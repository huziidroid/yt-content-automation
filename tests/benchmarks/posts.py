"""Replay complete batches. Never change projects or write over previous images."""

import argparse
import json
import resource
import time
from pathlib import Path

from sqlalchemy import select

from app.core.db import DATA, Session
from app.modules.assets.public import Asset
from app.modules.captions.public import usable_cues
from app.modules.clipping.public import Draft
from app.modules.clipping.publishing import Writer, make_post, retained
from app.modules.jobs.public import Artifact, Job
from app.modules.media.public import relative, source


def project(job_id):
    with Session() as db:
        job = db.get(Job, job_id)
        if job.state != "done" or job.params.get("corrected"):
            raise ValueError("Use completed automatic batches")
        asset = db.get(Asset, job.params["asset"])
        cues = usable_cues(
            db.scalar(select(Artifact.data).filter_by(job=job_id, step="transcript"))["cues"]
        )
        rows = db.scalars(
            select(Draft)
            .filter_by(job=job_id)
            .order_by(Draft.info["editorialOrder"].as_integer(), Draft.created)
        )
        return [
            dict(
                name=f"{asset.digest[:10]}-{i}",
                draft=row.info,
                cues=cues,
                src=source(asset),
                job=job_id,
                sourceSeconds=asset.info["duration"],
            )
            for i, row in enumerate(rows)
        ]


def replay(records, folder):
    writer = Writer()
    results = []
    start = time.monotonic()
    for record in records:
        draft = record["draft"].copy()
        if draft.get("revision"):
            raise ValueError("Only unedited cuts can be benchmarked")
        original = draft["preview"]
        link = folder / (record["name"] + ".mp4")
        if not link.exists():
            link.symlink_to(DATA / original)
        if link.resolve() != (DATA / original).resolve():
            raise ValueError("Use a fresh trial directory")
        draft["preview"] = relative(link)
        for field in (
            "coverText",
            "coverStyle",
            "coverPosition",
            "thumbnailAt",
            "creatorStyle",
            "headlines",
            "captionsByPlatform",
            "socialCaption",
            "thumbnail",
            "poster",
            "postNotice",
        ):
            draft.pop(field, None)
        draft["title"] = draft["genre"] + " highlight"
        words = retained(draft, record["cues"])
        before = time.monotonic()
        post = make_post(Path(record["src"]), draft, words, writer, True)
        writer.previous.append(post["title"])
        row = dict(
            name=record["name"],
            genre=draft["genre"],
            duration=draft["end"] - draft["start"],
            sourceSeconds=record.get("sourceSeconds"),
            preview=original,
            seconds=round(time.monotonic() - before, 3),
            post=post,
        )
        results.append(row)
        print(
            row["name"],
            row["seconds"],
            len(post.get("headlines", [])),
            post["title"],
            post.get("postNotice", ""),
            flush=True,
        )
        (folder / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2))
    print(
        len(results),
        round(time.monotonic() - start, 2),
        resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("--job", action="append", default=[])
    parser.add_argument("--fixtures", type=Path)
    args = parser.parse_args()
    folder = args.directory.resolve()
    folder.relative_to(DATA)
    folder.mkdir(parents=True, exist_ok=True)
    rows = [r for job in args.job for r in project(job)]
    if args.fixtures:
        rows.extend(json.loads(args.fixtures.read_text()))
    replay(rows, folder)
