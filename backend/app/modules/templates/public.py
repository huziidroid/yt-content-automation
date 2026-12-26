from sqlalchemy import String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import mapped_column as col

from app.core.db import Base, Scoped


class Template(Scoped, Base):
    __tablename__ = "templates"
    name = col(String, nullable=False)
    style = col(JSONB, nullable=False)
