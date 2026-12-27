"""Exercise real migration policies, including denied reads and deferred writes."""

import os
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import IntegrityError

from app.core import db
from app.entrypoints.api import main
from app.modules.assets.public import Asset
from app.modules.automations import accounts
from app.modules.clipping.brief import fit, interests, snapshot
from app.modules.clipping.public import Draft
from app.modules.jobs.public import Job, job_workspace, submit, update
from app.modules.niches.public import Account
from app.modules.projects.api.v1.router import ClipOptions
from app.modules.projects.public import Project


def test_multilingual_profile_is_a_soft_preference():
    profile = interests(dict(category="Custom", topics="खेल"))
    assert fit(profile, "खाली", []) == 0
    assert fit(profile, "खेल", []) == 4
    assert fit(interests(dict(category="Gaming")), "victory", []) > fit(
        interests(dict(category="Technology")), "victory", []
    )
    assert (
        fit(
            interests(dict(category="Technology")),
            "benchmark laptop software model code api device",
            [],
        )
        == 12
    )


@pytest.fixture()
def studio(tmp_path, monkeypatch):
    if not os.getenv("STUDIO_TEST_POSTGRES"):
        pytest.skip("Needs local PostgreSQL")
    schema = "niche_test_" + uuid4().hex
    original = db.engine
    with original.begin() as conn:
        conn.execute(text(f"create schema {schema}"))
    engine = create_engine(
        original.url, connect_args={"options": "-csearch_path=" + schema}, pool_size=2
    )
    try:
        monkeypatch.setattr(db, "engine", engine)
        monkeypatch.setattr(main, "DATA", tmp_path)
        db.Session.configure(bind=engine)
        config = Config("alembic.ini")
        command.upgrade(config, "a016_jobs_active")
        with engine.begin() as conn:
            conn.execute(
                text(
                    """insert into settings(id,value,created) values('publish:youtube','{"accounts":[{"id":"A","name":"Original"}]}',now())"""
                )
            )
        with pytest.raises(RuntimeError):
            db.verify_isolation()
        command.upgrade(config, "head")
        db.verify_isolation()
        client = TestClient(main.app)

        def create(category):
            r = client.post("/api/v1/niches", json=dict(name=category, category=category))
            assert r.is_success, r.text
            return r.json()["id"]

        yield client, create("Gaming"), create("Technology")
    finally:
        db.Session.configure(bind=original)
        engine.dispose()
        with original.begin() as conn:
            conn.execute(text(f"drop schema {schema} cascade"))


def headers(owner):
    return {"X-Studio-Niche": owner}


def test_concurrent_clip_requests_match_only_same_project_settings(studio, monkeypatch):
    client, gaming, tech = studio
    monkeypatch.setattr("app.modules.projects.api.v1.router.ready", lambda asset: True)

    def project(owner):
        with db.workspace(owner), db.Session.begin() as session:
            asset = Asset(name="test.mp4", digest="a" * 64, size=10)
            session.add(asset)
            session.flush()
            p = Project(title="Test", asset=asset.id)
            session.add(p)
            session.flush()
            return p.id

    def start(owner, pid, **options):
        response = client.post(
            f"/api/v1/projects/{pid}/clip?key={uuid4().hex}", headers=headers(owner), json=options
        )
        response.raise_for_status()
        return response.json()["id"]

    a, b = project(gaming), project(tech)
    with ThreadPoolExecutor(2) as pool:
        first, second = pool.map(lambda _: start(gaming, a), range(2))
    assert first == second
    assert start(gaming, a, length=30) != first
    assert start(tech, b) != first
    assert start(gaming, a) == first


def test_same_link_and_request_key_are_independent_per_niche(studio):
    client, gaming, tech = studio
    destinations = {}
    for owner in (gaming, tech):
        with db.workspace(owner), db.Session.begin() as session:
            accounts.save_profiles(session, "youtube", [{"id": owner, "name": "Same display name"}])
            destinations[owner] = session.scalar(select(Account.id).filter_by(platform="youtube"))

    def start(owner):
        result = client.post(
            "/api/v1/projects/from-link?key=identical",
            json={"url": "https://youtu.be/_I6PC3moHQw", "options": {"quality": "studio"}},
            headers=headers(owner),
        )
        result.raise_for_status()
        return result.json()

    with ThreadPoolExecutor(4) as pool:
        jobs = list(pool.map(start, [gaming, tech] * 5))
    assert len({job["project"] for job in jobs}) == len({job["id"] for job in jobs}) == 2
    for index, owner in enumerate((gaming, tech)):
        with db.workspace(owner), db.Session() as session:
            job = session.get(Job, jobs[index]["id"])
            assert job.params["generate"]["destination"] == destinations[owner]
            assert session.get(Job, jobs[1 - index]["id"]) is None


