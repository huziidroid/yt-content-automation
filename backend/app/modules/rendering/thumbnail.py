"""One clean, full-size cover from the retained footage, without burned-in subtitles."""

import logging
import re
import textwrap
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2
import numpy as np

from app.modules.captions.public import output_time, plain, source_time
from app.modules.clipping.public import headline_terms
from app.modules.media.public import DATA, ffmpeg, relative
from app.modules.reframing.speakers import mesh
from app.modules.runtime.install import FACE, MESH

from .public import picture_filter


def template(edit):
    requested = edit.get("creatorStyle", {}).get("cover", "auto")
    if requested in {"studio", "arcade", "impact"}:
        return requested
    if edit.get("genre") == "Gaming":
        return "arcade"
    if edit.get("genre") in {"Sport", "Challenge", "Comedy"}:
        return "impact"
    return "studio"


def expression(frame, face):
    """Prefer visible eyes and expressive mouths. These are pose cues, not emotion labels."""
    if not MESH.is_file():
        return 0
    x, y, w, h = map(float, face[:4])
    size = int(max(w, h) * 1.35)
    box = cv2.getRectSubPix(frame, (size, size), (x + w / 2, y + h / 2))
    rgb = cv2.resize(box, (192, 192))[:, :, ::-1].transpose(2, 0, 1)
    model = mesh()
    points, confidence = model.run(
        None, {model.get_inputs()[0].name: rgb[None].astype(np.float32) / 255}
    )
    if confidence.min() < 0:
        return 0

    def gap(i, j):
        return float(np.linalg.norm(points[0, i] - points[0, j]))

    scale = max(1, gap(10, 152))
    eyes = (gap(159, 145) + gap(386, 374)) / (2 * scale)
    mouth = gap(13, 14) / scale
    width = gap(61, 291) / scale
    return (
        min(1, mouth * 10 + max(0, width - 0.30) * 4)
        + min(0.5, eyes * 9)
        - (0.8 if eyes < 0.021 else 0)
    )


