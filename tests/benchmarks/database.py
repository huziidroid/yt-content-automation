"""Use a rollback-only temporary copy of the real jobs table, including its indexes."""

import json
import statistics
from time import perf_counter

from sqlalchemy import text

from app.core.db import engine

queries = {
    "feedback": """select d.info->'story'->>'hook',d.retention,p.asset from bench_drafts d
        join bench_projects p on p.id=d.project where p.deleted_at is null and p.asset!='99'
        and d.youtube_video is not null and d.analytics_at>=now()-interval '48 hours'
        and d.retention is not null and d.views>=100 and d.info->'story'->>'hook' is not null
        order by d.created desc limit 300""",
    "linked":"""select d.youtube_video from bench_drafts d join bench_projects p on p.id=d.project where d.youtube_video is not null and p.deleted_at is null""",
    "pending": "select id,kind,state from bench_jobs where pending is true order by created limit 20",
    "queue": "select id,project,kind,state,stage,progress,created from bench_jobs order by created desc limit 100",
    "events": "select updated,state from bench_jobs order by updated desc limit 1",
    "project": "select id,state from bench_jobs where project='7' order by created desc limit 60",
    "write": "update bench_jobs set progress=progress+1,updated=clock_timestamp() where id='8'",
}
with engine.connect() as conn:
    conn.execute(text("create temporary table bench_jobs (like jobs including all) on commit drop"))
    conn.execute(
        text("""insert into bench_jobs(id,project,kind,key,params,pending,state,progress,created,updated)
      select i::text,(i%250)::text,'clip',i::text,'{}',i<=12,case when i<=12 then 'queued' else 'done' end,
      0,now()-i*interval '1 second',now()-i*interval '1 second' from generate_series(1,10000) i""")
    )
    conn.execute(text("analyze bench_jobs"))
    conn.execute(text("create temp table bench_drafts (like drafts including indexes)"))
    conn.execute(text("create temp table bench_projects (like projects including indexes)"))
    conn.execute(
        text("""insert into bench_projects(id,created,asset,title,archived,credit,rights)
       select i::text,now(),i::text,'sample',false,'','' from generate_series(0,249) i""")
    )
    conn.execute(
        text("""insert into bench_drafts(id,created,project,job,info,views,retention,youtube_video,analytics_at)
       select i::text,now()-i*interval '1 second',(i%250)::text,'test','{"story":{"hook":"Question"}}',
       200,case when i%16=0 then 62.4 end,case when i%16=0 then i::text end,now() from generate_series(1,10000) i""")
    )
    conn.execute(text("analyze bench_projects"))
    conn.execute(text("analyze bench_drafts"))
    metrics = {}
    for name, query in queries.items():
        plan = conn.execute(text("explain " + query)).scalars().all()
        timings = []
        for i in range(105):
            start = perf_counter()
            r = conn.execute(text(query))
            if r.returns_rows:
                r.all()
            if i >= 5:
                timings.append((perf_counter() - start) * 1000)
        metrics[name] = {
            "median_ms": round(statistics.median(timings), 3),
            "p95_ms": round(sorted(timings)[94], 3),
            "plan": plan,
        }
    print(json.dumps(metrics, indent=2))
    conn.rollback()
