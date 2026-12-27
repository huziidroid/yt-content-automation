from sqlalchemy import BigInteger, DateTime, Float, ForeignKey, Index, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import mapped_column as col

from app.core.db import Base, Scoped

from .headlines import terms as headline_terms

__all__ = ["Draft", "headline_terms"]


class Draft(Scoped, Base):
    __tablename__ = "drafts"
    __table_args__ = (
        Index("draft_reviewed", "created", postgresql_where=text("decision IN ('keep','reject')")),
    )
    project = col(ForeignKey("projects.id"), nullable=False, index=True)
    job = col(ForeignKey("jobs.id"), nullable=False)
    info = col(JSONB, nullable=False)
    views = col(BigInteger)
    retention = col(Float)
    youtube_video = col(String(11))
    analytics_at = col(DateTime(timezone=True))
    decision = col(String, default="review")

    def view(self):
        # Preserve legacy analytics offline until ownership can be verified.
        private = {"views", "retention", "youtube_video", "analytics_at"}
        return {k: v for k, v in super().view().items() if k not in private}