def test_workspace_isolation(studio, tmp_path):
    client, a, b = studio
    root = "/api/v1"
    assert client.get(root + "/projects").status_code == 409
    for invalid in ("inbox", "*", "x" * 32):
        assert client.get(root + "/projects", headers=headers(invalid)).is_error
    assert client.get(root + "/jobs?niche=" + a, headers=headers(b)).status_code == 400
    assert client.get(root + "/analytics", headers=headers(a)).json()["accounts"] == []
    assert (
        client.post(root + "/niches/" + a + "/assign", headers=headers(b), json={}).status_code
        == 400
    )
    assert client.put(root + "/settings", headers=headers(a), json={"length": "20"}).is_success
    assert client.get(root + "/status", headers=headers(b)).json()["settings"] == {}
    source = dict(url="https://youtu.be/1EQ7PzTgEMY", title="original")
    sid = client.post(root + "/explore/save", headers=headers(a), json=source).json()["id"]
    assert not client.get(root + "/explore/library", headers=headers(b)).json()["videos"]
    assert client.post(root + "/explore/save", headers=headers(b), json=source).json()["id"] != sid
    assert (
        client.post(
            root + "/projects", headers=headers(b), json=dict(title="no", source=sid)
        ).status_code
        == 404
    )
    pid = client.post(
        root + "/projects", headers=headers(a), json=dict(title="only gaming", source=sid)
    ).json()["id"]
    path = root + "/projects/" + pid
    assert client.get(path, headers=headers(b)).status_code == 404
    assert client.delete(path, headers=headers(b)).status_code == 404
    with db.workspace(a), db.Session.begin() as session:
        asset = Asset(name="test.mp4", digest="b" * 64, size=2)
        session.add(asset)
        session.flush()
        session.get(Project, pid).asset = asset.id
        params = snapshot(session, ClipOptions(personalize=True)) | {"asset": asset.id}
        job = submit(session, pid, "clip", params)
        update(session, job, "failed", "test failure", 0)
        session.add(Draft(project=pid, job=job.id, info={}, views=100, youtube_video="1EQ7PzTgEMY"))
    assert "views" not in client.get(path, headers=headers(a)).json()["drafts"][0]
    assert client.get(root + "/jobs", headers=headers(b)).json() == []
    assert client.get(root + "/jobs/" + job.id + "/history", headers=headers(b)).json() == []
    assert client.post(root + "/jobs/" + job.id + "/retry", headers=headers(b)).status_code == 404
    for name in ("originals/" + asset.digest, "jobs/" + job.id + "/folder/test.mp4"):
        file = tmp_path / name
        file.parent.mkdir(parents=True)
        file.write_bytes(b"ok")
        assert client.get("/media/" + name + "?niche=" + a).content == b"ok"
        assert client.get("/media/" + name + "?niche=" + b).status_code == 404
    from app.modules.niches.public import Niche
    from app.modules.settings.public import Setting

    with db.workspace(b), db.Session() as session:
        assert session.get(Niche, a) is None
        assert session.get(Setting, "niche:" + a + ":preferences") is None
        assert session.get(Setting, "publish:youtube") is None
    with db.workspace(b), pytest.raises(IntegrityError), db.Session.begin() as session:
        session.add(Job(project=pid, key="bad", kind="clip"))
    with db.workspace(b), job_workspace(job.id, db.Session), db.Session() as session:
        assert db.niche_id() == a
        assert session.get(Job, job.id).params["brief"]["category"] == "Gaming"
    assert client.post(root + "/niches/" + a + "/state?action=reset").is_success
    assert client.post(root + "/jobs/" + job.id + "/retry", headers=headers(a)).is_success
    with db.workspace(a), db.Session() as session:
        retry = session.scalar(select(Job).where(Job.id != job.id))
        assert retry.params == job.params

    def read(owner):
        return client.get(root + "/projects", headers=headers(owner)).json()

    with ThreadPoolExecutor(max_workers=6) as pool:
        assert [len(items) for items in pool.map(read, [a, b] * 18)] == [1, 0] * 18


