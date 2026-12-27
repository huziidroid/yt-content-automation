import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import pytest
from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.orm import sessionmaker

from app.core.db import engine, now, uid
from app.core.registry import metadata
from app.modules.assets.public import Asset
from app.modules.automations import accounts, activities, publishers
from app.modules.automations.api.v1 import router as api
from app.modules.clipping.public import Draft
from app.modules.editor.public import Revision
from app.modules.jobs.public import Job
from app.modules.projects.public import Project
from app.modules.settings.public import Setting


def test_meta_app_setup(monkeypatch, tmp_path):
    monkeypatch.setattr(accounts, "ROOT", tmp_path)
    for key in ("META_APP_ID", "META_UNIFIED_CONFIG_ID", "META_APP_SECRET"):
        monkeypatch.delenv(key, raising=False)
    path = tmp_path / ".env"
    path.write_text("META_APP_ID=1\nMETA_UNIFIED_CONFIG_ID=2\nYOUTUBE_API_KEY=unrelated\n")
    assert accounts.needs_meta_secret()
    with pytest.raises(HTTPException):
        api.save_meta_secret(api.MetaSecret(secret="invalid"))
    assert api.save_meta_secret(api.MetaSecret(secret="b" * 32)) == {"configured": True}
    assert accounts.configured("instagram") and not accounts.needs_meta_secret()
    assert path.stat().st_mode & 0o777 == 0o600
    assert accounts.config()["YOUTUBE_API_KEY"] == "unrelated"
    with pytest.raises(HTTPException):
        api.save_meta_secret(api.MetaSecret(secret="a" * 32))


@pytest.fixture
def studio(monkeypatch, tmp_path):
    if not os.getenv("STUDIO_TEST_POSTGRES"):
        pytest.skip("Requires an isolated local database schema")
    name = "test_" + uid()
    db_engine = engine.execution_options(schema_translate_map={None: name})
    sessions = sessionmaker(db_engine, expire_on_commit=False)
    for module in (activities, api):
        monkeypatch.setattr(module, "Session", sessions)
        monkeypatch.setattr(module, "DATA", tmp_path)
    monkeypatch.setattr(accounts, "Session", sessions)
    monkeypatch.setattr(accounts, "token", lambda *a: "test")
    with engine.begin() as db:
        db.execute(text("CREATE SCHEMA " + name))
    try:
        metadata.create_all(db_engine)
        with sessions.begin() as db:
            asset = Asset(name="test.mp4", digest=uid(), size=100, info={"duration": 15})
            db.add(asset)
            db.flush()
            project = Project(asset=asset.id, title="Example")
            db.add(project)
            db.flush()
            job = Job(kind="clip", state="done", project=project.id, key=uid(), pending=False)
            db.add(job)
            db.flush()
            for platform in api.PLATFORMS:
                db.add(
                    Setting(
                        id="publish:" + platform,
                        value=dict(name=platform, id=platform + "1", method="direct"),
                    )
                )
            for i in range(3):
                draft = Draft(id=str(i), project=project.id, job=job.id, info={})
                db.add(draft)
                db.flush()
                db.add(
                    Revision(
                        id="r" + str(i),
                        project=project.id,
                        draft=draft.id,
                        name="saved",
                        edit={"start": 1, "end": 10, "volume": 0},
                    )
                )
                draft.info = {"revision": "r" + str(i)}
        yield sessions
    finally:
        with engine.begin() as db:
            db.execute(text("DROP SCHEMA " + name + " CASCADE"))


def request(n=0, mode="now"):
    return api.Publish(
        request=uuid4(),
        mode=mode,
        revision="r" + str(n),
        targets=[
            api.Destination(
                platform=p,
                account=p + "1",
                title="Clip",
                caption="post",
                kids=False,
                privacy="public",
            )
            for p in api.PLATFORMS
        ],
    )


