"""Cross-niche analytics checks against migrated PostgreSQL, never provider accounts."""

import os
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import timedelta
from threading import Event
from unittest.mock import patch

import httpx
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import IntegrityError, ProgrammingError

from app.core import db
from app.entrypoints.api import main
from app.modules.analytics import public as analytics
from app.modules.automations import accounts
from app.modules.clipping.public import Draft
from app.modules.editor.public import Revision
from app.modules.jobs.public import Job
from app.modules.niches.public import Account, Niche
from app.modules.projects.public import Project

ROOT = "/api/v1/analytics"


@contextmanager
def isolated_studio(before_analytics=None):
    """Run migrations in an empty search path, also used by the synthetic benchmark."""
    if not os.getenv("STUDIO_TEST_POSTGRES"):
        pytest.skip("Needs PostgreSQL with an ordinary Studio role")
    schema = "analytics_test_" + db.uid()
    original = db.engine
    engine = create_engine(
        original.url,
        connect_args={"options": f"-csearch_path={schema} -clock_timeout=5000"},
        pool_size=2,
        max_overflow=0,
    )
    with original.begin() as conn:
        conn.execute(text(f"create schema {schema}"))
    try:
        with (
            patch.dict(os.environ, {"YOUTUBE_WATCH_RANKING_APPROVED": "1"}),
            patch.object(db, "engine", engine),
            patch.object(accounts, "config", return_value={}),
            patch.object(accounts.Keyring, "get_password", return_value=None),
            patch.object(accounts.Keyring, "set_password", side_effect=AssertionError),
            patch.object(accounts.Keyring, "delete_password", side_effect=AssertionError),
            patch.object(httpx.HTTPTransport, "handle_request", side_effect=AssertionError),
        ):
            db.Session.configure(bind=engine)
            if before_analytics:
                command.upgrade(Config("alembic.ini"), "a017_niches")
                with db.workspace(db.ADMIN), db.Session.begin() as session:
                    before_analytics(session)
            command.upgrade(Config("alembic.ini"), "head")
            db.verify_isolation()
            # Without the lifespan context, TestClient does not start background services.
            client = TestClient(main.app)
            try:
                yield client
            finally:
                client.close()
    finally:
        db.Session.configure(bind=original)
        engine.dispose()
        with original.begin() as conn:
            conn.execute(text(f"drop schema {schema} cascade"))


def headers(owner):
    return {"X-Studio-Niche": owner}


@pytest.fixture
def studio(monkeypatch, tmp_path):
    monkeypatch.setattr(main, "DATA", tmp_path)
    with isolated_studio() as client:

        def create(name):
            r = client.post("/api/v1/niches", json={"name": name, "category": name})
            r.raise_for_status()
            return r.json()["id"]

        yield client, create("Gaming"), create("Technology")


def connect(owner, external, platform="youtube"):
    with db.workspace(owner), db.Session.begin() as session:
        accounts.save_profiles(session, platform, [{"id": external, "name": "Same display name"}])
        return session.scalar(select(Account.id).filter_by(platform=platform))


def test_no_concurrent_claim_or_reassignment_after_disconnect(studio):
    _, a, b = studio

    def claim(owner):
        try:
            return connect(owner, "same-channel")
        except accounts.Issue:
            return None

    with ThreadPoolExecutor(2) as pool:
        ids = list(pool.map(claim, [a, b]))
    assert sum(bool(i) for i in ids) == 1
    winner, other = (a, b) if ids[0] else (b, a)
    with db.workspace(winner), db.Session.begin() as session:
        accounts.save_profiles(session, "youtube", [])
    with pytest.raises(accounts.Issue):
        connect(other, "same-channel")
    assert connect(winner, "same-channel")


