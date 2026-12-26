import json
import os
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from app.core.db import engine, uid
from app.core.registry import metadata
from app.modules.jobs.api.v1 import router as jobs
from app.modules.projects.public import Project
from app.modules.providers import activities, services
from app.modules.providers.api.v1 import router as api


def test_price_and_selection(monkeypatch):
    model = "Seedance Pro"
    row = dict(endpoint_id=services.SHOTS[model][0], currency="USD", unit="second", unit_price=0.14)
    monkeypatch.setattr(services, "request", lambda *a, **kw: {"prices": [row]})
    assert services.price(model, "fake") == 70
    row["unit"] = "tokens"
    with pytest.raises(ValueError):
        services.price(model, "fake")
    payload = services.review_payload([{"id": "chosen", "text": "spoken passage"}])
    answer = {
        "ranking": [
            {
                "id": "chosen",
                "reason": "Clear opening",
                "headline": "A clear opening",
                "caution": "",
            }
        ]
    }
    monkeypatch.setattr(
        services,
        "request",
        lambda *a, **kw: {"candidates": [{"content": {"parts": [{"text": json.dumps(answer)}]}}]},
    )
    assert services.review(payload, "fake")["draft"] == "chosen"
    answer["ranking"][0]["id"] = "unknown"
    with pytest.raises(ValueError):
        services.review(payload, "fake")


def test_download_host(tmp_path):
    for url in (
        "https://fal.media.example.org/f.mp4",
        "http://fal.media/a",
        "https://fal.media@elsewhere.example/",
    ):
        with pytest.raises(ValueError):
            services.download(url, tmp_path / "output")


@pytest.fixture
def isolated(monkeypatch):
    from app.modules.projects.api.v1 import router as projects

    schema = "test_" + uid()
    sandbox = engine.execution_options(schema_translate_map={None: schema})
    sessions = sessionmaker(sandbox, expire_on_commit=False)
    for module in (api, jobs, activities, projects):
        monkeypatch.setattr(module, "Session", sessions)
    monkeypatch.setattr(services, "key", lambda _: "fake")
    monkeypatch.setattr(services, "price", lambda *_: 20)
    with engine.begin() as conn:
        conn.execute(text("CREATE SCHEMA " + schema))
    try:
        metadata.create_all(sandbox)
        yield sessions
    finally:
        with engine.begin() as conn:
            conn.execute(text("DROP SCHEMA " + schema + " CASCADE"))


@pytest.mark.skipif(
    not os.getenv("STUDIO_TEST_POSTGRES"), reason="Opt in to an isolated PostgreSQL schema"
)
def test_one_approval_one_charge(monkeypatch, isolated):
    sessions = isolated
    with sessions.begin() as db:
        p = Project(title="Provider test")
        db.add(p)
        db.flush()

    def quote():
        return api.quote(api.Quote(model="Seedance Pro", project=p.id, prompt="A quiet landscape"))[
            "id"
        ]

    api.budget(api.Budget(cents=20))
    q1, q2 = quote(), quote()

    def attempt(q):
        try:
            return api.approve(q)["job"]
        except HTTPException as e:
            assert e.status_code == 409

    with ThreadPoolExecutor(4) as pool:
        ids = list(pool.map(attempt, [q1, q2, q1, q2]))
    assert ids.count(None) == 2 and len(set(ids)) == 2
    job = next(filter(bool, ids))
    assert jobs.action(job, "cancel")["state"] == "cancelled"
    calls = []
    monkeypatch.setattr(services, "enqueue", lambda *a: calls.append(a) or "task")
    jid = api.approve(quote())["job"]
    assert activities.check(jid) == "waiting"

    def transient(*a):
        raise httpx.ReadTimeout("temporary")

    monkeypatch.setattr(services, "poll", transient)
    assert activities.check(jid) == "waiting"
    monkeypatch.setattr(services, "poll", lambda *a: "mock")
    monkeypatch.setattr(
        activities, "save_shot", lambda *a: {"name": "shot.mp4", "digest": uid(), "size": 64}
    )
    assert activities.check(jid) == "done"
    assert activities.check(jid) == "done" and len(calls) == 1
    assert api.status()["reserved"] == 20
    api.budget(api.Budget(cents=40))
    jid = api.approve(quote())["job"]
    monkeypatch.setattr(services, "price", lambda *_: 21)
    assert activities.check(jid) == "done"
    assert api.status()["reserved"] == 20
    assert len(calls) == 1


