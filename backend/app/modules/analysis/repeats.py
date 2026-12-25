"""Recognize a recording made almost entirely of copies of the same short excerpt."""

import numpy as np

HZ = 20


def envelope(samples):
    size = 8000 // HZ
    blocks = samples[: len(samples) // size * size].reshape(-1, size)
    return np.log(0.00001 + (blocks**2).mean(axis=1))


def loop_length(thumbnails, energy):
    # Compare the opening and every repeat. A repeated intro or static podcast backdrop is insufficient.
    n = len(thumbnails)
    if n < 30:
        return None
    images = np.asarray(thumbnails, dtype=np.float32).reshape(n, -1)
    if np.abs(np.diff(images, axis=0)).mean() < 1.0:
        return None
    audio = np.concatenate(energy) if energy else np.array([])
    candidates = []
    if len(audio) > HZ * 25 and np.std(audio) > 0.3:
        # Search up to ten minutes for a second copy of the first twelve seconds.
        sample = audio[: HZ * 12]
        prefix = sample - sample.mean()
        if np.std(prefix) < 0.25:
            return None
        window = audio[: HZ * 612]
        total = np.r_[0, np.cumsum(window, dtype=float)]
        squares = np.r_[0, np.cumsum(window**2, dtype=float)]
        size = len(prefix)
        variance = (squares[size:] - squares[:-size]) - (total[size:] - total[:-size]) ** 2 / size
        correlation = np.correlate(window, prefix) / np.sqrt(
            np.maximum(0.001, variance * (prefix @ prefix))
        )
        for i in np.flatnonzero(correlation > 0.83)[:100]:
            if i < HZ * 10 or i * 2 > len(audio) + HZ:
                continue
            # Check both sound and picture across the whole source at this offset.
            left, right = audio[i:], audio[:-i]
            chunks = max(1, len(left) // (10 * HZ))
            errors = np.array_split(abs(left - right), chunks)
            if np.corrcoef(left, right)[0, 1] > 0.9 and all(np.mean(err) < 0.9 for err in errors):
                candidates.append(i / HZ)
                break
    else:
        # A silent source needs an especially close picture match.
        for i in range(10, min(601, n // 2 + 1)):
            if np.abs(images[:10] - images[i : i + 10]).mean() < 2:
                candidates.append(float(i))
    for seconds in candidates[:5]:
        # At one picture per second a fractional period can cross a shot boundary.
        # Compare the first few multiples at the closest whole-second offset.
        for multiple in range(1, 5 if len(audio) and not seconds.is_integer() else 2):
            gap = round(multiple * seconds)
            if gap > n * 0.75 or n - gap < 10:
                break
            diff = np.abs(images[gap:] - images[:-gap]).mean(axis=1)
            other = np.abs(images[gap:] - images[: n - gap][::-1]).mean(axis=1)
            if multiple == 1 and np.mean(diff) >= 0.68 * np.mean(other):
                break
            if (
                np.mean(diff) < (0.42 if len(audio) else 0.15) * np.mean(other)
                and np.mean(diff) < 14
            ):
                return seconds
    return None
