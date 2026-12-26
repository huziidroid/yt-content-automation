"""Sample every automatic output, in order, without opening the editor."""

import json
import sys
from pathlib import Path

import cv2
import numpy as np


def sample(root, output):
    output.mkdir(exist_ok=True)
    for batch in sorted(root.glob("*/previews.json")):
        for i, draft in enumerate(json.loads(batch.read_text())["drafts"]):
            video = cv2.VideoCapture(str(root.parent / draft["preview"]))
            try:
                seconds = video.get(cv2.CAP_PROP_FRAME_COUNT) / video.get(cv2.CAP_PROP_FPS)
                images = []
                for t in (0.35, 1.5, 2.9, seconds / 2, seconds * 0.8, seconds - 0.35):
                    video.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
                    ok, picture = video.read()
                    if not ok:
                        raise ValueError(f"Missing frame at {t}")
                    images.append(cv2.resize(picture, (180, 320), interpolation=cv2.INTER_AREA))
                name = output / f"{batch.parent.name}-{i}.jpg"
                if not cv2.imwrite(str(name), np.hstack(images)):
                    raise OSError(name)
            finally:
                video.release()


if __name__ == "__main__":
    sample(Path(sys.argv[1]), Path(sys.argv[2]))
