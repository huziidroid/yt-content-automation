from sqlalchemy import Boolean, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import mapped_column as col

from app.core.db import Base, Scoped, now


class Source(Scoped, Base):
    __tablename__ = "sources"
    __table_args__ = (UniqueConstraint("niche_id", "url"),)
    url = col(String, nullable=False)
    info = col(JSONB, nullable=False)
    saved = col(Boolean, default=True)
    refreshed = col(DateTime(timezone=True), default=now)


class Creator(Scoped, Base):
    __tablename__ = "creators"
    __table_args__ = (UniqueConstraint("niche_id", "channel"),)
    name = col(String, nullable=False)
    channel = col(String, nullable=False)


class YouTubeHistory(Scoped, Base):
    __tablename__ = "youtube_history"
    id = col(ForeignKey("sources.id", ondelete="CASCADE"), primary_key=True)
    samples = col(JSONB, nullable=False)
    error = col(String)
