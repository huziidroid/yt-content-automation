"""From backend/: STUDIO_TEST_POSTGRES=1 PYTHONPATH=. .venv/bin/python ../tests/benchmarks/analytics.py

Synthetic, skewed load in a fresh migrated schema. No external requests, uploads or workers.
"Reconnect" closes the local SQL pool, leaving PostgreSQL and OS page caches warm.
"""

import json
import os
import platform
from statistics import median
from time import perf_counter

import psutil
from sqlalchemy import event, text

from app.core import db
from app.modules.analytics.activities import pending
from app.modules.projects.public import Project
from tests.test_analytics_isolation import ROOT, connect, headers, isolated_studio


def populate(client):
    first = None
    remaining = 5000
    for n in range(12):
        name = f"Benchmark {n}"
        r = client.post("/api/v1/niches", json={"name": name, "category": "Gaming"})
        r.raise_for_status()
        owner = r.json()["id"]
        with db.workspace(owner), db.Session.begin() as session:
            project = Project(title=name)
            session.add(project)
            session.flush()
        for destination in ("youtube", "instagram"):
            account = connect(owner, f"bench-{n}-{destination}", destination)
            if not first:
                first = owner, account
            # Half the publications belong to the busiest niche.
            count = 2500 if not n else min(228, remaining)
            if n:
                remaining -= count
            with db.workspace(owner), db.Session.begin() as session:
                seed(session, owner, account, project.id, count)
    assert not remaining
    with db.workspace(db.ADMIN), db.Session.begin() as session:
        for table in (
            "jobs",
            "projects",
            "publications",
            "analytics_observations",
            "analytics_runs",
            "analytics_grants",
        ):
            session.execute(text(f"analyze {table}"))
            print(table, session.scalar(text(f"select count(*) from {table}")), flush=True)
    return first


def measure(client, path, owner):
    def get():
        start = perf_counter()
        response = client.get(path, headers=headers(owner))
        response.raise_for_status()
        return (perf_counter() - start) * 1000, len(response.content)

    results = {}
    for mode, count in (("reconnect", 20), ("warm", 100)):
        samples = []
        for _ in range(count):
            if mode == "reconnect":
                db.engine.dispose()
            ms, size = get()
            samples.append(ms)
        results[mode] = {
            "n": count,
            "p50_ms": round(median(samples), 3),
            "p95_ms": round(sorted(samples)[int(count * 0.95) - 1], 3),
            "bytes": size,
        }
    print(path, json.dumps(results), flush=True)


def explain(owner, execute):
    """Replay the SELECTs that actually served the requests under the same RLS scope."""
    reads = {}

    def record(conn, cursor, statement, parameters, context, executemany):
        if statement.startswith(("SELECT", "WITH")) and any(
            name in statement
            for name in ("publications", "analytics_observations", "analytics_runs")
        ):
            reads.setdefault(statement, parameters)

    event.listen(db.engine, "before_cursor_execute", record)
    try:
        execute()
    finally:
        event.remove(db.engine, "before_cursor_execute", record)
    assert reads
    with db.workspace(owner), db.Session() as session:
        for statement, parameters in reads.items():
            plan = session.connection().exec_driver_sql(
                "EXPLAIN (ANALYZE, BUFFERS) " + statement, parameters
            )
            print("\n".join(plan.scalars()))


def maintenance(owner, account):
    """Explain due work and cleanup. Roll back even the synthetic deletions."""
    queries = [
        (db.ADMIN, "delete from analytics_observations where observed_at<now()-interval '30 days'"),
        (owner, "delete from analytics_observations where niche_id=:owner and account=:account"),
    ]
    for scope, query in queries:
        with db.workspace(scope), db.Session() as session:
            plan = session.scalars(
                text("explain (analyze,buffers) " + query), {"account": account, "owner": owner}
            )
            print(query, *plan, sep="\n")


