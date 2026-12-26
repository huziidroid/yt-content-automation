from app.modules.audio.public import enabled, mix, trim_filters
from app.modules.captions.public import highlight, overlays, subtitles, typography
from app.modules.media.public import DATA, ffmpeg, probe, relative, space
from app.modules.reframing.public import crop_center


def picture_filter(edit, width, height):
    scale = f"scale={width}:{height}:force_original_aspect_ratio="
    if edit["layout"] == "slides":
        # A vertical pair of cameras beside a desktop. Leave the seam for captions.
        side = "0" if edit["x"] < 50 else "iw-ow"
        desktop = "iw-ow" if edit["x"] < 50 else "0"
        upper = round(height * 0.2) * 2
        lower = height - upper
        vf = (
            f"split=2[col][screen];[col]crop=iw/4:ih:{side}:0,split=2[a][b];"
            f"[a]crop=iw:ih/2:0:0[left];[b]crop=iw:ih/2:0:ih-oh[right];"
            f"[left][right]hstack,scale={width}:{upper}:force_original_aspect_ratio=increase:force_divisible_by=2,"
            f"crop={width}:{upper},setsar=1[hosts];"
            f"[screen]crop=iw*0.75:ih:{desktop}:0,scale={width}:{lower}:force_original_aspect_ratio=decrease:force_divisible_by=2,"
            f"pad={width}:{lower}:(ow-iw)/2:oh-ih,setsar=1[slide];[hosts][slide]vstack"
        )
    elif edit["layout"] == "reaction":
        lower = round(height * 0.20) * 2
        upper = height - lower
        side = "0" if edit["x"] < 50 else "iw-ow"
        offset = "iw*.38" if edit["x"] < 50 else "iw*.62-ow"
        vf = (
            f"split=2[game][camera];[game]scale={width}:{upper}:force_original_aspect_ratio=increase:force_divisible_by=2,"
            f"crop={width}:{upper}:{offset}:(ih-oh)/2,setsar=1[main];"
            f"[camera]crop=iw*.44:ih*.56:{side}:ih-oh,scale={width}:{lower}:force_original_aspect_ratio=increase:force_divisible_by=2,"
            f"crop={width}:{lower},setsar=1[reaction];[main][reaction]vstack"
        )
    elif edit["layout"] == "stack":
        # One decode, then crop opposite sides of the frame for the two speakers.
        half = (height // 4) * 2
        vf = (
            f"scale={width}:{half}:force_original_aspect_ratio=increase:force_divisible_by=2,"
            f"split=2[left][right];[left]crop={width}:{half}:0:(ih-oh)/2[top];"
            f"[right]crop={width}:{half}:iw-ow:(ih-oh)/2[bottom];"
            f"[top][bottom]vstack,pad={width}:{height}:0:0"
        )
    elif edit["layout"] in ("stage", "detail"):
        # The detail layout reserves the central band for captions, away from HUDs.
        detail = edit["layout"] == "detail"
        lower = round(height / 6) * 2
        upper = round(height * 0.21) * 2 if detail else height - lower
        zoom = width * 2 if detail else width
        spacer = f",pad={width}:{height - lower}:0:0:color=0x10121c" if detail else ""
        x = crop_center(edit)
        vf = (
            f"split=2[person][wide];[person]scale={zoom}:{upper}:force_original_aspect_ratio=increase:force_divisible_by=2,"
            f"crop={width}:{upper}:clip(iw*{x}-ow/2\\,0\\,iw-ow):(ih-oh)/2,setsar=1{spacer}[main];"
            f"[wide]scale={width}:{lower}:force_original_aspect_ratio=decrease:force_divisible_by=2,"
            f"pad={width}:{lower}:(ow-iw)/2:(oh-ih)/2,setsar=1[full];[main][full]vstack"
        )
    elif edit["layout"] in ("night", "action"):
        # Preserve the center of play and lift shadows without clipping bright effects.
        small = round(54 * height / width) * 2
        active = min(height, round(width * (0.61 if edit["layout"] == "night" else 0.48)) * 2)
        exposure = (
            "format=gbrp,lutrgb=r=255*(val/255)^0.58:g=255*(val/255)^0.58:b=255*(val/255)^0.58,"
            if edit["layout"] == "night"
            else ""
        )
        vf = (
            f"split=2[bg][fg];[bg]scale=108:{small}:force_original_aspect_ratio=increase,crop=108:{small},"
            f"gblur=sigma=5,eq=brightness=-0.12,scale={width}:{height},setsar=1[blur];"
            f"[fg]scale={width}:{active}:force_original_aspect_ratio=increase:force_divisible_by=2,"
            f"crop={width}:{active}:clip(iw*{crop_center(edit)}-ow/2\\,0\\,iw-ow):(ih-oh)/2,"
            f"{exposure}format=yuv420p,setsar=1[front];"
            f"[blur][front]overlay=(W-w)/2:(H-h)/2"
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
    return vf


def render(src, info, edit, folder, preview=False):
    width = 360 if preview else 1080
    height = round(width * {"9:16": 16 / 9, "4:5": 5 / 4, "1:1": 1}[edit["ratio"]])
    duration = edit["end"] - edit["start"]
    space(int(duration * (250_000 if preview else 3_000_000)))
    out = folder / "clip.mp4"
    vf = picture_filter(edit, width, height)
    if edit["layout"] == "fill" and edit.get("pushIn"):
        # A gentle six percent move over three seconds. Keep the original frame rate.
        elapsed = "t" + "".join(
            f"-clip(t-({cut['start'] - edit['start']}),0,{cut['end'] - cut['start']})"
            for cut in edit.get("cuts", [])
        )
        factor = f"1.03-0.03*cos(PI*min(({elapsed})/3,1))"
        vf += (
            f",scale=w='2*ceil(iw*({factor})/2)':h='2*ceil(ih*({factor})/2)':eval=frame,"
            f"crop={width}:{height}:(iw-ow)/2:(ih-oh)/2"
        )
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
            align = {"top": 8, "middle": 5, "bottom": 2, "lower": 2}[edit["position"]]
            color = {"white": "FFFFFF", "yellow": "00FFFF", "cyan": "FFFF00"}[edit["color"]]
            font, border = typography(edit)
            margin = 74 if edit["position"] == "lower" else 24
            style = f"Fontname={font},BorderStyle={border},OutlineColour=&H00191313,Fontsize={edit['size']},PrimaryColour=&H00{color},Bold=1,Alignment={align},MarginV={margin},Outline=1"
            vf += f",subtitles=captions.srt:force_style='{style}'"
    if animated or edit.get("headline", "").strip():
        (folder / "overlay.ass").write_text(overlays(edit, width, height), encoding="utf-8")
        vf += ",subtitles=overlay.ass"
    if edit.get("cuts"):
        spans = [(cut["start"] - edit["start"], cut["end"] - edit["start"]) for cut in edit["cuts"]]
        keep = "+".join(f"gte(t,{a})*lt(t,{b})" for a, b in spans)
        offset = "+".join(f"gte(T,{b})*{b - a}" for a, b in spans)
        vf += f",trim=duration={duration},select='not({keep})',setpts='PTS-({offset})/TB'"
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
    inputs, audio = mix(info, edit, trim_filters(edit), duration)
    ffmpeg(
        src,
        *inputs,
        *args,
        *audio,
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
    if enabled(info, edit) != bool(meta["audio"]):
        raise ValueError("Audio track mismatch")
    if abs(result["duration"] - meta["duration"]) > 1 / max(meta["fps"], 1) + 0.002:
        raise ValueError("Export length differs from the selected range.")
    if meta["audio"] and (
        abs(meta["audioStart"] - meta["videoStart"]) > 0.06
        or abs(meta["audioDuration"] - meta["duration"]) > 0.09
    ):
        raise ValueError("Audio and video lengths differ.")
    from .review import inspect_export

    review = inspect_export(path, meta, edit)
    return result | {
        "review": review,
        "bytes": path.stat().st_size,
        "fps": meta["fps"],
        "audio": meta["audio"],
    }
