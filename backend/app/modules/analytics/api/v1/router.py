from datetime import timedelta
from typing import Literal

import httpx
from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import distinct_on, insert

from app.core.db import Session, niche_id, now, uid
from app.modules.analytics import access, feedback
from app.modules.analytics.public import (
    Grant,
    Observation,
    Publication,
    Rule,
    Run,
    clear_reports,
    schedule,
)
from app.modules.automations import accounts
from app.modules.clipping.preferences import CODES
from app.modules.jobs.public import Job
from app.modules.niches.public import Account, Niche
from app.modules.projects.api.v1.router import ClipOptions
from app.modules.projects.public import Project

router = APIRouter(prefix="/analytics", tags=["analytics"])


def owned(db, identifier, lock=False):
    account = db.get(Account, identifier, with_for_update=lock)
    if not account or account.niche_id != niche_id():
        raise HTTPException(404, "Account unavailable in this niche.")
    return account


def read_grant(db, identifier, lock=False):
    q = select(Grant).filter_by(account=identifier)
    return db.scalar(q.with_for_update() if lock else q)


def visible():
    return (
        select(Publication)
        .join(Job, Job.id == Publication.job)
        .join(Project, Project.id == Job.project)
        .where(
            Publication.niche_id == niche_id(),
            Project.deleted_at.is_(None),
            Job.kind == "publish",
            Job.state == "done",
        )
    )


def summary(post):
    return dict(
        id=post.id,
        job=post.job,
        account=post.account,
        created=post.created,
        title=post.details.get("title"),
        status=post.status,
        published=post.published_at,
        revision=post.revision,
        editorial={
            k: v
            for k, v in (post.details.get("editorial") or {}).items()
            if k not in ("context", "preferences")
        },
    )


def readings(account, ids, generation):
    return (
        select(Observation)
        .where(
            select(Grant.id)
            .where(Grant.account == account, Grant.enabled, Grant.generation == generation)
            .exists()
        )
        .where(
            Observation.niche_id == niche_id(),
            Observation.account == account,
            Observation.publication.in_(ids),
            Observation.observed_at > now() - timedelta(days=30),
        )
        .order_by(Observation.observed_at.desc())
    )


def matches(db, accounts, offset):
    """Pair the newest successful upload of each exact export on both platforms."""
    platforms = {a.platform: a.id for a in accounts}
    if not {"youtube", "instagram"} <= platforms.keys():
        return []

    digest = Publication.details["sha256"].astext
    identity = (Job.project, Publication.revision, digest, Publication.account)
    latest = (
        visible()
        .with_only_columns(
            Publication.id,
            Publication.created,
            Job.project,
            Publication.revision,
            digest.label("digest"),
            Publication.account,
        )
        .where(
            Publication.account.in_([platforms["youtube"], platforms["instagram"]]),
            func.length(digest) == 64,
        )
        .ext(distinct_on(*identity))
        .order_by(*identity, Publication.created.desc(), Publication.id.desc())
        .subquery()
        .c
    )
    # One row per destination remains. Group once instead of testing all pairs.
    youtube = func.max(latest.id).filter(latest.account == platforms["youtube"])
    instagram = func.max(latest.id).filter(latest.account == platforms["instagram"])
    return db.execute(
        select(youtube, instagram)
        .group_by(latest.project, latest.revision, latest.digest)
        .having(func.count() == 2)
        .order_by(func.max(latest.created).desc(), youtube.desc())
        .offset(offset)
        .limit(11)
    ).all()


def add_metrics(db, account, posts):
    ids = [p["id"] for p in posts if p["account"] == account["id"] and p["status"] == "verified"]
    if not ids or not account["enabled"]:
        return
    # Recheck permission and generation in the same statement as the measurements.
    newest = (
        readings(account["id"], ids, account["generation"])
        .order_by(None)
        .order_by(Observation.publication, Observation.observed_at.desc(), Observation.id.desc())
        .ext(distinct_on(Observation.publication))
    )
    latest = {item.publication: item for item in db.scalars(newest)}
    for post in posts:
        if item := latest.get(post["id"]):
            post.update(
                metrics={k: v for k, v in item.metrics.items() if k not in ("daily", "retention")},
                observed=item.observed_at,
            )


@router.get("/accounts")
def accounts_only():
    with Session() as db:
        return [
            dict(id=a.id, name=a.details["name"], platform=a.platform)
            for a in db.scalars(select(Account))
        ]


