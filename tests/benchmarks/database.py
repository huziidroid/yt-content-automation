"""Use a rollback-only temporary copy of the real jobs table, including its indexes."""

import json
import statistics
from time import perf_counter

from sqlalchemy import select, text

from app.core.db import engine
from app.modules.jobs.public import Job
from app.modules.projects.public import Project


def benchmark_sql(statement):
    query = str(statement.compile(engine, compile_kwargs={"literal_binds": True}))
    return query.replace("jobs", "bench_jobs").replace("projects", "bench_projects")


visible = select(Job.id).join(Project).where(Project.deleted_at.is_(None))
queue = Job.recent(visible, 100, Project.title)
project = Job.recent(select(Job.id).where(Job.project == "7"), 60)

queries = {
    "feedback": """select d.info->'story'->>'hook',d.retention,p.asset from bench_drafts d
        join bench_projects p on p.id=d.project where p.deleted_at is null and p.asset!='99'
        and d.youtube_video is not null and d.analytics_at>=now()-interval '48 hours'
        and d.retention is not null and d.views>=100 and d.info->'story'->>'hook' is not null
        order by d.created desc limit 300""",
    "linked":"""select d.youtube_video from bench_drafts d join bench_projects p on p.id=d.project where d.youtube_video is not null and p.deleted_at is null""",
    "local_preferences": """select p.asset,d.decision,d.info->>'start',d.info->>'end',d.info->'story'->>'hook',d.info->>'payoff',d.info->>'genre' from bench_drafts d join bench_projects p on p.id=d.project where p.deleted_at is null and p.asset!='7' and d.decision in ('keep','reject') order by d.created desc limit 250""",
    "previous_keeps": """select p.asset,d.decision,d.info->>'start',d.info->>'end',d.info->'story'->>'hook',d.info->>'payoff',d.info->>'genre' from bench_drafts d join bench_projects p on p.id=d.project where p.deleted_at is null and p.asset='7' and d.decision='keep' order by d.created desc""",
    "publish_slots": """select params->>'platform',params->>'account',params->>'revision',params->>'at'
        from bench_jobs where kind='publish' and state not in ('done','failed','cancelled')""",
    "publish_replay": """select id from bench_jobs where kind='publish' and project='7'
        and key like '7/publish/approval-7-%'""",
    "pending": "select id,kind,state from bench_jobs where pending is true order by created limit 20",
    "queue": benchmark_sql(queue),
    "events": "select updated,state from bench_jobs order by updated desc limit 1",
    "project": benchmark_sql(project),
    "write": "update bench_jobs set progress=progress+1,updated=clock_timestamp() where id='8'",
}
with engine.connect() as conn:
    conn.execute(text("create temporary table bench_jobs (like jobs including all) on commit drop"))
    conn.execute(
        text("""insert into bench_jobs(id,project,kind,key,params,pending,state,progress,created,updated)
      select i::text,(i%250)::text,'clip',i::text,'{}',i<=12,case when i<=12 then 'queued' else 'done' end,
      0,now()-i*interval '1 second',now()-i*interval '1 second' from generate_series(1,10000) i""")
    )
    conn.execute(text("""insert into bench_jobs(id,project,kind,key,params,pending,state,progress,created,updated)
        select 'job-'||i,(i%250)::text,'publish',(i%250)||'/publish/approval-'||i||'-youtube-channel',
        jsonb_build_object('platform','youtube','account',i%10,'revision',i,'at',now()),
        false,case when i<=50 then 'scheduled' else 'done' end,0,now(),now()
        from generate_series(1,5000) i"""))
    conn.execute(text("analyze bench_jobs"))
    conn.execute(text("create temp table bench_drafts (like drafts including defaults including indexes)"))
    conn.execute(text("create temp table bench_projects (like projects including defaults including indexes)"))
    conn.execute(
        text("""insert into bench_projects(id,created,asset,title,archived,credit,rights,audio_cleared)
       select i::text,now(),i::text,'sample',false,'','Personal review',false from generate_series(0,249) i""")
    )
    conn.execute(
        text("""insert into bench_drafts(id,created,project,job,info,decision,views,retention,youtube_video,analytics_at)
       select i::text,now()-i*interval '1 second',(i%250)::text,'test','{"story":{"hook":"Question"}}',
       case when i%7=0 then 'keep' when i%5=0 then 'reject' else 'review' end,200,case when i%16=0 then 62.4 end,case when i%16=0 then i::text end,now() from generate_series(1,10000) i""")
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
