"""One verified post per activity. Never hold database locks over network I/O."""

import asyncio
import random
from datetime import timedelta

import httpx
from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from temporalio import activity

from app.core.db import ADMIN, InactiveWorkspace, Session, niche_id, now, uid, workspace
from app.modules.jobs.public import Job
from app.modules.niches.public import Account, Niche
from app.modules.projects.public import Project

from . import access
from .feedback import native_value
from .providers import Access, Unsupported, instagram, youtube
from .public import Grant, Observation, Publication, Run, clear_reports


def fetch(account, grant, post):
    bearer = access.token(account.platform, grant.credential)
    adapter = {"youtube": youtube, "instagram": instagram}[account.platform]
    with httpx.Client(headers={"Authorization": "Bearer " + bearer}, timeout=10) as client:
        return adapter.read(client, account.external_id, post.remote, now())


def valid(db, run_id):
    snapshot = db.get(Run, run_id)
    if not snapshot:
        return None
    a = db.get(Account, snapshot.account, with_for_update=True)
    g = db.scalar(select(Grant).filter_by(account=snapshot.account).with_for_update())
    run = db.get(Run, run_id, with_for_update=True, populate_existing=True)
    if (
        not a
        or not g
        or not g.enabled
        or not run
        or g.generation != run.generation
        or run.state not in ("pending", "running")
    ):
        return None
    return a, g, run


def eligible(account):
    return (
        select(Publication)
        .join(Job, Job.id == Publication.job)
        .join(Project, Project.id == Job.project)
        .where(
            Publication.niche_id == niche_id(),
            Publication.account == account,
            Job.state == "done",
            Job.kind == "publish",
            Project.deleted_at.is_(None),
            Publication.next_check <= now(),
        )
    )


def sync(run_id):
    with workspace(ADMIN), Session() as db:
        owner = db.scalar(select(Run.niche_id).filter_by(id=run_id))
    if not owner:
        return False
    with workspace(owner):
        try:
            return sync_scoped(run_id)
        except InactiveWorkspace:
            return False


def sync_scoped(run_id):
    with Session.begin() as db:
        state = valid(db, run_id)
        if not state:
            return False
        account, grant, run = state
        post = db.scalar(eligible(account.id).order_by(Publication.next_check).limit(1))
        if not post:
            run.state = "done"
            return False
        run.state = "running"
        run.attempts += 1
        run.due = now() + timedelta(minutes=15)
    failure = None
    try:
        result = fetch(account, grant, post)
    except Access:
        failure = "reconnect"
    except Unsupported:
        failure = "unsupported"
    except Exception:
        failure = "retry"
    with Session.begin() as db:
        state = valid(db, run_id)
        if not state:
            return False
        a, g, current = state
        if (
            a.external_id != account.external_id
            or g.generation != grant.generation
            or current.attempts != run.attempts
        ):
            return False
        row = db.scalar(
            eligible(a.id).where(Publication.id == post.id).with_for_update(of=Publication)
        )
        if not row or row.remote != post.remote:
            current.state = "done"
            return False
        if failure == "reconnect":
            access.retire(db, g.credential)
            g.status = "reconnect"
            g.generation = uid()
            g.enabled = False
            g.credential = None
            clear_reports(db, a.id)
            return False
        stamp = now()
        if failure == "retry":
            current.state = "failed"
            g.status = "retry"
            retry_at = stamp + timedelta(minutes=random.randint(15, 30))
            db.execute(
                update(Publication)
                .where(
                    Publication.niche_id == niche_id(),
                    Publication.account == a.id,
                    Publication.next_check < retry_at,
                )
                .values(next_check=retry_at)
            )
            return False
        if failure == "unsupported":
            result = dict(status="unavailable", published_at=None, metrics={})
        row.status = result["status"]
        row.published_at = result["published_at"]
        g.checked = stamp
        g.status = "ready"
        initial = row.published_at or row.created
        periods = (24, 48, 72, 168, 672)
        hours = (stamp - initial).total_seconds() / 3600
        window = str(max((h for h in periods if hours >= h), default=0))
        row.next_check = next(
            (initial + timedelta(hours=h) for h in periods if hours < h), stamp + timedelta(days=25)
        )
        # Late or incomplete day-three reports get one more chance before day seven.
        if row.status == "verified" and 72 <= hours < 84:
            if native_value(a.platform, result["metrics"]) is None:
                row.next_check = initial + timedelta(hours=84)
        if row.status != "verified":
            db.execute(delete(Observation).where(Observation.publication == row.id))
            row.next_check = stamp + timedelta(hours=2 if row.status == "processing" else 24)
        elif result["metrics"]:
            # A delayed daily report must not replace a verified retention curve.
            if a.platform == "youtube" and any(k.startswith("public") for k in result["metrics"]):
                window = "public-" + window
            # A manual refresh after day three must not overwrite the comparable report.
            if window == "72":
                if hours >= 96 or native_value(a.platform, result["metrics"]) is None:
                    window = "followup-72"
            stmt = insert(Observation).values(
                account=a.id,
                publication=row.id,
                window=window,
                metrics=result["metrics"],
                observed_at=stamp,
            )
            db.execute(
                stmt.on_conflict_do_nothing(index_elements=["publication", "window"])
                if window == "72"
                else stmt.on_conflict_do_update(
                    index_elements=["publication", "window"],
                    set_={"observed_at": stamp, "metrics": result["metrics"]},
                )
            )
        current.attempts = 0
        current.due = stamp + timedelta(minutes=15)
        return True


