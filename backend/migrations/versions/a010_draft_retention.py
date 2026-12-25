"""Optional audience measurements for local ranking."""

import sqlalchemy as sa
from alembic import op

revision = "a010_draft_retention"
down_revision = "a009_provider_billing"


def upgrade():
    op.add_column("drafts", sa.Column("views", sa.BigInteger))
    op.add_column("drafts", sa.Column("retention", sa.Float))
    op.create_index(
        "ix_drafts_measured",
        "drafts",
        ["created"],
        postgresql_where=sa.text("retention IS NOT NULL"),
    )


def downgrade():
    op.drop_index("ix_drafts_measured", table_name="drafts")
    op.drop_column("drafts", "retention")
    op.drop_column("drafts", "views")