@pytest.mark.skipif(
    not os.getenv("STUDIO_TEST_POSTGRES"), reason="Opt in to an isolated PostgreSQL schema"
)
def test_explore_download_is_bound_to_selected_video(isolated):
    from app.modules.explore.public import Source
    from app.modules.jobs.public import Job
    from app.modules.projects.api.v1 import router as projects

    with isolated.begin() as db:
        source = Source(url="https://www.youtube.com/watch?v=1EQ7PzTgEMY", info={})
        db.add(source)
        db.flush()
        p = Project(title="Test", source=source.id)
        db.add(p)
        db.flush()
    params = projects.ClipOptions(limit=10, words=True)

    def start(_):
        return projects.clip(p.id, params, uid())["id"]

    with ThreadPoolExecutor(4) as pool:
        ids = set(pool.map(start, range(8)))
    assert len(ids) == 1
    with isolated() as db:
        job = db.get(Job, ids.pop())
        assert job.kind == "download" and job.params["url"] == source.url
        assert job.params["generate"] == params.model_dump()
        assert "params" not in job.brief()
    link = projects.Link(url="https://example.com/movie.mp4?token=private", options=params)
    with ThreadPoolExecutor(4) as pool:
        ids = set(pool.map(lambda _: projects.from_link(link, uid())["id"], range(8)))
    assert len(ids) == 1


def test_model_estimates_are_private_and_fail_closed(monkeypatch):
    from decimal import Decimal

    published = {
        "Seedance 2.5",
        "Seedance 2",
        "Seedance 2 Fast",
        "Seedance 2 Mini",
        "Gemini Omni 1.1 Flash",
        "Kling 4.0",
        "Kling 3.0",
        "Kling 3.0 Pro",
        "Kling 3.0 Turbo",
        "MiniMax H3 Max",
        "Wan 3.0",
        "Veo 3.1",
    }
    assert published <= set(services.SHOTS)

    def estimate(url, key, body):
        assert url.endswith("/pricing/estimate")
        (item,) = body["items"]
        settings = item["input"]
        assert settings["prompt"] == "A silent shot of a landscape"
        assert settings["aspect_ratio"] == "9:16"
        assert not settings.get("generate_audio") and not settings.get("audio")
        return dict(
            status="complete",
            currency="USD",
            confidence=confidence,
            cost_subtotal=str(Decimal("0.281")),
            items=[dict(endpoint_id=item["endpoint_id"], status="complete", warnings=warnings)],
        )

    monkeypatch.setattr(services, "request", estimate)
    confidence, warnings = "exact", []
    for model in published:
        assert services.price(model, "fake") == 29
    confidence = "approximate"
    with pytest.raises(ValueError):
        services.price("Seedance 2", "fake")
    confidence, warnings = "exact", ["Unknown duration"]
    with pytest.raises(ValueError):
        services.price("Seedance 2", "fake")


def make_job(sessions):
    with sessions.begin() as db:
        p = Project(title="Provider delivery")
        db.add(p)
        db.flush()
    api.budget(api.Budget(cents=20))
    quote = api.quote(api.Quote(model="Seedance Pro", project=p.id, prompt="A landscape"))
    return quote["id"], api.approve(quote["id"])["job"]


pg = pytest.mark.skipif(
    not os.getenv("STUDIO_TEST_POSTGRES"), reason="Needs isolated PostgreSQL schema"
)


