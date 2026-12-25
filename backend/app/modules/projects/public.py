from sqlalchemy import Boolean, DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import mapped_column as col

from app.core.db import Base


class Project(Base):
    __tablename__ = "projects"
    title = col(String, nullable=False)
    deleted_at = col(DateTime(timezone=True))
    archived = col(Boolean, nullable=False, default=False)
    asset = col(ForeignKey("assets.id"))
    source = col(ForeignKey("sources.id"))
    cuts = col(JSONB)
    link_hash = col(String)

    def view(self):
        data = super().view()
        data["linked"] = bool(data.pop("link_hash") or self.source)
        return data

    credit = col(String, nullable=False, default="")
    rights = col(String, nullable=False, default="Personal review")
