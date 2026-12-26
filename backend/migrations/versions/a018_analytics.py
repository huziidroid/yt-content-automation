"""Verified per-owner publication receipts, scoped reporting and explicit editorial preferences."""

from alembic import op

revision = "a018_analytics"
down_revision = "a017_niches"

tables = {
    "analytics_owners": "identity varchar unique not null",
    "analytics_grants": """account varchar unique not null, generation varchar not null, enabled boolean not null,
 credential varchar, status varchar not null, checked timestamptz""",
    "publications": """account varchar not null, job varchar not null unique, revision varchar not null,
 remote varchar not null, details jsonb not null, status varchar not null, published_at timestamptz,
 next_check timestamptz, unique(account,remote), unique(niche_id,account,id),
 foreign key(niche_id,job) references jobs(niche_id,id),
 foreign key(niche_id,revision) references revisions(niche_id,id)""",
    "analytics_observations": """account varchar not null, publication varchar not null, "window" varchar not null,
 metrics jsonb not null, observed_at timestamptz not null, unique(publication,"window"),
 foreign key(niche_id,account,publication) references publications(niche_id,account,id) on delete cascade""",
    "analytics_runs": """account varchar not null, generation varchar not null, due timestamptz not null,
 state varchar not null, attempts integer not null default 0""",
    "editorial_preferences": """account varchar, period varchar not null, genre varchar not null, code varchar not null,
 active boolean not null, unique nulls not distinct(niche_id,account,period,genre,code)""",
    "editorial_events": """draft varchar not null, action varchar not null, features jsonb not null,
 foreign key(niche_id,draft) references drafts(niche_id,id) on delete cascade""",
}


def upgrade():
    op.execute("select set_config('studio.niche','*',true)")
    for parent in ("niche_accounts", "revisions"):
        op.create_unique_constraint(parent + "_owner_id", parent, ["niche_id", "id"])
    for table, fields in tables.items():
        if table not in ("analytics_owners", "editorial_events", "analytics_observations"):
            fields += ", foreign key(niche_id,account) references niche_accounts(niche_id,id) on delete cascade"
        op.execute(f"""create table {table} (id varchar primary key,created timestamptz not null,
          niche_id varchar not null references niches(id) on delete cascade, {fields})""")
        op.execute(f"alter table {table} enable row level security")
        op.execute(f"alter table {table} force row level security")
        op.execute(f"""create policy workspace on {table}
          using (current_setting('studio.niche',true) in (niche_id,'*'))
          with check(current_setting('studio.niche',true) in (niche_id,'*'))""")
    op.execute("""insert into analytics_owners(id,created,niche_id,identity)
        select id,now(),niche_id,encode(sha256(convert_to(platform||':'||external_id,'UTF8')),'hex')
        from niche_accounts where niche_id is not null""")
    op.execute("create index publication_history on publications(niche_id,account,created desc)")
    op.execute(
        "create index publication_due on publications(next_check,account) where next_check is not null"
    )
    op.execute("create index observation_age on analytics_observations(observed_at)")
    op.execute(
        "create index observation_recent on analytics_observations(niche_id,account,publication,observed_at desc)"
    )
    op.execute(
        "create unique index one_sync on analytics_runs(account) where state in ('pending','running')"
    )
    op.execute("create index sync_due on analytics_runs(due)")
    op.execute("create index event_history on editorial_events(niche_id,draft,created desc)")


def downgrade():
    for name in reversed(tables):
        op.drop_table(name)
    for parent in ("niche_accounts", "revisions"):
        op.drop_constraint(parent + "_owner_id", parent, type_="unique")