def test_scoped_endpoints(studio):
    client, a, b = studio
    account = connect(a, "only-gaming")
    assert client.get(ROOT).status_code == 409
    assert client.get(ROOT, params={"niche": a}, headers=headers(b)).status_code == 400
    assert client.get(ROOT, params=[("niche", a), ("niche", b)]).status_code == 400
    duplicate_headers = [("X-Studio-Niche", a), ("X-Studio-Niche", b)]
    assert client.get(ROOT, headers=duplicate_headers).status_code == 400
    assert client.get(ROOT, headers=headers(db.INBOX)).is_error
    assert client.get(ROOT, headers=headers(db.ADMIN)).is_error
    assert client.get(ROOT, params={"account": account}, headers=headers(b)).status_code == 404
    refresh = f"{ROOT}/accounts/{account}/refresh"
    assert client.post(refresh, headers=headers(b)).status_code == 404
    assert (
        client.post(f"{ROOT}/accounts/only-gaming/refresh", headers=headers(a)).status_code == 404
    )
    assert client.get(ROOT + "/posts/only-gaming", headers=headers(a)).status_code == 404
    assert client.get(ROOT, headers=headers(a)).is_success
    assert client.post(refresh, headers=headers(a)).is_error
    with db.workspace(a), db.Session() as session:
        assert session.scalar(select(analytics.Run)) is None


def seed(owner, marker, platform="youtube"):
    account = connect(owner, marker, platform)
    with db.workspace(owner), db.Session.begin() as session:
        project = Project(title=marker)
        session.add(project)
        session.flush()
        revision = Revision(project=project.id, name=marker, edit={"start": 0, "end": 60})
        job = Job(project=project.id, kind="publish", key=marker, pending=False, state="done")
        session.add_all([job, revision])
        session.flush()
        draft = Draft(project=project.id, job=job.id, info={"genre": "Gaming"})
        session.add(draft)
        session.flush()
        analytics.capture(session, draft, "shown")
        session.add(analytics.Rule(account=account, period="1", genre="Gaming", code="story"))
        grant = analytics.Grant(
            account=account, enabled=True, credential="hidden-" + marker, status="enabled"
        )
        post = db.uid()
        publication = analytics.Publication(
            id=post,
            account=account,
            job=job.id,
            revision=revision.id,
            remote="media-" + marker,
            details={"title": marker},
            status="verified",
            published_at=db.now(),
        )
        session.add_all([grant, publication])
        session.flush()
        session.add(
            analytics.Observation(
                publication=post,
                account=account,
                window="summary",
                metrics={"views": 1776},
            )
        )
        session.add(analytics.Run(account=account, generation=grant.generation, state="done"))
    return account, post


def test_database_rejects_unscoped_and_mixed_ownership(studio):
    _, a, b = studio
    account, post = seed(a, "sentinel-gaming")
    foreign = connect(b, "sentinel-technology")
    sibling = connect(a, "sibling", "instagram")
    tables = db.Base.metadata.tables
    for name in (
        "publications",
        "analytics_grants",
        "analytics_observations",
        "analytics_runs",
        "analytics_owners",
        "editorial_preferences",
        "editorial_events",
    ):
        table = tables[name]
        assert not table.c.niche_id.nullable
        with db.workspace(a), db.Session() as session:
            assert session.scalar(select(table.c.niche_id)) == a
        for scope in (db.INBOX, b):
            with db.workspace(scope), db.Session.begin() as session:
                assert session.scalar(select(table.c.niche_id).where(table.c.niche_id == a)) is None
                assert session.execute(table.delete().where(table.c.niche_id == a)).rowcount == 0
        with (
            db.workspace(a),
            pytest.raises(ProgrammingError) as denied,
            db.Session.begin() as session,
        ):
            session.execute(table.update().values(niche_id=b))
        assert denied.value.orig.sqlstate == "42501"

    for owner, selected, code in (
        (b, foreign, "23503"),
        (a, sibling, "23503"),
        (a, foreign, "23503"),
        (None, account, "23502"),
    ):
        with (
            db.workspace(owner or db.ADMIN),
            pytest.raises(IntegrityError) as denied,
            db.Session.begin() as session,
        ):
            session.execute(
                analytics.Observation.__table__.insert().values(
                    niche_id=owner,
                    publication=post,
                    account=selected,
                    window="new",
                    metrics={"views": 99},
                )
            )
        assert denied.value.orig.sqlstate == code


