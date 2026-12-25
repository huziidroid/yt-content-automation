"""Recoverable deletion in the local workspace."""

from alembic import op
import sqlalchemy as sa

revision = "a005_project_trash"
down_revision = "a6255957b7e9"


def upgrade():
    op.add_column("projects", sa.Column("deleted_at", sa.DateTime(timezone=True)))


def downgrade():
    op.drop_column("projects", "deleted_at")
