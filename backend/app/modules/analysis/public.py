"""Sample the picture once per second. Retain numbers, never the decoded frames."""

import json
import logging
import math
import subprocess

import cv2
import numpy as np

from app.modules.media.public import ffmpeg, relative
from app.modules.runtime.install import FACE

from .repeats import envelope, loop_length
from .vision import labels


def picture_detail(image):
    small = cv2.resize(image, (96, 54), interpolation=cv2.INTER_AREA)
    blue, green, red = cv2.split(small)
    excess = cv2.subtract(red, cv2.max(green, blue))
    # Count strongly red pixels. Compare to neighboring frames before using this cue.
    fraction = float(((excess > 30) & (excess > 0.55 * red)).mean())
    center = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)[7:-7, 8:-8]
    return round(fraction, 4), float(cv2.Laplacian(center, cv2.CV_32F).var()) < 20


def signals(src, info, folder, progress):
    duration = info["duration"]
    cv2.setNumThreads(2)
    width, height = 320, 180
    if info["height"] > info["width"]:
        width, height = height, width
    if not FACE.exists():
        raise ValueError("Run make models before detecting subjects.")
    detector = cv2.FaceDetectorYN_create(str(FACE), "", (width, height), 0.72)
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-threads",
        "3",
        "-protocol_whitelist",
        "file",
        "-i",
        src,
        "-an",
        "-vf",
        f"fps=1,scale={width}:{height}",
        "-pix_fmt",
        "bgr24",
        "-f",
        "rawvideo",
        "-",
    ]
    frames = []
    thumbnails = []
    energy = []
    last = None
    interval = max(3, math.ceil(duration / 240))
    vision = True
    last_sample = -interval
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as proc:
        while True:
            raw = proc.stdout.read(width * height * 3)
            if len(raw) != width * height * 3:
                break
            image = np.frombuffer(raw, dtype=np.uint8).reshape(height, width, 3)
            thumbnails.append(
                cv2.cvtColor(
                    cv2.resize(image, (12, 8), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY
                )
            )
            _, faces = detector.detect(image)
            centers = (
                []
                if faces is None
                else [round(float(x + w / 2) / width, 3) for x, y, w, h in faces[:, :4]]
            )
            motion = 0 if last is None else round(float(cv2.absdiff(image, last).mean()), 2)
            bands = (
                []
                if faces is None
                else [
                    [round(float(y / height), 2), round(float((y + h) / height), 2)]
                    for _, y, _, h in faces[:, :4]
                ]
            )
            red, soft = picture_detail(image)
            frames.append(
                dict(
                    motion=motion,
                    red=red,
                    soft=soft,
                    cut=motion > 32,
                    faces=centers,
                    bands=bands,
                    black=bool(thumbnails[-1].max() < 19),
                    level=0,
                )
            )
            index = len(frames) - 1
            if vision and (
                index - last_sample >= interval
                or (motion > 32 and index - last_sample >= max(2, interval // 2))
            ):
                try:
                    frames[-1]["labels"] = labels(image)
                except Exception:
                    logging.exception("Image labels unavailable, using motion and faces")
                    vision = False
                last_sample = index
            last = image
            if len(frames) % 30 == 0:
                progress(0.85 * len(frames) / duration)
        if proc.wait():
            raise ValueError("Could not decode video. Check the original recording.")
    if info["audio"]:
        for start in range(0, len(frames), 120):
            raw = ffmpeg(
                src,
                "-vn",
                "-t",
                "120",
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
            energy.append(envelope(audio))
            for i, frame in enumerate(frames[start : start + 120]):
                samples = audio[i * 8000 : (i + 1) * 8000]
                if samples.size:
                    frame["level"] = round(float(np.sqrt(np.mean(samples * samples))), 4)
    period = loop_length(thumbnails, energy)
    if period:
        frames[0]["loopSeconds"] = period
    path = folder / "signals.json"
    path.write_text(json.dumps(frames))
    return {"file": relative(path), "loopSeconds": period, "scenes": sum(f["cut"] for f in frames)}
