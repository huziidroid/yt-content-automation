"""Look up the most recent explicit editorial choices without scanning unreviewed drafts."""

import sqlalchemy as sa
from alembic import op

revision = "a013_local_choices"
down_revision = "a012_published"


def upgrade():
    op.create_index(
        "draft_reviewed",
        "drafts",
        ["created"],
        postgresql_where=sa.text("decision IN ('keep','reject')"),
    )


def downgrade():
    op.drop_index("draft_reviewed", table_name="drafts")