def test_reads_across_reused_connections(studio):
    client, a, b = studio
    _, gaming = seed(a, "sentinel-gaming")
    _, tech = seed(b, "sentinel-technology")

    def read(owner):
        post, marker, denied, other = (
            (gaming, "sentinel-gaming", tech, "sentinel-technology")
            if owner == a
            else (tech, "sentinel-technology", gaming, "sentinel-gaming")
        )
        for path in (ROOT, ROOT + "?overview=true", f"{ROOT}/posts/{post}"):
            response = client.get(path, headers=headers(owner))
            assert response.status_code == 200, response.text
            assert marker in response.text and other not in response.text
            assert "hidden-" not in response.text
            assert response.headers["cache-control"] == "private, no-store"
        response = client.get(f"{ROOT}/posts/{denied}", headers=headers(owner))
        assert response.status_code == 404
        assert other not in response.text
        assert response.headers["cache-control"] == "private, no-store"

    with ThreadPoolExecutor(6) as pool:
        list(pool.map(read, [a, b] * 10))


def test_delivery_replay_one_receipt_per_destination(studio):
    _, owner, other = studio
    youtube = connect(owner, "channel")
    instagram = connect(owner, "profile", "instagram")
    foreign = connect(other, "another-channel")
    with db.workspace(owner), db.Session.begin() as session:
        project = Project(title="Same exported clip")
        session.add(project)
        session.flush()
        revision = Revision(project=project.id, name="Original", edit={"start": 0, "end": 60})
        session.add(revision)
        session.flush()
        for platform, account, binding, legacy in (
            ("youtube", "channel", youtube, False),
            ("instagram", "profile", instagram, False),
            ("youtube", "channel", youtube, True),
            ("youtube", "another-channel", foreign, False),
        ):
            params = dict(
                platform=platform,
                account=account,
                binding=binding,
                legacyReceipt=legacy,
                title=platform,
                revision=revision.id,
                cover="cover.jpg",
            )
            job = Job(
                project=project.id,
                kind="publish",
                key=db.uid(),
                state="done",
                pending=False,
                params=params,
            )
            session.add(job)
            session.flush()
            result = {"remote": "legacy-id" if legacy else "same-id"}
            if platform == "youtube":
                result["warning"] = "Cover not confirmed"
            analytics.receipt(session, job, result, "a" * 64)
            job.params = params | {"title": "Later edit"}
            analytics.receipt(session, job, result, "b" * 64)

    with db.workspace(owner), db.Session() as session:
        posts = session.scalars(select(analytics.Publication)).all()
        assert len(posts) == 2
        assert {p.revision for p in posts} == {revision.id}
        assert {p.account: p.details["title"] for p in posts} == {
            instagram: "instagram",
            youtube: "youtube",
        }
        assert {p.details["sha256"] for p in posts} == {"a" * 64}
        assert not next(p for p in posts if p.account == youtube).details["coverConfirmed"]
        assert session.scalar(select(analytics.Run)) is None


def test_concurrent_refresh_coalesces_and_disconnection_erases_reports(studio):
    _, owner, _ = studio
    account, _ = seed(owner, "channel")

    def schedule(_):
        with db.workspace(owner), db.Session.begin() as session:
            grant = session.scalar(select(analytics.Grant).filter_by(account=account))
            analytics.schedule(session, grant)

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(schedule, range(10)))
    with db.workspace(owner), db.Session.begin() as session:
        active = session.scalars(select(analytics.Run).filter_by(state="pending")).all()
        assert len(active) == 1
        accounts.save_profiles(session, "youtube", [])
    replacement = connect(owner, "another-channel")
    assert replacement != account
    with db.workspace(owner), db.Session() as session:
        for model in (analytics.Observation, analytics.Run, analytics.Grant, analytics.Rule):
            assert session.scalar(select(model.id)) is None


