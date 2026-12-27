"""Real tenant policies, receipts and read workflow. Only provider replies are synthetic."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from sqlalchemy import select
from test_analytics_isolation import connect, headers
from test_analytics_isolation import studio as studio

from app.core import db
from app.entrypoints.worker import runner
from app.modules.analytics import activities, feedback
from app.modules.analytics.public import Grant, Observation, Publication, Run, receipt
from app.modules.assets.public import Asset
from app.modules.clipping.brief import snapshot
from app.modules.clipping.preferences import apply_examples
from app.modules.editor.public import Revision
from app.modules.jobs.public import Artifact, Job, submit
from app.modules.projects.api.v1.router import ClipOptions
from app.modules.projects.public import Project


def upload_history(
    owner, platform, marker, winning="Question", count=6, genre="Gaming", setting="Auto", length=60
):
    account = connect(owner, marker, platform)
    with db.workspace(owner), db.Session.begin() as session:
        session.add(Grant(account=account, enabled=True, status="ready", credential="fixture"))
        session.flush()
        options = snapshot(session, ClipOptions(length=length, genre=setting))
        for i in range(count):
            asset = Asset(name="source", size=100, digest=db.uid() * 2)
            session.add(asset)
            session.flush()
            project = Project(title=marker, asset=asset.id)
            session.add(project)
            session.flush()
            revision = Revision(project=project.id, name="Local", edit={})
            session.add(revision)
            session.flush()
            won = i % 2 == 0
            hook = winning if won else ("Direct start" if winning == "Question" else "Question")
            edit = dict(
                story={"hook": hook},
                genre=genre,
                format=setting,
                layout="fit",
                outputSeconds=length,
                context=feedback.publication_context(options, "en", {}),
            )
            job = Job(
                project=project.id,
                kind="publish",
                pending=False,
                state="done",
                key=db.uid(),
                params=dict(
                    title=marker,
                    platform=platform,
                    binding=account,
                    asset=asset.id,
                    revision=revision.id,
                    account=marker,
                    editorial=edit,
                ),
            )
            session.add(job)
            session.flush()
            receipt(session, job, {"remote": str(i)}, "c" * 64)
    return account


def collect(monkeypatch, owner, account, hours=74, incomplete=False):
    def report(profile, grant, publication):
        assert profile.id == grant.account == publication.account == account
        strong = int(publication.remote) % 2 == 0
        return dict(
            status="verified",
            published_at=publication.published_at or db.now() - timedelta(hours=120),
            metrics={"publicViews": 1000}
            if incomplete
            else dict(
                views=520,
                averageViewPercentage=85 if strong else 32,
                start="2026-11-01",
                through="2026-11-03",
            )
            if profile.platform == "youtube"
            else dict(views=540, ig_reels_avg_watch_time=25000 if strong else 9000),
        )

    monkeypatch.setattr(activities, "fetch", report)
    monkeypatch.setattr(activities, "now", lambda: db.now() - timedelta(hours=120 - hours))
    with db.workspace(owner), db.Session.begin() as session:
        run = session.scalar(select(Run).filter_by(account=account, state="pending"))
        if not run:
            grant = session.scalar(select(Grant).filter_by(account=account))
            run = Run(account=account, generation=grant.generation)
            session.add(run)
            session.flush()
        for p in session.scalars(select(Publication).filter_by(account=account)):
            p.next_check = activities.now()
    for _ in range(210):
        if not activities.sync(run.id):
            return
    raise AssertionError("refresh never completed")


def clip_job(owner, **settings):
    with db.workspace(owner), db.Session.begin() as session:
        asset = Asset(name="next", size=10, digest="00000001" + db.uid())
        session.add(asset)
        session.flush()
        p = Project(title="new", asset=asset.id)
        session.add(p)
        session.flush()
        options = snapshot(session, ClipOptions(**settings))
        return submit(session, p.id, "clip", options | {"asset": asset.id})


def read(owner, job, language="en"):
    with db.workspace(owner), db.Session() as session:
        return feedback.for_run(session, job, language)


def candidates():
    return [
        dict(
            genre="Gaming",
            story=dict(hook=h),
            outputSeconds=60,
            score=90 - i,
            status="Checked",
            layout="fit",
            editorialOrder=i + 1,
        )
        for i, h in enumerate(["Direct start", "Question"])
    ]


def test_scopes_and_reversal(studio, monkeypatch):
    client, a, b = studio
    yt = upload_history(a, "youtube", "channel")
    ig = upload_history(a, "instagram", "reels", "Direct start")
    foreign = upload_history(b, "instagram", "other", "Direct start")
    for owner, account in [(a, yt), (a, ig), (b, foreign)]:
        collect(monkeypatch, owner, account)
    assert not read(a, clip_job(a))
    assert not read(b, clip_job(b, feedbackTarget="off"))
    job = clip_job(a, feedbackTarget=yt)
    assert "averageViewPercentage" not in str(job.params)
    assert not read(b, job) and not read(a, job, "hi")
    assert not read(a, clip_job(a, feedbackTarget=yt, genre="Gaming"))
    assert not read(a, clip_job(a, feedbackTarget=yt, length=30))
    assert read(a, clip_job(a, feedbackTarget=yt, personalize=True, destination=yt))
    assert not read(a, clip_job(a, feedbackTarget=yt, prompt="a particular moment"))
    alt = clip_job(a, feedbackTarget=ig)
    other = clip_job(b)
    checks = [(a, job, "Question"), (a, alt, "Direct start"), (b, other, "Direct start")]

    def verify(case):
        owner, record, expected = case
        assert read(owner, record) == {"Gaming": feedback.Example("hook", expected, 60, 60)}

    with ThreadPoolExecutor(6) as pool:
        list(pool.map(verify, checks * 6))
    body = client.get("/api/v1/analytics?overview=true", headers=headers(a)).json()
    assert all(r["feedback"]["active"] for r in body["accounts"])
    assert "other" not in str(body) and "learnFrom" not in str(body)
    collect(monkeypatch, a, yt, 120)
    assert read(a, job)
    with db.workspace(a), db.Session.begin() as session:
        obs = session.scalar(select(Observation).filter_by(account=yt, window="72"))
        obs.metrics = obs.metrics | {
            "averageViewPercentage": 32 if obs.metrics["averageViewPercentage"] == 85 else 85
        }
    assert not read(a, clip_job(a, feedbackTarget=yt))
    assert read(a, alt)
    client.post(f"/api/v1/niches/{a}/state?action=reset").raise_for_status()
    assert not read(a, job) and not read(a, alt)
    verify(checks[2])


@pytest.mark.parametrize("change", ["pause", "reset", None])
def test_worker_rechecks_feedback_before_commit(studio, monkeypatch, tmp_path, change):
    client, owner, _ = studio
    account = upload_history(owner, "instagram", "ig")
    collect(monkeypatch, owner, account)
    job = clip_job(owner, limit=1)
    with db.workspace(owner), db.Session.begin() as session:
        session.add(Artifact(job=job.id, step="transcript", data={"language": "en"}))
        session.add(Artifact(job=job.id, step="rank", data={"moments": candidates()}))
        session.get(Job, job.id).token = "token"
    monkeypatch.setattr(runner, "DATA", tmp_path)

    def render(step, asset, params, prior, folder, progress):
        first = prior["rank"]["moments"][0]
        assert first["story"]["hook"] == "Question"
        if change:
            path = (
                f"/api/v1/analytics/accounts/{account}/pause"
                if change == "pause"
                else f"/api/v1/niches/{owner}/state?action=reset"
            )
            client.post(path, headers=headers(owner)).raise_for_status()
        return {"drafts": [first]}

    monkeypatch.setattr("app.modules.media.services.process", render)
    with db.workspace(owner):
        if change:
            with pytest.raises(
                (RuntimeError, ValueError), match="Feedback changed|preferences changed"
            ):
                runner.run(job.id, "previews", "token")
            assert not read(owner, job)
        else:
            runner.run(job.id, "previews", "token")
        with db.Session() as session:
            result = session.scalar(select(Artifact).filter_by(job=job.id, step="previews"))
            if change:
                assert result is None
            else:
                assert result.data["drafts"][0]["story"]["hook"] == "Question"


def test_ties_checks_incomplete_and_expired_evidence():
    for bad in (
        {},
        {"views": 99, "ig_reels_avg_watch_time": 1},
        {"views": 300, "ig_reels_avg_watch_time": float("nan")},
    ):
        assert feedback.native_value("instagram", bad) is None
    assert feedback.native_value("youtube", {"publicViews": 50000}) is None
    assert not feedback.publication_context({"feedbackTarget": "auto"}, None, {})
    assert not feedback.patterns([({"context": {}}, 55)])[1]
    examples = {"Gaming": feedback.Example("hook", "Question", 60, 60)}
    for edit in (
        {"checks": ["missing ending"]},
        {"score": 80},
        {"status": "Review"},
        {"outputSeconds": 10},
        {"genre": "Commentary"},
    ):
        rows = candidates()
        rows[1].update(edit)
        assert not apply_examples(rows, examples, 1)
    rows = candidates()
    assert apply_examples(rows, examples, 1)
    assert rows[0]["score"] == 89 and rows[0]["editorialOrder"] == 1


def test_delayed_reports_expire_and_exclude_current_source(studio, monkeypatch):
    _, owner, _ = studio
    account = upload_history(owner, "youtube", "channel")
    collect(monkeypatch, owner, account, incomplete=True)
    assert not read(owner, clip_job(owner))
    with db.workspace(owner), db.Session() as session:
        post = session.scalar(select(Publication))
        assert post.next_check == post.published_at + timedelta(hours=84)
        asset = post.details["asset"]
    collect(monkeypatch, owner, account, hours=84)
    job = clip_job(owner)
    assert read(owner, job)
    job.params = job.params | {"asset": asset}
    assert not read(owner, job)
    with db.workspace(owner), db.Session.begin() as session:
        session.scalar(select(Observation).filter_by(window="72")).observed_at = (
            db.now() - timedelta(days=31)
        )
    assert not read(owner, clip_job(owner))


def test_layout_and_control_group():
    assert feedback.control_group("00000005")
    assert not feedback.control_group("00000006")
    ctx = dict(language="en", ratio="9:16", length=60, pacing=True, captions=True, framing="auto")
    edit = dict(context=ctx, format="Auto", genre="Gaming", outputSeconds=60, hook="Question")
    rows = [(edit | {"layout": "fit" if i < 3 else "fill"}, 80 - i) for i in range(6)]
    _, choices = feedback.patterns(rows)
    assert list(choices.values()) == [feedback.Example("layout", "fit", 60, 60)]
    ctx["framing"] = "fit"
    assert not feedback.patterns(rows)[1]


def test_watch_preference_can_overcome_quality_gap_and_promote_multiple():
    patterns = {"Gaming": feedback.Example("hook", "Question", 60, 60)}
    rows = candidates()
    rows[1]["score"] = 83
    rows.append(rows[1] | dict(editorialOrder=3, score=82))
    assert apply_examples(rows, patterns, 2)
    assert [c["originalOrder"] for c in rows] == [2, 3, 1]
    assert [c["score"] for c in rows] == [83, 82, 90]
    rows = candidates()
    rows[0]["ruleBonus"] = 3
    assert not apply_examples(rows, patterns, 2)


def test_youtube_reporting_is_separate_from_derived_ranking(studio, monkeypatch):
    _, owner, _ = studio
    account = upload_history(owner, "youtube", "channel")
    collect(monkeypatch, owner, account)
    job = clip_job(owner)
    assert read(owner, job)
    collect(monkeypatch, owner, account, 80)
    assert read(owner, job)
    monkeypatch.setenv("YOUTUBE_WATCH_RANKING_APPROVED", "0")
    assert not read(owner, job)
    assert clip_job(owner).params["feedbackScope"] is None


def test_watch_model_tolerates_one_outlier_with_history_but_not_a_reversal():
    ctx = dict(language="en", ratio="9:16", length=60, pacing=True, captions=True, framing="auto")
    edit = dict(context=ctx, format="Auto", genre="Gaming", outputSeconds=60)
    rows = [
        (edit | dict(hook=h), v)
        for i in range(6)
        for h, v in (("Question", 20 if i == 5 else 80), ("Direct start", 40))
    ]
    assert next(iter(feedback.patterns(rows)[1].values())).value == "Question"
    assert not feedback.patterns(list(reversed(rows)))[1]


def test_watch_model_counts_distinct_sources(studio, monkeypatch):
    _, owner, _ = studio
    account = upload_history(owner, "instagram", "same-link")
    collect(monkeypatch, owner, account)
    job = clip_job(owner)
    assert read(owner, job)
    with db.workspace(owner), db.Session.begin() as session:
        a, b = session.scalars(select(Project).filter_by(title="same-link").limit(2))
        assert a.asset != b.asset
        a.link_hash = b.link_hash = "a" * 64
    assert not read(owner, job)


def test_watch_can_counter_generic_question_bias():
    patterns = {"Gaming": feedback.Example("hook", "Direct start", 60, 60)}
    for gap, changed in [(16, True), (19, False)]:
        direct, question = candidates()
        direct["score"] = question["score"] - gap
        rows = [question, direct]
        assert apply_examples(rows, patterns, 1) is changed
        assert direct["score"] == question["score"] - gap