def test_approval_is_atomic_and_idempotent(studio):
    body = request()
    body.targets[1].privacy = "private"
    with pytest.raises(HTTPException):
        api.publish("0", body)
    assert api.recent() == []
    body.targets[1].privacy = "public"
    with ThreadPoolExecutor(4) as pool:
        jobs = list(pool.map(lambda _: api.publish("0", body), range(4)))
    assert len({j["id"] for pair in jobs for j in pair}) == 2
    assert len({j["export"] for pair in jobs for j in pair}) == 1
    with pytest.raises(HTTPException):
        api.publish("0", request())
    changed = body.model_copy(deep=True)
    changed.targets[0].privacy = "private"
    with pytest.raises(HTTPException, match="already approved"):
        api.publish("0", changed)
    with pytest.raises(HTTPException, match="already approved"):
        api.publish(
            "0", body.model_copy(update={"mode": "schedule", "at": now() + timedelta(days=1)})
        )
    first, second = jobs[0]
    assert api.cancel(first["id"])["state"] == "cancelled"
    assert activities.deliver(first["id"]) == 0
    assert activities.deliver(second["id"]) == 4
    with studio() as db:
        assert len(db.scalars(select(Job).filter_by(kind="export")).all()) == 1


def test_slot_reservations_and_schedule(studio):
    for p in api.PLATFORMS:
        api.save_slots(
            p, p + "1", api.Slots(days=[0, 1, 2, 3, 4, 5, 6], zone="Asia/Karachi", time="20:00")
        )
    with ThreadPoolExecutor(3) as pool:
        rows = list(pool.map(lambda i: api.publish(str(i), request(i, "slot")), range(3)))
    assert len({r[0]["at"] for r in rows}) == 3
    assert activities.deliver(rows[0][0]["id"]) > 0
    with pytest.raises(HTTPException):
        api.publish("1", request(2))
    with pytest.raises(HTTPException):
        api.publish(
            "2", request(2, "schedule").model_copy(update={"at": now() - timedelta(hours=1)})
        )


def test_missed_time_and_dst():
    slots = api.Slots(days=[6], time="02:30", zone="America/New_York")
    after = datetime(2026, 3, 7, tzinfo=UTC)
    assert api.next_slot(slots, after, set()).day == 15


def test_reconnected_destination_requires_new_approval(studio, monkeypatch):
    monkeypatch.setattr(accounts, "binding", lambda *args: "original")
    jobs = api.publish("0", request())
    with studio.begin() as db:
        db.get(Job, jobs[0]["export"]).state = "done"
    monkeypatch.setattr(accounts, "binding", lambda *args: "replacement")
    monkeypatch.setattr(accounts, "token", lambda *args: pytest.fail("unexpected token request"))
    for job in jobs:
        assert activities.deliver(job["id"]) == 0
    assert all("connected account changed" in job["error"] for job in api.recent())


def test_delivery_does_not_repeat_after_disconnect_or_timeout(studio, tmp_path, monkeypatch):
    jobs = api.publish("0", request())
    video = tmp_path / "export.mp4"
    video.write_bytes(b"video")
    with studio.begin() as db:
        export = db.get(Job, jobs[0]["export"])
        export.state = "done"
        export.result = dict(video=video.name, bytes=5, sha256=publishers.digest(video))
        db.get(Setting, "publish:instagram").value = dict(id="changed", name="new")
    calls = []

    def lost(*args):
        calls.append(1)
        raise httpx.ReadTimeout("do not leak credentials")

    monkeypatch.setattr(publishers, "youtube", lost)
    for j in jobs:
        for _ in range(2):
            assert activities.deliver(j["id"]) == 0
    assert len(calls) == 1
    assert all(j["state"] == "failed" and "credentials" not in j["error"] for j in api.recent())
    video.write_bytes(b"other")
    fresh = api.publish(
        "0", api.Publish(request=uuid4(), mode="now", revision="r0", targets=request().targets[:1])
    )
    assert fresh[0]["export"] != jobs[0]["export"]


