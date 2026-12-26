from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import mapped_column as col

from app.core.db import Base, Scoped


class Operation(Scoped, Base):
    __tablename__ = "operations"
    project = col(ForeignKey("projects.id"), nullable=False, index=True)
    model = col(String, nullable=False)
    payload = col(JSONB, nullable=False)
    cents = col(Integer, nullable=False)
    state = col(String, nullable=False, default="quoted")
    billed_cents = col(Integer)
    job = col(ForeignKey("jobs.id"), unique=True)
    remote = col(String)
    account = col(String, nullable=False)
