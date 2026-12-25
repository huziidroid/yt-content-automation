from sqlalchemy import Boolean, DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import mapped_column as col

from app.core.db import Base, now


class Source(Base):
    __tablename__ = "sources"
    url = col(String, unique=True, nullable=False)
    info = col(JSONB, nullable=False)
    saved = col(Boolean, default=True)
    refreshed = col(DateTime(timezone=True), default=now)


class Creator(Base):
    __tablename__ = "creators"
    name = col(String, nullable=False)
    channel = col(String, unique=True, nullable=False)


class YouTubeHistory(Base):
    __tablename__ = "youtube_history"
    id = col(ForeignKey("sources.id", ondelete="CASCADE"), primary_key=True)
    samples = col(JSONB, nullable=False)
    error = col(String)
