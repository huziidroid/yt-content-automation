"""Compare installed models on identical local frames, without external requests."""

import argparse
import os
import time
from pathlib import Path

import cv2
from PIL import Image

from app.modules.clipping.vision import IMPACT_QUESTION
from app.modules.runtime.local_models import STUDIO_VISION, VISION


def compare(source, seconds):
    os.environ["HF_HUB_OFFLINE"] = "1"
    from mlx_vlm import generate, load
    from mlx_vlm.prompt_utils import apply_chat_template

    capture = cv2.VideoCapture(str(source.resolve(strict=True)))
    try:
        for bundle in [STUDIO_VISION, VISION]:
            model, processor = load(str(bundle.folder))
            prompt = apply_chat_template(processor, model.config, IMPACT_QUESTION, num_images=1)
            for second in seconds:
                capture.set(cv2.CAP_PROP_POS_MSEC, second * 1000 + 500)
                ok, picture = capture.read()
                if not ok:
                    raise ValueError(f"No picture at {second}s")
                frame = Image.fromarray(cv2.cvtColor(picture, cv2.COLOR_BGR2RGB))
                frame.thumbnail((480, 480))
                started = time.monotonic()
                result = generate(
                    model,
                    processor,
                    prompt,
                    image=[frame],
                    max_tokens=7,
                    temperature=0,
                    verbose=False,
                )
                print(
                    bundle.name,
                    second,
                    result.text[:55],
                    round(time.monotonic() - started, 2),
                    flush=True,
                )
            del model, processor
    finally:
        capture.release()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("seconds", nargs="+", type=int)
    args = parser.parse_args()
    compare(args.source, args.seconds)
