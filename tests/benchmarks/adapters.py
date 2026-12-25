"""Opt-in smoke test of authorized, public spoken-word URLs. No projects or uploads.

From backend run PYTHONPATH=. .venv/bin/python ../tests/benchmarks/adapters.py URL ...
"""

import json
import sys
import tempfile
import time
from pathlib import Path

from app.modules.analysis.public import signals
from app.modules.clipping.services import rank
from app.modules.editor.schemas import Edit
from app.modules.media import links
from app.modules.media.public import DATA, probe
from app.modules.rendering.public import render, validate


def check(url):
    if links.site(url) not in {"twitch.tv", "kick.com", "dailymotion.com"}:
        raise ValueError("Supply a supported platform recording.")
    started = time.monotonic()
    with tempfile.TemporaryDirectory(dir=DATA) as root:
        directory = Path(root)
        result = links.fetch(url, directory, lambda _: None)
        path = directory / result["file"]
        info = probe(path)
        seconds = round(time.monotonic() - started, 2)
        if info["duration"] > 240:
            raise ValueError("Choose a short recording for this smoke test.")
        data = signals(path, info, directory, lambda _: None)
        frames = json.loads((DATA / data["file"]).read_text())
        opts = {"genre": "Demonstration", "ratio": "9:16", "length": 10, "limit": 1}
        moments = rank(frames, [], info["duration"], opts)
        if not moments:
            print(
                "Import passed. No visual event detected, verifying the first ten seconds."
            )
        moment = (
            moments[0] if moments else {"start": 0, "end": min(10, info["duration"])}
        )
        edit = Edit(**moment).model_dump()
        output = validate(render(path, info, edit, directory, True), info, edit)
        print(
            links.site(url),
            info["duration"],
            "s source",
            seconds,
            "s import",
            output["duration"],
            "s verified",
            output["audio"],
            round(time.monotonic() - started, 2),
            "s total",
            flush=True,
        )


if __name__ == "__main__":
    # This standalone process applies a tighter transfer cap than the studio.
    links.MAX_SIZE = 128 * 1024**2
    failed = 0
    for number, link in enumerate(sys.argv[1:], 1):
        try:
            check(link)
        except (OSError, RuntimeError, ValueError) as error:
            failed += 1
            print("Source", number, type(error).__name__, str(error)[:155], flush=True)
    sys.exit(int(bool(failed)))