@pg
def test_recheck_key_after_pricing(monkeypatch, isolated):
    _, jid = make_job(isolated)
    calls = []

    def change(*args):
        monkeypatch.setattr(services, "key", lambda *_: "other")
        return 20

    monkeypatch.setattr(services, "price", change)
    monkeypatch.setattr(services, "enqueue", lambda *args: calls.append(args))
    assert activities.check(jid) == "done"
    assert not calls and api.status()["reserved"] == 0


@pg
def test_overlap_and_invoice(monkeypatch, isolated):
    from threading import Barrier

    oid, jid = make_job(isolated)
    barrier = Barrier(2, timeout=5)
    calls = []

    def price(*args):
        barrier.wait()
        return 20

    monkeypatch.setattr(services, "price", price)
    monkeypatch.setattr(services, "enqueue", lambda *args: calls.append(args) or "shot123")
    with ThreadPoolExecutor(2) as pool:
        assert list(pool.map(activities.check, [jid, jid])) == ["waiting", "waiting"]
    assert len(calls) == 1
    with pytest.raises(HTTPException):
        api.invoice(oid, api.Budget(cents=0))
    monkeypatch.setattr(services, "poll", lambda *args: None)
    assert activities.check(jid) == "waiting"
    assert api.status()["activity"][0]["remote"] == "shot123"


@pg
@pytest.mark.parametrize("state", ["reserved", "submitting", "waiting"])
def test_interrupted_request(monkeypatch, isolated, state):
    import asyncio

    from app.modules.jobs import activities as worker
    from app.modules.providers.public import Operation

    oid, jid = make_job(isolated)
    monkeypatch.setattr(worker, "Session", isolated)
    with isolated.begin() as db:
        op = db.get(Operation, oid)
        op.state = state
        if state == "waiting":
            op.remote = "remote123"
    asyncio.run(worker.mark_failed(jid))
    report = api.status()
    if state == "reserved":
        assert report["reserved"] == 0 and not report["activity"]
    else:
        assert report["reserved"] == 20 and report["activity"][0]["state"] == "review"
        if state == "waiting":
            assert report["activity"][0]["remote"] == "remote123"
        for _ in range(2):
            api.invoice(oid, api.Budget(cents=14))
            assert api.status()["reserved"] == 14


