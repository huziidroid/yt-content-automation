"""Keep download provenance when reusing a recording from the library."""

import sqlalchemy as sa
from alembic import op

revision = "a015_asset_origin"
down_revision = "a014_source_audio"


def upgrade():
    op.add_column(
        "assets", sa.Column("downloaded", sa.Boolean(), nullable=False, server_default=sa.false())
    )
    op.execute("""update assets set downloaded = true where id in
        (select asset from projects where source is not null or link_hash is not null)""")


def downgrade():
    op.drop_column("assets", "downloaded")