def choose_frame(preview, edit, words):
    duration = output_time(edit["end"], edit)
    terms = headline_terms(edit.get("coverText", ""))
    mentions = [at for at, w in words if terms.intersection(headline_terms(w))]
    # A later score or price can contradict an otherwise sharp cover.
    numbers = set(re.findall(r"\b\d+(?:[.,]\d+)?\b", edit.get("coverText", "")))
    exact = [at for at, w in words if w.strip("$₹£€.,!?") in numbers]
    capture = cv2.VideoCapture(str(preview))
    detector = None
    use_mesh = True
    selected = source_time(duration / 2, edit)
    peak = edit.get("peak", selected)
    action = edit.get("genre") in {"Gaming", "Challenge", "Sport", "Demonstration"}
    # The speaker may be recapping a play over a motionless lobby or loading card.
    replay = edit.get("genre") == "Gaming" and bool(exact) and not edit.get("gameRule")
    if replay and any(2 < t - peak < 9 for t in exact):
        # A bright peak just before a late score call is often the scene transition.
        peak = source_time(max(0, output_time(peak, edit) - 1.5), edit)
    best = -float("inf")
    top = False
    try:
        # Score a bounded set of frames, always in playback order.
        samples = {duration * n / 12 for n in range(1, 12)}
        samples.add(min(0.97 * duration, max(0.03 * duration, output_time(peak, edit))))
        for at in (exact or mentions)[:6]:
            target = output_time(at, edit)
            for lead in (0, 3, 6) if replay else (0,):
                samples.add(max(0, min(duration - 0.05, target - lead)))
        for elapsed in sorted(samples):
            capture.set(cv2.CAP_PROP_POS_MSEC, elapsed * 1000)
            ok, frame = capture.read()
            if not ok:
                continue
            at = source_time(elapsed, edit)
            h, w = frame.shape[:2]
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            if not 24 < gray.mean() < 236:
                continue
            edges = cv2.Canny(gray, 70, 150)
            upper = edges[h // 12 : h // 3].mean() / 255
            lower = edges[2 * h // 3 : 11 * h // 12].mean() / 255
            center = gray[h // 5 : h * 2 // 3, w // 8 : 7 * w // 8]
            score = min(1, cv2.Laplacian(center, cv2.CV_64F).var() / 250) + min(
                1, center.std() / 50
            )
            if FACE.is_file():
                if detector is None:
                    detector = cv2.FaceDetectorYN_create(str(FACE), "", (w, h), 0.8)
                _, faces = detector.detect(frame)
                if faces is not None:
                    for x, y, fw, fh in faces[:, :4]:
                        if y < h * 0.35:
                            upper += 1
                        if y + fh > h * 0.65:
                            lower += 1
                    face = max(faces, key=lambda f: f[2])
                    x, y, fw, fh = face[:4]
                    if x < 2 or x + fw > w - 2 or y < 2 or y + fh > h - 2:
                        score -= 1
                    elif fw > w * 0.09:
                        score += 0.6 if action else 1.4
                        if use_mesh:
                            try:
                                score += expression(frame, face)
                            except Exception:
                                # Native ONNX errors do not share one exception base.
                                use_mesh = False
                                logging.getLogger(__name__).warning(
                                    "Expression model unavailable", exc_info=True
                                )
                        score += 0.4 * (1 - abs((x + fw / 2) / w - 0.5))
            if exact:
                # Damage calls and commentary can follow the action by several seconds.
                # Favor a score counter at its timestamp, but avoid a blank transition.
                proximity = min(abs(at - t) for t in exact)
                score += (7 if edit.get("gameRule") else 2) / (1 + 3 * proximity)
            if replay:
                # Compare only the play area so animated captions don't imply movement.
                capture.set(cv2.CAP_PROP_POS_MSEC, max(0, elapsed - 0.4) * 1000)
                ok, prior = capture.read()
                if ok:
                    before = cv2.cvtColor(prior, cv2.COLOR_BGR2GRAY)
                    motion = cv2.absdiff(gray, before)[h // 3 : 2 * h // 3].mean()
                    if motion < 4:
                        score -= 5
            if center.std() < 22 or edges[h // 3 : h * 2 // 3].mean() < 2:
                score -= 5
            elif not exact and any(abs(t - at) < 1.5 for t in mentions):
                score += 3 if edit.get("genre") == "Demonstration" else 1.5
            if edit.get("genre") == "Demonstration":
                # Avoid filling a phone-sized cover with dense screen text.
                score -= 4 * max(upper, lower) if max(upper, lower) < 1 else 0
            score += (1.35 if action else 0.35) / (1 + abs(at - peak))
            score -= min(upper, lower)
            if score > best:
                best, selected, top = score, at, upper + 0.02 < lower
    finally:
        capture.release()
    return selected, top


def lettering(text, height, style="studio", top=False):
    words = plain(text).upper().split()
    lines = [" ".join(words)]
    if len(words) > 1 and len(text) > 10:
        split = min(
            range(1, len(words)),
            key=lambda i: abs(len(" ".join(words[:i])) - len(" ".join(words[i:]))),
        )
        lines = [" ".join(words[:split]), " ".join(words[split:])]
    if len(text) > 28 and height > 1350:
        wrapped = textwrap.wrap(
            " ".join(words),
            width=max(15, (len(text) + 2) // 3 + 2),
            break_long_words=False,
            break_on_hyphens=False,
        )
        if len(wrapped) == 3:
            lines = wrapped
    size = min(144, 1440 // max(map(len, lines)))
    color = {"studio": "54E8FF", "arcade": "80FF49", "impact": "FFFFFF"}[style]
    italic = -1 if style == "arcade" else 0
    border = 3 if style == "impact" else 1
    ink = "002533D5" if style == "impact" else "300B0712"
    align = 8 if top else 2
    lines[-1] = r"{\c&H" + color + "&}" + lines[-1]
    title = r"\N".join(lines)
    return f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: {height}
ScaledBorderAndShadow: yes
WrapStyle: 2
[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Cover,Arial Black,{size},&H00FFFFFF,&H00FFFFFF,&H{ink},&H90000000,-1,{italic},0,0,100,100,0,0,{border},7,4,{align},55,55,{round(height * 0.10)},1
[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
Dialogue: 0,0:00:00.00,0:00:05.00,Cover,,0,0,0,,{title}
"""


def thumbnail(src, edit, words):
    preview = DATA / edit["preview"]
    at, top = choose_frame(preview, edit, words)
    style = template(edit)
    poster = preview.with_name(preview.stem + "-poster.jpg")
    target = preview.with_name(preview.stem + "-cover.jpg")
    height = {"9:16": 1920, "4:5": 1350, "1:1": 1080}[edit["ratio"]]
    cover_edit = edit | {"start": at}
    if edit["layout"] in {"stage", "detail", "reaction"}:
        cover_edit.update(layout="blur", focus=[])
    vf = picture_filter(cover_edit, 1080, height) + ",setsar=1,format=yuv420p"
    with TemporaryDirectory(dir=target.parent) as folder:
        temp = Path(folder)
        if edit.get("coverText"):
            (temp / "cover.ass").write_text(
                lettering(edit["coverText"], height, style, top), encoding="utf-8"
            )
            y = "1-Y/H" if top else "Y/H"
            vf += f",geq=lum='lum(X,Y)*(1-0.82*clip(({y}-0.51)/0.4,0,1))':cb='cb(X,Y)':cr='cr(X,Y)',subtitles=cover.ass"
        image = temp / "cover.jpg"
        ffmpeg(src, "-vf", vf, "-frames:v", "1", "-q:v", "2", "-an", image, seek=at, cwd=temp)
        small = temp / "poster.jpg"
        frame = cv2.imread(str(image))
        if frame is None or not cv2.imwrite(
            str(small), cv2.resize(frame, (360, height // 3), interpolation=cv2.INTER_AREA)
        ):
            raise ValueError("Could not save thumbnail")
        small.replace(poster)
        image.replace(target)
    return dict(
        thumbnail=relative(target),
        poster=relative(poster),
        thumbnailAt=at,
        coverStyle=style,
        coverPosition="top" if top else "bottom",
    )