def test_migration_preserves_owner_and_skips_unassigned():
    a, b, unassigned = db.uid(), db.uid(), db.uid()

    def legacy(session):
        session.add_all([Niche(id=a, name="Gaming"), Niche(id=b, name="Technology")])
        session.flush()
        for identifier, owner, channel in [
            (db.uid(), a, "known"),
            (unassigned, None, "unassigned"),
        ]:
            session.add(
                Account(
                    id=identifier,
                    niche_id=owner,
                    platform="youtube",
                    external_id=channel,
                    details={"name": "Same name", "id": channel},
                )
            )

    with isolated_studio(legacy) as client:
        with db.workspace(db.ADMIN), db.Session() as session:
            assert session.scalars(select(analytics.Binding.niche_id)).all() == [a]
            assert session.scalar(select(analytics.Grant)) is None
            assert session.scalar(select(analytics.Publication)) is None
        with db.workspace(a), db.Session.begin() as session:
            accounts.save_profiles(session, "youtube", [])
        with pytest.raises(accounts.Issue):
            connect(b, "known")
        response = client.post(f"/api/v1/niches/{b}/assign", json={"accounts": [unassigned]})
        assert response.is_success, response.text
        with db.workspace(b), db.Session.begin() as session:
            accounts.save_profiles(session, "youtube", [])
        with pytest.raises(accounts.Issue):
            connect(a, "unassigned")


def test_oauth_callback_is_single_use_and_failed_commit_removes_new_credential(studio, monkeypatch):
    from app.modules.analytics import access

    _, a, b = studio
    account = connect(a, "channel")
    with db.workspace(a), db.Session.begin() as session:
        grant = analytics.Grant(account=account, status="authorizing", credential="old")
        session.add(grant)

    class FakeRing:
        entries = {(access.SERVICE, "old"): "previous"}

        def get_password(self, service, key):
            return self.entries.get((service, key))

        def set_password(self, service, key, value):
            self.entries[service, key] = value

        def delete_password(self, service, key):
            del self.entries[service, key]

    monkeypatch.setattr(access, "Keyring", FakeRing)
    with db.workspace(b):
        access.finish(account, grant.generation, "wrong-niche")
    with db.workspace(a):
        access.finish(account, "earlier-generation", "late")
        with (
            patch.object(access, "schedule", side_effect=RuntimeError),
            pytest.raises(RuntimeError),
        ):
            access.finish(account, grant.generation, "uncommitted")
    assert FakeRing.entries == {(access.SERVICE, "old"): "previous"}

    def complete(value):
        with db.workspace(a):
            access.finish(account, grant.generation, value)

    with ThreadPoolExecutor(2) as pool:
        list(pool.map(complete, ["first", "second"]))
    with db.workspace(a), db.Session() as session:
        active = session.get(analytics.Grant, grant.id)
        assert active.enabled and active.status == "ready"
        assert list(FakeRing.entries) == [(access.SERVICE, active.credential)]
        assert FakeRing.entries[access.SERVICE, active.credential] in ("first", "second")
        assert session.scalars(select(analytics.Run.generation)).all() == [grant.generation]


def test_report_expiry_and_delete_leave_publishing_intact(studio):
    client, owner, other = studio
    account, post = seed(owner, "channel")
    url = f"{ROOT}/accounts/{account}/delete"
    assert client.post(url, headers=headers(other)).status_code == 404

    def reports():
        response = client.get(f"{ROOT}/posts/{post}", headers=headers(owner))
        response.raise_for_status()
        return response.json()["reports"]

    assert reports()[0]["metrics"] == {"views": 1776}
    with db.workspace(owner), db.Session.begin() as session:
        session.scalar(select(analytics.Observation)).observed_at = db.now() - timedelta(days=31)
    assert not reports()
    assert "metrics" not in client.get(ROOT, headers=headers(owner)).json()["posts"][0]
    client.post(url, headers=headers(owner)).raise_for_status()
    with db.workspace(owner), db.Session() as session:
        assert accounts.profiles(session, "youtube")[0]["id"] == "channel"
        assert session.get(analytics.Publication, post)
        assert session.scalar(select(analytics.Observation)) is None
        assert session.scalar(select(analytics.Run)) is None
        grant = session.scalar(select(analytics.Grant))
        assert not grant.enabled and not grant.credential


