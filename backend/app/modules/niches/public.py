from sqlalchemy import Boolean, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import mapped_column as col

from app.core.db import Base


class Niche(Base):
    __tablename__ = "niches"
    name = col(String, nullable=False)
    profile = col(JSONB, nullable=False, default=dict)
    version = col(Integer, nullable=False, default=1)
    archived = col(Boolean, nullable=False, default=False)


class Account(Base):
    __tablename__ = "niche_accounts"
    __table_args__ = (
        UniqueConstraint("niche_id", "platform"),
        UniqueConstraint("platform", "external_id"),
    )
    # Null owners are unassigned migration records.
    niche_id = col(String)
    platform = col(String, nullable=False)
    external_id = col(String, nullable=False)
    details = col(JSONB, nullable=False)


class SoundAccess(Base):
    __tablename__ = "niche_audio"
    __table_args__ = (UniqueConstraint("niche_id", "digest"),)
    niche_id = col(String, nullable=False)
    digest = col(String, nullable=False)