def test_account_conflicts_and_assignment(studio):
    client, a, b = studio
    inbox = client.get("/api/v1/niches/inbox").json()
    account = inbox["accounts"][0]["id"]
    with db.Session.begin() as session:
        project = Project(title="original")
        session.add(project)
        session.flush()
        job = submit(session, project.id, "clip", {})
        update(session, job, "done", "done", 100)

    def claim(owner):
        return client.post(
            f"/api/v1/niches/{owner}/assign", json={"accounts": [account], "projects": [project.id]}
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(claim, [a, b]))
    assert sorted(r.status_code for r in results) == [200, 409]
    winner, other = (a, b) if results[0].is_success else (b, a)
    with db.workspace(other), db.Session() as session:
        assert not accounts.profiles(session, "youtube")
        assert session.get(Project, project.id) is None
        assert session.get(Job, job.id) is None
        with pytest.raises(accounts.Issue):
            accounts.save_profiles(session, "youtube", [{"id": "A"}])
    with db.workspace(winner), db.Session() as session:
        assert session.get(Account, account).external_id == "A"
        assert session.get(Project, project.id)
        assert session.get(Job, job.id)
        with pytest.raises(accounts.Issue):
            accounts.save_profiles(session, "youtube", [{"id": "B"}])
    assert client.get("/api/v1/niches/inbox").json()["projects"] == []


def test_archive_rechecks_pending_work(studio):
    client, a, b = studio
    with ThreadPoolExecutor(max_workers=1) as pool:
        with db.workspace(a), db.Session.begin() as session:
            project = Project(title="queued")
            session.add(project)
            session.flush()
            archive = pool.submit(client.post, f"/api/v1/niches/{a}/state?action=archive")
            submit(session, project.id, "clip", {})
        assert archive.result(timeout=4).status_code == 409
    assert client.post(f"/api/v1/niches/{b}/state?action=archive").is_success
    assert client.get("/api/v1/projects", headers=headers(b)).status_code == 404
    with db.workspace(b), pytest.raises(db.InactiveWorkspace), db.Session() as session:
        session.scalar(select(Project))
    assert client.post(f"/api/v1/niches/{b}/state?action=delete").is_success


def test_review_history_stays_in_its_niche_and_learning_period(studio):
    from app.modules.clipping.preferences import freeze, restored

    client, a, b = studio
    with db.workspace(a), db.Session.begin() as session:
        brief = snapshot(session, ClipOptions(personalize=True))
        for i in range(3):
            asset = Asset(name=str(i), digest=str(i) * 64, size=100)
            session.add(asset)
            session.flush()
            project = Project(title=str(i), asset=asset.id)
            session.add(project)
            session.flush()
            job = submit(session, project.id, "clip", brief | {"asset": asset.id})
            update(session, job, "done", "done", 100)
            session.add(
                Draft(
                    project=project.id,
                    job=job.id,
                    decision="keep",
                    info={"genre": "Gaming", "story": {"hook": "reveal"}, "payoff": "victory"},
                )
            )
    with db.workspace(a), db.Session() as session:
        learned = freeze(session, brief | {"asset": "new"})
        assert restored(learned)["preferences"] == {("Gaming", "reveal"): 5}
        assert learned["known"] == ["victory"]
    with db.workspace(b), db.Session() as session:
        assert not freeze(session, brief | {"asset": "new"})["votes"]
    assert client.post(f"/api/v1/niches/{a}/state?action=reset").is_success
    with db.workspace(a), db.Session() as session:
        new = snapshot(session, ClipOptions(personalize=True))
        assert not freeze(session, new | {"asset": "new"})["votes"]


def test_cannot_disconnect_scheduled_destination_or_see_pending_login(studio, monkeypatch):
    client, a, b = studio
    with db.workspace(a), db.Session.begin() as session:
        accounts.save_profiles(session, "instagram", [{"id": "1", "name": "@test"}])
        p = Project(title="test")
        session.add(p)
        session.flush()
        j = submit(session, p.id, "publish", {"account": "1", "platform": "instagram"})
        update(session, j, "scheduled", "scheduled", 0)
    with db.workspace(a), pytest.raises(accounts.Issue, match="cancel uploads"):
        accounts.manage("instagram", "1", "disconnect")
    monkeypatch.setattr(accounts, "_login_owner", a)
    monkeypatch.setattr(accounts, "_pending", {"example": accounts.Profile("private", "1", "test")})
    with db.workspace(b):
        assert not accounts.instagram_status()["choices"]
        with pytest.raises(accounts.Issue):
            accounts.instagram({}, "example")
    assert client.post(f"/api/v1/automations/{j.id}/cancel", headers=headers(b)).status_code == 404
    assert client.post(f"/api/v1/niches/{a}/state?action=archive").status_code == 409