@pytest.mark.parametrize("action", ["delete", "pause", "archive", "reset"])
def test_late_worker_response_cannot_restore_reports(studio, monkeypatch, action):
    from app.modules.analytics import activities

    client, owner, _ = studio
    account, post = seed(owner, "channel")
    with db.workspace(owner), db.Session.begin() as session:
        analytics.schedule(session, session.scalar(select(analytics.Grant)))
        run_id = session.scalar(select(analytics.Run.id).filter_by(state="pending"))

    started, release = Event(), Event()
    calls = []

    def delayed(profile, grant, publication):
        calls.append((profile.id, grant.account, publication.id))
        started.set()
        assert release.wait(10)
        return dict(status="verified", published_at=db.now(), metrics={"views": 9001})

    monkeypatch.setattr(activities, "fetch", delayed)
    with ThreadPoolExecutor(1) as pool:
        future = pool.submit(activities.sync, run_id)
        try:
            assert started.wait(5)
            # A network call must not hold locks needed by revocation.
            invalidate = (
                f"{ROOT}/accounts/{account}/{action}"
                if action in ("delete", "pause")
                else f"/api/v1/niches/{owner}/state?action={action}"
            )
            client.post(invalidate, headers=headers(owner)).raise_for_status()
        finally:
            release.set()
        future.result(timeout=5)
    activities.sync(run_id)
    assert calls == [(account, account, post)]
    with db.workspace(db.ADMIN), db.Session() as session:
        metrics = session.scalars(select(analytics.Observation.metrics)).all()
        assert metrics == ([{"views": 1776}] if action in ("pause", "reset") else [])
        assert session.scalar(select(analytics.Run)) is None


@pytest.mark.parametrize("failure", ["retry", "reconnect", "private"])
def test_worker_preserves_freshness_only_on_transient_failure(studio, monkeypatch, failure):
    from app.modules.analytics import activities

    client, owner, _ = studio
    account, post = seed(owner, "channel")
    [run_id] = activities.pending()
    assert activities.pending() == [run_id]

    def fail(*args):
        if failure == "retry":
            raise httpx.ReadTimeout("sensitive-provider-details")
        if failure == "reconnect":
            raise activities.Access("sensitive-provider-details")
        return dict(status="private", published_at=None, metrics={})

    monkeypatch.setattr(activities, "fetch", fail)
    activities.sync(run_id)
    response = client.get(ROOT, headers=headers(owner))
    response.raise_for_status()
    assert "sensitive-provider-details" not in response.text
    with db.workspace(owner), db.Session() as session:
        grant = session.scalar(select(analytics.Grant).filter_by(account=account))
        publication = session.get(analytics.Publication, post)
        if failure == "retry":
            assert grant.enabled and grant.status == "retry" and not grant.checked
            assert publication.next_check > db.now()
            assert session.scalar(select(analytics.Observation.metrics)) == {"views": 1776}
        else:
            assert session.scalar(select(analytics.Observation)) is None
            if failure == "reconnect":
                assert not grant.enabled and not grant.credential
            else:
                assert grant.enabled and publication.status == "private"


