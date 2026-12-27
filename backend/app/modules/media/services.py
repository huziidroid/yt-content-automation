"""The workflow hands these functions small references. Files stay on the Mac."""

import hashlib
import json

from app.core.db import niche_id
from app.modules.editor.schemas import Edit
from app.modules.media.public import DATA, ffmpeg, probe, relative, source, space


def proxy(src, info, folder):
    space(int(info["duration"] * 550000))
    image = folder / "cover.jpg"
    ffmpeg(
        src,
        "-frames:v",
        "1",
        "-vf",
        "scale=720:-2",
        "-q:v",
        "3",
        image,
        seek=min(4, info["duration"] * 0.15),
    )
    if not image.exists():
        raise ValueError("No displayable frames.")
    playback = src
    if (
        info["video"] != "h264"
        or info["audio"] not in ("aac", None)
        or max(info["width"], info["height"]) > 1920
        or info["extension"] != ".mp4"
        or "mp4" not in info.get("container", "mp4")
    ):
        playback = folder / "playback.mp4"
        ffmpeg(
            src,
            "-map",
            "0:v:0",
            "-map",
            "0:a:0?",
            "-vf",
            "scale=1280:1280:force_original_aspect_ratio=decrease:force_divisible_by=2,format=yuv420p",
            "-c:v",
            "libx264",
            "-threads",
            "4",
            "-preset",
            "veryfast",
            "-crf",
            "23",
            "-c:a",
            "aac",
            "-map_metadata",
            "-1",
            "-map_metadata:s",
            "-1",
            "-map_chapters",
            "-1",
            "-movflags",
            "+faststart",
            playback,
        )
        probe(playback)
    return info | dict(cover=relative(image), playback=relative(playback))


def check_preview(video, duration, info):
    meta = probe(video)
    if not meta:
        return
    if abs(meta["duration"] - duration) > max(0.12, 2 / max(meta["fps"], 1)):
        raise ValueError("Preview timing differs from the edit.")
    if bool(meta["audio"]) != bool(info["audio"]):
        raise ValueError("Preview audio is missing.")
    if meta["audio"] and abs(meta["audioDuration"] - meta["duration"]) > 0.15:
        raise ValueError("Audio drift detected.")


def preview_clip(src, info, edit, target, preview):
    from app.modules.rendering.public import render

    if preview.is_file():
        duration = edit["end"] - edit["start"] - sum(c["end"] - c["start"] for c in edit["cuts"])
        try:
            check_preview(preview, duration, info)
            return
        except ValueError:
            preview.unlink()
    result = render(src, info, edit, target, True)
    video = DATA / result["video"]
    check_preview(video, result.get("duration", edit["end"] - edit["start"]), info)
    video.replace(preview)


def reviewed_preview(reviewer, src, info, edit, target, preview, moment, params):
    # A job may restart after rendering only some of its previews. Each attempt
    # publishes a small receipt last, so a crash cannot validate a partial pair.
    receipt = preview.with_suffix(".json")
    key = hashlib.sha256(json.dumps(edit, sort_keys=True).encode()).hexdigest()
    if preview.is_file() and receipt.is_file():
        try:
            prior = json.loads(receipt.read_text())
            if prior["key"] == key and prior["stamp"] == preview.stat().st_mtime_ns:
                saved = prior["moment"]
                check_preview(preview, saved["outputSeconds"], info)
                moment.update(saved)
                return
        except (ValueError, KeyError, TypeError, OSError):
            pass
    receipt.unlink(missing_ok=True)
    preview.unlink(missing_ok=True)
    preview_clip(src, info, edit, target, preview)
    inspect_preview(reviewer, src, info, edit, target, preview, moment, params)
    render_openings(src, info, edit, target, preview, moment)
    meta = target / "review.json"
    meta.write_text(json.dumps(dict(key=key, stamp=preview.stat().st_mtime_ns, moment=moment)))
    meta.replace(receipt)


def opening_span(edit, start):
    end = min(start + 3, edit["end"])
    cuts = []
    for cut in edit["cuts"]:
        if cut["end"] <= start:
            continue
        if cut["start"] <= start:
            return None
        if cut["start"] >= end:
            break
        end = min(edit["end"], end + cut["end"] - cut["start"])
        cuts.append(cut)
    if start < edit["start"] or end - start - sum(c["end"] - c["start"] for c in cuts) < 1:
        return None
    return end, cuts


