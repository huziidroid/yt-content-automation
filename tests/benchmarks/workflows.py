"""Measure local workflow events without retrieving job inputs or result payloads."""

import os
import json
from itertools import groupby

from sqlalchemy import select

from app.core.db import Session,workspace
from app.core.registry import metadata as metadata
from app.modules.jobs.public import Event, Job
from app.modules.projects.public import Project

query = (
    select(
        Job.id,
        Job.created,
        Project.title,
        Job.kind,
        Job.state,
        Event.message,
        Event.created.label("at"),
    )
    .select_from(Job)
    .join(Project, Project.id == Job.project)
    .join(Event, Event.job == Job.id)
    .order_by(Job.created, Job.id, Event.created)
)
owner=os.getenv("STUDIO_BENCH_NICHE","")
if len(owner)!=32 or not all(c in "0123456789abcdef" for c in owner):
    print("Set STUDIO_BENCH_NICHE to include workflow timings for one workspace.")
    raise SystemExit(0)

with workspace(owner),Session() as db:
    rows = []
    for _, group in groupby(db.execute(query), key=lambda row: row.id):
        events = []
        for row in group:
            events.append(
                {"stage": row.message, "t": round((row.at - row.created).total_seconds(), 3)}
            )
        rows.append(
            dict(
                title=row.title,
                kind=row.kind,
                state=row.state,
                wait=events[0]["t"],
                elapsed=events[-1]["t"],
                events=events,
            )
        )
    print(json.dumps(rows, indent=2))
