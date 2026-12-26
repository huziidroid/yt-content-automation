"""Inspect real completed batches. Run inside backend with PYTHONPATH=. and clip job IDs."""

import argparse
import hashlib
import json
from itertools import combinations

from sqlalchemy import select

from app.core.db import DATA, Session
from app.modules.assets.public import Asset
from app.modules.clipping.public import Draft
from app.modules.jobs.public import Event, Job
from app.modules.media.public import ffmpeg, probe


def measure(job_id, decode=False):
    with Session() as db:
        job = db.get(Job, job_id)
        if not job or job.kind != "clip" or job.state != "done":
            raise ValueError(f"Use a completed clip job, got {job_id}")
        asset = db.get(Asset, job.params["asset"])
        rows = sorted(
            db.scalars(select(Draft.info).filter_by(job=job_id)),
            key=lambda d: d.get("editorialOrder", 100),
        )
        events = list(db.scalars(select(Event).filter_by(job=job_id).order_by(Event.created)))
    if not rows:
        raise ValueError(f"Empty batch: {job_id}")
    clips = []
    duplicates = set()
    for d in rows:
        path = DATA / d["preview"]
        info = probe(path)
        if decode:
            ffmpeg(path, "-xerror", "-f", "null", "-")
        duration = d["end"] - d["start"] - sum(c["end"] - c["start"] for c in d.get("cuts", []))
        if abs(duration - info["duration"]) > max(0.12, 2 / max(1, info["fps"])):
            raise ValueError("Unexpected preview duration")
        if bool(info["audio"]) != bool(asset.info["audio"]):
            raise ValueError("Audio track mismatch")
        if not 0 <= d["start"] < d["end"] <= asset.info["duration"] + 0.001:
            raise ValueError("Outside recording")
        with path.open("rb") as file:
            digest = hashlib.file_digest(file, "sha256").hexdigest()
        if digest in duplicates:
            raise ValueError("Identical preview file")
        duplicates.add(digest)
        clips.append(
            dict(
                start=d["start"],
                seconds=round(duration, 2),
                layout=d["layout"],
                genre=d.get("genre"),
                captions=d["captions"],
                vision=d.get("visualModel"),
                checks=d.get("checks"),
                edits=len(d.get("cuts", [])),
                story_edits=sum(c.get("reason") == "story" for c in d.get("cuts", [])),
                push_in=bool(d.get("pushIn")),
                tracked_speaker=bool(d.get("trackedSpeaker")),
                inspection=d.get("inspection"),
                status=d.get("status"),
            )
        )
    stages = {}
    for event, following in zip(events, events[1:]):
        stages[event.message] = round(
            stages.get(event.message, 0) + (following.created - event.created).total_seconds(), 3
        )
    overlap = max(
        (min(a["end"], b["end"]) - max(a["start"], b["start"]) for a, b in combinations(rows, 2)),
        default=0,
    )
    if overlap > 2.001:
        raise ValueError("Overlapping batch")
    return dict(
        job=job.id,
        source_s=round(asset.info["duration"], 2),
        elapsed_s=round((events[-1].created - job.created).total_seconds(), 2),
        stages=stages,
        audio=bool(asset.info["audio"]),
        clips=clips,
        skipped=job.result.get("skipped", 0),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("jobs", nargs="+")
    p.add_argument("--decode", action="store_true")
    args = p.parse_args()
    print(json.dumps([measure(j, args.decode) for j in args.jobs], indent=2))
