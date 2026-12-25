"""Suggest reversible cuts in source time. Preserve short pauses and mixed speech."""

import numpy as np

FILLERS = {"um", "umm", "uh", "uhh", "erm", "उम्", "अं", "उम्म"}


def suggest(audio, start, end, cues):
    blocks = audio[: len(audio) // 320 * 320].reshape(-1, 320)
    if not len(blocks):
        return []
    rms = np.sqrt(np.mean(blocks**2, axis=1))
    voice = float(np.percentile(rms, 90))
    if voice < 0.006:
        return []
    quiet = rms < min(0.006, voice * 0.06)
    edges = np.flatnonzero(np.diff(np.r_[False, quiet, False]))
    candidates = []
    for a, b in edges.reshape(-1, 2):
        if b - a >= 42:
            candidates.append((start + a * 0.02 + 0.16, start + b * 0.02 - 0.16, "pause"))
    for i, c in enumerate(cues):
        a, b = c["start"], c["end"]
        if not start < a < b < end or not 0.12 <= b - a <= 1:
            continue
        if c["text"].strip(" .,!?।…").casefold() not in FILLERS:
            continue
        if (i and a - cues[i - 1]["end"] < 0.12) or (
            i + 1 < len(cues) and cues[i + 1]["start"] - b < 0.12
        ):
            continue
        candidates.append((a, b, "filler"))
    budget = (end - start) * 0.25
    cuts = []
    for a, b, reason in sorted(candidates):
        if cuts and a < cuts[-1]["end"]:
            continue
        if reason == "pause":
            b = min(b, a + budget)
            if b - a < 0.3:
                continue
        if b - a > budget + 1e-6:
            continue
        cuts.append(dict(start=round(a, 3), end=round(b, 3), reason=reason))
        budget -= b - a
        if len(cuts) == 16:
            break
    return cuts
