"""The workflow hands these functions small references. Files stay on the Mac."""

import json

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


def process(step, asset, params, prior, folder, progress):
    from pathlib import Path

    src = source(asset)
    info = asset.info
    if not src.exists():
        raise ValueError("Restore the missing original and retry.")
    if step == "inspect":
        return probe(src) | {"extension": Path(asset.name).suffix.lower()}
    if step == "proxy":
        return proxy(src, prior["inspect"], folder)
    if step == "signals":
        from app.modules.analysis.public import signals

        cache = DATA / "analysis" / asset.digest / "picture-v4"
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
        transcript = transcribe(
            src,
            info,
            params["language"],
            lambda n: progress(n * 0.7 if translate else n),
            params.get("vocabulary", ""),
        )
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
        options = params | {"wide": info["width"] >= 1.55 * info["height"]}
        if not info["audio"]:
            options.update(editorial=False, speaker=False)
            if params["genre"] == "Interview" and not prior["transcript"]["cues"]:
                options["genre"] = "Music"
        options["semantic"] = True

        def inspect_scenes(candidates):
            from app.modules.clipping.vision import describe
            from app.modules.runtime.local_models import VISION

            if not VISION.ready():
                raise ValueError("Install SmolVLM in Models or turn off visual analysis.")
            try:
                describe(src, candidates, lambda fraction: progress(0.15 + 0.32 * fraction))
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
                moment["cuts"] = suggest(read_audio(src, a, b - a), a, b, speech)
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
        return {"moments": moments, "loopSeconds": period}
    if step == "previews":
        from app.modules.captions.public import usable_cues
        from app.modules.rendering.public import render

        drafts = []
        cues = usable_cues(prior["transcript"]["cues"]) if params.get("captions") else []
        moments = prior["rank"]["moments"]
        for index, moment in enumerate(moments):
            target = folder / str(index)
            target.mkdir()
            lines = [c for c in cues if c["end"] > moment["start"] and c["start"] < moment["end"]]
            captions = ("word" if params.get("words") else "burn") if lines else "off"
            moment["captionLanguage"] = "en" if "speech" in prior["transcript"] else "source"
            if moment["captionLanguage"] == "en":
                if not lines:
                    progress((index + 1) / len(moments))
                    continue
                headline = " ".join(line["text"] for line in lines)
                moment["title"] = (
                    headline if len(headline) <= 70 else headline[:67].rsplit(" ", 1)[0] + "…"
                )
            moment["theme"] = params.get("theme", "classic")
            moment["motion"] = params.get("motion", "none")
            edit = Edit(**moment, ratio=params["ratio"], cues=lines, captions=captions).model_dump()
            # Attempts live under the same job. Publish each complete preview atomically.
            preview = folder.parent / f"preview-{index}.mp4"
            if not preview.is_file():
                result = render(src, info, edit, target, True)
                video = DATA / result["video"]
                probe(video)
                video.replace(preview)
            drafts.append(
                moment
                | {"ratio": params["ratio"], "preview": relative(preview), "captions": captions}
            )
            progress((index + 1) / len(moments))
        if moments and not drafts:
            raise ValueError("No English captions matched these moments. Try original captions.")
        return {
            "drafts": drafts,
            "skipped": len(moments) - len(drafts),
            "loopSeconds": prior["rank"].get("loopSeconds"),
            "spoken": prior["transcript"].get("language"),
        }
    if step == "encode":
        from app.modules.rendering.public import render

        return render(src, info, params["edit"], folder)
    if step == "validate":
        from app.modules.rendering.public import validate

        return validate(prior["encode"], info, params["edit"])
    raise ValueError("Unknown processing stage")
