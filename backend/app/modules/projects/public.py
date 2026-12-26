from typing import Literal, get_args

from sqlalchemy import Boolean, DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import mapped_column as col

from app.core.db import Base, Scoped

Rights = Literal["Personal review", "I own this recording", "Licensed for editing", "Public domain"]


class Project(Scoped, Base):
    __tablename__ = "projects"
    title = col(String, nullable=False)
    deleted_at = col(DateTime(timezone=True))
    archived = col(Boolean, nullable=False, default=False)
    asset = col(ForeignKey("assets.id"))
    source = col(ForeignKey("sources.id"))
    cuts = col(JSONB)
    link_hash = col(String)

    audio_cleared = col(Boolean, nullable=False, default=False)

    def export_issue(self, asset, edit):
        if not (self.source or self.link_hash or asset.downloaded):
            return None
        if self.rights not in get_args(Rights) or self.rights == "Personal review":
            return "Confirm video permissions in Project details before exporting."
        if asset.info.get("audio") and edit.get("volume", 100) and not self.audio_cleared:
            return "Confirm original audio rights in Project details or mute source audio in the editor."
        return None

    def view(self):
        data = super().view()
        data["linked"] = bool(data.pop("link_hash") or self.source)
        return data

    credit = col(String, nullable=False, default="")
    rights = col(String, nullable=False, default="Personal review")
