"""Disposable model rehearsal. Run from backend with PYTHONPATH=. STUDIO_TEST_POSTGRES=1."""

import json
import os
import re
import sys
from pathlib import Path
from random import Random
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from sqlalchemy import event, select

if __name__ == "__main__":
    scratch = TemporaryDirectory()
    os.environ["STUDIO_DATA"] = scratch.name


sys.path.insert(0, str(Path("tests").resolve()))
from test_analytics_isolation import isolated_studio
from test_local_feedback import clip_job
from test_ranker import read, reviews

from app.core import db
from app.entrypoints.worker import runner
from app.modules.analysis.public import signals
from app.modules.assets.public import Asset
from app.modules.clipping import ranker
from app.modules.clipping.preferences import for_job
from app.modules.clipping.public import Draft
from app.modules.clipping.quality import finish
from app.modules.clipping.services import rank
from app.modules.jobs.public import Artifact, Job
from app.modules.media.public import probe


def stats(times):
    return round(median(times), 3), round(sorted(times)[int(0.95 * len(times)) - 1], 3)


def compare(frames, cues, info, params, models):
    runs = []
    for use in (False, True):
        start = perf_counter()
        options = params | {"wide": True, "extraGenres": list(models) if use else []}
        rows = rank(frames, cues, info["duration"], options)
        for row in rows:
            finish(row, frames, info, options)
        if use:
            ranker.apply(rows, models, params["limit"])
        runs.append((rows[: params["limit"]], 1000 * (perf_counter() - start)))
    return runs


def explain(owner, job):
    saved = []

    def log(conn, cursor, stmt, args, context, executemany):
        if stmt.startswith("SELECT") and "editorial_events" in stmt:
            saved.append((stmt, args))

    event.listen(db.engine, "before_cursor_execute", log)
    try:
        read(owner, job)
    finally:
        event.remove(db.engine, "before_cursor_execute", log)
    with db.workspace(owner), db.Session() as session:
        stmt, args = saved[0]
        print(
            *session.connection()
            .exec_driver_sql("EXPLAIN (ANALYZE, BUFFERS) " + stmt, args)
            .scalars(),
            sep="\n",
        )


def exercise(client, niche, genre, early):
    owner = client.post("/api/v1/niches", json=dict(name=niche, category=niche)).json()["id"]
    reviews(owner, count=200, genre=genre, early=early)
    job = clip_job(owner, personalize=True, genre=genre, limit=3, length=11)
    with db.workspace(owner), db.Session() as session:
        params = job.params | for_job(session, job.params)
    times = []
    for _ in range(60):
        start = perf_counter()
        models = read(owner, job)
        times.append(1000 * (perf_counter() - start))
    assert models[genre].weights and models[genre].count == 200
    print(niche, "200 sources warm read and fit ms median,p95", stats(times))
    if early:
        explain(owner, job)
    # Novel motion traces, the same fixed short script for both arms, no reuse of training assets.
    lines = [
        "The player closed the gate just before the last enemy crossed the bridge.",
        "The team found a new route to the village through the dark tunnel.",
        "The engineer removed the old battery and connected a backup power supply.",
        "The new display worked because the cable had a more secure connector.",
        "The developer found the source of the problem by inspecting the logs.",
        "The first test finished before the system loaded the second program.",
        "Our captain saved the match by using a shield to block the final shot.",
        "The squad escaped the arena just before the last light turned red.",
    ]
    info = dict(width=1280, height=720, audio=True, duration=120)
    timing = [[], []]
    changes = better = worse = 0
    for trial in range(100):
        rng = Random(trial)
        frames = [
            dict(motion=rng.uniform(0, 14), level=rng.uniform(0.01, 0.1), cut=False, faces=[])
            for _ in range(120)
        ]
        cues = [
            dict(start=i * 15, end=i * 15 + 11, text=t)
            for i, t in enumerate(rng.sample(lines, len(lines)))
        ]
        runs = compare(frames, cues, info, params, models)
        for i, (_, elapsed) in enumerate(runs):
            timing[i].append(elapsed)
        left, right = (r[0] for r in runs)
        if [c["start"] for c in left] != [c["start"] for c in right]:
            changes += 1

            def alignment(rows):
                return sum(
                    (3 - i) * (c["peak"] - c["start"]) / (c["end"] - c["start"])
                    for i, c in enumerate(rows)
                )

            diff = (alignment(right) - alignment(left)) * (-1 if early else 1)
            better += diff > 0
            worse += diff < 0
    print(
        niche,
        "100 simulated trials changed,closer,farther",
        changes,
        better,
        worse,
        "cached baseline,model ms",
        [stats(t) for t in timing],
    )


