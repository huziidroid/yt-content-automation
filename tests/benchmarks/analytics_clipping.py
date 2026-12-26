"""Run from backend with PYTHONPATH=. .venv/bin/python ../tests/benchmarks/analytics_clipping.py

Optional STUDIO_TEST_POSTGRES=1 times rule resolution and concurrent refresh in disposable schemas.
Only synthetic local media, fixed subtitles and existing local models are used.
"""

import json
import os
import platform
import subprocess
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

import psutil

from app.core import db
from app.modules.analysis.public import signals
from app.modules.clipping.services import rank
from app.modules.editor.schemas import Edit
from app.modules.media.public import probe
from app.modules.rendering.public import render, validate

LINES = [
    "The captain ordered supplies at the market and returned before sunset.",
    "A quiet morning at the river gave us enough time to rest our legs.",
    "An enemy attack at the harbor forced our squad through the rear gate.",
    "The final shot stopped the chase just before our truck crossed the bridge.",
    "Heavy rain flooded the road and delayed our departure until the next morning.",
    "The enemy moved behind us so we left the camp and escaped through the hills.",
    "Our mechanic found a loose cable and restored power to the entire village.",
    "A surprise attack near the tower forced the scouts to defend the entrance.",
]


def compare(name, operation):
    times = {False: [], True: []}
    values = {}
    for i in range(101):
        for enabled in (bool(i % 2), not bool(i % 2)):
            start = perf_counter()
            result = operation(enabled)
            elapsed = 1000 * (perf_counter() - start)
            if not i:
                values[enabled] = result
                print(name, "enabled", enabled, "first ms", round(elapsed, 3))
            else:
                assert result == values[enabled]
                times[enabled].append(elapsed)
    for enabled, sample in times.items():
        print(
            name,
            "enabled",
            enabled,
            "warm n",
            len(sample),
            "p50/p95 ms",
            round(median(sample), 3),
            round(sorted(sample)[94], 3),
        )
    return values


def lookup():
    from app.modules.analytics.public import Rule
    from app.modules.clipping.preferences import rules
    from app.modules.niches.public import Niche
    from tests.test_analytics_isolation import connect, isolated_studio

    with isolated_studio() as client:
        response = client.post("/api/v1/niches", json={"name": "Benchmark", "category": "Sports"})
        response.raise_for_status()
        owner = response.json()["id"]
        destination = connect(owner, "synthetic")
        with db.workspace(owner), db.Session.begin() as session:
            brief = session.get(Niche, owner).profile
            session.add(
                Rule(
                    niche_id=owner,
                    account=destination,
                    period=brief["learnFrom"],
                    genre="Commentary",
                    code="action",
                    active=True,
                )
            )

        def resolve(enabled):
            with db.workspace(owner), db.Session() as session:
                return rules(
                    session,
                    dict(
                        personalize=enabled,
                        brief=brief,
                        destination=destination,
                        genre="Commentary",
                    ),
                )

        result = compare("PostgreSQL session + rule lookup", resolve)
        assert result == {False: [], True: ["action"]}
        return result


