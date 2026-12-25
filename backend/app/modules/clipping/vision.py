"""Describe a bounded storyboard with the installed model. No remote media access."""

import hashlib
import os
from tempfile import NamedTemporaryFile

from app.core.db import DATA
from app.modules.runtime.local_models import VISION

QUESTION = (
    "These are three frames from one short video in time order. "
    "Describe the visible action or change in one short sentence. "
    "If nothing changes, describe the scene. Do not infer names or motives."
)


def frames_at(moment):
    start, end = moment["start"], moment["end"]
    middle = max(start + 0.6, min(moment["peak"], end - 0.6))
    return (max(start, middle - 2), middle, min(end - 0.1, middle + 2))


def describe(src, candidates, progress):
    import cv2
    from PIL import Image

    os.environ["HF_HUB_OFFLINE"] = "1"
    from mlx_vlm import generate, load
    from mlx_vlm.prompt_utils import apply_chat_template

    path = DATA / "analysis" / "storyboards"
    path.mkdir(parents=True, exist_ok=True)
    model = None
    capture = cv2.VideoCapture(str(src))
    try:
        for i, c in enumerate(candidates):
            times = frames_at(c)
            key = hashlib.sha256(
                str((src.name, src.stat().st_size, VISION.revision, QUESTION, times)).encode()
            ).hexdigest()
            cached = path / (key + ".txt")
            if not cached.exists():
                images = []
                for second in times:
                    capture.set(cv2.CAP_PROP_POS_MSEC, second * 1000)
                    ok, picture = capture.read()
                    if not ok:
                        break
                    frame = Image.fromarray(cv2.cvtColor(picture, cv2.COLOR_BGR2RGB))
                    frame.thumbnail((480, 480))
                    images.append(frame)
                if len(images) != 3:
                    c["visualWarning"] = "Could not sample this scene."
                    continue
                if model is None:
                    model, processor = load(str(VISION.folder))
                    prompt = apply_chat_template(processor, model.config, QUESTION, num_images=3)
                result = generate(
                    model,
                    processor,
                    prompt,
                    image=images,
                    max_tokens=42,
                    temperature=0,
                    verbose=False,
                )
                text = " ".join(result.text.split())[:260]
                with NamedTemporaryFile(dir=path, mode="w", delete=False) as f:
                    f.write(text)
                os.replace(f.name, cached)
            c["observation"] = cached.read_text()
            progress((i + 1) / len(candidates))
    finally:
        capture.release()
