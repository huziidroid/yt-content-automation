"""Isolate existing rows in an inbox and enforce ownership on reads and writes."""

import uuid
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "a017_niches"
down_revision = "a016_jobs_active"
tables = (
    "assets",
    "sources",
    "creators",
    "youtube_history",
    "templates",
    "projects",
    "jobs",
    "drafts",
    "artifacts",
    "job_events",
    "revisions",
    "operations",
)
parents = {
    "projects": {"source": "sources", "asset": "assets"},
    "youtube_history": {"id": "sources"},
    "jobs": {"project": "projects"},
    "job_events": {"job": "jobs"},
    "artifacts": {"job": "jobs"},
    "drafts": {"project": "projects", "job": "jobs"},
    "revisions": {"project": "projects", "draft": "drafts"},
    "operations": {"job": "jobs", "project": "projects"},
}


def identity():
    return [
        sa.Column("id", sa.String, primary_key=True),
        sa.Column(
            "created", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    ]


def upgrade():
    db = op.get_bind()
    if db.scalar(
        sa.text("select rolsuper or rolbypassrls from pg_roles where rolname=current_user")
    ):
        raise RuntimeError(
            "Run Studio as a database owner without BYPASSRLS or superuser privileges."
        )
    op.create_table(
        "niches",
        *identity(),
        sa.Column("name", sa.String, nullable=False),
        sa.Column("profile", JSONB, nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("archived", sa.Boolean, nullable=False),
    )
    op.execute(
        """insert into niches (id,name,profile,version,archived) values ('inbox','Unassigned','{}',1,true)"""
    )
    op.execute("create unique index niches_name on niches(lower(name)) where id <> 'inbox'")
    accounts = op.create_table(
        "niche_accounts",
        *identity(),
        sa.Column("niche_id", sa.String, sa.ForeignKey("niches.id")),
        sa.Column("platform", sa.String, nullable=False),
        sa.Column("external_id", sa.String, nullable=False),
        sa.Column("details", JSONB, nullable=False),
        sa.UniqueConstraint("niche_id", "platform"),
        sa.UniqueConstraint("platform", "external_id"),
    )
    op.create_table(
        "niche_audio",
        *identity(),
        sa.Column("niche_id", sa.String, sa.ForeignKey("niches.id"), nullable=False),
        sa.Column("digest", sa.String, nullable=False),
        sa.UniqueConstraint("niche_id", "digest"),
    )
    for platform in ("youtube", "instagram"):
        value = db.scalar(
            sa.text("select value from settings where id=:id"), dict(id="publish:" + platform)
        )
        if not value:
            continue
        slots = db.scalar(
            sa.text("select value from settings where id=:id"), dict(id="slots:" + platform)
        )
        for account in value.get("accounts", [dict(value, slots=slots)]):
            if platform == "instagram" and account.get("method") != "direct":
                continue
            db.execute(
                accounts.insert().values(
                    id=uuid.uuid4().hex,
                    platform=platform,
                    external_id=account["id"],
                    details=account,
                )
            )
    # Only move idle databases. Older workers know nothing about ownership.
    if db.scalar(
        sa.text(
            "select exists(select 1 from jobs where state not in ('done','cancelled','failed'))"
        )
    ):
        raise RuntimeError("Finish pending jobs before migrating workspace ownership.")
    for table in tables:
        op.add_column(
            table,
            sa.Column(
                "niche_id",
                sa.String,
                sa.ForeignKey("niches.id"),
                nullable=False,
                server_default="inbox",
            ),
        )
        op.create_index("ix_" + table + "_niche_id", table, ["niche_id"])
        if table in ("assets", "sources", "jobs", "projects", "drafts"):
            op.create_unique_constraint(table + "_owner_id", table, ["niche_id", "id"])
    for table, refs in parents.items():
        for field, parent in refs.items():
            op.create_foreign_key(
                f"{table}_{field}_owner",
                table,
                parent,
                ["niche_id", field],
                ["niche_id", "id"],
                deferrable=True,
                initially="DEFERRED",
            )
    for table, column in (("assets", "digest"), ("sources", "url"), ("creators", "channel")):
        op.drop_constraint(f"{table}_{column}_key", table, type_="unique")
        op.create_unique_constraint(f"{table}_{column}_owner_key", table, ["niche_id", column])
    op.create_index("jobs_owner_updated", "jobs", ["niche_id", "updated"])
    op.create_index("jobs_owner_recent", "jobs", ["niche_id", "created"])
    op.create_index("projects_owner_recent", "projects", ["niche_id", "created"])
    # Scoped sessions can only see their own brief, defaults and creator voices.
    # The worker heartbeat and the external spend cap belong to the whole device.
    for table, condition in (
        ("niches", "id=current_setting('studio.niche',true)"),
        (
            "settings",
            "id in ('worker','external-budget') or split_part(id,':',1)='niche' and split_part(id,':',2)=current_setting('studio.niche',true)",
        ),
    ):
        op.execute(f"alter table {table} enable row level security")
        op.execute(f"alter table {table} force row level security")
        op.execute(
            f"create policy workspace on {table} using (current_setting('studio.niche',true)='*' or ({condition}))"
        )
    for table in (*tables, "niche_accounts", "niche_audio"):
        op.execute(f"alter table {table} enable row level security")
        op.execute(f"alter table {table} force row level security")
        op.execute(f"""create policy workspace on {table}
            using (current_setting('studio.niche',true) in (niche_id,'*'))
            with check (current_setting('studio.niche',true) in (niche_id,'*'))""")


def downgrade():
    op.execute("select set_config('studio.niche','*',true)")
    # Merging unrelated workspaces would expose their data.
    if op.get_bind().scalar(sa.text("select exists(select 1 from niches where id <> 'inbox')")):
        raise RuntimeError(
            "Restore the pre-migration backup to undo a populated workspace migration."
        )
    for table in (*tables, "settings"):
        op.execute(f"drop policy workspace on {table}")
        op.execute(f"alter table {table} disable row level security")
    for table, refs in parents.items():
        for field in refs:
            op.drop_constraint(f"{table}_{field}_owner", table)
    for table, column in (("assets", "digest"), ("sources", "url"), ("creators", "channel")):
        op.create_unique_constraint(f"{table}_{column}_key", table, [column])
    for table in reversed(tables):
        op.drop_column(table, "niche_id")
    for table in ("niche_audio", "niche_accounts", "niches"):
        op.drop_table(table)
