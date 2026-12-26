"""Refine recognizer word boundaries at short pauses, preserving the spoken text."""

import hashlib
import json

import numpy as np

from app.core.db import niche_id

from .public import DATA, read_audio, save


def align(cue, energy, offset):
    a, b = cue["start"], cue["end"]
    words = cue["text"].split()
    if not words or b - a < 0.045 * len(words):
        return cue
    lo, hi = round((a - offset) * 100), round((b - offset) * 100)
    local = energy[lo:hi]
    if len(local) < 4 or local.max() < 0.003:
        return cue
    threshold = max(0.001, float(np.percentile(local, 90)) * 0.09)
    voiced = local > threshold
    if not voiced.any():
        return cue
    starts = cue.get("words", [])
    measured = (
        len(starts) == len(words)
        and starts == sorted(set(starts))
        and a <= starts[0] <= starts[-1] < b
    )
    if not measured:
        # Interpolate by time spent speaking, so a long pause doesn't swallow a word.
        voiced_positions = np.flatnonzero(voiced)
        sustained = [p for p in voiced_positions if voiced[p : p + 5].sum() >= 3]
        if not sustained:
            return cue
        first = int(sustained[0])
        active = voiced_positions[voiced_positions >= first]
        lengths = np.cumsum([0] + [min(9, max(2, len(w))) for w in words])
        positions = active[len(active) * lengths[:-1] // lengths[-1]]
        starts = [a + int(p) / 100 for p in positions]
    onsets = np.flatnonzero(voiced & ~np.r_[False, voiced[:-1]])
    onsets = [
        int(p)
        for p in onsets
        if (p == 0 or not voiced[max(0, p - 5) : p].any()) and voiced[p : p + 5].sum() >= 3
    ]
    refined = []
    for i, t in enumerate(starts):
        following = starts[i + 1] if i + 1 < len(words) else b
        nearby = [a + p / 100 for p in onsets if abs(a + p / 100 - t) <= 0.12]
        chosen = min(nearby, key=lambda s: abs(s - t), default=t)
        if (refined and chosen - refined[-1] < 0.045) or following - chosen < 0.045:
            chosen = t
        if (refined and chosen <= refined[-1]) or chosen >= b:
            return cue
        refined.append(chosen)
    return cue | {"words": refined}


def refine(src, cues, duration):
    key = hashlib.sha256(json.dumps([duration, cues], sort_keys=True).encode()).hexdigest()
    cache = DATA / "analysis" / niche_id() / src.name / "alignment-v2"
    cache.mkdir(parents=True, exist_ok=True)
    path = cache / (key + ".json")
    if path.is_file():
        return json.loads(path.read_text())
    # One bounded audio decode per two minutes. Work on a copy of the cached transcript.
    batch = -1
    result = []
    for cue in cues:
        start = int(cue["start"] // 120) * 120
        if start != batch:
            batch = start
            audio = read_audio(src, start, min(125, duration - start))
            blocks = audio[: len(audio) // 160 * 160].reshape(-1, 160)
            energy = np.sqrt(np.mean(blocks**2, axis=1))
        if cue["end"] - batch > len(energy) / 100 + 0.02:
            result.append(cue)
        else:
            result.append(align(cue, energy, batch))
    save(path, result)
    return result