@pytest.mark.parametrize(
    "data",
    [
        {"items": [{"id": "another-channel"}]},
        {"items": []},
        {"items": [{"id": "youtube1"}, {"id": "another-channel"}]},
        {"items": [{"id": "youtube1"}], "nextPageToken": "more"},
        {},
        None,
    ],
)
def test_youtube_verifies_destination_before_sending_metadata(tmp_path, data):
    methods = []

    def mock(req):
        methods.append(req.method)
        assert req.url.path == "/youtube/v3/channels" and req.url.params["mine"] == "true"
        assert not req.content
        return httpx.Response(503 if data is None else 200, json=data)

    with httpx.Client(transport=httpx.MockTransport(mock)) as client:
        with pytest.raises(accounts.Issue, match="channel"):
            publishers.youtube(client, request().targets[0].model_dump(), tmp_path / "video", None)
    assert methods == ["GET"]


def test_adapters_stream_local_video(tmp_path):
    video = tmp_path / "file.mp4"
    video.write_bytes(b"local MP4 bytes")
    cover = tmp_path / "image.jpg"
    cover.write_bytes(b"test thumbnail")
    writes = []

    def mock(req):
        assert "secret" not in str(req.url)
        if req.url.path.endswith("/channels"):
            return httpx.Response(200, json={"items": [{"id": "youtube1"}]})
        if req.url.path.endswith("/videos"):
            assert json.loads(req.content)["status"]["privacyStatus"] == "private"
            return httpx.Response(200, headers={"location": "https://www.googleapis.com/session"})
        if req.url.path.endswith("/session") or req.url.host == "rupload.facebook.com":
            writes.append(req.content)
            return httpx.Response(200, json={"id": "video-id"})
        if req.url.path.endswith("/thumbnails/set"):
            assert req.content == cover.read_bytes()
            return httpx.Response(403)
        if req.url.path.endswith("/media"):
            assert b"thumb_offset=350" in req.content and b"upload_type=resumable" in req.content
            return httpx.Response(200, json={"id": "1234"})
        if req.url.path.endswith("/1234"):
            return httpx.Response(200, json={"status_code": "FINISHED"})
        if req.url.path.endswith("/media_publish"):
            return httpx.Response(200, json={"id": "5678"})
        return httpx.Response(200, json={"permalink": "https://www.instagram.com/reel/test/"})

    with httpx.Client(transport=httpx.MockTransport(mock)) as client:
        yt, ig = request().targets
        yt.privacy = "private"
        assert "warning" in publishers.youtube(client, yt.model_dump(), video, cover)
        ig.frame = 350
        assert publishers.instagram(client, ig.model_dump(), video, "secret")["remote"] == "5678"
    assert writes == [video.read_bytes(), video.read_bytes()]


