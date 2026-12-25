"""Compare the same transcript and frames with and without the local editor.
From backend run PYTHONPATH=. .venv/bin/python ../tests/benchmarks/editorial.py CLIP_JOB_ID.
No content is uploaded or rendered. Output includes local titles for human review.
"""

import argparse
import json
import platform
import resource
import time

from app.core.db import DATA, Session
from app.modules.assets.public import Asset
from app.modules.clipping.services import rank
from app.modules.jobs.public import Artifact, Job
from app.modules.runtime.local_models import EDITOR
from sqlalchemy import select


def benchmark(jid):
    with Session() as db:
        job = db.get(Job, jid)
        if not job or job.kind != "clip" or job.state != "done":
            raise ValueError("Choose a completed local clip job.")
        info = db.get(Asset, job.params["asset"]).info
        data = dict(
            db.execute(
                select(Artifact.step, Artifact.data).where(
                    Artifact.job == jid, Artifact.step.in_(["signals", "transcript"])
                )
            ).all()
        )
    frames = json.loads((DATA / data["signals"]["file"]).read_text())
    cues = data["transcript"]["cues"]
    params = job.params | {
        "wide": info["width"] >= 1.55 * info["height"],
        "semantic": True,
    }
    print(
        platform.machine(),
        info["duration"],
        "s · cached frames and transcript",
        len(cues),
        "cues",
    )
    for label in ["fast", "editor", "repeat"] if EDITOR.ready() else ["fast"]:
        t = time.monotonic()
        rows = rank(
            frames, cues, info["duration"], params | {"editorial": label != "fast"}
        )
        print(
            label,
            round(time.monotonic() - t, 3),
            "s",
            len(rows),
            "clips",
            round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024**2),
            "MiB process peak",
        )
        alternatives = [
            (r, a) for r in rows for a in (r.get("story") or {}).get("alternatives", [])
        ]
        assert all(r["start"] < a["start"] <= r["end"] - 7.99 for r, a in alternatives)
        assert all(
            any(
                round(c["start"], 3) == a["start"]
                and c["text"].lstrip(" ->").startswith(a["text"])
                for c in cues
            )
            for _, a in alternatives
        )
        print(
            len(alternatives),
            "alternate openings",
            sum((r["story"] or {}).get("kind") == "Open question" for r in rows[:3]),
            "unanswered openings in top three",
        )
        for i, row in enumerate(rows):
            assert 0 <= row["start"] < row["end"] <= info["duration"] + 0.001
            assert all(
                min(other["end"], row["end"]) - max(other["start"], row["start"]) <= 2
                for other in rows[:i]
            )
            if label != "repeat":
                print(
                    row["score"],
                    row["start"],
                    row["end"],
                    row.get("review", ""),
                    row["title"],
                )
        if label == "editor":
            first = rows
        if label == "repeat":
            assert rows == first


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("job")
    benchmark(parser.parse_args().job)
