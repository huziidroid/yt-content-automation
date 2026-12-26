import os
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy import DateTime, String, create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.orm import mapped_column as col

ROOT = Path(__file__).resolve().parents[3]
DATA = Path(os.getenv("STUDIO_DATA", "~/Movies/Reel Studio")).expanduser().resolve()
DATA.mkdir(parents=True, exist_ok=True)
secret = dotenv_values(ROOT / "infra/.env").get("STUDIO_PASS")
engine = create_engine(
    os.getenv("STUDIO_DB", f"postgresql+psycopg://studio:{secret}@127.0.0.1:16432/studio"),
    pool_pre_ping=True,
)
Session = sessionmaker(engine, expire_on_commit=False)


def uid():
    return uuid.uuid4().hex


def now():
    return datetime.now(UTC)


class Base(DeclarativeBase):
    id = col(String, primary_key=True, default=uid)
    created = col(DateTime(timezone=True), nullable=False, default=now)

    def view(self):
        return {c.name: getattr(self, c.name) for c in self.__table__.columns}


# HTTP requests must supply a real niche. The inbox is only used by legacy
# imports. Dispatch and explicit workspace administration can span niches.
INBOX = "inbox"
ADMIN = "*"
_scope = ContextVar("niche", default=INBOX)


def niche_id():
    return _scope.get()


@contextmanager
def workspace(identifier):
    token = _scope.set(identifier)
    try:
        yield
    finally:
        _scope.reset(token)


class InactiveWorkspace(Exception):
    pass


@event.listens_for(Session, "after_begin")
def bind_workspace(session, transaction, connection):
    # SET LOCAL expires at transaction end, including rollbacks on pooled connections.
    if not transaction.nested:
        connection.execute(text("select set_config('studio.niche', :id, true)"), {"id": niche_id()})

        if niche_id() not in (ADMIN, INBOX):
            active = connection.scalar(
                text("select id from niches where id=:id and not archived for share"),
                {"id": niche_id()},
            )
            if not active:
                raise InactiveWorkspace()


class Scoped:
    niche_id = col(String, nullable=False, default=niche_id, index=True)


def preference_key(key):
    return key if niche_id() == INBOX else f"niche:{niche_id()}:{key}"


def verify_isolation():
    """Refuse to serve requests or dispatch work from an unsafe installation."""
    with engine.connect() as connection:
        protected = set(
            connection.scalars(
                text("""
            select relname from pg_class
            where relnamespace=current_schema()::regnamespace
              and relrowsecurity and relforcerowsecurity and row_security_active(oid)
        """)
            )
        )
    if not set(Base.metadata.tables).issubset(protected):
        raise RuntimeError(
            "Studio requires the migrated database and a role with active row security. "
            "Check the database connection and run migrations before starting Studio."
        )