@pytest.mark.skipif(not os.getenv("STUDIO_TEST_TEMPORAL"), reason="Local Temporal test worker")
def test_real_timer_and_shared_export(studio, monkeypatch, tmp_path):
    """Isolated task queues and schema. No live provider credentials or network calls."""
    import asyncio
    import statistics
    import subprocess
    from time import perf_counter

    from temporalio.client import Client
    from temporalio.worker import Worker

    from app.modules.jobs.workflows import StudioRun

    path = tmp_path / "sample.mp4"
    source = os.getenv("STUDIO_TEST_UPLOAD_MP4")
    if source:
        import shutil

        shutil.copyfile(source, path)
    else:
        subprocess.run(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                "testsrc2=size=1080x1920:rate=24:duration=5",
                "-threads",
                "3",
                "-preset",
                "veryfast",
                "-c:v",
                "libx264",
                str(path),
            ],
            check=True,
        )
    seen = []

    monkeypatch.setattr(accounts, "token", lambda platform, account: f"test-{platform}-{account}")

    def local_delivery(client, p, video, *args):
        expected = f"test-{p['platform']}-{p['account']}"
        assert client.headers["Authorization"] == "Bearer " + expected
        if p["platform"] == "instagram":
            assert args == (expected,)
        seen.append((p["account"], sum(map(len, publishers.chunks(video)))))
        return dict(remote="local-test")

    for platform in api.PLATFORMS:
        monkeypatch.setattr(publishers, platform, local_delivery)

    async def run():
        queue = "check-" + uid()
        client = await Client.connect(
            os.getenv("TEMPORAL_ADDRESS", "127.0.0.1:17233"), namespace="studio"
        )
        async with (
            Worker(client, task_queue=queue, workflows=[StudioRun]),
            Worker(client, task_queue=queue + "-uploads", activities=[activities.publish_step]),
        ):
            at = now() + timedelta(seconds=3)
            body = request(mode="schedule").model_copy(update={"at": at})
            with studio.begin() as db:
                for p in api.PLATFORMS:
                    original = accounts.profiles(db, p)
                    accounts.save_profiles(
                        db, p, [*original, dict(id=p + "2", name="Another " + p, slots=None)]
                    )
            body.targets.extend(
                [t.model_copy(update={"account": t.platform + "2"}) for t in body.targets]
            )
            start = perf_counter()
            jobs = api.publish("0", body)
            submission = perf_counter() - start
            # Changing the default before delivery must not change the approved token.
            for platform in api.PLATFORMS:
                accounts.manage(platform, platform + "2", "default")
            with studio.begin() as db:
                export = db.get(Job, jobs[0]["export"])
                export.result = dict(
                    video=path.name, bytes=path.stat().st_size, sha256=publishers.digest(path)
                )
                export.state = "done"
            await asyncio.gather(
                *(
                    client.execute_workflow(
                        StudioRun.run,
                        args=[j["id"], "publish"],
                        id="check-" + j["id"],
                        task_queue=queue,
                        execution_timeout=timedelta(seconds=25),
                    )
                    for j in jobs
                )
            )
            late = (now() - at).total_seconds()
            assert 0 <= late < 20
            assert len(seen) == 4 and {v for _, v in seen} == {path.stat().st_size}
            assert {a for a, _ in seen} == {t.account for t in body.targets}
            samples = []
            for _ in range(50):
                start = perf_counter()
                assert all(j["state"] == "done" for j in api.recent())
                samples.append(1000 * (perf_counter() - start))
            print(
                f"4 jobs in {submission * 1000:.1f} ms. All completed {late:.3f}s after target. Job list median {statistics.median(samples):.2f} ms, p95 {sorted(samples)[47]:.2f} ms. {path.stat().st_size} bytes."
            )

    asyncio.run(run())


