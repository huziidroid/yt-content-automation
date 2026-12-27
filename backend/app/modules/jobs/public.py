from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    select,
)
from sqlalchemy.dialects.postgresql import JSONB, insert
from sqlalchemy.orm import mapped_column as col

from app.core.db import Base, Scoped, niche_id, now, uid
from app.modules.media.public import NO_PICTURE_STREAM

LEGACY_DOWNLOAD_ERROR = "Choose one public, non-music recording."
TERMINAL = {"done", "failed", "cancelled"}
_PRIVATE_FIELDS = {"params", "token", "key"}


class Job(Scoped, Base):
    __tablename__ = "jobs"
    project = col(ForeignKey("projects.id"), index=True, nullable=False)
    kind = col(String, nullable=False)
    key = col(String, unique=True, nullable=False)
    params = col(JSONB, default=dict, nullable=False)
    pending = col(Boolean, nullable=False, default=True)
    state = col(String, nullable=False, default="queued")
    stage = col(String, default="Waiting for worker")
    progress = col(Integer, default=0)
    attempt = col(Integer, default=0)
    token = col(String)
    error = col(String)
    result = col(JSONB)
    updated = col(DateTime(timezone=True), index=True, default=now, onupdate=now)

    def brief(self):
        data = {
            c.name: getattr(self, c.name)
            for c in self.__table__.columns
            if c.name not in _PRIVATE_FIELDS
        }

        if self.kind == "download" and self.state == "failed":
            if self.error == NO_PICTURE_STREAM:
                data["retryable"] = False
            elif self.error == LEGACY_DOWNLOAD_ERROR:
                data["error"] = "A video-only import is now available to try."
        return data

    @classmethod
    def recent(cls, scope, limit, *fields):
        """Limit history without hiding older active jobs or loading large job inputs."""
        columns = [c for c in cls.__table__.columns if c.name not in _PRIVATE_FIELDS]
        base = scope.where(cls.niche_id == niche_id(), cls.kind != "publish").with_only_columns(
            *columns, *fields
        )
        active = base.where(cls.state.not_in(sorted(TERMINAL)))
        history = base.where(cls.state.in_(TERMINAL)).order_by(cls.created.desc()).limit(limit)
        rows = active.union_all(history).order_by(cls.created.desc())
        return select(cls, *fields).from_statement(rows)


Index("jobs_active", Job.state, postgresql_where=Job.state.not_in(sorted(TERMINAL)))
Index("jobs_pending", Job.created, postgresql_where=Job.pending.is_(True))
Index("jobs_recent", Job.created)


class Event(Scoped, Base):
    __tablename__ = "job_events"
    job = col(ForeignKey("jobs.id"), index=True, nullable=False)
    message = col(String, nullable=False)
    progress = col(Integer)


class Artifact(Scoped, Base):
    __tablename__ = "artifacts"
    __table_args__ = (UniqueConstraint("job", "step", name="artifacts_job_step_key"),)
    job = col(ForeignKey("jobs.id"), index=True, nullable=False)
    step = col(String, nullable=False)
    data = col(JSONB, nullable=False)


def submit(db, project, kind, params, key=None):
    if kind == "clip" and params.get("brief") and "reviewHistory" not in params:
        from app.modules.clipping.preferences import freeze

        params = params | {"reviewHistory": freeze(db, params)}
        if params.get("personalize"):
            params["rankBefore"] = now().isoformat()
    key = f"{project}/{kind}/{key or uid()}"
    statement = (
        insert(Job)
        .values(project=project, kind=kind, params=params, key=key)
        .on_conflict_do_nothing(index_elements=["key"])
        .returning(Job)
    )
    created = db.scalar(statement)
    return created or db.scalar(select(Job).filter_by(key=key))


def update(db, job, state, stage, progress):
    job.state, job.stage, job.progress = state, stage, progress
    if state in TERMINAL:
        job.pending = False
    db.add(Event(job=job.id, message=stage, progress=progress))


def job_workspace(job_id, sessions):
    """Resolve ownership from the durable job, never the current browser."""
    from app.core.db import ADMIN, workspace

    with workspace(ADMIN), sessions() as db:
        owner = db.execute(select(Job.niche_id).where(Job.id == job_id)).scalar_one()
    return workspace(owner)
