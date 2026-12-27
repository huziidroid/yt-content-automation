"""Fit with real scoped decisions and PostgreSQL. Never contact providers."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import select
from test_analytics_isolation import connect, headers
from test_analytics_isolation import studio as studio
from test_local_feedback import clip_job

from app.core import db
from app.entrypoints.worker import runner
from app.modules.analytics.public import capture
from app.modules.assets.public import Asset
from app.modules.clipping import ranker
from app.modules.clipping.brief import snapshot
from app.modules.clipping.public import Draft
from app.modules.jobs.public import Artifact, Job
from app.modules.projects.api.v1.router import ClipOptions
from app.modules.projects.public import Project


def options(account=""):
    return dict(personalize=True, destination=account, genre="Gaming")


def choices(first="Direct start", genre="Gaming"):
    hooks = ["Direct start", "Question"]
    if first != hooks[0]:
        hooks.reverse()
    return [
        dict(
            genre=genre,
            story=dict(hook=hook),
            start=60 * i,
            end=60 * (i + 1),
            peak=60 * i + 20,
            outputSeconds=60,
            status="Checked",
            checks=[],
            score=90 - i,
            editorialOrder=i + 1,
        )
        for i, hook in enumerate(hooks)
    ]


def reviews(owner, prefer="Question", count=12, account="", early=None, **changes):
    ids = []
    with db.workspace(owner), db.Session.begin() as session:
        settings = snapshot(session, ClipOptions(**(options(account) | changes)))
        for i in range(count):
            a = Asset(name="test", size=1, digest=db.uid() * 2)
            session.add(a)
            session.flush()
            project = Project(asset=a.id, title="Training recording")
            session.add(project)
            session.flush()
            job = Job(
                project=project.id,
                kind="clip",
                key=db.uid(),
                state="done",
                pending=False,
                params=settings | {"asset": a.id},
                result=dict(spoken=changes.get("language", "en")),
            )
            session.add(job)
            session.flush()
            first = "Direct start" if prefer == "Question" else "Question"
            for info in choices(first):
                decision = "keep" if info["story"]["hook"] == prefer else "reject"
                if early is not None:
                    info["genre"] = settings["genre"]
                    info["story"] = {"hook": "Direct start"}
                    offset = (3 + i % 9) if (decision == "keep") == early else (57 - i % 9)
                    info["peak"] = info["start"] + offset
                d = Draft(id=db.uid(), project=project.id, job=job.id, info=info, decision=decision)
                session.add(d)
                session.flush()
                capture(session, d, decision)
                ids.append(d.id)
    return ids


def read(owner, job, spoken="en", lock=False):
    with db.workspace(owner), db.Session() as session:
        return ranker.for_job(session, job, spoken, lock=lock)


def test_opposite_models_and_pool_reuse(studio):
    _, a, b = studio
    account = connect(a, "only")
    reviews(a)
    reviews(a, "Direct start", account=account)
    reviews(b, "Direct start")
    shared = clip_job(a, **options())
    channel = clip_job(a, **options(account))
    other = clip_job(b, **options())
    assert not read(b, shared) and not read(a, other)
    assert not read(a, channel, "hi")
    assert not read(a, clip_job(a, **options(), prompt="explicit"))
    assert not read(a, clip_job(a, **options(), ratio="4:5"))
    assert not read(a, clip_job(a, personalize=True, genre="Auto"))
    assert not read(a, clip_job(a))
    assert "weights" not in str(shared.brief())

    def run(task):
        owner, job, first, expected = task
        models = read(owner, job)
        rows = choices(first)
        report = ranker.apply(rows, models, 1)
        assert report == dict(recordings=12, minimum=12, ready=True, changed=True)
        assert rows[0]["story"]["hook"] == expected and rows[0]["score"] == 89

    jobs = [
        (a, shared, "Direct start", "Question"),
        (b, other, "Question", "Direct start"),
        (a, channel, "Question", "Direct start"),
    ]
    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(run, jobs * 5))


def test_cutoff_undo_and_deleted_project(studio):
    client, a, _ = studio
    ids = reviews(a)
    job = clip_job(a, **options())
    assert read(a, job, lock=True)["Gaming"].weights
    for decision in ("review", "keep"):
        client.patch(
            f"/api/v1/drafts/{ids[-1]}?decision={decision}", headers=headers(a)
        ).raise_for_status()
        assert read(a, job)["Gaming"].count == 11
    next_job = clip_job(a, **options())
    assert read(a, next_job)["Gaming"].weights
    with db.workspace(a), db.Session.begin() as session:
        d = session.get(Draft, ids[0])
        session.get(Project, d.project).deleted_at = db.now()
        session.get(Draft, ids[2]).info = {"revision": "edited"}
    assert read(a, next_job)["Gaming"].count == 10
    reviews(a, count=2)
    assert read(a, next_job)["Gaming"].count == 10
    assert read(a, clip_job(a, **options()))["Gaming"].weights


@pytest.mark.parametrize("change", ["reset", "disconnect", "undo", None])
def test_worker_checks_current_training_scope(studio, monkeypatch, tmp_path, change):
    client, a, _ = studio
    account = connect(a, "channel")
    ids = reviews(a, account=account)
    job = clip_job(a, **options(account), limit=1)
    with db.workspace(a), db.Session.begin() as session:
        session.get(Job, job.id).token = "preview"
        session.add(Artifact(job=job.id, step="transcript", data={"language": "en"}))
        session.add(Artifact(job=job.id, step="rank", data={"moments": choices()}))
    monkeypatch.setattr(runner, "DATA", tmp_path)

    def render(step, asset, params, prior, folder, progress):
        (folder / "partial").touch()
        assert len(prior["rank"]["moments"]) == 1
        assert prior["rank"]["moments"][0]["story"]["hook"] == "Question"
        if change == "reset":
            client.post(f"/api/v1/niches/{a}/state?action=reset").raise_for_status()
        elif change == "disconnect":
            from app.modules.niches.public import Account

            with db.workspace(a), db.Session.begin() as session:
                session.delete(session.get(Account, account))
        elif change == "undo":
            client.patch(
                f"/api/v1/drafts/{ids[0]}?decision=review", headers=headers(a)
            ).raise_for_status()
        return {"drafts": prior["rank"]["moments"]}

    monkeypatch.setattr("app.modules.media.services.process", render)
    with db.workspace(a):
        if change:
            with pytest.raises((RuntimeError, ValueError), match="preferences changed"):
                runner.run(job.id, "previews", "preview")
            assert not list(tmp_path.rglob("partial"))
        else:
            runner.run(job.id, "previews", "preview")
        with db.Session() as session:
            current = session.get(Job, job.id)
            if change:
                assert current.result is None
            else:
                assert current.result["localRanker"]["changed"]
                assert "weights" not in str(current.brief())


def test_quality_guards_and_validation():
    rows = choices()
    diff = ranker.features(rows[1] | rows[1]["story"]) - ranker.features(rows[0] | rows[0]["story"])
    good = (diff, False, 1)
    assert not ranker.fit([good] * 11).weights
    assert not ranker.fit([(diff, True, 1)] * 12).weights
    assert not ranker.fit([(-diff, False, 1)] * 4 + [good] * 8).weights
    model = ranker.fit([good] * 12)
    assert model.weights
    for patch in (
        {"checks": ["bad"]},
        {"score": 81},
        {"status": "Review"},
        {"promo": True},
        {"visualWarning": "invalid"},
        {"genre": "Interview"},
    ):
        rows = choices()
        rows[1].update(patch)
        assert not ranker.apply(rows, {"Gaming": model}, 1)["changed"]


def test_repeated_links_language_and_opt_out(studio):
    _, owner, _ = studio
    reviews(owner, count=12, personalize=False)
    assert not read(owner, clip_job(owner, **options()))
    ids = reviews(owner)
    with db.workspace(owner), db.Session.begin() as session:
        for did in ids[:4:2]:
            project = session.get(Project, session.get(Draft, did).project)
            project.link_hash = "same-url"
    job = clip_job(owner, **options())
    assert read(owner, job)["Gaming"].count == 11
    assert not read(owner, job, "auto")
    with db.workspace(owner), db.Session.begin() as session:
        session.get(Project, job.project).link_hash = "same-url"
    assert read(owner, job)["Gaming"].count == 10


def test_shared_and_account_skip_lists_and_stale_retry(studio, monkeypatch, tmp_path):
    from app.modules.clipping.preferences import freeze

    client, owner, _ = studio
    account = connect(owner, "only")
    ids = reviews(owner, count=1, account=account)
    with db.workspace(owner), db.Session.begin() as session:
        asset = session.get(Project, session.get(Draft, ids[0]).project).asset
        for target in (account, ""):
            p = snapshot(session, ClipOptions(**options(target), fresh=True))
            assert bool(freeze(session, p | {"asset": asset})["avoid"]) == bool(target)
    job = clip_job(owner, **options(account))
    with db.workspace(owner), db.Session.begin() as session:
        session.get(Job, job.id).state = "cancelled"
    client.post(f"/api/v1/niches/{owner}/state?action=reset").raise_for_status()
    assert not read(owner, job)
    response = client.post(f"/api/v1/jobs/{job.id}/retry", headers=headers(owner))
    response.raise_for_status()
    retry = response.json()["id"]
    with db.workspace(owner), db.Session.begin() as session:
        session.get(Job, retry).token = "retry"
        session.add(Artifact(job=retry, step="transcript", data={"language": "en"}))
        session.add(Artifact(job=retry, step="signals", data={}))

    def process(step, asset, params, prior, folder, progress):
        assert not params["personalize"] and not params["preferences"] and not params["avoid"]
        if step == "rank":
            return {"moments": choices()}
        assert prior["rank"]["standardOnly"]
        return {"drafts": prior["rank"]["moments"]}

    monkeypatch.setattr(runner, "DATA", tmp_path)
    monkeypatch.setattr("app.modules.media.services.process", process)
    with db.workspace(owner):
        runner.run(retry, "rank", "retry")
        runner.run(retry, "previews", "retry")
        with db.Session() as session:
            assert session.get(Job, retry).result["localRanker"] is None


@pytest.mark.parametrize("signal", ["reviews", "watch", "conflict", "rule"])
def test_combined_worker_uses_one_audience(studio, monkeypatch, tmp_path, signal):
    from test_local_feedback import collect, upload_history

    from app.modules.analytics import feedback

    _, owner, other = studio
    account = upload_history(owner, "youtube", "one", setting="Gaming")
    collect(monkeypatch, owner, account)
    reviews(owner, account=account, early=True)
    job = clip_job(owner, genre="Gaming", limit=1)
    p = job.params
    assert p["personalize"] and p["destination"] == p["feedbackScope"]["account"] == account
    assert read(owner, job)["Gaming"].weights
    assert not read(other, job)
    assert feedback.publication_context(p, "en", {})
    rows = choices()
    rows[0]["story"]["hook"] = "Specific opening"
    if signal == "reviews":
        rows.reverse()
        rows[0].update(peak=115, editorialOrder=1)
        rows[1].update(peak=5, editorialOrder=2)
    if signal == "conflict":
        rows[0]["peak"] = 5
        rows[1]["peak"] = 115
    if signal == "rule":
        rows[0]["ruleBonus"] = 3
    with db.workspace(owner), db.Session.begin() as session:
        assert feedback.for_run(session, job, "en")["Gaming"].value == "Question"
        session.add(Artifact(job=job.id, step="transcript", data={"language": "en"}))
        session.add(Artifact(job=job.id, step="rank", data={"moments": rows}))
        session.get(Job, job.id).token = "attempt"
    monkeypatch.setattr(runner, "DATA", tmp_path)

    def render(step, asset, params, prior, folder, progress):
        assert len(prior["rank"]["moments"]) == 1
        first = prior["rank"]["moments"][0]
        assert first["story"]["hook"] == ("Specific opening" if signal == "rule" else "Question")
        return dict(drafts=[first])

    monkeypatch.setattr("app.modules.media.services.process", render)
    with db.workspace(owner):
        runner.run(job.id, "previews", "attempt")
        with db.Session() as session:
            result = session.get(Job, job.id).result
            assert result["localRanker"]["ready"]
            assert result["localRanker"]["changed"] == (signal == "reviews")
            assert result["watchRanking"] == {
                "ready": True,
                "changed": signal != "rule",
            }


def test_auto_shared_off_and_conflicting_destinations(studio):
    from fastapi import HTTPException

    from app.modules.clipping.preferences import freeze

    _, owner, b = studio
    a = connect(owner, "a")
    second = connect(owner, "sibling", "instagram")
    outside = connect(b, "other")
    ids = reviews(owner, count=1, personalize=False, account=a, feedbackTarget="off")
    with db.workspace(owner), db.Session() as session:
        shared = snapshot(session, ClipOptions())
        assert shared["destination"] == "" and not shared["feedbackScope"]
        for key in [outside, second]:
            with pytest.raises(HTTPException):
                snapshot(session, ClipOptions(destination=a, feedbackTarget=key))
        with pytest.raises(HTTPException):
            snapshot(session, ClipOptions(destination=outside))
        asset = session.get(Project, session.get(Draft, ids[0]).project).asset
        for target in (a, second, ""):
            p = snapshot(
                session,
                ClipOptions(
                    fresh=True,
                    personalize=False,
                    destination=target,
                    genre="Gaming",
                    feedbackTarget="off",
                ),
            )
            assert bool(freeze(session, p | {"asset": asset})["avoid"]) == (target == a)


def test_legacy_watch_account_cannot_train_shared_or_another_model(studio):
    from sqlalchemy import select

    _, owner, _ = studio
    dest = connect(owner, "channel")
    other = connect(owner, "second", "instagram")
    reviews(owner)
    with db.workspace(owner), db.Session.begin() as session:
        for job in session.scalars(select(Job)):
            job.params = job.params | {"feedbackScope": {"owner": owner, "account": dest}}
    assert not read(owner, clip_job(owner, **options()))
    assert read(owner, clip_job(owner, **options(dest)))["Gaming"].weights
    assert not read(owner, clip_job(owner, **options(other)))
    with db.workspace(owner), db.Session.begin() as session:
        for job in session.scalars(select(Job).filter_by(state="done")):
            job.params = job.params | {"destination": other}
    assert not read(owner, clip_job(owner, **options(dest)))
    assert not read(owner, clip_job(owner, **options(other)))


def test_blended_ranking_remains_isolated_when_another_niche_reverses(studio, monkeypatch):
    from test_local_feedback import collect, upload_history

    from app.modules.analytics import feedback
    from app.modules.analytics.public import Observation
    from app.modules.clipping.preferences import apply_examples

    _, a, b = studio
    jobs = {}
    for owner, hook, prefer in [(a, "Question", "Direct start"), (b, "Direct start", "Question")]:
        account = upload_history(owner, "instagram", owner, winning=hook, setting="Gaming")
        collect(monkeypatch, owner, account)
        reviews(owner, prefer=prefer, account=account)
        jobs[owner] = clip_job(owner, **options(account))

    def decide(owner):
        job = jobs[owner]
        with db.workspace(owner), db.Session() as session:
            model = ranker.for_job(session, job, "en")
            assert model["Gaming"].weights
            pattern = feedback.for_run(session, job, "en")
            rows = choices()
            ranker.apply(rows, model, 1)
            apply_examples(rows, pattern, 1, models=model)
            return model["Gaming"].weights, rows[0]["story"]["hook"]

    baseline = decide(a)
    assert baseline[1] == "Question" and decide(b)[1] == "Direct start"
    with db.workspace(b), db.Session.begin() as session:
        for obs in session.scalars(select(Observation).filter_by(window="72")):
            value = obs.metrics["ig_reels_avg_watch_time"]
            obs.metrics = obs.metrics | {"ig_reels_avg_watch_time": 34000 - value}
    assert decide(b)[1] == "Question"
    assert decide(a) == baseline