@pg
def test_export_kept_is_idempotent_and_uses_matching_captions(monkeypatch, isolated, tmp_path):
    from sqlalchemy import select

    from app.modules.assets.public import Asset
    from app.modules.clipping.public import Draft
    from app.modules.editor.api.v1 import router as editor
    from app.modules.editor.public import Revision
    from app.modules.jobs.public import Artifact, Job

    monkeypatch.setattr(editor, "Session", isolated)
    with isolated.begin() as db:
        asset = Asset(name="local.mp4", digest=uid(), size=100)
        db.add(asset)
        db.flush()
        p = Project(title="Local", asset=asset.id)
        db.add(p)
        db.flush()
        job = Job(project=p.id, kind="clip", key=uid(), state="done")
        db.add(job)
        db.flush()
        cues = [dict(start=i, end=i + 2, text=str(i)) for i in (0, 10)]
        db.add(Artifact(job=job.id, step="transcript", data={"cues": cues}))
        drafts = [
            Draft(
                job=job.id,
                project=p.id,
                decision="keep",
                info=dict(
                    start=i, end=i + 5, layout="stage", title=str(i), captions="word", motion="pop"
                ),
            )
            for i in (0, 10)
        ]
        db.add_all(drafts)
        db.flush()
    request = editor.Kept(drafts=[d.id for d in drafts])
    with ThreadPoolExecutor(3) as pool:
        results = list(pool.map(lambda _: editor.export_kept(p.id, request), range(3)))
    assert len(set().union(*(r["jobs"] for r in results))) == 2
    with isolated() as db:
        edits = list(db.scalars(select(Revision.edit)))
        assert len(edits) == 2
        assert all(
            len(e["cues"]) == 1 and e["cues"][0]["start"] == e["start"] and e["motion"] == "pop"
            for e in edits
        )
    # A manual save takes precedence over the old bulk revision on just this clip.
    from app.entrypoints.worker import runner
    from app.modules.media import services as media

    monkeypatch.setattr(runner, "Session", isolated)
    monkeypatch.setattr(runner, "DATA", tmp_path)
    with isolated.begin() as db:
        db.get(Asset, asset.id).info = {"duration": 30}

    def save_trim(end):
        body = editor.Save(
            name="Square",
            draft=drafts[0].id,
            edit={"start": 1, "end": end, "ratio": "1:1", "volume": 0},
        )
        return editor.save(p.id, body)["id"]

    before = save_trim(4)
    current = save_trim(3)
    assert current != before and save_trim(3) == current
    exports = editor.export_kept(p.id, request)["jobs"]
    with isolated() as db:
        previews = db.scalars(select(Job).filter_by(kind="preview").order_by(Job.created)).all()
        assert len(previews) == 2
        assert len(set(exports).intersection(results[0]["jobs"])) == 1
        assert current in {db.get(Job, jid).params["revision"] for jid in exports}
        assert db.get(Draft, drafts[0].id).info["previewJob"] == previews[-1].id

    def rendered(step, asset, params, prior, folder, progress):
        return {"preview": params["revision"] + ".mp4", "end": params["edit"]["end"]}

    monkeypatch.setattr(media, "process", rendered)
    for job in reversed(previews):
        with isolated.begin() as db:
            db.get(Job, job.id).token = "attempt"
        runner.run(job.id, "revision", "attempt")
    with isolated() as db:
        info = db.get(Draft, drafts[0].id).info
        assert info["preview"] == current + ".mp4" and info["end"] == 3
        assert "previewJob" not in info
        assert db.get(Revision, before).edit["end"] == 4
    editor.decide(drafts[0].id, "reject")
    with pytest.raises(HTTPException):
        editor.export_kept(p.id, request)


@pg
def test_stale_pricing_failure_cannot_fail_winner(monkeypatch, isolated):
    from threading import Event

    _, jid = make_job(isolated)
    checking, submitted = Event(), Event()

    def stale(*args):
        checking.set()
        assert submitted.wait(timeout=5)
        raise httpx.ReadTimeout("timeout")

    monkeypatch.setattr(services, "price", stale)
    with ThreadPoolExecutor(1) as pool:
        loser = pool.submit(activities.check, jid)
        assert checking.wait(timeout=5)
        monkeypatch.setattr(services, "price", lambda *_: 20)
        monkeypatch.setattr(services, "enqueue", lambda *_: "paid_once")
        assert activities.check(jid) == "waiting"
        submitted.set()
        assert loser.result() == "waiting"
    report = api.status()["activity"][0]
    assert report["state"] == "waiting" and report["remote"] == "paid_once"


@pg
def test_music_source_queues_video_only_and_reuses_the_same_project(isolated):
    from app.modules.explore.public import Source
    from app.modules.jobs.public import Job
    from app.modules.projects.api.v1 import router as projects

    with isolated.begin() as db:
        s = Source(url="https://www.youtube.com/watch?v=abcdefghijk", info={"music": True})
        db.add(s)
        db.flush()
        p = Project(title="Music video", source=s.id)
        db.add(p)
        db.flush()
    settings = projects.ClipOptions(genre="Music")
    job = projects.clip(p.id, settings, uid())
    assert job["kind"] == "download"
    assert projects.clip(p.id, settings, uid())["id"] == job["id"]
    with isolated() as db:
        j = db.get(Job, job["id"])
        assert j.params["url"] == s.url
        assert j.params["generate"]["language"] == "off"


