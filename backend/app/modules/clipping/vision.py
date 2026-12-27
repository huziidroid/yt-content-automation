"""Describe a bounded storyboard with the installed model. No remote media access."""

import hashlib
import json
import os
import re
import sys
from tempfile import NamedTemporaryFile

from app.core.db import DATA, niche_id
from app.modules.captions.public import source_time
from app.modules.runtime.local_models import VISION

QUESTION = (
    "These are three frames from one short video in time order. "
    "Describe the visible action or change in one short sentence. "
    "If nothing changes, describe the scene. Do not infer names or motives."
)


IMPACT_QUESTION = (
    "In the center of this game scene, what is closest to the player? Choose exactly one: "
    "HOSTILE for a monster or attacker, PASSIVE for a pet or farm animal, TERRAIN for scenery or buildings, "
    "MENU for a crafting screen, OTHER if uncertain. Output one label."
)


RESULT_QUESTION = (
    "Review the sequence of gameplay frames. Classify the most visible result after the action. "
    "Choose one label: IMPACT for a visible fight, hit, blast or defeat, REACTION for escape "
    "or a player reacting, MENU for inventory or a title, ROUTINE for walking or building, "
    "UNCLEAR for no visible result. Return only the label."
)


GAME_QUESTION = (
    "Compare these three gameplay frames in order. In one short factual sentence describe "
    "what the player does, the target, and any visible result. Describe scenery, traversal "
    "or menus plainly if that is all you see. Color or camera movement alone is not a hit."
)


PROMO = re.compile(
    r"\b(minting soon|use (?:my |promo )?code|promo code|sponsored by|link in (?:the )?description|"
    r"subscribe now|shop now|limited time offer|start (?:your )?free trial)\b",
    re.I,
)


def promo_card(image):
    return any(PROMO.search(line) for line in screen_text(image))


def screen_text(image, *, accurate=False):
    """Transient local OCR. Never persist the recognized screen text."""
    if sys.platform != "darwin":
        return []
    import cv2
    import Foundation
    import objc
    import Vision

    with objc.autorelease_pool():
        height, width = image.shape[:2]
        if width > 720 and not accurate:
            image = cv2.resize(image, (720, round(height * 720 / width)))
        encoded, jpeg = cv2.imencode(".jpg", image)
        if not encoded:
            return []
        data = Foundation.NSData.dataWithBytes_length_(jpeg.tobytes(), len(jpeg))
        opts = Foundation.NSDictionary.dictionary()
        handler = Vision.VNImageRequestHandler.alloc().initWithData_options_(data, opts)
        request = Vision.VNRecognizeTextRequest.alloc().init()
        if not accurate:
            request.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelFast)
        request.setUsesLanguageCorrection_(False)
        ok, _ = handler.performRequests_error_([request], None)
        if not ok:
            return []
        return [
            str(candidate.string())
            for line in request.results()
            for candidate in line.topCandidates_(1)
        ]


def frames_at(moment, frames=None):
    start, end = moment["start"], moment["end"]
    cuts = moment.get("cuts", [])
    if cuts or moment.get("wholeClip"):
        # Sample the joined story in playback order, skipping every omitted span.
        retained = end - start - sum(c["end"] - c["start"] for c in cuts)

        return tuple(source_time(f * retained, moment) for f in (0.15, 0.5, 0.85))
    if end - start < 1.2:
        return tuple(start + f * (end - start) for f in (0.15, 0.5, 0.85))
    middle = max(start + 0.6, min(moment["peak"], end - 0.6))
    if moment.get("impact"):
        return (max(start, middle - 1.5), middle + 0.5, min(end - 0.1, middle + 1.5))
    if frames and end - start >= 6:
        # Prefer a stable setup and a distinct outcome on opposite sides of the event.
        lo = max(start, min(middle - 1, start + (end - start) * 0.15))
        hi = min(end - 0.1, max(middle + 1, end - (end - start) * 0.15))

        def stable(t):
            samples = range(max(int(start) + 1, int(t) - 1), min(len(frames), int(end), int(t) + 2))
            return min(samples, key=lambda x: frames[x]["motion"], default=t)

        return (
            round(min(stable(lo), middle - 0.5), 3),
            middle,
            round(max(stable(hi), middle + 0.5), 3),
        )
    return (max(start, middle - 2), middle, min(end - 0.1, middle + 2))