def run():
    if not os.getenv("STUDIO_TEST_POSTGRES"):
        raise SystemExit("Set STUDIO_TEST_POSTGRES=1 for the disposable schema benchmark.")
    proc = psutil.Process()
    print(
        platform.platform(),
        psutil.cpu_count(),
        "logical CPUs",
        psutil.virtual_memory().total,
        "bytes RAM",
    )
    with isolated_studio() as client:
        print("PostgreSQL", db.engine.dialect.server_version_info)
        start = perf_counter()
        owner, account = populate(client)
        print("Seed time", round(perf_counter() - start, 2), "seconds")
        paths = [ROOT, ROOT + "?overview=true", f"{ROOT}/posts/{account[:24]}00000001"]
        rss = proc.memory_info().rss
        for path in paths:
            measure(client, path, owner)
        print("API RSS bytes before/after", rss, proc.memory_info().rss)

        def read_pages():
            for path in paths:
                response = client.get(path, headers=headers(owner))
                response.raise_for_status()
                data = response.json()
                if path == ROOT:
                    assert len(data["posts"]) == 25 and "metrics" in data["posts"][0]
                elif "overview" in path:
                    assert len(data["pairs"]) == 10 and data["more"]
                else:
                    assert len(data["reports"]) == 30

        explain(owner, read_pages)
        maintenance(owner, account)
        explain(db.ADMIN, pending)
    print("Completed, no HTTP failures.")


def seed(session, owner, account, project, count):
    values = {"owner": owner, "account": account, "project": project, "n": count}
    session.execute(
        text("""
        insert into analytics_grants(id,niche_id,account,generation,enabled,credential,status,created)
        values (:account,:owner,:account,'fixture',true,'fixture','ready',now())
    """),
        values,
    )
    session.execute(
        text("""
        insert into jobs(id,niche_id,project,kind,key,params,pending,state,created)
        select left(:account,24) || lpad(i::text,8,'0'),:owner,:project,'publish',left(:account,24) || lpad(i::text,8,'0'),'{}',false,
            'done',now() - i * interval '1 hour' from generate_series(1,:n) i
    """),
        values,
    )
    session.execute(
        text("""
        insert into revisions(id,niche_id,project,name,edit,created)
        select left(:project,24) || lpad(i::text,8,'0'),:owner,:project,'One minute','{"start": 0,"end": 60}',now()
        from generate_series(1,:n) i on conflict do nothing
    """),
        values,
    )
    session.execute(
        text("""
        insert into publications(id,niche_id,account,job,revision,remote,details,status,published_at,next_check,created)
        select id,:owner,:account,id,left(:project,24)||lpad(i::text,8,'0'),id,
            jsonb_build_object('sha256',lpad(i::text,64,'0'),'title','Fixture ' || i,'duration',60,'format','Gaming'),
            'verified',now() - i * interval '1 hour', now() + (i-3) * interval '1 hour', now() - i * interval '1 hour'
        from (select i,left(:account,24) || lpad(i::text,8,'0') id from generate_series(1,:n) i) s
    """),
        values,
    )
    session.execute(
        text("""
        insert into analytics_observations(id,niche_id,account,publication,"window",metrics,observed_at,created)
        select p.id || '-' || i,p.niche_id,p.account,p.id,i::text,
            jsonb_build_object('views',i * 100,'likes',i,'comments',i / 4),
            now() - least(now() - p.published_at, interval '31 days') * (i-1) / 100,now()
        from publications p cross join generate_series(1,100) i
        where p.niche_id=:owner and p.account=:account
    """),
        values,
    )
    session.execute(
        text("""
        insert into analytics_runs(id,niche_id,account,generation,due,state,created)
        select left(:account,24) || lpad(i::text,8,'0'),:owner,:account,'fixture',now() - i * interval '1 hour',
            case when i=1 then 'pending' else 'done' end,now()
        from generate_series(1,500) i
    """),
        values,
    )


if __name__ == "__main__":
    run()
