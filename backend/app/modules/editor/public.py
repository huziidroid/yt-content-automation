from sqlalchemy import ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import mapped_column as col

from app.core.db import Base


class Revision(Base):
    __tablename__ = "revisions"
    project = col(ForeignKey("projects.id"), index=True, nullable=False)
    name = col(String, nullable=False)
    edit = col(JSONB, nullable=False)
    draft = col(ForeignKey("drafts.id"))
