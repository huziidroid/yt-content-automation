"""Local publication identities and per-account read grants. Native reports stay inside analytics."""

from sqlalchemy import Boolean, DateTime, Integer, String, delete, select, update
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import mapped_column as col

from app.core.db import Base, Scoped, niche_id, now, uid
from app.modules.niches.public import Account


class Binding(Scoped, Base):
    __tablename__ = "analytics_owners"
    identity = col(String, nullable=False, unique=True)


class Grant(Scoped, Base):
    __tablename__ = "analytics_grants"
    account = col(String, unique=True, nullable=False)
    generation = col(String, default=uid, nullable=False)
    enabled = col(Boolean, default=False, nullable=False)
    credential = col(String)
    status = col(String, default="off", nullable=False)
    checked = col(DateTime(timezone=True))


class Publication(Scoped, Base):
    __tablename__ = "publications"
    account = col(String, nullable=False)
    job = col(String, nullable=False, unique=True)
    revision = col(String, nullable=False)
    remote = col(String, nullable=False)
    details = col(JSONB, nullable=False)
    status = col(String, default="pending", nullable=False)
    published_at = col(DateTime(timezone=True))
    next_check = col(DateTime(timezone=True), default=now)


class Observation(Scoped, Base):
    __tablename__ = "analytics_observations"
    account = col(String, nullable=False)
    publication = col(String, nullable=False)
    window = col(String, nullable=False)
    metrics = col(JSONB, nullable=False)
    observed_at = col(DateTime(timezone=True), default=now, nullable=False)


class Run(Scoped, Base):
    __tablename__ = "analytics_runs"
    account = col(String, nullable=False)
    generation = col(String, nullable=False)
    due = col(DateTime(timezone=True), nullable=False, default=now)
    state = col(String, nullable=False, default="pending")
    attempts = col(Integer, nullable=False, default=0)


class Rule(Scoped, Base):
    __tablename__ = "editorial_preferences"
    account = col(String)
    period = col(String, nullable=False)
    genre = col(String, nullable=False)
    code = col(String, nullable=False)
    active = col(Boolean, default=True, nullable=False)


class EditorialEvent(Scoped, Base):
    __tablename__ = "editorial_events"
    draft = col(String, nullable=False)
    action = col(String, nullable=False)
    features = col(JSONB, nullable=False)


def capture(db, draft, action, reason=""):
    info = draft.info
    features = {
        k: info.get(k)
        for k in (
            "revision",
            "genre",
            "strategy",
            "editorialOrder",
            "layout",
            "start",
            "end",
            "score",
        )
    }
    features.update(hook=(info.get("story") or {}).get("hook"), reason=reason)
    db.add(EditorialEvent(draft=draft.id, action=action, features=features))


def claim(db, platform, external):
    import hashlib

    identity = hashlib.sha256((platform + ":" + external).encode()).hexdigest()
    if not db.scalar(select(Binding.id).filter_by(identity=identity)):
        db.add(Binding(identity=identity))


def reset_verification(db, owner, account=None):
    stmt = update(Publication).where(Publication.niche_id == owner)
    if account is not None:
        stmt = stmt.where(Publication.account == account)
    db.execute(stmt.values(status="pending", published_at=None, next_check=now()))


def clear_reports(db, account):
    reset_verification(db, niche_id(), account)
    for table in (Run, Observation):
        db.execute(delete(table).where(table.niche_id == niche_id(), table.account == account))


def schedule(db, grant):
    from sqlalchemy.dialects.postgresql import insert

    if grant.enabled:
        db.execute(
            insert(Run)
            .values(account=grant.account, generation=grant.generation)
            .on_conflict_do_nothing()
        )


def receipt(db, job, result, checksum):
    p = job.params
    if not result.get("remote") or p.get("legacyReceipt") or not p.get("binding"):
        return
    account = db.get(Account, p["binding"], with_for_update=True)
    if not account or (account.platform, account.external_id) != (p["platform"], p["account"]):
        return
    fields = (
        "title",
        "caption",
        "coverDigest",
        "privacy",
        "frame",
        "feed",
        "asset",
        "draft",
        "export",
        "editorial",
    )
    details = {k: p.get(k) for k in fields}
    details.update(
        sha256=checksum, coverConfirmed=bool(p.get("cover") and not result.get("warning"))
    )
    from sqlalchemy.dialects.postgresql import insert

    db.execute(
        insert(Publication)
        .values(
            account=account.id,
            job=job.id,
            revision=p["revision"],
            remote=result["remote"],
            details=details,
        )
        .on_conflict_do_nothing()
    )
    grant = db.scalar(select(Grant).filter_by(account=account.id))
    if grant:
        schedule(db, grant)
