"""Use only a scratch database. Roll back synthetic data after timing the migrated tables."""

from time import perf_counter
from statistics import median
from uuid import uuid4

from sqlalchemy import select, text

from app.core.db import ADMIN, Session, engine, workspace, niche_id
from app.core.registry import metadata as metadata
from app.modules.jobs.public import Job
from app.modules.projects.public import Project
from app.modules.niches.public import Niche

if not engine.url.database.startswith("studio_niche_rehearsal_"):
    raise SystemExit("Set STUDIO_DB to a private rehearsal copy first.")

owners = [uuid4().hex for _ in range(12)]
with engine.connect() as conn, conn.begin() as outer:
    with workspace(ADMIN), Session(bind=conn) as session:
        with session.begin():
            for owner in owners:
                session.add(Niche(id=owner, name=owner))
            session.flush()
            session.execute(
                text("""insert into projects(id,title,created,niche_id,archived,rights,credit,audio_cleared)
            select owner||i, 'benchmark',now(),owner,false,'Personal review','',false
            from unnest(cast(:owners as text[])) owner, generate_series(1,50) i"""),
                {"owners": owners},
            )
            session.execute(
                text("""insert into jobs(id,project,kind,key,params,pending,state,progress,created,updated,niche_id,attempt)
            select owner||i,owner||(i%50+1),'clip',owner||i,'{}',i=1,case when i=1 then 'queued' else 'done' end,
            0,now()-i*interval '1 second',now()-i*interval '1 second',owner,0
            from unnest(cast(:owners as text[])) owner, generate_series(1,1250) i"""),
                {"owners": owners},
            )
            session.execute(text("set constraints all immediate"))
            for table in ("jobs", "projects"):
                session.execute(text("analyze " + table))
    with workspace(owners[0]), Session(bind=conn) as session:
        queue = Job.recent(
            select(Job.id).join(Project).where(Project.deleted_at.is_(None)), 100, Project.title
        )
        for name, stmt in (
            ("queue", queue),
            (
                "events",
                select(Job.updated, Job.state)
                .where(Job.niche_id == niche_id())
                .order_by(Job.updated.desc())
                .limit(1),
            ),
        ):
            sql = str(stmt.compile(engine, compile_kwargs={"literal_binds": True}))
            for line in session.execute(text("explain (analyze,buffers) " + sql)).scalars():
                if "Scan" in line or "Time:" in line:
                    print(line)
            times = []
            for _ in range(50):
                start = perf_counter()
                rows = session.execute(stmt).all()
                times.append(1000 * (perf_counter() - start))
                if name == "queue":
                    assert len(rows) == 101 and all(
                        job.niche_id == owners[0] for job, title in rows
                    )
            print(name, "median", round(median(times), 2), "p95", round(sorted(times)[47], 2))
    outer.rollback()
