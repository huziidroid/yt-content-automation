"""Owner-only workspace administration. Scoped studio endpoints never use this session."""

from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError

from app.core.db import ADMIN, INBOX, Session, now, workspace
from app.modules.editor.public import Revision
from app.modules.explore.public import Creator, Source
from app.modules.jobs.public import TERMINAL, Job
from app.modules.niches.public import Account, Niche, SoundAccess
from app.modules.projects.public import Project
from app.modules.settings.public import Setting
from app.modules.templates.public import Template

router = APIRouter(prefix="/niches", tags=["niches"])


class Profile(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    name: str = Field(min_length=1, max_length=56)
    category: str = Field(min_length=1, max_length=50)
    topics: str = Field("", max_length=200)
    audience: str = Field("", max_length=150)
    instructions: str = Field("", max_length=500)
    language: Literal["auto", "en", "hi"] = "auto"
    objective: Literal["Balanced", "Story", "Action", "Education", "Comedy"] = "Balanced"


def summary(row):
    return dict(
        id=row.id,
        name=row.name,
        category=row.profile["category"],
        archived=row.archived,
        version=row.version,
    )


@router.get("")
def directory():
    with workspace(ADMIN), Session() as db:
        return [
            summary(n)
            for n in db.scalars(select(Niche).where(Niche.id != INBOX).order_by(Niche.created))
        ]


def locked(db, identifier):
    row = db.get(Niche, identifier, with_for_update=True)
    if not row or identifier == INBOX:
        raise HTTPException(404, "Niche unavailable.")
    return row


@router.post("")
def create(data: Profile):
    try:
        with workspace(ADMIN), Session.begin() as db:
            row = Niche(
                name=data.name,
                profile=data.model_dump(exclude={"name"}) | {"learnFrom": now().isoformat()},
            )
            db.add(row)
            db.flush()
            return summary(row)
    except IntegrityError:
        raise HTTPException(409, "Choose a different niche name.") from None


@router.put("/{identifier}")
def edit(identifier: str, data: Profile, version: int):
    try:
        with workspace(ADMIN), Session.begin() as db:
            row = locked(db, identifier)
            if row.version != version or row.archived:
                raise HTTPException(409, "This profile changed. Refresh before editing.")
            if row.profile["category"] != data.category:
                row.profile = row.profile | {"learnFrom": now().isoformat()}
            row.name = data.name
            row.profile = row.profile | data.model_dump(exclude={"name"})
            row.version += 1
            return summary(row)
    except IntegrityError:
        raise HTTPException(409, "Choose a different niche name.") from None


@router.post("/{identifier}/state")
def change(identifier: str, action: Literal["archive", "restore", "reset", "delete"]):
    with workspace(ADMIN), Session.begin() as db:
        row = locked(db, identifier)
        if action == "reset":
            from sqlalchemy import delete as reset_runs

            from app.modules.analytics.public import Run

            db.execute(reset_runs(Run).where(Run.niche_id == identifier))
            row.profile = row.profile | {"learnFrom": now().isoformat()}
        elif action == "delete":
            used = any(
                db.scalar(select(model.id).where(model.niche_id == identifier).limit(1))
                for model in (Project, Account, Source, Creator, Template, SoundAccess)
            )
            if (
                not row.archived
                or used
                or db.scalar(
                    select(Setting.id).where(Setting.id.startswith(f"niche:{identifier}:")).limit(1)
                )
            ):
                raise HTTPException(
                    409,
                    "Only empty, archived niches can be deleted. Keep this niche archived to preserve its data.",
                )
            db.delete(row)
            return {"deleted": True}
        else:
            if action == "archive" and db.scalar(
                select(Job.id)
                .where(Job.niche_id == identifier, Job.state.not_in(TERMINAL))
                .limit(1)
            ):
                raise HTTPException(
                    409, "Finish or cancel pending jobs and uploads before archiving."
                )
            row.archived = action == "archive"
            if row.archived:
                from sqlalchemy import delete as erase

                from app.core.db import uid
                from app.modules.analytics.access import retire
                from app.modules.analytics.public import Grant, Observation, Run, reset_verification

                reset_verification(db, identifier)

                for model in (Run, Observation):
                    db.execute(erase(model).where(model.niche_id == identifier))
                for grant in db.scalars(
                    select(Grant).filter_by(niche_id=identifier).with_for_update()
                ):
                    retire(db, grant.credential)
                    grant.credential = None
                    grant.status = "off"
                    grant.enabled = False
                    grant.generation = uid()
        row.version += 1
        return summary(row)


def groups(db):
    # A proxy or thumbnail may live inside another import job for the same
    # recording. Move the entire linked group or leave it in the inbox.
    rows = list(
        db.scalars(select(Project).where(Project.niche_id == INBOX).order_by(Project.created))
    )
    result = []
    while rows:
        group = [rows.pop(0)]
        for item in group:
            for p in rows.copy():
                if (p.asset and p.asset == item.asset) or (p.source and p.source == item.source):
                    rows.remove(p)
                    group.append(p)
        result.append(group)
    return result


@router.get("/inbox")
def inbox():
    with workspace(ADMIN), Session() as db:
        return dict(
            accounts=[
                dict(id=a.id, name=a.details["name"], platform=a.platform, externalId=a.external_id)
                for a in db.scalars(select(Account).where(Account.niche_id.is_(None)))
            ],
            projects=[
                dict(id=g[0].id, titles=[p.title + (" (Trash)" if p.deleted_at else "") for p in g])
                for g in groups(db)
            ],
            library=any(
                db.scalar(select(t.id).where(t.niche_id == INBOX).limit(1))
                for t in (Creator, Template)
            )
            or bool(
                db.scalar(
                    select(Source.id)
                    .where(
                        Source.niche_id == INBOX,
                        ~select(Project.id).where(Project.source == Source.id).exists(),
                    )
                    .limit(1)
                )
            )
            or bool(
                db.scalar(
                    select(Setting.id)
                    .where(Setting.id.startswith("creator:") | (Setting.id == "preferences"))
                    .limit(1)
                )
            ),
        )


class Assignment(BaseModel):
    projects: set[str] = Field(default_factory=set)
    accounts: set[str] = Field(default_factory=set)
    library: bool = False


def move_projects(db, ids, target):
    selected = [g for g in groups(db) if g[0].id in ids]
    if len(selected) != len(ids):
        raise HTTPException(409, "The inbox changed. Refresh to check your selection.")
    projects = [p.id for g in selected for p in g]
    if not projects:
        return
    values = {"target": target, "projects": projects}
    db.execute(
        text("""update jobs set params=params || jsonb_build_object('legacyReceipt',true)
    where niche_id='inbox' and kind='publish' and project=any(:projects)"""),
        values,
    )
    # Composite foreign keys are checked at commit after all dependents move.
    for table, condition in (
        ("assets", "id in (select asset from projects where id=any(:projects))"),
        ("youtube_history", "id in (select source from projects where id=any(:projects))"),
        ("sources", "id in (select source from projects where id=any(:projects))"),
        ("projects", "id=any(:projects)"),
        ("job_events", "job in (select id from jobs where project=any(:projects))"),
        ("artifacts", "job in (select id from jobs where project=any(:projects))"),
        ("jobs", "project=any(:projects)"),
        ("drafts", "project=any(:projects)"),
        ("revisions", "project=any(:projects)"),
        ("operations", "project=any(:projects)"),
    ):
        db.execute(
            text(f"update {table} set niche_id=:target where niche_id='inbox' and {condition}"),
            values,
        )
    for edit in db.scalars(select(Revision.edit).where(Revision.project.in_(projects))):
        for field in ("bed", "voice"):
            key = edit.get(field, "")
            if len(key) == 64:
                db.execute(
                    insert(SoundAccess).values(niche_id=target, digest=key).on_conflict_do_nothing()
                )


@router.post("/{identifier}/assign")
def assign(identifier: str, body: Assignment):
    try:
        with workspace(ADMIN), Session.begin() as db:
            db.execute(text("select pg_advisory_xact_lock(327109)"))
            if locked(db, identifier).archived:
                raise HTTPException(409, "Restore this niche first.")
            for key in body.accounts:
                account = db.get(Account, key, with_for_update=True)
                if not account or account.niche_id is not None:
                    raise HTTPException(409, "This account is no longer available.")
                account.niche_id = identifier
                import hashlib

                from app.modules.analytics.public import Binding

                digest = hashlib.sha256(
                    (account.platform + ":" + account.external_id).encode()
                ).hexdigest()
                db.add(Binding(identity=digest, niche_id=identifier))
            move_projects(db, body.projects, identifier)
            if body.library:
                db.execute(
                    text("""update youtube_history set niche_id=:target where niche_id='inbox'
                and not exists(select 1 from projects where source=youtube_history.id)"""),
                    {"target": identifier},
                )
                db.execute(
                    text("""update sources set niche_id=:target where niche_id='inbox'
                and not exists(select 1 from projects where source=sources.id)"""),
                    {"target": identifier},
                )
                for table in ("templates", "creators"):
                    db.execute(
                        text(f"update {table} set niche_id=:target where niche_id='inbox'"),
                        {"target": identifier},
                    )
                db.execute(
                    text("""update settings set id='niche:' || :target || ':' || id
                   where id='preferences' or id like 'creator:%'"""),
                    {"target": identifier},
                )
    except IntegrityError:
        raise HTTPException(
            409, "This niche already has that platform, source or saved item. Nothing was moved."
        ) from None
    return {"assigned": True}
