"""Hindi and Hinglish speech. Keep utterances short and split on quiet intervals."""

import re

import numpy as np

RATE = 16000


def chunks(samples, seconds=28):
    start = 0
    while start < len(samples):
        end = start + seconds * RATE
        if end + RATE >= len(samples):
            end = len(samples)
        else:
            # Prefer a late pause but take a clean earlier break over cutting through speech.
            earliest = start + min(12, seconds // 2) * RATE
            energy = (samples[earliest:end].reshape(-1, 160) ** 2).mean(axis=1)
            smooth = np.convolve(energy, np.ones(20) / 20, mode="valid")
            tail = max(0, len(smooth) - 380)
            quiet = tail + int(np.argmin(smooth[tail:]))
            threshold = max(1e-7, float(np.percentile(energy, 80)) * 0.0025)
            if smooth[quiet] > threshold and smooth.min() < threshold:
                quiet = int(np.argmin(smooth))
            end = earliest + (quiet + 10) * 160
        yield start / RATE, samples[start:end]
        start = end


def utterances(samples):
    """Split long Hindi turns at sustained pauses so word estimates stay close to speech."""
    for offset, part in chunks(samples):
        if len(part) < 10 * RATE:
            yield offset, part
            continue
        energy = np.sqrt(np.mean(part[: len(part) // 160 * 160].reshape(-1, 160) ** 2, axis=1))
        quiet = energy < max(0.001, 0.095 * np.percentile(energy, 95))
        edges = np.flatnonzero(np.diff(np.r_[0, quiet, 0])).reshape(-1, 2)
        start = 0
        for a, b in edges:
            if b - a < 80:
                continue
            split = int((a + b) // 2) * 160
            if split - start >= 5 * RATE and len(part) - split >= 4 * RATE:
                yield offset + start / RATE, part[start:split]
                start = split
        yield offset + start / RATE, part[start:]


def timed_lines(samples, text, offset):
    """Qwen ASR has no word timestamps. Estimate them from syllable length and voice energy."""
    words = text.strip().split()
    if not words or len(samples) < 160 or re.search(r"(.{6,}?)\1{3,}", text):
        return []
    energy = np.sqrt(np.mean(samples[: len(samples) // 160 * 160].reshape(-1, 160) ** 2, axis=1))
    level = float(np.percentile(energy, 95))
    voiced = np.flatnonzero(energy > max(0.001, level * 0.055))
    if not len(voiced):
        return []
    lo, hi = int(voiced[0]), int(voiced[-1]) + 1
    mass = np.cumsum(np.clip(energy[lo:hi] / max(level * 0.4, 0.001), 0.03, 1))
    weights = np.cumsum([0] + [max(2, min(9, len(w))) for w in words])
    boundaries = np.searchsorted(mass, weights / weights[-1] * mass[-1])
    boundaries[-1] = hi - lo
    times = [offset + (lo + int(b)) / 100 for b in boundaries]
    lines = []
    i = 0
    for j, word in enumerate(words, 1):
        if (
            j == len(words)
            or word.endswith(("।", "?", "!", ".", ","))
            or j - i >= 6
            or times[j] - times[i] >= 3
        ):
            if times[j] > times[i]:
                lines.append(
                    dict(
                        start=times[i],
                        end=times[j],
                        text=" ".join(words[i:j]),
                        words=times[i:j],
                        confidence=None,
                    )
                )
            i = j
    return lines


def recognize(model, samples, offset, vocabulary=""):
    names = [
        w.split("=", 1)[-1].strip() for w in vocabulary.split(",") if w.split("=", 1)[-1].strip()
    ]
    # Quiet context protects words at utterance edges. Align on the unpadded source.
    result = model.generate(
        np.pad(samples, RATE // 5),
        language="Hindi",
        temperature=0.0,
        max_tokens=640,
        verbose=False,
        hotwords=names or None,
    )
    return timed_lines(
        samples, result.text.replace("。", "।").replace("？", "?").replace("，", ","), offset
    )