def render_openings(src, info, edit, target, preview, moment):
    """Render up to three comparable cuts. Never cross an omitted interval."""
    story = moment.get("story") or {}
    for index, option in enumerate(story.get("comparison", [])[:3]):
        start = option["start"]
        span = opening_span(edit, start)
        if not span:
            option["notice"] = "This opening was removed by a pacing cut."
            continue
        end, cuts = span
        lines = [c for c in edit["cues"] if c["start"] < end and c["end"] > start]
        variant = edit | dict(
            start=start,
            end=end,
            headline=edit.get("headline", "") if start == edit["start"] else "",
            cues=lines,
            cuts=cuts,
            captions=edit["captions"] if lines else "off",
            layout=moment["layout"],
            x=moment.get("x", 50),
            focus=moment.get("focus", []),
            pushIn=moment.get("pushIn", False),
        )
        path = preview.with_stem(f"{preview.stem}-open-{index}")
        path.unlink(missing_ok=True)
        try:
            preview_clip(src, info, variant, target, path)
        except (ValueError, RuntimeError):
            path.unlink(missing_ok=True)
            option["notice"] = "Opening preview unavailable. Review the source."
            continue
        option["video"] = relative(path)
    playable = [o for o in story.get("comparison", []) if o.get("video")]
    if not any(o["start"] == story.get("recommendedStart") for o in playable):
        if playable:
            story["recommendedStart"] = playable[0]["start"]
        else:
            story.pop("recommendedStart", None)


def inspect_preview(reviewer, src, info, edit, target, preview, moment, params):
    audio, vision = bool(info.get("audio")), bool(params.get("vision"))
    report, notes, clipped = reviewer.inspect(preview, edit, audio, vision)
    if clipped and params.get("framing", "auto") == "auto":
        # Only replace the first render once the wider version passes inspection.
        change = dict(layout="blur", pushIn=False, focus=[], x=50)
        wider = target / "wide.mp4"
        try:
            preview_clip(src, info, edit | change, target, wider)
            checked, warnings, _ = reviewer.inspect(wider, edit | change, audio, vision)
        except (RuntimeError, ValueError):
            notes.append("Could not widen this crop automatically.")
        else:
            wider.replace(preview)
            moment.update(change, note="Full scene retained over a blurred background")
            report, notes = checked, warnings
            report["repair"] = "Widened a tight face crop"
    moment["inspection"] = report
    if notes:
        moment.setdefault("checks", []).extend(notes)
        moment.update(status="Review", score=min(79, moment["score"]))


