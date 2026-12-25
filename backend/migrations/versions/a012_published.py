"""Associate one published YouTube Short with one source draft."""
import sqlalchemy as sa
from alembic import op

revision="a012_published"
down_revision="a011_youtube_history"


def upgrade():
    op.add_column("drafts",sa.Column("youtube_video",sa.String(11)))
    op.add_column("drafts",sa.Column("analytics_at",sa.DateTime(timezone=True)))
    op.create_index("published_video","drafts",["youtube_video"],unique=True,postgresql_where=sa.text("youtube_video IS NOT NULL"))


def downgrade():
    op.drop_index("published_video",table_name="drafts")
    op.drop_column("drafts","analytics_at")
    op.drop_column("drafts","youtube_video")
