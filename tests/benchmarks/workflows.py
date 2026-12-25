"""Read measurements for completed real jobs from application tables."""

import json

from sqlalchemy import select

from app.core.db import Session
from app.core.registry import metadata as metadata
from app.modules.jobs.public import Event, Job
from app.modules.projects.public import Project

with Session() as db:
    rows = []
    for j, title in db.execute(select(Job, Project.title).join(Project).order_by(Job.created)):
        times = db.scalars(select(Event).filter_by(job=j.id).order_by(Event.created)).all()
        if not times:
            continue
        events = [
            {"stage": event.message, "t": round((event.created - j.created).total_seconds(), 3)}
            for event in times
        ]
        rows.append(
            dict(
                title=title,
                kind=j.kind,
                state=j.state,
                wait=events[0]["t"],
                elapsed=events[-1]["t"],
                events=events,
            )
        )
    print(json.dumps(rows, indent=2))