def process(step, asset, params, prior, folder, progress):
    from pathlib import Path

    src = source(asset)
    info = asset.info
    if not src.exists():
        raise ValueError("Restore the missing original and retry.")
    if step == "inspect":
        from .sound import health

        metadata = probe(src)
        sound = (info or {}).get("sound") or health(src, metadata)
        return metadata | {
            "extension": Path(asset.name).suffix.lower(),
            "sound": sound,
        }
    if step == "proxy":
        return proxy(src, prior["inspect"], folder)
    if step == "signals":
        from app.modules.analysis.public import signals

        cache = DATA / "analysis" / niche_id() / asset.digest / "picture-v6"
        cache.mkdir(parents=True, exist_ok=True)
        path = cache / "signals.json"
        if path.is_file():
            cached = json.loads(path.read_text())
            return {
                "file": relative(path),
                "loopSeconds": cached[0].get("loopSeconds") if cached else None,
            }
        result = signals(src, info, folder, progress)
        (DATA / result["file"]).replace(path)
        return {"file": relative(path), "loopSeconds": result.get("loopSeconds")}
    if step == "transcript":
        from app.modules.transcription.public import english_captions, transcribe

        if info.get("sound") == "silent" and not params.get("corrected"):
            return {"cues": [], "engine": "Silent audio track"}
        if cues := params.get("corrected"):
            if cues[-1]["end"] > info["duration"]:
                raise ValueError("Check subtitle timestamps against the original recording.")
            return {"cues": cues, "engine": "Corrected subtitles"}
        period = prior.get("signals", {}).get("loopSeconds")
        if period:
            info = info | {"duration": period, "loopSeconds": period}
        translate = (
            params.get("captionLanguage") == "en" and info["audio"] and params.get("captions")
        )
        from app.modules.runtime.install import TURBO, TURBO_SHA, verified
        from app.modules.transcription.verification import (
            disagreements,
            english,
            pace,
            repair_loops,
        )

        compare = (
            params.get("quality") == "studio"
            and params["language"] in ("auto", "en")
            and params.get("brief", {}).get("category") in ("Gaming", "Technology")
        )
        share = 0.7 if translate else 1
        transcript = transcribe(
            src,
            info,
            params["language"],
            lambda n: progress(n * share * (0.4 if compare else 1)),
            params.get("vocabulary", ""),
        )
        if (
            compare
            and transcript.get("language") in ("auto", "en")
            and (params["language"] == "en" or english(transcript["cues"]))
        ):
            second = {"cues": []}
            if TURBO.is_file() and verified(TURBO, TURBO_SHA):
                second = transcribe(
                    src, info, "en", lambda n: progress(share * (0.4 + 0.6 * n)), turbo=True
                )
            from app.modules.captions.public import unreliable

            if (
                second["cues"]
                and not unreliable(second["cues"])
                and len(second["cues"]) >= len(transcript["cues"]) * 0.5
            ):
                second["cues"], second["loopAt"] = repair_loops(second["cues"], transcript["cues"])
                from app.modules.transcription.verification import bridge_sentences, vocabulary

                second["cues"] = bridge_sentences(second["cues"], transcript["cues"])
                second["cues"] = vocabulary(second["cues"], params["brief"]["category"])
                second["verifyAt"] = disagreements(second["cues"], transcript["cues"])
                transcript = second
            else:
                transcript["verificationWarning"] = (
                    "Second speech check unavailable or incomplete. Check captions against the audio."
                )
        if (
            params.get("quality") == "studio"
            and params.get("words")
            and params.get("captions")
            and not translate
            and transcript["cues"]
        ):
            from app.modules.transcription.alignment import refine

            transcript["cues"] = refine(src, transcript["cues"], info["duration"])
            if "verifyAt" in transcript:
                transcript["cues"] = pace(transcript["cues"], info["duration"])
        if params.get("captionLanguage") == "roman":
            from app.modules.transcription.roman import romanize

            transcript["speech"] = transcript["cues"]
            transcript["cues"] = romanize(transcript["cues"])
        if translate:
            transcript["speech"] = transcript["cues"]
            transcript["cues"] = english_captions(
                src,
                info["duration"],
                transcript.get("language", "auto"),
                lambda n: progress(0.7 + n * 0.3),
            )
        return transcript
    if step == "rank":
        from app.modules.clipping.services import rank

        frames = json.loads((DATA / prior["signals"]["file"]).read_text())
        period = prior["signals"].get("loopSeconds")
        duration = period or info["duration"]
        speech = prior["transcript"].get("speech", prior["transcript"]["cues"])
        if period:
            frames = frames[: int(period) + 1]
            speech = [c | {"end": min(c["end"], duration)} for c in speech if c["start"] < duration]
        options = params | {
            "sourceTitle": getattr(asset, "name", ""),
            "wide": info["width"] >= 1.55 * info["height"],
        }
        if not info["audio"]:
            options.update(editorial=False, speaker=False)
            if params["genre"] == "Interview" and not prior["transcript"]["cues"]:
                options["genre"] = "Music"
        options["semantic"] = True
        if params.get("quality") == "studio":
            options["reserve"] = 1

        def inspect_scenes(candidates):
            from app.modules.clipping.vision import describe
            from app.modules.runtime.local_models import STUDIO_VISION, VISION

            bundle = (
                STUDIO_VISION
                if params.get("quality") == "studio" and STUDIO_VISION.ready()
                else VISION
            )
            if not bundle.ready():
                raise ValueError("Install SmolVLM in Models or turn off visual analysis.")
            try:
                describe(
                    src,
                    candidates,
                    lambda fraction: progress(0.15 + 0.32 * fraction),
                    frames,
                    bundle,
                )
            except (ImportError, RuntimeError, OSError, ValueError, TypeError) as exc:
                for c in candidates:
                    if not c.get("observation"):
                        c["visualWarning"] = (
                            f"Scene description unavailable ({type(exc).__name__}). Used frame analysis."
                        )

        moments = rank(
            frames, speech, duration, options, inspect_scenes if options.get("vision") else None
        )
        if options.get("tighten") and info["audio"] and speech:
            from app.modules.clipping.pacing import suggest
            from app.modules.transcription.public import read_audio

            for moment in moments:
                a, b = moment["start"], moment["end"]
                story = moment.get("cuts", [])
                pacing = suggest(read_audio(src, a, b - a), a, b, speech)
                extra = [
                    c
                    for c in pacing
                    if all(c["end"] <= s["start"] or c["start"] >= s["end"] for s in story)
                ]
                moment["cuts"] = sorted(story + extra[: 16 - len(story)], key=lambda c: c["start"])
        if options.get("speaker") and info["audio"]:
            from app.modules.reframing.speakers import speaker_view

            for i, moment in enumerate(moments):
                if moment["layout"] == "stack" or moment["panel"]:
                    speaker_view(src, moment, frames)
                progress(0.5 + 0.5 * (i + 1) / len(moments))
        if params.get("framing", "auto") != "auto":
            for moment in moments:
                if moment["panel"] and params["framing"] in ("stage", "fill"):
                    continue
                if moment["layout"] == "stack" and params["framing"] in ("stage", "fill"):
                    moment["note"] = "Both speakers retained · uncertain speaker"
                    continue
                moment["layout"] = params["framing"]
                if params["framing"] in ("blur", "fit"):
                    moment["focus"] = []
                    moment["note"] = "Full frame retained"
                elif moment["layout"] == "stage":
                    moment["note"] = "Speaker above full scene · " + moment["note"]
                elif "Estimated speaker" not in moment["note"]:
                    moment["note"] = "Portrait crop · check framing"
        from app.modules.clipping.quality import finish

        for moment in moments:
            from app.modules.transcription.verification import retained_warnings

            moment.setdefault("checks", []).extend(retained_warnings(prior["transcript"], moment))
            finish(moment, frames, info, options)
        return {
            "moments": moments,
            "loopSeconds": period,
            "creatorStyle": params.get("creatorStyle", {}),
        }
    if step == "previews":
        from app.modules.captions.public import usable_cues

        drafts = []
        failures = []
        transcript = usable_cues(prior["transcript"]["cues"])
        cues = transcript if params.get("captions") else []
        preview_share = 0.8 if info.get("width") else 1
        moments = prior["rank"]["moments"]
        limit = min(params.get("limit", len(moments)), len(moments))
        reviewer = None
        if params.get("quality") == "studio":
            from .inspection import Reviewer

            reviewer = Reviewer()
        for index, moment in enumerate(moments):
            if len(drafts) == limit:
                break
            target = folder / str(index)
            target.mkdir()
            lines = [c for c in cues if c["end"] > moment["start"] and c["start"] < moment["end"]]
            captions = ("word" if params.get("words") else "burn") if lines else "off"
            moment["captionLanguage"] = (
                params.get("captionLanguage", "en") if "speech" in prior["transcript"] else "source"
            )
            if moment["captionLanguage"] == "en" and not lines:
                progress(preview_share * (index + 1) / len(moments))
                continue
            if (
                reviewer
                and params.get("storyMode")
                and captions == "word"
                and moment["captionLanguage"] == "source"
            ):
                from app.modules.clipping.hooks import opening_quote

                moment["headline"] = opening_quote(lines, moment)
                confidence = [
                    c["confidence"]
                    for c in lines
                    if c["start"] < moment["start"] + 3 and c.get("confidence") is not None
                ]
                if confidence and sum(confidence) / len(confidence) < 0.55:
                    moment.setdefault("checks", []).append(
                        "Low confidence in the opening words. Check captions."
                    )
                    moment.update(headline="", status="Review", score=min(79, moment["score"]))
            if (
                moment.get("strategy") in ("Technology", "Gaming")
                and params.get("framing", "auto") == "auto"
                and captions == "word"
                and moment["captionLanguage"] == "source"
                and not moment.get("headline")
            ):
                if moment.get("gameRule"):
                    moment["headline"] = moment["gameRule"]
                elif moment.get("strategy") == "Technology":
                    from app.modules.clipping.publishing import retained
                    from app.modules.clipping.strategy import demo_topic, topic_label

                    words = retained(moment, lines)
                    intro = " ".join(word for time, word in words if time < moment["start"] + 18)
                    topic = demo_topic(" ".join(word for _, word in words))
                    label = topic_label(intro) or (topic[0] if topic else None)
                    if label and len(label) <= 20:
                        moment["headline"] = label
            moment["theme"] = params.get("theme", "classic")
            moment["motion"] = params.get("motion", "none")
            if moment.get("layout") == "detail" and not lines:
                moment["layout"] = "stage"
            if (
                reviewer
                and captions == "word"
                and moment["theme"] == "spotlight"
                and moment["layout"] != "detail"
            ):
                devanagari = any(
                    "\u0900" <= char <= "\u097f" for line in lines for char in line["text"]
                )
                moment["size"] = 25 if devanagari else 22
            # Attempts live under the same job. Publish each complete preview atomically.
            preview_root = (
                folder
                if params.get("feedbackScope") or params.get("personalize")
                else folder.parent
            )
            preview = preview_root / f"preview-{index}.mp4"
            try:
                edit = Edit(
                    **moment, ratio=params["ratio"], cues=lines, captions=captions
                ).model_dump()
                if reviewer:
                    reviewed_preview(reviewer, src, info, edit, target, preview, moment, params)
                else:
                    preview_clip(src, info, edit, target, preview)
            except (RuntimeError, ValueError) as exc:
                preview.unlink(missing_ok=True)
                failures.append(str(exc))
                progress(preview_share * (index + 1) / len(moments))
                continue
            if index >= limit and failures and reviewer:
                report = moment.setdefault("inspection", {})
                report["repair"] = "Replaced a failed preview" + (
                    " · " + report["repair"] if report.get("repair") else ""
                )
            drafts.append(
                moment
                | {"ratio": params["ratio"], "preview": relative(preview), "captions": captions}
            )
            progress(preview_share * (index + 1) / len(moments))
        if failures and not drafts:
            raise ValueError(
                "No previews passed inspection. Try a continuous cut with original captions. "
                + failures[0][:160]
            )
        if moments and not drafts:
            raise ValueError("No English captions matched these moments. Try original captions.")
        if drafts and info.get("width"):
            from app.modules.clipping.publishing import enrich

            del reviewer
            enrich(
                src,
                drafts,
                transcript,
                lambda n: progress(preview_share + (1 - preview_share) * n),
                params | {"creatorStyle": prior["rank"].get("creatorStyle", {})},
            )
            if params.get("quality") == "studio":
                from .inspection import review_posts

                review_posts(drafts, transcript, params.get("vision"), src)
        return {
            "drafts": drafts,
            "skipped": limit - len(drafts),
            "loopSeconds": prior["rank"].get("loopSeconds"),
            "spoken": prior["transcript"].get("language"),
        }
    if step == "revision":
        from app.modules.rendering.public import render, validate
        from app.modules.rendering.thumbnail import thumbnail

        edit = params["edit"]
        original = params["original"]
        result = render(src, info, edit, folder, preview=True)
        checked = validate(result, info, edit)
        progress(0.85)
        # Cues (potentially an entire transcript) live only on the revision.
        updated = {k: v for k, v in edit.items() if k != "cues"}
        updated.update(
            preview=result["video"],
            outputSeconds=result["duration"],
            postNotice="The video was edited. Recheck the suggested post against the saved cut.",
            postVerdict=None,
            fastCaptions=checked["review"]["fastCaptions"],
            checks=checked["review"]["notes"],
            inspection={"frames": checked["review"]["frames"], "audio": bool(checked["audio"])},
        )
        import logging

        import cv2

        # A failed optional cover must not conceal a valid saved edit.
        updated["coverText"] = edit.get("headline", "").strip() or original.get(
            "generatedCover", original.get("coverText", "")
        )
        updated["generatedCover"] = original.get("generatedCover", original.get("coverText", ""))
        try:
            from app.modules.clipping.publishing import retained

            updated.update(thumbnail(src, original | updated, retained(edit, edit.get("cues", []))))
        except (OSError, ValueError, RuntimeError, cv2.error):
            logging.getLogger(__name__).warning("Saved preview has no cover", exc_info=True)
            updated["checks"].append("Cover unavailable. The video is ready to review.")
        return updated
    if step == "encode":
        from app.modules.rendering.public import render

        return render(src, info, params["edit"], folder)
    if step == "validate":
        from app.modules.rendering.public import validate

        result = validate(prior["encode"], info, params["edit"])
        with (DATA / result["video"]).open("rb") as f:
            result["sha256"] = hashlib.file_digest(f, "sha256").hexdigest()
        return result
    raise ValueError("Unknown processing stage")
