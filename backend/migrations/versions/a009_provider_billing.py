"""Reconcile reserved spend against a provider invoice."""

import sqlalchemy as sa
from alembic import op

revision = "a009_provider_billing"
down_revision = "a008_project_links"


def upgrade():
    op.add_column("operations", sa.Column("billed_cents", sa.Integer))
    op.create_index(
        "ix_operations_approved",
        "operations",
        ["created"],
        postgresql_where=sa.text("job is not null"),
    )


def downgrade():
    op.drop_index("ix_operations_approved", table_name="operations")
    op.drop_column("operations", "billed_cents")
