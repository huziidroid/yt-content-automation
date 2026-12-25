import os
import uuid
from datetime import UTC, datetime
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy import DateTime, String, create_engine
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
