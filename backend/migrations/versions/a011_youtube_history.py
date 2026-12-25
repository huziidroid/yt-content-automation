"""Bounded local history of public YouTube counters for tracked sources."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "a011_youtube_history"
down_revision = "a010_draft_retention"


def upgrade():
    op.create_table(
        "youtube_history",
        sa.Column(
            "id", sa.String, sa.ForeignKey("sources.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
        sa.Column("samples", JSONB, nullable=False),
        sa.Column("error", sa.String),
    )


def downgrade():
    op.drop_table("youtube_history")
