from app.modules.captions.public import highlight, overlays, subtitles, typography
from app.modules.media.public import DATA, ffmpeg, probe, relative, space
from app.modules.reframing.public import crop_center


def render(src, info, edit, folder, preview=False):
    width = 360 if preview else 1080
    height = round(width * {"9:16": 16 / 9, "4:5": 5 / 4, "1:1": 1}[edit["ratio"]])
    duration = edit["end"] - edit["start"]
    space(int(duration * (250_000 if preview else 3_000_000)))
    out = folder / "clip.mp4"
    scale = f"scale={width}:{height}:force_original_aspect_ratio="
    if edit["layout"] == "stack":
        # One decode, then crop opposite sides of the frame for the two speakers.
        half = (height // 4) * 2
        vf = (
            f"scale={width}:{half}:force_original_aspect_ratio=increase:force_divisible_by=2,"
            f"split=2[left][right];[left]crop={width}:{half}:0:(ih-oh)/2[top];"
            f"[right]crop={width}:{half}:iw-ow:(ih-oh)/2[bottom];"
            f"[top][bottom]vstack,pad={width}:{height}:0:0"
        )
    elif edit["layout"] == "stage":
        lower = round(height / 6) * 2
        upper = height - lower
        x = crop_center(edit)
        vf = (
            f"split=2[person][wide];[person]scale={width}:{upper}:force_original_aspect_ratio=increase:force_divisible_by=2,"
            f"crop={width}:{upper}:clip(iw*{x}-ow/2\\,0\\,iw-ow):(ih-oh)/2,setsar=1[main];"
            f"[wide]scale={width}:{lower}:force_original_aspect_ratio=decrease:force_divisible_by=2,"
            f"pad={width}:{lower}:(ow-iw)/2:(oh-ih)/2,setsar=1[full];[main][full]vstack"
        )
    elif edit["layout"] == "blur":
        small_height = round(90 * height / width) * 2
        vf = (
            f"split=2[bg][fg];[bg]scale=180:{small_height}:force_original_aspect_ratio=increase,"
            f"crop=180:{small_height},gblur=sigma=6,eq=brightness=-0.18,scale={width}:{height}[blur];"
            f"[fg]{scale}decrease:force_divisible_by=2[front];[blur][front]overlay=(W-w)/2:(H-h)/2"
        )
    elif edit["layout"] == "fit":
        vf = f"{scale}decrease:force_divisible_by=2,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2"
    else:
        x = crop_center(edit)
        vf = f"{scale}increase:force_divisible_by=2,crop={width}:{height}:clip(iw*{x}-ow/2\\,0\\,iw-ow):(ih-oh)/2"
    vf += ",setsar=1,format=yuv420p"
    result = {"video": relative(out), "width": width, "height": height, "duration": duration}
    animated = edit["captions"] == "word" and edit.get("motion", "none") != "none"
    if edit["captions"] != "off" and not animated:
        # Burn overlays in source time before removing frames. Only sidecars need remapping.
        srt = (
            highlight(edit)
            if edit["captions"] == "word"
            else subtitles(edit if edit["captions"] == "srt" else edit | {"cuts": []})
        )
        if not srt:
            raise ValueError("Add a caption within your trim or turn subtitles off.")
        path = folder / "captions.srt"
        path.write_text(srt, encoding="utf-8")
        if edit["captions"] == "srt":
            result["subtitles"] = relative(path)
        else:
            align = {"top": 8, "middle": 5, "bottom": 2}[edit["position"]]
            color = {"white": "FFFFFF", "yellow": "00FFFF", "cyan": "FFFF00"}[edit["color"]]
            font, border = typography(edit)
            style = f"Fontname={font},BorderStyle={border},OutlineColour=&H00191313,Fontsize={edit['size']},PrimaryColour=&H00{color},Bold=1,Alignment={align},MarginV=24,Outline=1"
            vf += f",subtitles=captions.srt:force_style='{style}'"
    if animated or edit.get("headline", "").strip():
        (folder / "overlay.ass").write_text(overlays(edit, width, height), encoding="utf-8")
        vf += ",subtitles=overlay.ass"
    audio_filters = ""
    if edit.get("cuts"):
        spans = [(cut["start"] - edit["start"], cut["end"] - edit["start"]) for cut in edit["cuts"]]
        keep = "+".join(f"gte(t,{a})*lt(t,{b})" for a, b in spans)
        offset = "+".join(f"gte(T,{b})*{b - a}" for a, b in spans)
        vf += f",trim=duration={duration},select='not({keep})',setpts='PTS-({offset})/TB'"
        audio_filters = (
            f"aresample=48000,asetnsamples=n=48:p=0,aselect='not({keep})',asetpts=N/SR/TB,"
        )
        duration -= sum(b - a for a, b in spans)
        result["duration"] = duration
    args = [
        "-t",
        str(duration),
        "-map",
        "0:v:0",
        "-vf",
        vf,
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "24" if preview else "18",
        "-threads",
        "4",
    ]
    if info["audio"] and edit["volume"]:
        args += [
            "-map",
            "0:a:0",
            "-af",
            f"{audio_filters}volume={edit['volume'] / 100},apad",
            "-c:a",
            "aac",
            "-b:a",
            "160k",
        ]
    else:
        args += ["-an"]
    ffmpeg(
        src,
        *args,
        "-map_metadata",
        "-1",
        "-map_metadata:s",
        "-1",
        "-map_chapters",
        "-1",
        "-movflags",
        "+faststart",
        out,
        cwd=folder,
        seek=edit["start"],
    )
    return result


def validate(result, info, edit):
    path = DATA / result["video"]
    meta = probe(path)
    if any(meta[k] != result[k] for k in ("width", "height")) or meta["video"] != "h264":
        raise ValueError("Output dimensions or codec differ from the selected preset.")
    if bool(info["audio"] and edit["volume"]) != bool(meta["audio"]):
        raise ValueError("Audio track mismatch")
    if abs(result["duration"] - meta["duration"]) > 1 / max(meta["fps"], 1) + 0.002:
        raise ValueError("Export length differs from the selected range.")
    if meta["audio"] and (
        abs(meta["audioStart"] - meta["videoStart"]) > 0.06
        or abs(meta["audioDuration"] - meta["duration"]) > 0.09
    ):
        raise ValueError("Audio and video lengths differ.")
    ffmpeg(path, "-xerror", "-f", "null", "-")
    return result | {"bytes": path.stat().st_size, "fps": meta["fps"], "audio": meta["audio"]}
