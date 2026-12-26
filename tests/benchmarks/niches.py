"""Read existing local signal files and compare selection. No media writes or publishing."""

import json
import os
from statistics import median
from time import perf_counter

from sqlalchemy import select

from app.core.db import DATA, Session, workspace
from app.core.registry import metadata as metadata
from app.modules.assets.public import Asset
from app.modules.clipping.services import rank
from app.modules.jobs.public import Artifact, Job
from app.modules.projects.public import Project

with workspace(os.environ["STUDIO_BENCH_NICHE"]), Session() as db:
    seen = set()
    for job, asset in db.execute(
        select(Job, Asset)
        .join(Project, Job.project == Project.id)
        .join(Asset, Asset.id == Project.asset)
        .where(Job.kind == "clip", Job.state == "done")
        .order_by(Job.created)
    ):
        if asset.id in seen:
            continue
        seen.add(asset.id)
        prior = dict(db.execute(select(Artifact.step, Artifact.data).filter_by(job=job.id)).all())
        frames = json.loads((DATA / prior["signals"]["file"]).read_text())
        speech = prior["transcript"].get("speech", prior["transcript"]["cues"])
        duration = prior["signals"].get("loopSeconds") or asset.info["duration"]
        if duration < 60:
            continue
        opts = dict(
            length=60,
            limit=3,
            semantic=True,
            genre=job.params["genre"],
            sourceTitle=asset.name,
            quality="balanced",
            wide=True,
        )
        print("input", round(duration), opts["genre"], len(speech), flush=True)
        for category in ("", "Gaming", "Technology"):
            runs = []
            for _ in range(3):
                start = perf_counter()
                clips = rank(
                    frames,
                    speech,
                    duration,
                    opts | {"brief": {"category": category} if category else {}},
                )
                runs.append(round((perf_counter() - start) * 1000))
            print(
                category or "baseline",
                "ms",
                runs,
                "median",
                median(runs),
                "starts",
                [round(c["start"]) for c in clips],
                flush=True,
            )
