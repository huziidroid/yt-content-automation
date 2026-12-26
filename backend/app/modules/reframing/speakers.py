"""Match sustained mouth motion to speech energy. Keep both faces when unsure."""

import subprocess
from functools import lru_cache

import cv2
import numpy as np

from app.modules.media.public import ffmpeg
from app.modules.runtime.install import FACE, MESH

FPS = 8


def samples(src, start, end, fps=FPS):
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-threads",
        "3",
        "-protocol_whitelist",
        "file",
        "-ss",
        str(start),
        "-i",
        src,
        "-t",
        str(end - start),
        "-an",
        "-vf",
        f"fps={fps},scale=640:360",
        "-pix_fmt",
        "bgr24",
        "-f",
        "rawvideo",
        "-",
    ]
    size = 640 * 360 * 3
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as proc:
        i = 0
        while raw := proc.stdout.read(size):
            if len(raw) != size:
                raise ValueError("Incomplete video frame during speaker analysis.")
            yield start + i / fps, np.frombuffer(raw, np.uint8).reshape(360, 640, 3)
            i += 1
        if proc.wait():
            raise ValueError("Speaker analysis could not read the clip.")


def audio_levels(src, start, duration):
    raw = ffmpeg(
        src,
        "-vn",
        "-t",
        str(duration),
        "-ac",
        "1",
        "-ar",
        "8000",
        "-f",
        "f32le",
        "-",
        seek=start,
        capture=True,
    )
    audio = np.frombuffer(raw, dtype="<f4")
    n = 8000 // FPS
    blocks = audio[: len(audio) // n * n].reshape(-1, n)
    return np.sqrt(np.mean(blocks**2, axis=1))


@lru_cache(maxsize=1)
def mesh():
    import onnxruntime as ort

    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    return ort.InferenceSession(str(MESH), options, providers=["CPUExecutionProvider"])


def mouths(detector, image):
    _, faces = detector.detect(cv2.resize(image, (320, 180)))
    if faces is None:
        return {}
    # Track seats from left to right. Drop crowded or overlapping faces.
    seats = []
    for face in sorted(faces, key=lambda f: f[0] + f[2] / 2):
        x, y, w, h = face[:4]
        if w < 17:
            continue
        cx = x + w / 2
        if seats and cx / 3.2 - seats[-1][0] < 14:
            return {}
        size = int(max(w, h) * 2.7)
        crop = cv2.getRectSubPix(image, (size, size), (float(cx * 2), float(y * 2 + h)))
        seats.append((cx / 3.2, cv2.resize(crop, (192, 192))))
    if not 2 <= len(seats) <= 4:
        return {}
    model = mesh()
    inputs = np.stack([crop for _, crop in seats])[:, :, :, ::-1].transpose(0, 3, 1, 2)
    landmarks, presence = model.run(
        None, {model.get_inputs()[0].name: inputs.astype(np.float32) / 255}
    )
    if np.min(presence) < 0:
        return {}
    result = {}
    for side, points in enumerate(landmarks):
        # Normalized inner-lip separation and width are stable when the head turns.
        def distance(a, b):
            return float(np.linalg.norm(points[a] - points[b]))

        scale = max(1, distance(10, 152))
        opening = distance(13, 14) / scale
        width = distance(61, 291) / scale
        result[side] = (seats[side][0], opening, width)
    return result


def decisions(observations):
    # Score one-second windows every half second. Ignore low-energy or ambiguous intervals.
    votes = []
    for i in range(0, len(observations), FPS // 2):
        window = [r for r in observations[i : i + FPS] if r is not None]
        if len(window) < 4:
            continue
        seats = len(window[0][2])
        if any(
            len(r[2]) != seats or max(abs(a - b) for a, b in zip(r[3], window[0][3])) > 10
            for r in window
        ):
            continue
        scores = []
        for side in range(seats):
            motion = np.array([r[2][side] for r in window])
            level = np.array([r[1] for r in window])
            weights = np.clip(level / max(0.005, np.median(level)), 0.2, 2)
            scores.append(float(np.average(motion, weights=weights)))
        best, second = sorted(range(seats), key=scores.__getitem__, reverse=True)[:2]
        if scores[best] < 2 or scores[best] - scores[second] < max(1.1, scores[best] * 0.2):
            continue
        center = int(round(np.median([r[3][best] for r in window])))
        votes.append((window[0][0], center))
    return votes


def switches(votes, start):
    if not votes:
        return None
    # Let one short interjection pass before locking the opening shot.
    opening = [(t, x) for t, x in votes[:5] if t - start <= 3]
    first = next(
        (
            x
            for t, x in opening
            if sum(abs(x - y) < 12 and abs(t - u) <= 1.5 for u, y in opening) >= 2
        ),
        None,
    )
    if first is None:
        return None
    initial = current = first
    points = []
    for (time, x), (next_time, next_x) in zip(votes, votes[1:]):
        if (
            abs(x - current) > 13
            and abs(x - next_x) < 12
            and next_time - time <= 0.875
            and time - (points[-1]["time"] if points else start) >= 1.5
        ):
            points.append({"time": round(time, 3), "x": x})
            current = x
    if len(points) <= 16:
        return initial, points
    return None


# Rank steps run in a short-lived process. Avoid retrying broken weights per candidate.
_asd_failed = False


def omitted(moment, when):
    return any(c["start"] <= when < c["end"] for c in moment.get("cuts", []))


def speaker_view(src, moment, levels):
    global _asd_failed
    from .active import WEIGHTS, votes

    if not _asd_failed and WEIGHTS.is_file():
        start = moment["start"]
        end = moment["end"]
        try:
            estimates = votes(src, start, end)
            estimates = [v for v in estimates if not omitted(moment, v[0])]
            result = switches(estimates, start)
            if result and len(estimates) >= max(2, (end - start) * 0.35):
                x, focus = result
                moment.update(
                    panel=False,
                    trackedSpeaker=True,
                    layout="fill",
                    x=x,
                    focus=focus,
                    note=f"Estimated speaker · Light-ASD · Speaker changes: {len(focus)} · check framing",
                )
                return
        except Exception:
            _asd_failed = True
    if _asd_failed:
        moment["speakerWarning"] = "Light-ASD unavailable. Using mouth motion."
    motion_view(src, moment, levels)


def motion_view(src, moment, levels):
    if not MESH.exists():
        return
    start = moment["start"]
    duration = moment["end"] - start
    cv2.setNumThreads(2)
    detector = cv2.FaceDetectorYN_create(str(FACE), "", (320, 180), 0.75)
    energy = audio_levels(src, start, duration)
    observations = []
    previous = {}
    for i, (when, image) in enumerate(samples(src, start, moment["end"])):
        if omitted(moment, when):
            observations.append(None)
            previous = {}
            continue
        current = mouths(detector, image)
        observations.append(None)
        if (
            len(previous) == len(current) >= 2
            and i < len(energy)
            and energy[i] > 0.006
            and levels[min(int(when), len(levels) - 1)]["level"] > 0.008
            and all(abs(current[s][0] - previous[s][0]) < 7 for s in current)
        ):
            motion = []
            for s in current:
                opening = abs(current[s][1] - previous[s][1])
                width = abs(current[s][2] - previous[s][2])
                motion.append(200 * (opening + 0.35 * width))
            observations[-1] = (when, energy[i], motion, [current[s][0] for s in current])
        previous = current
    votes = decisions(observations)
    if len(votes) < max(2, duration * 0.35):
        return
    result = switches(votes, start)
    if result is None:
        return
    initial, focus = result
    moment.update(
        panel=False,
        trackedSpeaker=True,
        layout="fill",
        x=initial,
        focus=focus,
        note=f"Estimated speaker · {len(focus)} {'switch' if len(focus) == 1 else 'switches'} · check framing",
    )