def test_google_callback_rejects_swapped_state_and_granted_scope(monkeypatch):
    """Only a loopback callback is real. The OAuth exchange and provider are both local fakes."""
    from types import SimpleNamespace
    from urllib.parse import urlencode

    from google_auth_oauthlib.flow import InstalledAppFlow

    from app.modules.analytics import access

    completed = Event()
    account = Account(id="local", platform="youtube", external_id="expected")
    monkeypatch.setattr(
        accounts, "config", lambda: {"YOUTUBE_CLIENT_ID": "id", "YOUTUBE_CLIENT_SECRET": "secret"}
    )
    flow = SimpleNamespace(
        authorization_url=lambda **kw: ("login", "fresh-state"),
        credentials=SimpleNamespace(
            token="fixture",
            granted_scopes=access.SCOPES[:1],
            scopes=access.SCOPES,
            refresh_token="should-not-be-enabled",
        ),
    )
    exchanges = []
    flow.fetch_token = lambda code, **kw: exchanges.append(code)
    monkeypatch.setattr(InstalledAppFlow, "from_client_config", lambda *args, **kw: flow)
    grants = []

    def finish(*args):
        grants.append(args)
        completed.set()

    monkeypatch.setattr(access, "finish", finish)
    with patch.object(access.youtube, "verify") as verify:
        access.begin(account, "generation", "http://localhost:4310")
        with httpx.Client(trust_env=False, timeout=3) as callback:
            invalid = callback.get(flow.redirect_uri + "?state=tampered&code=swapped")
            assert invalid.status_code == 400 and not exchanges
            valid = callback.get(
                flow.redirect_uri + "?" + urlencode({"state": "fresh-state", "code": "good"})
            )
            assert valid.status_code == 303 and completed.wait(3)
        assert exchanges == ["good"] and verify.call_args.args[1] == "expected"
    assert grants == [("local", "generation", None)]


def test_receipt_lookup_requires_same_owner_account_and_live_generation(studio):
    client, owner, other = studio
    account, post = seed(owner, "specific-post")
    dashboard = client.get(ROOT, headers=headers(owner)).json()
    lookup = ROOT + "/publications/" + dashboard["posts"][0]["job"]
    assert client.get(lookup, headers=headers(other)).status_code == 404
    assert client.get(lookup, headers=headers(owner)).json() == {"account": account, "post": post}
    detail = ROOT + "/posts/" + post
    params = {"generation": dashboard["accounts"][0]["generation"], "account": account}
    assert client.get(detail, params=params, headers=headers(owner)).is_success
    assert (
        client.get(
            detail, params=params | {"account": "another"}, headers=headers(owner)
        ).status_code
        == 404
    )
    assert client.post(f"{ROOT}/accounts/{account}/delete", headers=headers(owner)).is_success
    assert client.get(detail, params=params, headers=headers(owner)).status_code == 404
    row = client.get(detail, headers=headers(owner)).json()
    assert row["published"] is None and row["status"] == "pending" and not row["reports"]


@pytest.mark.skipif(not os.getenv("STUDIO_TEST_TEMPORAL"), reason="Needs local Temporal")
def test_real_report_workflow(studio, monkeypatch):
    import asyncio
    import time

    from temporalio.client import Client
    from temporalio.worker import Worker

    from app.modules.analytics import activities
    from app.modules.analytics.workflows import RefreshReports

    client, owner, other = studio
    account, post = seed(owner, "temporal-report")
    [run_id] = activities.pending()
    starts = []

    def report(profile, grant, row):
        starts.append(time.perf_counter())
        assert profile.id == account and row.id == post
        return {"status": "verified", "published_at": db.now(), "metrics": {"views": 0, "likes": 5}}

    monkeypatch.setattr(activities, "fetch", report)

    async def exercise():
        client = await Client.connect("127.0.0.1:17233", namespace="studio")
        queue = "test-reports-" + db.uid()
        async with Worker(
            client,
            task_queue=queue,
            workflows=[RefreshReports],
            activities=[activities.refresh_report],
        ):
            start = time.perf_counter()
            await client.execute_workflow(
                RefreshReports.run,
                run_id,
                id=queue,
                task_queue=queue,
                execution_timeout=timedelta(seconds=25),
            )
            print(
                "report time to fetch and complete", starts[0] - start, time.perf_counter() - start
            )

    asyncio.run(exercise())
    assert len(starts) == 1
    assert not activities.sync(run_id)
    assert client.get(ROOT, headers=headers(owner)).json()["posts"][0]["metrics"] == {
        "views": 0,
        "likes": 5,
    }
    assert client.get(ROOT + "/posts/" + post, headers=headers(other)).status_code == 404


