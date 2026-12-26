from sqlalchemy import BigInteger, Boolean, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import mapped_column as col

from app.core.db import Base, Scoped


class Asset(Scoped, Base):
    __tablename__ = "assets"
    __table_args__ = (UniqueConstraint("niche_id", "digest"),)
    digest = col(String, nullable=False)
    name = col(String, nullable=False)
    size = col(BigInteger, nullable=False)
    info = col(JSONB)
    downloaded = col(Boolean, nullable=False, default=False)