@activity.defn
async def refresh_report(run_id: str) -> bool:
    try:
        return await asyncio.to_thread(sync, run_id)
    except Exception:
        raise RuntimeError("Report storage temporarily unavailable.") from None


def pending():
    """Only identifiers leave maintenance scope. Reconcile missed runs after sleep."""
    with workspace(ADMIN), Session.begin() as db:
        stamp = now()
        db.execute(delete(Observation).where(Observation.observed_at <= stamp - timedelta(days=30)))
        db.execute(
            delete(Run).where(
                Run.due < stamp - timedelta(days=7), Run.state.in_(["done", "failed"])
            )
        )
        db.execute(delete(Run).where(Run.state == "running", Run.due < stamp))
        due = (
            select(Grant.niche_id, Grant.account, Grant.generation)
            .join(Publication, Publication.account == Grant.account)
            .join(Niche, Niche.id == Grant.niche_id)
            .join(Job, Job.id == Publication.job)
            .join(Project, Project.id == Job.project)
            .where(
                Niche.archived.is_(False),
                Grant.enabled.is_(True),
                Project.deleted_at.is_(None),
                Publication.next_check <= stamp,
                Job.state == "done",
                Job.kind == "publish",
            )
            .distinct()
            .limit(50)
        )
        for owner, account, generation in db.execute(due):
            current = db.scalar(
                select(Grant.id)
                .filter_by(niche_id=owner, account=account, generation=generation, enabled=True)
                .with_for_update(skip_locked=True)
            )
            if not current:
                continue
            db.execute(
                insert(Run)
                .values(niche_id=owner, account=account, generation=generation, due=stamp)
                .on_conflict_do_nothing()
            )
        return list(
            db.scalars(
                select(Run.id)
                .where(Run.state == "pending", Run.due <= stamp)
                .order_by(Run.due)
                .limit(50)
            )
        )


async def dispatch(client):
    import logging

    from temporalio.common import WorkflowIDReusePolicy
    from temporalio.exceptions import WorkflowAlreadyStartedError

    from .workflows import RefreshReports

    while True:
        try:
            for run_id in await asyncio.to_thread(pending):
                try:
                    await client.start_workflow(
                        RefreshReports.run,
                        run_id,
                        id="analytics-" + run_id,
                        task_queue="studio-analytics",
                        id_reuse_policy=WorkflowIDReusePolicy.REJECT_DUPLICATE,
                        rpc_timeout=timedelta(seconds=5),
                    )
                except WorkflowAlreadyStartedError:
                    pass
                with workspace(ADMIN), Session.begin() as db:
                    run = db.get(Run, run_id, with_for_update=True)
                    if run and run.state == "pending":
                        run.state = "running"
                        run.due = now() + timedelta(minutes=15)
        except Exception:
            logging.warning("Analytics dispatcher will retry.")
        await asyncio.sleep(15)