def test_public_counts_preserve_verified_analytics_in_same_window(studio, monkeypatch):
    from app.modules.analytics import activities

    client, owner, other = studio
    account, post = seed(owner, "counters")
    point = db.now()
    metrics = {"views": 7, "through": "2026-03-07", "retention": [[0.5, 0.75]]}

    def refresh(payload):
        with db.workspace(owner), db.Session.begin() as session:
            session.get(analytics.Publication, post).next_check = db.now()
        [run] = activities.pending()
        monkeypatch.setattr(
            activities,
            "fetch",
            lambda *args: dict(status="verified", published_at=point, metrics=payload),
        )
        assert activities.sync(run)
        assert not activities.sync(run)
        return client.get(ROOT + "/posts/" + post, headers=headers(owner)).json()["reports"]

    original = refresh(metrics)[0]
    reports = refresh({"publicViews": 10})
    assert original in reports and reports[0]["metrics"] == {"publicViews": 10}
    assert client.get(ROOT + "/posts/" + post, headers=headers(other)).status_code == 404


@pytest.mark.parametrize("status", [429, 500, 503])
def test_temporary_google_failures_do_not_trigger_revoke(monkeypatch, status):
    from app.modules.analytics import access

    monkeypatch.setattr(
        accounts,
        "config",
        lambda: dict(YOUTUBE_CLIENT_ID="fixture", YOUTUBE_CLIENT_SECRET="fixture"),
    )
    monkeypatch.setattr(accounts.Keyring, "get_password", lambda *a: "fixture")
    monkeypatch.setattr(
        httpx,
        "post",
        lambda *a, **kw: httpx.Response(
            status,
            json={"error": "server_error"},
            request=httpx.Request("POST", "https://example.org"),
        ),
    )
    with pytest.raises(httpx.HTTPStatusError):
        access.token("youtube", "fixture")


def test_connector_status_omits_reports_and_repeated_signin_keeps_first_attempt(
    studio, monkeypatch
):
    from app.modules.analytics import access

    client, owner, other = studio
    identifier, _ = seed(owner, "read-access")
    status = client.get(ROOT, params={"connections_only": True}, headers=headers(owner)).json()
    assert set(status) == {"accounts"}
    assert status["accounts"][0]["id"] == identifier
    assert client.get(ROOT, params={"connections_only": True}, headers=headers(other)).json() == {
        "accounts": []
    }
    with db.workspace(owner), db.Session.begin() as session:
        grant = session.scalar(select(analytics.Grant))
        grant.enabled = False
        grant.status = "authorizing"
        grant.checked = db.now()
        original = grant.generation
    monkeypatch.setattr(access, "begin", lambda *args: pytest.fail("Duplicate authorization"))
    assert (
        client.post(f"{ROOT}/accounts/{identifier}/enable", headers=headers(owner)).status_code
        == 409
    )
    with db.workspace(owner), db.Session() as session:
        assert session.scalar(select(analytics.Grant.generation)) == original


def publish_reel(session, original, account, title, digest, revision=None):
    source = session.get(analytics.Publication, original)
    job = Job(
        project=session.get(Job, source.job).project,
        kind="publish",
        key=db.uid(),
        pending=False,
        state="done",
        params=dict(
            binding=account,
            platform="instagram",
            account=session.get(Account, account).external_id,
            name=session.get(Account, account).details["name"],
            mode="now",
            draft="example",
            export="example",
            at=db.now().isoformat(),
            title=title,
            revision=revision or source.revision,
        ),
    )
    session.add(job)
    session.flush()
    analytics.receipt(session, job, {"remote": db.uid()}, digest)
    post = session.scalar(select(analytics.Publication).filter_by(job=job.id))
    post.status = "verified"
    post.published_at = db.now()
    return post


