"""Reuse active URL imports without exposing signed URLs."""

import sqlalchemy as sa
from alembic import op

revision = "a008_project_links"
down_revision = "a007_operations"


def upgrade():
    op.add_column("projects", sa.Column("link_hash", sa.String))
    op.create_index(
        "ix_projects_link_hash",
        "projects",
        ["link_hash"],
        postgresql_where=sa.text("link_hash is not null"),
    )


def downgrade():
    op.drop_index("ix_projects_link_hash", table_name="projects")
    op.drop_column("projects", "link_hash")