@pg
def test_worker_persists_track_detection_before_transfer(isolated, monkeypatch):
    from app.entrypoints.worker import runner
    from app.modules.explore.public import Source
    from app.modules.jobs.public import Job

    monkeypatch.setattr(runner, "Session", isolated)
    with isolated.begin() as db:
        s = Source(url="https://www.youtube.com/watch?v=abcdefghijk", info={})
        db.add(s)
        db.flush()
        p = Project(title="Silent clip", source=s.id)
        db.add(p)
        db.flush()
        j = Job(
            project=p.id,
            kind="download",
            key=uid(),
            token=uid(),
            state="running",
            params={"url": s.url},
        )
        db.add(j)
        db.flush()
    runner.remember_music(j.id, j.token)
    with isolated.begin() as db:
        assert db.get(Source, s.id).info["music"]
        assert db.get(Job, j.id).params["videoOnly"]
        db.get(Job, j.id).state = "failed"
    retried = jobs.action(j.id, "retry")
    with isolated() as db:
        assert db.get(Job, retried["id"]).params["videoOnly"]


@pytest.mark.skipif(not os.getenv("STUDIO_TEST_POSTGRES"), reason="Uses isolated Postgres")
def test_generation_settings_and_youtube_tracking(monkeypatch, isolated):
    from datetime import timedelta

    from app.core.db import now
    from app.modules.explore import performance
    from app.modules.explore.public import Source
    from app.modules.jobs.public import Job
    from app.modules.projects.api.v1 import router as projects
    from app.modules.projects.public import Project

    monkeypatch.setattr(performance, "Session", isolated)
    monkeypatch.setattr(performance, "api_key", lambda: "configured")
    monkeypatch.setattr(performance, "retry_after", None)
    calls = []

    def counts(ids):
        calls.append(ids)
        return {key: dict(views=100, likes=1, comments=None) for key in ids}

    monkeypatch.setattr(performance, "collect", counts)
    with isolated.begin() as db:
        a = Source(
            info={"title": "Original", "music": True}, url=performance.PREFIX + "abcdef12345"
        )
        b = Source(info={"title": "Saved"}, url=performance.PREFIX + "12345abcdef")
        db.add_all([a, b])
        db.flush()
        project = Project(title="Test", source=a.id)
        db.add(project)
        db.flush()
        db.add(
            Job(
                project=project.id,
                kind="clip",
                key="old",
                state="cancelled",
                created=now() - timedelta(minutes=3),
                params={"genre": "Interview"},
            )
        )
        db.add(
            Job(
                project=project.id,
                kind="clip",
                key="new",
                state="running",
                params={
                    "language": "hi",
                    "genre": "Comedy",
                    "limit": 5,
                    "captionLanguage": "en",
                    "asset": "private",
                    "corrected": [],
                },
            )
        )
    with isolated() as db:
        run = projects.current_generation(db, project.id)
        assert run["options"] == {
            "language": "hi",
            "genre": "Comedy",
            "limit": 5,
            "captionLanguage": "en",
        }
    performance.sync(source=a.id)
    assert len(calls) == 1 and calls[0] == ["abcdef12345"]
    performance.sync()
    performance.sync()
    assert len(calls) == 2 and calls[1] == ["12345abcdef"]
    assert performance.history(a.id)[0]["video"]["music"]
    assert performance.history(a.id)[0]["samples"][0]["views"] == 100
    with isolated.begin() as db:
        db.get(Source, a.id).saved = False
        db.get(Project, project.id).deleted_at = now()
    assert not performance.history(a.id)


