"""Immutable one-off remote operations and spending reservations."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "a007_operations"
down_revision = "a006_link_cuts"


def upgrade():
    op.create_table(
        "operations",
        sa.Column("id", sa.String, primary_key=True),
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
        sa.Column("project", sa.String, sa.ForeignKey("projects.id"), nullable=False, index=True),
        sa.Column("model", sa.String, nullable=False),
        sa.Column("payload", JSONB, nullable=False),
        sa.Column("cents", sa.Integer, nullable=False),
        sa.Column("state", sa.String, nullable=False),
        sa.Column("job", sa.String, sa.ForeignKey("jobs.id"), unique=True),
        sa.Column("remote", sa.String),
        sa.Column("account", sa.String, nullable=False),
    )


def downgrade():
    op.drop_table("operations")
