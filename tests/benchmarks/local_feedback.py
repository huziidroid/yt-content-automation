"""Local feedback rehearsal with disposable PG reports and native media rendering."""

import json
import subprocess
import sys
from pathlib import Path
from random import Random
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from pytest import MonkeyPatch

sys.path.insert(0, str(Path("tests").resolve()))
from analytics import explain
from test_analytics_isolation import isolated_studio
from test_local_feedback import clip_job, collect, read, upload_history

from app.core import db
from app.modules.analysis.public import signals
from app.modules.analytics.feedback import Example
from app.modules.clipping.preferences import apply_examples
from app.modules.clipping.quality import finish
from app.modules.clipping.services import rank
from app.modules.editor.schemas import Edit
from app.modules.media.public import probe
from app.modules.rendering.public import render, validate

PROGRAMS = [
    (
        "Gaming",
        "youtube",
        "Gaming",
        [
            "Can we escape? We saved our teammate and ran through the door just before it closed.",
            "Our captain hid behind the truck and stopped the last enemy with a single shot.",
            "The final attack pushed us across the bridge and we escaped because our team defended the gate.",
            "Who won? The final shot stopped the chase just before our truck crossed the bridge.",
            "The enemy moved behind us so we left the camp and escaped through the hills.",
            "We survived the boss fight by using the spare shield to block the final hit.",
            "Why hide? The enemy squad had the high ground and we won by waiting for sunset.",
            "Our last arrow hit the target and finally saved the camp from the attacking squad.",
        ],
    ),
    (
        "Technology",
        "instagram",
        "Demonstration",
        [
            "Why switch? The smaller laptop runs cooler because its processor can idle between frames.",
            "The second battery lasted longer because the screen automatically lowered its brightness.",
            "Our laptop finished the benchmark twice as fast after the software update.",
            "Which wins? The smaller processor finished the render first because it used less memory.",
            "The keyboard now works without a cable because the new device supports wireless pairing.",
            "Our camera recorded a sharper image because the second lens collected more light.",
            "Why upgrade? The new browser took less memory because it stopped background tabs.",
            "The computer opened the app instantly because we cached the model on the device.",
        ],
    ),
]


def run(folder, client):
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
    start = perf_counter()
    data = signals(src, info, folder, lambda _: None)
    frames = json.loads((db.DATA / data["file"]).read_text())
    print(
        "Uncached 120s 720p30 silent AAC test pattern, signal seconds",
        round(perf_counter() - start, 3),
    )
    for winning in ("Question", "Direct start"):
        for niche, provider, genre, lines in PROGRAMS:
            scenario(client, winning, niche, provider, genre, lines, frames, info, folder, src)


def scenario(client, winning, niche, provider, genre, lines, frames, info, folder, src):
    print("Simulated preference", winning)
    owner = client.post(
        "/api/v1/niches", json=dict(name=niche + " " + winning, category=niche)
    ).json()["id"]
    account = upload_history(
        owner,
        provider,
        niche + winning,
        winning=winning,
        count=12,
        genre=genre,
        setting=genre,
        length=11,
    )
    with MonkeyPatch.context() as patch:
        collect(patch, owner, account)
    job = clip_job(owner, genre=genre, length=11, limit=3)
    samples = []
    for _ in range(100):
        start = perf_counter()
        examples = read(owner, job)
        samples.append(1000 * (perf_counter() - start))
    assert examples == {genre: Example("hook", winning, 11, 11)}
    print(
        niche,
        "warm feedback read p50/p95 ms",
        round(median(samples), 3),
        round(sorted(samples)[94], 3),
    )
    if niche == "Gaming" and winning == "Question":
        explain(owner, lambda: read(owner, job))
    times = [[], []]
    moves = 0
    cases = []
    changed_pair = False
    alternatives = 0
    hits = [0, 0]
    changed_sets = 0
    for trial in range(40):
        script = Random(trial).sample(lines, len(lines))
        cues = [dict(start=i * 15, end=i * 15 + 11, text=line) for i, line in enumerate(script)]
        groups = {}
        order = {}
        for mode in [trial % 2, 1 - trial % 2]:
            start = perf_counter()
            params = job.params | {"extraGenres": [genre] if mode else [], "wide": True}
            rows = rank(frames, cues, 120, params)
            for c in rows:
                finish(c, frames, info, params)
            old = [r["start"] for r in rows[:3]]
            if mode and apply_examples(rows, examples, 3):
                assert old != [r["start"] for r in rows[:3]]
                moves += 1
            times[mode].append(1000 * (perf_counter() - start))
            groups[mode] = {r["start"] for r in rows[:3]}
            hits[mode] += sum(r["story"]["hook"] == winning for r in rows[:3])
            order[mode] = rows[:3]
            if mode:
                alternatives += int(any(r["story"]["hook"] == winning for r in rows[3:]))
        if not trial:
            cases = [(mode, order[mode][0], cues) for mode in (0, 1)]
        if not changed_pair:
            for lhs, rhs in zip(order[0], order[1], strict=True):
                if lhs["start"] != rhs["start"]:
                    cases = [(0, lhs, cues), (1, rhs, cues)]
                    changed_pair = True
                    break
        changed_sets += groups[0] != groups[1]
    print(niche, "remaining reserve with target hook", alternatives)
    print(niche, "changed sets", changed_sets, "target hooks in 120 output slots", hits)
    assert hits[1] >= hits[0]
    print(
        niche,
        "changed selections/order",
        moves,
        "/40 fixed script permutations; cached rank + checks (no embeddings), p50/p95 ms",
        [(round(median(t), 3), round(sorted(t)[37], 3)) for t in times],
    )
    for mode, clip, cues in cases:
        edit = Edit(**clip, ratio="9:16", captions="burn", cues=cues).model_dump()
        start = perf_counter()
        checked = validate(render(src, info, edit, folder), info, edit)
        print(
            niche,
            mode,
            clip["start"],
            clip["story"]["hook"],
            "render + validate s",
            round(perf_counter() - start, 3),
            checked["duration"],
            checked["review"]["notes"],
        )


if __name__ == "__main__":
    with TemporaryDirectory(dir=db.DATA) as temp, isolated_studio() as client:
        run(Path(temp), client)
