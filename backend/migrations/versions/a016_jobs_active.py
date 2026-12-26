"""Keep the active queue lookup small as processing history grows."""

from alembic import op

revision = "a016_jobs_active"
down_revision = "a015_asset_origin"


def upgrade():
    op.create_index(
        "jobs_active",
        "jobs",
        ["state"],
        postgresql_where="state NOT IN ('cancelled', 'done', 'failed')",
    )


def downgrade():
    op.drop_index("jobs_active", table_name="jobs")
