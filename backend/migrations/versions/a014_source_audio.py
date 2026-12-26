"""Keep permission to use original audio separate from permission to edit video."""

import sqlalchemy as sa
from alembic import op

revision = "a014_source_audio"
down_revision = "a013_local_choices"


def upgrade():
    op.add_column(
        "projects",
        sa.Column("audio_cleared", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade():
    op.drop_column("projects", "audio_cleared")
