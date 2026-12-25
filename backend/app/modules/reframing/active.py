"""Light-ASD inference on synchronized 25 fps face tracks and 100 Hz audio features."""

from functools import lru_cache

import cv2
import numpy as np

from app.modules.media.public import ffmpeg
from app.modules.runtime.install import FACE, MODEL

WEIGHTS = MODEL.parent / "light-asd-v1.onnx"


@lru_cache(maxsize=1)
def network():
    import onnxruntime as ort

    options = ort.SessionOptions()
    options.intra_op_num_threads = 3
    return ort.InferenceSession(str(WEIGHTS), options, providers=["CPUExecutionProvider"])


def faces(detector, image):
    _, detections = detector.detect(cv2.resize(image, (320, 180)))
    if detections is None:
        return []
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    tracks = []
    for x, y, w, h, *_ in sorted(detections, key=lambda f: f[0] + f[2] / 2):
        if w < 17:
            continue
        cx = float(2 * x + w)
        radius = float(max(w, h))
        size = round(radius * 1.4)
        # Center 112 pixels of the reference 224px face crop, shifted towards the mouth.
        patch = cv2.getRectSubPix(gray, (size, size), (cx, float(2 * y + h + 0.4 * radius)))
        tracks.append((cx / 6.4, cv2.resize(patch, (112, 112))))
    return tracks if 2 <= len(tracks) <= 4 else []


def identify(scores, centers, start):
    """Abstain when two people talk at once or the model has no confident winner."""
    for offset in (0, 12, 25, 37):
        logits = np.mean(scores[:, offset : offset + 12], axis=1)
        winner, other = np.argsort(logits)[-2:][::-1]
        if logits[winner] > 0.2 and logits[other] < 0 and logits[winner] - logits[other] > 0.7:
            yield (start + offset / 25, round(centers[winner]))


def votes(src, start, end):
    from python_speech_features import mfcc

    from .speakers import samples

    raw = ffmpeg(
        src,
        "-vn",
        "-t",
        str(end - start),
        "-ac",
        "1",
        "-ar",
        "16000",
        "-f",
        "s16le",
        "-",
        seek=start,
        capture=True,
    )
    if len(raw) < 64000:
        return []
    audio = mfcc(np.frombuffer(raw, dtype="<i2"), 16000).astype("float32")
    audio = np.pad(audio, ((0, 2), (0, 0)), mode="edge")
    detector = cv2.FaceDetectorYN_create(str(FACE), "", (320, 180), 0.75)
    result = []
    window = []
    for i, (_, image) in enumerate(samples(src, start, end, 25)):
        current = faces(detector, image)
        if not current or any(b[0] - a[0] < 14 for a, b in zip(current, current[1:])):
            window = []
            continue
        if window and (
            len(current) != len(window[0])
            or any(abs(a[0] - b[0]) > 6 for a, b in zip(current, window[0]))
        ):
            window = []
        centers = [x for x, _ in current]
        window.append(current)
        if len(window) < 50:
            continue
        offset = i - 49
        if offset * 4 + 200 <= len(audio):
            sound = audio[offset * 4 : offset * 4 + 200][None]
            scores = []
            for track in zip(*window):
                video = np.stack([patch for _, patch in track]).astype("float32")[None]
                scores.append(network().run(None, {"audio": sound, "video": video})[0])
            result.extend(identify(np.array(scores), centers, start + offset / 25))
        window = []
    return result