def test_overview_pairs_exact_exports_and_limits_each_grant(studio):
    client, owner, other = studio
    yt, original = seed(owner, "Winning move")
    ig = connect(owner, "gaming-reels", "instagram")
    seed(other, "private-tech", "instagram")
    url = ROOT + "?overview=true"

    def overview():
        r = client.get(url, headers=headers(owner))
        r.raise_for_status()
        assert "private-tech" not in r.text and "hidden-" not in r.text
        return r.json()

    with db.workspace(owner), db.Session.begin() as session:
        post = session.get(analytics.Publication, original)
        post.details = post.details | {"sha256": "a" * 64}
        other_edit = Revision(project=session.get(Job, post.job).project, name="New edit", edit={})
        session.add(other_edit)
        session.flush()
        publish_reel(session, original, ig, "Winning move", "b" * 64)
        publish_reel(session, original, ig, "Winning move", "a" * 64, other_edit.id)
        publish_reel(session, original, ig, "Winning move", None)
    assert not overview()["pairs"]
    with db.workspace(owner), db.Session.begin() as session:
        publish_reel(session, original, ig, "First upload", "a" * 64)
        newest = publish_reel(session, original, ig, "Final shot", "a" * 64)
        session.add(analytics.Grant(account=ig, enabled=True, status="ready"))
        session.flush()
        session.add(
            analytics.Observation(
                account=ig,
                publication=newest.id,
                window="summary",
                metrics={"views": 0, "saved": 5},
            )
        )
        for _ in range(12):
            publish_reel(session, original, ig, "Different render", db.uid() * 2)
    data = overview()
    assert len(data["posts"]) == 9
    assert all(p["id"] != newest.id for p in data["posts"])
    (pair,) = data["pairs"]
    assert pair["youtube"]["metrics"] == {"views": 1776}
    assert pair["instagram"]["id"] == newest.id
    assert pair["instagram"]["metrics"] == {"views": 0, "saved": 5}
    assert not client.get(ROOT, params={"account": yt}, headers=headers(owner)).json()["pairs"]
    assert not client.get(url, headers=headers(other)).json()["pairs"]
    assert client.get(url + "&account=" + yt, headers=headers(other)).status_code == 404
    client.post(ROOT + "/accounts/" + ig + "/pause", headers=headers(owner)).raise_for_status()
    (pair,) = overview()["pairs"]
    assert "metrics" not in pair["instagram"] and pair["youtube"]["metrics"]["views"] == 1776
    with db.workspace(owner), db.Session.begin() as session:
        session.get(Project, other_edit.project).deleted_at = db.now()
    assert not overview()["pairs"] and not overview()["posts"]


def test_comparison_pages_keep_equal_dates_and_skip_unreported_values(studio):
    client, owner, _ = studio
    yt, original = seed(owner, "Overview channel")
    ig = connect(owner, "Overview reels", "instagram")
    same_time = db.now()
    with db.workspace(owner), db.Session.begin() as session:
        source = session.get(analytics.Publication, original)
        project = session.get(Job, source.job).project
        for index in range(12):
            title = f"Edition {index}"
            digest = f"{index:064x}"
            job = Job(
                project=project,
                kind="publish",
                state="done",
                key=db.uid(),
                pending=False,
                params=dict(
                    binding=yt,
                    platform="youtube",
                    account="Overview channel",
                    revision=source.revision,
                    title=title,
                ),
            )
            session.add(job)
            session.flush()
            analytics.receipt(session, job, {"remote": db.uid()}, digest)
            video = session.scalar(select(analytics.Publication).filter_by(job=job.id))
            reel = publish_reel(session, original, ig, title, digest)
            video.created = reel.created = same_time

    def page(offset):
        response = client.get(
            ROOT, params={"overview": True, "offset": offset}, headers=headers(owner)
        )
        response.raise_for_status()
        data = response.json()
        assert all("metrics" not in post for pair in data["pairs"] for post in pair.values())
        assert all(pair["youtube"]["title"] == pair["instagram"]["title"] for pair in data["pairs"])
        return [pair["youtube"]["id"] for pair in data["pairs"]], data["more"]

    first, more = page(0)
    assert len(first) == 10 and more
    last, more = page(10)
    assert len(last) == 2 and not more
    assert len(set(first + last)) == 12
    assert page(0)[0] == first