@pytest.mark.skipif(not os.getenv("STUDIO_TEST_POSTGRES"), reason="Requires isolated PostgreSQL")
def test_channel_analytics_verified_uploads(monkeypatch, isolated):
    from app.modules.assets.public import Asset
    from app.modules.clipping import analytics, feedback
    from app.modules.clipping.public import Draft
    from app.modules.jobs.public import Job
    from app.modules.settings.public import Setting

    monkeypatch.setattr(analytics, "Session", isolated)
    with isolated.begin() as db:
        db.add(Setting(id=analytics.ACCOUNT, value={"channel": "our-channel", "name": "Demo"}))
        asset = Asset(name="input.mp4", digest=uid(), size=90)
        db.add(asset)
        db.flush()
        p = Project(title="test", asset=asset.id)
        db.add(p)
        db.flush()
        j = Job(project=p.id, kind="clip", key=uid())
        db.add(j)
        db.flush()
        draft = Draft(project=p.id, job=j.id, info={"story": {"hook": "Question"}})
        db.add(draft)
    calls = []

    def request(req):
        calls.append(req.url)
        if req.url.path.endswith("/videos"):
            owner = "our-channel" if req.url.params["id"] == "video123456" else "other"
            return httpx.Response(200, json={"items": [{"snippet": {"channelId": owner}}]})
        assert req.url.params["filters"] == "video==video123456"
        return httpx.Response(
            200,
            json={
                "columnHeaders": [{"name": k} for k in ("video", "views", "averageViewPercentage")],
                "rows": [["video123456", 345, 75.5]],
            },
        )

    monkeypatch.setattr(
        analytics, "authorized", lambda: httpx.Client(transport=httpx.MockTransport(request))
    )
    with pytest.raises(ValueError, match="connected channel"):
        analytics.link(draft.id, "another1234")
    analytics.link(draft.id, "video123456")
    with isolated() as db:
        assert db.execute(feedback.measurements("other")).all() == [("Question", 75.5, asset.id)]
        assert not db.execute(feedback.measurements(asset.id)).all()
    analytics.sync()
    analytics.sync()
    assert len(calls) == 4
    analytics.link(draft.id, None)
    with isolated() as db:
        assert db.get(Draft, draft.id).retention is None
        assert not db.execute(feedback.measurements("other")).all()


@pytest.mark.skipif(not os.getenv("STUDIO_TEST_POSTGRES"), reason="Isolated PostgreSQL schema")
def test_download_rights_follow_library_asset_and_retries(isolated, monkeypatch):
    from app.modules.assets.public import Asset
    from app.modules.editor.api.v1 import router as editor
    from app.modules.editor.public import Revision
    from app.modules.projects.api.v1 import router as projects

    monkeypatch.setattr(editor, "Session", isolated)
    with isolated.begin() as db:
        a = Asset(downloaded=True, info={"audio": "aac"}, digest="test", name="video", size=100)
        db.add(a)
        db.flush()
        p = Project(asset=a.id, title="Reused recording")
        db.add(p)
        db.flush()
        r = Revision(project=p.id, name="Cut", edit={"volume": 100})
        db.add(r)
        db.flush()
    with pytest.raises(HTTPException, match="video permissions"):
        editor.export(r.id)
    projects.patch(p.id, projects.Change(rights="Licensed for editing"))
    with pytest.raises(HTTPException, match="audio rights"):
        editor.export(r.id)
    projects.patch(p.id, projects.Change(audio_cleared=True))
    job = editor.export(r.id)
    assert jobs.action(job["id"], "cancel")["state"] == "cancelled"
    changed = projects.patch(p.id, projects.Change(rights="Personal review"))
    assert not changed["audio_cleared"]
    with pytest.raises(HTTPException, match="video permissions"):
        jobs.action(job["id"], "retry")


@pytest.mark.skipif(not os.getenv("STUDIO_TEST_POSTGRES"), reason="Uses isolated Postgres")
def test_concurrent_creator_profiles(isolated, monkeypatch):
    from app.modules.clipping import voices

    monkeypatch.setattr(voices, "Session", isolated)

    def save(i):
        return voices.learn(
            voices.Example(
                name="Travel", title=f"Trip number {i}?", caption="Which route would you take?"
            )
        )

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(save, range(24)))
    assert voices.voices()[0]["count"] == 20
    assert save(23)["count"] == 20
    with isolated() as db:
        assert voices.read(db, "travel")["question"]
        assert not voices.read(db, "unknown")
    voices.reset("Travel")
    assert voices.voices() == []