@router.get("")
def home(
    account: str = "",
    offset: int = Query(default=0, ge=0, le=1000000),
    genre: str = "",
    days: int = Query(default=0, ge=0, le=3650),
    series: str = Query(default="", max_length=90),
    connections_only: bool = False,
    overview: bool = False,
):
    with Session() as db:
        rows = db.scalars(select(Account).order_by(Account.platform.desc())).all()
        period = db.get(Niche, niche_id()).profile.get("learnFrom")
        info = []
        for row in rows:
            g = read_grant(db, row.id)
            active = db.scalar(
                select(Run.id)
                .where(Run.account == row.id, Run.state.in_(["running", "pending"]))
                .limit(1)
            )
            state = g.status if g else "off"
            if (
                g
                and state == "authorizing"
                and g.checked
                and g.checked < now() - timedelta(minutes=4)
            ):
                state = "reconnect"
            info.append(
                dict(
                    id=row.id,
                    name=row.details["name"],
                    platform=row.platform,
                    watchAllowed=feedback.learning_allowed(row.platform),
                    status=state,
                    enabled=bool(g and g.enabled),
                    checked=g.checked if g else None,
                    generation=g.generation if g else "",
                    syncing=bool(active),
                )
            )
        if connections_only:
            return {"accounts": info}
        selected = owned(db, account) if account else (rows[0] if rows else None)
        for entry in info:
            if (
                entry["enabled"]
                and entry["status"] == "ready"
                and (overview or selected and selected.id == entry["id"])
            ):
                examples = feedback.references(
                    db, entry["id"], entry["generation"], period, before=now()
                )
                groups, choices = feedback.patterns(examples)
                entry["feedback"] = dict(
                    recordings=max((len(group) for group in groups.values()), default=0),
                    minimum=feedback.MIN_RECORDINGS,
                    active=bool(choices),
                )
        posts = []
        more = False
        pairs = []
        if overview and account:
            raise HTTPException(400, "Choose the niche overview or one account.")
        if overview:
            for row in rows:
                page = db.scalars(
                    visible()
                    .where(Publication.account == row.id)
                    .order_by(Publication.created.desc(), Publication.id.desc())
                    .limit(8)
                )
                posts.extend(summary(p) for p in page)
            matches_page = matches(db, rows, offset)
            more = len(matches_page) > 10
            pairs = matches_page[:10]
        elif selected:
            query = visible().where(Publication.account == selected.id)
            if genre:
                query = query.where(Publication.details["editorial"]["genre"].astext == genre)
            if days:
                query = query.where(Publication.published_at >= now() - timedelta(days=days))
            if series.strip():
                query = query.where(Project.title.icontains(series.strip(), autoescape=True))
            page = db.scalars(
                query.order_by(Publication.created.desc(), Publication.id.desc())
                .offset(max(offset, 0))
                .limit(26)
            ).all()
            more = len(page) > 25
            posts = [summary(p) for p in page[:25]]
        by_id = {p["id"]: p for p in posts}
        missing = {key for pair in pairs for key in pair} - by_id.keys()
        if missing:
            for post in db.scalars(visible().where(Publication.id.in_(missing))):
                by_id[post.id] = summary(post)
        for row in info:
            add_metrics(db, row, by_id.values())
        rules = db.scalars(
            select(Rule).filter_by(niche_id=niche_id(), period=period, active=True)
        ).all()
        return dict(
            accounts=info,
            posts=posts,
            pairs=[
                dict(youtube=by_id[y], instagram=by_id[i])
                for y, i in pairs
                if y in by_id and i in by_id
            ],
            more=more,
            rules=[dict(id=r.id, genre=r.genre, code=r.code, account=r.account) for r in rules],
        )


@router.get("/publications/{job}")
def lookup(job: str):
    with Session() as db:
        post = db.scalar(visible().where(Publication.job == job))
        if not post:
            raise HTTPException(404, "No verified Studio publication is linked to this job.")
        owned(db, post.account)
        return {"account": post.account, "post": post.id}


@router.get("/posts/{identifier}")
def detail(identifier: str, account: str | None = None, generation: str | None = None):
    with Session() as db:
        post = db.scalar(visible().where(Publication.id == identifier))
        if not post:
            raise HTTPException(404, "Publication unavailable.")
        owned(db, post.account)
        grant = read_grant(db, post.account)
        if (account is not None and account != post.account) or (
            generation is not None and generation != (grant.generation if grant else "")
        ):
            raise HTTPException(404, "Publication unavailable.")
        reports = []
        if grant and grant.enabled and post.status == "verified":
            reports = [
                dict(observed=r.observed_at, metrics=r.metrics, window=r.window)
                for r in db.scalars(readings(post.account, [post.id], grant.generation).limit(30))
            ]
        job = db.get(Job, post.job)
        export = db.get(Job, job.params["export"]) if job.params.get("export") else None
        video = None
        if (
            export
            and export.project == job.project
            and export.kind == "export"
            and export.result
            and export.result.get("sha256") == post.details.get("sha256")
        ):
            video = export.result.get("video")
        return summary(post) | dict(
            reports=reports,
            caption=post.details.get("caption"),
            video=video,
            coverConfirmed=post.details.get("coverConfirmed"),
            project=job.project,
        )