def subtitle_time(value):
    h, m, s, ms = map(int, re.split("[:,]", value))
    return h * 3600 + m * 60 + s + ms / 1000


def pilot(folder, video, subtitle, model, owner):
    src = Path.home() / "Movies/YouTube Pilot - M3 Pro" / video
    if not src.exists():
        print("Pilot unavailable", video)
        return
    info = probe(src)
    cues = []
    for block in src.with_name(subtitle).read_text(encoding="utf-8-sig").strip().split("\n\n"):
        _, stamp, *lines = block.splitlines()
        start, end = map(subtitle_time, stamp.split(" --> "))
        cues.append(dict(start=start, end=end, text=" ".join(lines)))
    before = perf_counter()
    data = signals(src, info, folder, lambda _: None)
    frames = json.loads((db.DATA / data["file"]).read_text())
    print(
        video,
        info["duration"],
        info["width"],
        info["height"],
        "uncached signals seconds",
        round(perf_counter() - before, 3),
    )
    params = dict(
        genre="Comedy",
        language="hi",
        personalize=True,
        ratio="9:16",
        length=24,
        limit=3,
        captions=True,
    )
    times = [[], []]
    # Exercise hot path with a fixed test preference, never save either model.
    for _ in range(20):
        runs = compare(frames, cues, info, params, {"Comedy": model})
        for i, (_, elapsed) in enumerate(runs):
            times[i].append(elapsed)
    print(
        "cached baseline/model ms",
        [stats(t) for t in times],
        "starts",
        [[c["start"] for c in rows] for rows, _ in runs],
    )

    # Exercise production worker code, with identical precomputed signals and local captions.
    for enabled in (False, True):
        j = clip_job(
            owner,
            personalize=True,
            genre="Comedy",
            language="hi",
            length=24,
            quality="fast",
            corrected=cues,
        )
        with db.workspace(owner), db.Session.begin() as session:
            job = session.get(Job, j.id)
            a = session.get(Asset, j.params["asset"])
            a.info = info
            path = db.DATA / "originals" / a.digest
            path.parent.mkdir(exist_ok=True)
            path.symlink_to(src)
            if not enabled:
                # Replay the pre-model branch with the existing preference rules intact.
                job.params = {k: v for k, v in job.params.items() if k != "rankBefore"}
            session.add(Artifact(job=j.id, step="signals", data=data))
        timing = []
        with db.workspace(owner):
            for step in ("transcript", "rank", "previews"):
                token = db.uid()
                with db.Session.begin() as session:
                    session.get(Job, j.id).token = token
                stamp = perf_counter()
                runner.run(j.id, step, token)
                timing.append(round(perf_counter() - stamp, 3))
            with db.Session() as session:
                job = session.get(Job, j.id)
                drafts = session.scalars(select(Draft).filter_by(job=j.id)).all()
                rows = sorted(drafts, key=lambda d: d.info["editorialOrder"])
                assert job.state == "done" and rows
                assert all(probe(db.DATA / d.info["preview"])["duration"] > 0 for d in rows)
                print(
                    "worker model",
                    enabled,
                    "times",
                    timing,
                    "starts",
                    [d.info["start"] for d in rows],
                    job.result,
                )
                if enabled:
                    assert job.result["localRanker"]["ready"]


if __name__ == "__main__":
    with isolated_studio() as client:
        exercise(client, "Gaming", "Gaming", True)
        exercise(client, "Technology", "Demonstration", False)
        owner = client.post("/api/v1/niches", json=dict(name="Comedy", category="Comedy")).json()[
            "id"
        ]
        reviews(owner, count=20, genre="Comedy", language="hi", early=True)
        job = clip_job(owner, personalize=True, genre="Comedy", language="hi", length=24)
        comedy = read(owner, job, "hi")["Comedy"]
        assert comedy.weights
        with TemporaryDirectory(dir=db.DATA) as temp:
            pilot(Path(temp), "Cartoon studio/Cloud-Mail.mp4", "Cloud-Mail.srt", comedy, owner)
            pilot(Path(temp), "3D Comedy/A-Blender.mp4", "Donut.hi.srt", comedy, owner)
    scratch.cleanup()