def compare_render(src, info, edit, folder):
    """Reuse one cut, matching the one-second sleep in the refresh workflow."""
    import hashlib
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from time import sleep
    from unittest.mock import patch

    from analytics import seed
    from sqlalchemy import func, select, update

    from app.modules.analytics import activities
    from app.modules.analytics.public import Observation, Publication, Run
    from app.modules.projects.public import Project
    from tests.test_analytics_isolation import connect, isolated_studio

    def fixture(account, grant, post):
        assert grant.credential == "fixture" and post.account == account.id
        sleep(0.1)
        metrics = {"views": 12345, "retention": [[i / 100, 1 - i / 200] for i in range(1, 101)]}
        return dict(status="verified", published_at=post.published_at, metrics=metrics)

    def refresh(stop):
        count = 0
        while True:
            assert activities.sync(run)
            count += 1
            if stop.wait(1):
                return count

    with (
        isolated_studio() as client,
        patch.object(activities, "fetch", fixture),
        ThreadPoolExecutor(1) as pool,
    ):
        response = client.post("/api/v1/niches", json={"name": "Render", "category": "Sports"})
        response.raise_for_status()
        owner = response.json()["id"]
        account = connect(owner, "synthetic")
        with db.workspace(owner), db.Session.begin() as session:
            project = Project(title="Render")
            session.add(project)
            session.flush()
            seed(session, owner, account, project.id, 128)
            session.execute(update(Publication).values(next_check=db.now()))
            run = session.scalars(select(Run.id).filter_by(state="pending")).one()

        digest = None
        writes = 0
        pairs = []
        for index in range(13):
            times = {}
            for busy in (bool(index % 2), not bool(index % 2)):
                stop = Event()
                task = pool.submit(refresh, stop) if busy else None
                try:
                    start = perf_counter()
                    output = render(src, info, edit, folder)
                    times[busy] = perf_counter() - start
                finally:
                    stop.set()
                if task:
                    writes += task.result(timeout=10)
                validate(output, info, edit)
                with (db.DATA / output["video"]).open("rb") as video:
                    checksum = hashlib.file_digest(video, "sha256").hexdigest()
                digest = digest or checksum
                assert checksum == digest
            if index:
                pairs.append((times[False], times[True]))
            print(
                "render pair",
                index,
                "idle / sync s",
                round(times[False], 4),
                round(times[True], 4),
                flush=True,
            )
        with db.workspace(owner), db.Session() as session:
            rows = session.scalar(
                select(func.count())
                .select_from(Observation)
                .where(Observation.metrics["views"].as_integer() == 12345)
            )
        assert rows == writes
        idle, busy = [median(values) for values in zip(*pairs)]
        print(
            "Fixed cut",
            edit["start"],
            edit["end"],
            "12 warm pairs, median idle / sync s",
            round(idle, 4),
            round(busy, 4),
            "median ratio change %",
            round((busy / idle - 1) * 100, 2),
            "median paired change %",
            round(median((b / a - 1) * 100 for a, b in pairs), 2),
            "mock observations incl warmup",
            writes,
            "identical outputs",
            digest,
        )


def benchmark(folder):
    print(
        platform.platform(),
        psutil.cpu_count(),
        "logical CPUs",
        psutil.virtual_memory().total,
        "bytes RAM",
    )
    if platform.system() == "Darwin":
        print(
            subprocess.check_output(["sysctl", "-n", "machdep.cpu.brand_string"], text=True).strip()
        )
    src = folder / "pattern.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=s=1280x720:r=30:d=120",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=48000:cl=mono:d=120",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-threads",
            "4",
            "-crf",
            "28",
            "-c:a",
            "aac",
            src,
        ],
        check=True,
    )
    info = probe(src)
    print("testsrc2 720p 30 fps silent AAC", info["duration"], "s", src.stat().st_size, "bytes")
    start = perf_counter()
    data = signals(src, info, folder, lambda _: None)
    frames = json.loads((db.DATA / data["file"]).read_text())
    print("uncached signal extraction s", round(perf_counter() - start, 3), "frames", len(frames))
    assert len(frames) == 120
    cues = [dict(start=i * 15, end=i * 15 + 11, text=line) for i, line in enumerate(LINES)]
    rules = lookup() if os.getenv("STUDIO_TEST_POSTGRES") else {False: [], True: ["action"]}

    def select(enabled):
        opts = dict(
            genre="Commentary",
            length=11,
            limit=3,
            brief={"category": "Sports"},
            personalize=enabled,
            creatorRules=rules[enabled],
        )
        return rank(frames, cues, info["duration"], opts)

    results = compare("rank, cached signals and subtitles, no embeddings", select)
    assert results[False][0]["start"] != results[True][0]["start"]
    for enabled, clips in results.items():
        assert len(clips) == 3
        print(
            "enabled",
            enabled,
            "top three (start, score)",
            [(c["start"], c["score"]) for c in clips],
        )
        clip = clips[0]
        edit = Edit(
            start=clip["start"], end=clip["end"], layout="fit", captions="burn", cues=cues
        ).model_dump()
        start = perf_counter()
        output = render(src, info, edit, folder)
        checked = validate(output, info, edit)
        print(
            "1080x1920 render + validation s",
            round(perf_counter() - start, 3),
            "duration",
            checked["duration"],
            "fps",
            checked["fps"],
            "review",
            checked["review"]["notes"],
        )
    if os.getenv("STUDIO_TEST_POSTGRES"):
        compare_render(src, info, edit, folder)
    print("No failures.")


if __name__ == "__main__":
    with TemporaryDirectory(dir=db.DATA) as scratch:
        benchmark(Path(scratch))
