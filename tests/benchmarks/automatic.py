"""Replay raw machine analysis through the production rank and render steps.

From backend: HF_HUB_OFFLINE=1 PYTHONPATH=. .venv/bin/python ../tests/benchmarks/automatic.py JOB_ID ...
Creates a fresh directory under the studio data path, without writing to the DB.
"""

import argparse
import json
import resource
import statistics
import sys
import tempfile
import time
import traceback
from pathlib import Path

from sqlalchemy import select

from app.core.db import DATA, Session
from app.modules.assets.public import Asset
from app.modules.captions.public import output_time
from app.modules.jobs.public import Artifact, Job
from app.modules.media.public import probe
from app.modules.media.services import process
from app.modules.projects.api.v1.router import ClipOptions

OPTIONS = ClipOptions(
    quality="studio",
    genre="Auto",
    length=49,
    limit=2,
    storyMode=True,
    master=True,
    theme="spotlight",
    words=True,
    motion="pulse",
    speaker=True,
    editorial=True,
    vision=True,
    tighten=True,
).model_dump()


def inputs(jid):
    with Session() as db:
        job = db.get(Job, jid)
        if not job or job.kind != "clip" or job.state != "done":
            raise ValueError("Expected a finished clip job")
        if (
            job.params.get("corrected")
            or job.params.get("vocabulary")
            or job.params.get("captionLanguage", "source") != "source"
        ):
            raise ValueError("Expected untouched machine speech")
        asset = db.get(Asset, job.params["asset"])
        prior = {
            row.step: row.data
            for row in db.scalars(
                select(Artifact).where(
                    Artifact.job == jid, Artifact.step.in_(["signals", "transcript"])
                )
            )
        }
        return asset, prior


def measure(draft):
    info = probe(DATA / draft["preview"])
    return dict(
        start=draft["start"],
        end=draft["end"],
        seconds=round(info["duration"], 2),
        portrait=info["width"] * 16 == info["height"] * 9,
        audio=bool(info["audio"]),
        captions=draft["captions"],
        openingQuote=bool(draft.get("headline")),
        layout=draft["layout"],
        genre=draft["genre"],
        checks=draft.get("checks", []),
        status=draft["status"],
        cuts=len(draft.get("cuts", [])),
        peakDelay=round(output_time(draft["peak"], draft), 2)
        if draft.get("peak") is not None
        else None,
    )


def run(jid, folder, transcribe=False):
    asset, prior = inputs(jid)
    result = dict(
        source=asset.digest[:12], seconds=asset.info["duration"], audio=bool(asset.info["audio"])
    )
    steps = ["rank", "previews"]
    if transcribe:
        steps.insert(0, "transcript")
    for step in steps:
        path = folder / step
        path.mkdir(parents=True)
        now = time.monotonic()
        prior[step] = process(step, asset, OPTIONS.copy(), prior, path, lambda _: None)
        result[step + "Seconds"] = round(time.monotonic() - now, 2)
        (folder / (step + ".json")).write_text(json.dumps(prior[step], ensure_ascii=False))
    drafts = prior["previews"]["drafts"]
    if not drafts:
        result["failure"] = "No drafts"
    result["outputs"] = [measure(draft) for draft in drafts]
    result["warnings"] = sum(
        bool(d.get("visualWarning") or d.get("speakerWarning")) for d in drafts
    )
    return result


def summarize(rows):
    outputs = [o for row in rows for o in row["outputs"]]
    overlaps = sum(
        min(a["end"], b["end"]) - max(a["start"], b["start"]) > 2
        for row in rows
        for i, a in enumerate(row["outputs"])
        for b in row["outputs"][:i]
    )
    return dict(
        sources=len(rows),
        outputs=len(outputs),
        portrait=sum(o["portrait"] for o in outputs),
        withAudio=sum(o["audio"] for o in outputs),
        captioned=sum(o["captions"] != "off" for o in outputs),
        automaticChecksPassed=sum(o["status"] == "Checked" for o in outputs),
        openingQuotes=sum(o["openingQuote"] for o in outputs),
        overlapOverTwoSeconds=overlaps,
        medianSeconds=round(statistics.median(o["seconds"] for o in outputs), 2)
        if outputs
        else None,
        sourceMinutes=round(sum(row.get("seconds", 0) for row in rows) / 60, 1),
        rankAndRenderSeconds=round(
            sum(row.get("rankSeconds", 0) + row.get("previewsSeconds", 0) for row in rows), 2
        ),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--transcribe", action="store_true")
    parser.add_argument("jobs", nargs="+")
    args = parser.parse_args()
    root = Path(tempfile.mkdtemp(prefix="auto-", dir=DATA))
    print(root, flush=True)
    rows = []
    for index, jid in enumerate(args.jobs):
        try:
            row = run(jid, root / str(index), args.transcribe)
        except Exception as exc:
            traceback.print_exc()
            row = {"failure": type(exc).__name__, "outputs": []}
        print(row, flush=True)
        rows.append(row)
        (root / "results.json").write_text(
            json.dumps(
                dict(
                    options=OPTIONS,
                    results=rows,
                    summary=summarize(rows),
                    peakRSS=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                ),
                indent=2,
            )
            + "\n"
        )
    if any("failure" in r for r in rows):
        sys.exit(1)
