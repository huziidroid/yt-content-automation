"""Time only the shortlist on fixed local inputs, with neural model calls disabled.

Run from backend with PYTHONPATH=. .venv/bin/python ../tests/benchmarks/long_form.py JOB ...
Use the same completed job IDs and database on each revision.
"""

import argparse
import json
import statistics
import time

from sqlalchemy import select

from app.core.db import DATA, Session
from app.modules.assets.public import Asset
from app.modules.clipping.services import rank
from app.modules.jobs.public import Artifact, Job


def measure(job_id):
    with Session() as db:
        job = db.get(Job, job_id)
        if not job or job.kind != "clip" or job.state != "done":
            raise ValueError("Use a completed clip job")
        asset = db.get(Asset, job.params["asset"])
        records = dict(
            db.execute(
                select(Artifact.step, Artifact.data).where(
                    Artifact.job == job_id, Artifact.step.in_(["signals", "transcript"])
                )
            ).all()
        )
    transcript = records["transcript"]
    cues = transcript.get("speech", transcript["cues"])
    frames = json.loads((DATA / records["signals"]["file"]).read_text())
    duration = asset.info["duration"]
    params = job.params | dict(
        wide=asset.info["width"] >= 1.55 * asset.info["height"],
        sourceTitle=asset.name,
        semantic=False,
        editorial=False,
        vision=False,
        speaker=False,
    )
    timings = []
    for _ in range(4):
        start = time.perf_counter()
        rows = rank(frames, cues, duration, params)
        timings.append(time.perf_counter() - start)
    return dict(
        source_s=round(duration),
        cues=len(cues),
        median_ms=round(1000 * statistics.median(timings[1:]), 1),
        starts=[row["start"] for row in rows],
        checks=[row.get("checks") for row in rows],
        story_cuts=sum(c["reason"] == "story" for row in rows for c in row.get("cuts", [])),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("jobs", nargs="+")
    print(json.dumps([measure(job) for job in parser.parse_args().jobs]))
