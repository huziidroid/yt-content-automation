"""Store editable streaming clip boundaries separately from rendered drafts."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "a006_link_cuts"
down_revision = "a005_project_trash"


def upgrade():
    op.add_column("projects", sa.Column("cuts", JSONB))


def downgrade():
    op.drop_column("projects", "cuts")