def aftermath(peak, end):
    # Don't treat a repeated final frame as evidence for a resolution.
    span = min(9, end - 0.15 - peak)
    if span < 3:
        return ()
    step = min(2, (span - 0.6) / 3)
    return (span + peak - 2 * step, span + peak - step, span + peak)


def describe(src, candidates, progress, frames=None, bundle=VISION):
    import cv2
    from PIL import Image

    os.environ["HF_HUB_OFFLINE"] = "1"
    from mlx_vlm import generate, load
    from mlx_vlm.prompt_utils import apply_chat_template

    path = DATA / "analysis" / niche_id() / "storyboards"
    path.mkdir(parents=True, exist_ok=True)
    model = None
    capture = cv2.VideoCapture(str(src))
    try:
        for i, c in enumerate(candidates):
            times = frames_at(c, frames)
            question = GAME_QUESTION if c.get("genre") == "Gaming" else QUESTION
            if c.get("wholeClip"):
                question = QUESTION
            check_impact = c.get("genre") == "Gaming" and (
                c.get("impact") or (c.get("passage") and bundle.name.startswith("Qwen3"))
            )
            if check_impact:
                later = aftermath(c["peak"], c["end"])
                check_impact = bool(later)
                times = (*times, *later)
            version = (
                question + IMPACT_QUESTION + RESULT_QUESTION + "-distinct"
                if check_impact
                else question
            )
            key = hashlib.sha256(
                str((src.name, src.stat().st_size, bundle.revision, version, times)).encode()
            ).hexdigest()
            cached = path / (key + ".json")
            if not cached.exists():
                images = []
                promo = False
                for second in times:
                    if not capture.set(cv2.CAP_PROP_POS_MSEC, second * 1000):
                        break
                    ok, picture = capture.read()
                    if not ok:
                        break
                    promo = promo or promo_card(picture)
                    frame = Image.fromarray(cv2.cvtColor(picture, cv2.COLOR_BGR2RGB))
                    frame.thumbnail((480, 480))
                    images.append(frame)
                if len(images) != len(times):
                    c["visualWarning"] = "Could not sample this scene."
                    continue
                if model is None:
                    model, processor = load(str(bundle.folder))
                prompt = apply_chat_template(processor, model.config, question, num_images=3)
                result = generate(
                    model,
                    processor,
                    prompt,
                    image=images[:3],
                    max_tokens=42,
                    temperature=0,
                    verbose=False,
                )
                text = " ".join(result.text.split())[:260]
                record = dict(observation=text, promo=promo)
                if check_impact and len({frame.tobytes() for frame in images[3:]}) == 3:
                    # Dark HUD edges should not hide a clear central subject, or vice versa.
                    center = images[1].convert("L").resize((32, 18)).crop((8, 3, 24, 15))
                    record["darkScene"] = sum(center.histogram()[:48]) > 0.85 * 16 * 12
                    prompt = apply_chat_template(
                        processor, model.config, IMPACT_QUESTION, num_images=1
                    )
                    subject = generate(
                        model,
                        processor,
                        prompt,
                        image=[images[1]],
                        max_tokens=7,
                        temperature=0,
                        verbose=False,
                    )
                    record["peakSubject"] = (subject.text.strip().upper().split() or ["OTHER"])[
                        0
                    ].strip(".,:")
                    prompt = apply_chat_template(
                        processor, model.config, RESULT_QUESTION, num_images=4
                    )
                    response = generate(
                        model,
                        processor,
                        prompt,
                        image=[images[1], *images[3:]],
                        max_tokens=5,
                        temperature=0,
                        verbose=False,
                    )
                    label = (response.text.strip().upper().split() or ["UNCLEAR"])[0].strip(".,:")
                    record["outcome"] = (
                        label if label in {"IMPACT", "REACTION", "MENU", "ROUTINE"} else "UNCLEAR"
                    )
                    # Uniform dark end cards can look like a sudden hit to the motion detector.
                    if any(
                        sum(frame.convert("L").histogram()[:15]) > 0.92 * frame.width * frame.height
                        for frame in images[3:]
                    ):
                        record["outcome"] = "MENU"
                with NamedTemporaryFile(dir=path, mode="w", delete=False) as f:
                    json.dump(record, f)
                os.replace(f.name, cached)
            c.update(json.loads(cached.read_text()))
            c["visualModel"] = bundle.name.split("-Instruct")[0]
            progress((i + 1) / len(candidates))
    finally:
        capture.release()
