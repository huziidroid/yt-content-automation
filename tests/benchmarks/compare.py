"""Blind the top three clips from each editor. No uploads or media processing.

Prepare with compare.py prepare INPUT OUTPUT. Each INPUT/<recording>/{studio,kixy}
contains 1.mp4, 2.mp4 and 3.mp4. Fill in OUTPUT/review/ratings.csv, then run
compare.py score OUTPUT. Use separate output directories for independent judges.
"""

import argparse
import csv
import json
import random
import shutil
from pathlib import Path
from statistics import median

CHECKS = (
    "clear_opening",
    "complete_payoff",
    "accurate_captions",
    "good_framing",
    "distinct",
)


def prepare(source, output):
    files = [
        (recording.name, editor, rank, recording / editor / f"{rank}.mp4")
        for recording in sorted(source.iterdir())
        if recording.is_dir() and not recording.name.startswith(".")
        for editor in ("studio", "kixy")
        for rank in range(1, 4)
    ]
    if not files:
        raise ValueError("Supply at least one pair of ranked exports.")
    for _, _, _, path in files:
        if not path.is_file() or not path.stat().st_size:
            raise ValueError(f"Missing or empty export {path}")
    # Preserve the order of the top three within each anonymous batch.
    rng = random.SystemRandom()
    batches = list(dict.fromkeys((r, editor) for r, editor, _, _ in files))
    rng.shuffle(batches)
    labels = {batch: i for i, batch in enumerate(batches, 1)}
    files.sort(key=lambda item: labels[item[:2]])
    output.mkdir(parents=True, exist_ok=False)
    review = output / "review"
    review.mkdir()
    key = {}
    with (review / "ratings.csv").open("w", newline="") as stream:
        table = csv.writer(stream)
        table.writerow(["clip", *CHECKS, "edit_seconds"])
        for recording, editor, rank, path in files:
            name = f"{labels[recording, editor]:04d}-{rank}.mp4"
            shutil.copyfile(path, review / name)
            key[name] = [recording, editor, rank]
            table.writerow([name] + [""] * (len(CHECKS) + 1))
    (output / "key.json").write_text(json.dumps(key, indent=2))


def score(output):
    key = json.loads((output / "key.json").read_text())
    totals = {"studio": [], "kixy": []}
    with (output / "review/ratings.csv").open(newline="") as stream:
        for row in csv.DictReader(stream):
            name = row["clip"]
            if name not in key:
                raise ValueError(f"Unexpected or duplicate clip {name}")
            _, editor, _ = key.pop(name)
            if (
                any(row[c] not in {"0", "1"} for c in CHECKS)
                or not row["edit_seconds"].isdigit()
            ):
                raise ValueError(
                    f"Rate every check 0 or 1 and enter whole seconds for {name}"
                )
            totals[editor].append(row)
    if key:
        raise ValueError("Incomplete ratings")
    for editor, rows in totals.items():
        passed = sum(all(row[c] == "1" for c in CHECKS) for row in rows)
        seconds = median(int(row["edit_seconds"]) for row in rows)
        print(
            f"{editor}  {passed}/{len(rows)} passed all checks  {seconds}s median edit"
        )
        print({c: sum(row[c] == "0" for row in rows) for c in CHECKS}, "failed checks")


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    cmd = args.add_subparsers(required=True)
    build = cmd.add_parser("prepare")
    build.add_argument("source", type=Path)
    build.add_argument("output", type=Path)
    build.set_defaults(run=prepare)
    report = cmd.add_parser("score")
    report.add_argument("output", type=Path)
    report.set_defaults(run=score)
    options = vars(args.parse_args())
    options.pop("run")(**options)