@router.post("/accounts/{identifier}/enable")
def enable(identifier: str, request: Request):
    with Session.begin() as db:
        account = owned(db, identifier, True)
        grant = read_grant(db, identifier, True)
        if grant and grant.enabled:
            raise HTTPException(409, "Analytics is already enabled.")
        if (
            grant
            and grant.status == "authorizing"
            and grant.checked
            and grant.checked >= now() - timedelta(minutes=4)
        ):
            raise HTTPException(409, "Finish the current sign-in before trying again.")
        if not grant:
            grant = Grant(account=identifier)
            db.add(grant)
        grant.generation = uid()
        grant.status = "authorizing"
        grant.checked = now()
    try:
        return access.begin(account, grant.generation, request.headers.get("origin"))
    except Exception as exc:
        access.finish(identifier, grant.generation, None)
        raise HTTPException(
            400,
            str(exc)
            if isinstance(exc, accounts.Issue)
            else "Couldn’t start authorization. Check Connectors.",
        ) from None


@router.post("/accounts/{identifier}/refresh")
def refresh(identifier: str):
    with Session.begin() as db:
        owned(db, identifier, True)
        grant = read_grant(db, identifier, True)
        if not grant or not grant.enabled:
            raise HTTPException(409, "Enable analytics for this account first.")
        recent = db.scalar(
            select(Run.id)
            .where(Run.account == identifier, Run.created > now() - timedelta(minutes=2))
            .limit(1)
        )
        if not recent:
            db.execute(
                update(Publication)
                .where(Publication.account == identifier, Publication.niche_id == niche_id())
                .values(next_check=now())
            )
            schedule(db, grant)
        return {"queued": not recent}


@router.post("/accounts/{identifier}/{action}")
def control(identifier: str, action: Literal["pause", "resume", "delete", "revoke"]):
    key = None
    with Session.begin() as db:
        account = owned(db, identifier, True)
        grant = read_grant(db, identifier, True)
        if not grant:
            raise HTTPException(409, "Analytics is already off.")
        if action == "resume" and grant.status != "paused":
            raise HTTPException(409, "Enable analytics in Connectors first.")
        if action == "pause" and not grant.enabled:
            raise HTTPException(409, "Analytics is already off.")
        grant.generation = uid()
        grant.enabled = action == "resume"
        db.execute(delete(Run).where(Run.account == identifier))
        if action in ("delete", "revoke"):
            key = grant.credential
            grant.credential = None
            clear_reports(db, identifier)
            grant.status = "off"
        elif grant.enabled:
            grant.status = "ready"
            schedule(db, grant)
        else:
            grant.status = "paused"
    revoked = False
    if key and action == "revoke" and account.platform == "youtube":
        try:
            token = access.Keyring().get_password(access.SERVICE, key)
            if token:
                revoked = httpx.post(
                    "https://oauth2.googleapis.com/revoke", data={"token": token}, timeout=10
                ).is_success
        except Exception:
            pass
    access.remove(key)
    return {"revoked": revoked}


class Preference(BaseModel):
    account: str = ""
    genre: str = "Auto"
    code: str = Field(max_length=32)
    active: bool


@router.put("/rules")
def change_rule(body: Preference):
    if (
        body.code not in CODES
        or body.genre not in ClipOptions.model_json_schema()["properties"]["genre"]["enum"]
    ):
        raise HTTPException(422, "Choose a supported format and preference.")
    with Session.begin() as db:
        if body.account:
            owned(db, body.account, True)
        period = db.get(Niche, niche_id()).profile["learnFrom"]
        stmt = insert(Rule).values(
            niche_id=niche_id(),
            account=body.account or None,
            period=period,
            genre=body.genre,
            code=body.code,
            active=body.active,
        )
        db.execute(
            stmt.on_conflict_do_update(
                index_elements=["niche_id", "account", "period", "genre", "code"],
                set_={"active": body.active},
            )
        )
        return {"active": body.active}
