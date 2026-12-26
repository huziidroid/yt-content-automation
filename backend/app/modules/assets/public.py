from sqlalchemy import BigInteger, Boolean, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import mapped_column as col

from app.core.db import Base


class Asset(Base):
    __tablename__ = "assets"
    digest = col(String, nullable=False, unique=True)
    name = col(String, nullable=False)
    size = col(BigInteger, nullable=False)
    info = col(JSONB)
    downloaded = col(Boolean, nullable=False, default=False)