def test_multiple_accounts_keep_grants_and_destinations_separate(studio, monkeypatch):
    grants = {}

    class FakeRing:
        def set_password(self, service, key, value):
            grants[key] = value

        def get_password(self, service, key):
            return grants.get(key)

        def delete_password(self, service, key):
            del grants[key]

    monkeypatch.setattr(accounts, "Keyring", FakeRing)
    monkeypatch.setattr(accounts, "configured", lambda platform: True)
    monkeypatch.setattr(
        accounts, "youtube", lambda env: ({"id": "youtube2", "name": "Music"}, "fake-video")
    )
    monkeypatch.setattr(
        accounts,
        "instagram",
        lambda env, choice, grant: (
            {"id": "instagram2", "name": "@sports", "method": "direct"},
            "fake-reels",
        ),
    )
    body = request(mode="slot")
    for p in api.PLATFORMS:
        for _ in range(2):
            accounts.connect(p, grant="test-grant")
        items = api.connectors()[p]["accounts"]
        assert [item["id"] for item in items] == [p + "1", p + "2"]
        for i, item in enumerate(items):
            api.save_slots(p, item["id"], api.Slots(zone="UTC", days=[1], time=f"1{i}:00"))
        body.targets.append(
            body.targets[0 if p == "youtube" else 1].model_copy(update={"account": p + "2"})
        )
    assert "fake-" not in json.dumps(api.connectors())
    assert len(grants) == 2
    with ThreadPoolExecutor(3) as pool:
        approvals = list(pool.map(lambda _: api.publish("0", body), range(3)))
    rows = approvals[0]
    assert len({j["id"] for group in approvals for j in group}) == 4
    assert len({j["export"] for j in rows}) == 1
    assert {j["accountId"]: datetime.fromisoformat(j["at"]).hour for j in rows} == {
        "youtube1": 10,
        "youtube2": 11,
        "instagram1": 10,
        "instagram2": 11,
    }
    with pytest.raises(HTTPException):
        api.publish("0", body.model_copy(update={"targets": body.targets[:1]}))
    with pytest.raises(HTTPException):
        api.connect("youtube", "disconnect")
    target = api.AccountChoice(account="youtube2")
    api.connect("youtube", "default", target)
    assert api.connectors()["youtube"]["accounts"][0]["name"] == "Music"
    api.connect("youtube", "disconnect", target)
    assert grants == {"instagram:instagram2": "fake-reels"}
    assert [a["id"] for a in api.connectors()["youtube"]["accounts"]] == ["youtube1"]
    assert {j["accountId"] for j in api.recent()} == {j["accountId"] for j in rows}
    with pytest.raises(HTTPException):
        api.save_slots("youtube", "youtube2", api.Slots(zone="UTC", days=[1], time="11:00"))
    with pytest.raises(HTTPException):
        api.publish("1", request(1).model_copy(update={"targets": body.targets}))
    assert len(api.recent()) == 4


def test_active_jobs_outlive_queue_and_project_history_limits(studio, monkeypatch):
    from app.modules.jobs.api.v1 import router as queue

    monkeypatch.setattr(queue, "Session", studio)
    with studio.begin() as db:
        pid = db.scalar(select(Project.id))
        older = now() - timedelta(days=1)

        def add(kind, state, created):
            job = Job(kind=kind, state=state, project=pid, key=uid(), created=created)
            db.add(job)
            return job

        running = add("clip", "running", older)
        add("publish", "running", older)
        for i in range(110):
            add("preview", "done", now())
    rows = queue.recent()
    assert len(rows) == 101
    assert rows[-1]["id"] == running.id
    assert all(j["kind"] != "publish" and j["title"] == "Example" for j in rows)
    with studio() as db:
        jobs = db.scalars(Job.recent(select(Job.id).where(Job.project == pid), 60)).all()
        assert len(jobs) == 61 and jobs[-1].id == running.id


def test_editorial_review_cannot_approve_new_export_problems(studio, monkeypatch):
    with studio.begin() as db:
        d = db.get(Draft, "0")
        d.info = d.info | {"checks": ["Check title"]}
    body = request()
    with pytest.raises(HTTPException, match="flagged"):
        api.publish("0", body)
    with studio() as db:
        assert not db.scalar(select(Job).where(Job.kind.in_(["export", "publish"])))
    body.reviewed = True
    jobs = api.publish("0", body)
    assert api.publish("0", body) == jobs
    monkeypatch.setattr(accounts, "token", lambda *_: pytest.fail("Reached credentials"))
    with studio.begin() as db:
        export = db.get(Job, jobs[0]["export"])
        export.state = "done"
        export.result = {"review": {"fastCaptions": 7}}
    activities.deliver(jobs[0]["id"])
    with studio.begin() as db:
        assert "captions" in db.get(Job, jobs[0]["id"]).error
        r = db.get(Revision, "r0")
        r.edit = r.edit | {"volume": 100}
        db.get(Job, jobs[1]["export"]).result = {"audio": "aac", "review": {"sound": "silent"}}
    activities.deliver(jobs[1]["id"])
    with studio() as db:
        assert "silent" in db.get(Job, jobs[1]["id"]).error
