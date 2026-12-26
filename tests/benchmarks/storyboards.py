"""Time local scene descriptions on the same frames. Use one process per model."""

import argparse
import json
import resource
import tempfile
import time
from pathlib import Path

from sqlalchemy import select

from app.core.db import DATA, Session
from app.modules.assets.public import Asset
from app.modules.clipping import vision
from app.modules.jobs.public import Artifact, Job
from app.modules.media.public import source
from app.modules.runtime.local_models import STUDIO_VISION, VISION


def benchmark(job_id, model):
    if not model.ready():
        raise ValueError(f"Install {model.name} locally first.")
    with Session() as db:
        job = db.get(Job, job_id)
        if not job or job.kind != "clip" or job.state != "done":
            raise ValueError("Use a finished clip job.")
        src = source(db.get(Asset, job.params["asset"]))
        artifacts = dict(
            db.execute(
                select(Artifact.step, Artifact.data).where(
                    Artifact.job == job_id, Artifact.step.in_(["signals", "rank"])
                )
            ).all()
        )
    frames = json.loads((DATA / artifacts["signals"]["file"]).read_text())
    rows = [
        {k: row[k] for k in ("start", "peak", "end", "cuts") if k in row}
        for row in artifacts["rank"]["moments"][:3]
    ]
    # Keep benchmark results out of the normal storyboard cache.
    with tempfile.TemporaryDirectory() as folder:
        old = vision.DATA
        try:
            vision.DATA = Path(folder)
            start = time.monotonic()
            vision.describe(src, rows, lambda _: None, frames, model)
            seconds = round(time.monotonic() - start, 2)
        finally:
            vision.DATA = old
    print(
        model.name,
        seconds,
        "s",
        round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024**2),
        "MiB on macOS",
    )
    for row in rows:
        print(vision.frames_at(row, frames), row.get("observation") or row.get("visualWarning"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job")
    parser.add_argument("model", choices=["smol", "qwen"])
    args = parser.parse_args()
    benchmark(args.job, VISION if args.model == "smol" else STUDIO_VISION)
