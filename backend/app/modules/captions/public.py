def confidence_of(cues):
    measured = [c["confidence"] for c in cues if c.get("confidence") is not None]
    return sum(measured) / len(measured) if measured else None


def unreliable(cues):
    confidence = confidence_of(cues)
    return confidence is not None and confidence < 0.4


def usable_cues(cues):
    """Use the same non-overlapping speech intervals in previews and edits."""
    if not cues or unreliable(cues):
        return []
    result = []
    for i, cue in enumerate(cues):
        end = cue["end"]
        if i + 1 < len(cues):
            end = min(end, cues[i + 1]["start"])
        if cue["start"] < end and cue["text"].strip():
            words = cue["text"].split()
            offset = 1 if words[0] in (">>", "-", "–") else 0
            if not words[offset:]:
                continue
            clean = cue | {"end": end, "text": " ".join(words[offset:]).lstrip(">").strip()}
            if offset and cue.get("words"):
                clean["words"] = cue["words"][offset:]
            if clean["text"]:
                result.append(clean)
    return result


def stamp(seconds):
    minutes, ms = divmod(round(seconds * 1000), 60000)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{ms // 1000:02},{ms % 1000:03}"


def output_time(timestamp, edit):
    return (
        timestamp
        - edit["start"]
        - sum(max(0, min(timestamp, cut["end"]) - cut["start"]) for cut in edit.get("cuts", []))
    )


def source_time(seconds, edit):
    at = edit["start"] + seconds
    for cut in edit.get("cuts", []):
        if at >= cut["start"]:
            at += cut["end"] - cut["start"]
    return at


def subtitles(edit):
    blocks = []
    for cue in edit["cues"]:
        a = max(cue["start"], edit["start"])
        b = min(cue["end"], edit["end"])
        if a >= b or not cue["text"].strip():
            continue
        a, b = output_time(a, edit), output_time(b, edit)
        if b - a < 0.001:
            continue
        times = f"{stamp(a)} --> {stamp(b)}"
        blocks.append(f"{len(blocks) + 1}\n{times}\n{cue['text'].strip()}\n")
    return "\n".join(blocks)


def word_events(edit):
    """Use measured starts, or even spacing for manual or invalid cues."""
    safe = str.maketrans("<>{}", "‹›（）")

    for cue in edit["cues"]:
        words = cue["text"].split()
        a, b = cue["start"], cue["end"]
        if not words or b <= edit["start"] or a >= edit["end"]:
            continue
        starts = cue.get("words", [])
        if (
            len(starts) != len(words)
            or any(not a <= t < b for t in starts)
            or starts != sorted(set(starts))
        ):
            starts = [a + i * (b - a) / len(words) for i in range(len(words))]
        stops = [*starts, b]
        for i, word in enumerate(words):
            start = max(stops[i], edit["start"]) - edit["start"]
            end = min(stops[i + 1], edit["end"]) - edit["start"]
            if end - start < 0.001:
                continue
            size = {"spotlight": 1, "newsroom": 3}.get(edit.get("theme"), 5)
            if size == 5 and 6 <= len(words) <= 8:
                size = (len(words) + 1) // 2
            group = i // size * size
            line = [w.translate(safe) for w in words[group : group + size]]
            yield start, end, line, i - group


def highlight(edit):
    rows = []
    for start, end, line, index in word_events(edit):
        accent = "#50F2DB" if edit["color"] == "yellow" else "#FFDB4D"
        line[index] = f'<font color="{accent}">{line[index]}</font>'
        rows.append(f"{len(rows) + 1}\n{stamp(start)} --> {stamp(end)}\n{' '.join(line)}\n")
    return "\n".join(rows)


def ass_time(seconds):
    total = round(seconds * 100)
    minutes, cs = divmod(total, 6000)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02}:{cs // 100:02}.{cs % 100:02}"


def plain(value):
    # A pasted title or subtitle must not inject ASS control codes or new events.
    return " ".join(value.translate(str.maketrans("{" + chr(92) + "}", "（＼）")).split())


def typography(edit):
    theme = edit.get("theme", "classic")
    font = {
        "classic": "Arial",
        "impact": "Arial Black",
        "editorial": "Georgia",
        "boxed": "Helvetica Neue",
        "newsroom": "Helvetica Neue",
        "spotlight": "Arial Black",
    }[theme]
    return font, 3 if theme in ("boxed", "newsroom") else 1


def overlays(edit, width, height):
    """Render a short opening headline and spring emphasis on spoken words."""
    scale = height / 288
    color = {"white": "FFFFFF", "yellow": "00FFFF", "cyan": "FFFF00"}[edit["color"]]
    align = {"top": 8, "middle": 5, "bottom": 2, "lower": 2}[edit["position"]]
    inset = round(width * 0.05)
    margin = round(height * (0.255 if edit["position"] == "lower" else 0.08))
    # Leave the HUD and embedded credits inside the active picture unobscured.
    if edit["position"] == "lower" and height > 1.6 * width:
        if edit.get("layout") == "action":
            margin = round(height * 0.115)
        elif edit.get("layout") == "blur":
            margin = round(height * 0.19)
    outline = max(1, round(scale * (1.7 if edit.get("theme") == "spotlight" else 1)))
    font, border = typography(edit)
    title_top = align == 5 or edit.get("layout") in ("action", "blur") and align != 8
    label_band = (
        edit.get("layout") == "detail" and align == 5 and len(edit.get("headline", "")) <= 20
    )
    label_offset = 0.586 if label_band else 0.10
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
ScaledBorderAndShadow: yes
WrapStyle: 0
[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Words,{font},{edit["size"] * scale:.2f},&H00{color},&H00FFFFFF,&H00131319,&H80000000,-1,0,0,0,100,100,0,0,{border},{outline},0,{align},{inset},{inset},{margin},1
Style: Title,Arial,{13 * scale:.2f},&H00FFFFFF,&H00FFFFFF,&H281A1423,&H70000000,-1,0,0,0,100,100,0,0,3,{outline * 2},0,{8 if title_top else 5},{inset},{inset},{round(height * label_offset)},1
[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""
    events = []
    if edit["captions"] == "word" and edit.get("motion", "none") != "none":
        accent = "DBF250" if edit["color"] == "yellow" else "4DDBFF"
        for a, b, words, index in word_events(edit):
            if ass_time(a) == ass_time(b):
                continue
            words = list(map(plain, words))
            if edit.get("theme") == "spotlight":
                words = [w.upper() for w in words]
            duration = min(140, max(10, int((b - a) * 1000)))
            effect = edit["motion"]
            if effect == "reveal":
                words = words[: index + 1]
                transform = rf"\alpha&HAA&\t(0,{duration},\alpha&H00&)"
            elif effect == "pulse":
                transform = rf"\fscx92\fscy92\t(0,{duration // 2},\fscx109\fscy109)\t({duration // 2},{duration},\fscx100\fscy100)"
            else:
                transform = rf"\fscx115\fscy115\t(0,{duration},\fscx100\fscy100)"
            if edit.get("theme") == "spotlight":
                # Reserve side margins for long names and the initial pop animation.
                size = min(edit["size"] * scale, width * 0.88 / max(1, 0.84 * len(words[0])))
                transform = rf"\fs{size:.1f}" + transform
            tag = r"{\c&H" + accent + "&" + transform + "}"
            words[index] = tag + words[index] + r"{\rWords}"
            events.append(
                f"Dialogue: 0,{ass_time(a)},{ass_time(b)},Words,,0,0,0,,{' '.join(words)}"
            )
        if not events:
            raise ValueError("Add a caption within your trim or turn subtitles off.")
    title = plain(edit.get("headline", ""))
    if title:
        end = ass_time(min(3, edit["end"] - edit["start"]))
        events.append(f"Dialogue: 1,0:00:00.00,{end},Title,,0,0,0,,{title}")
    return header + "\n".join(events) + "\n"


def reading_speed(edit):
    active = []
    if edit.get("captions", "off") != "off":
        for cue in edit.get("cues", []):
            a = max(edit["start"], cue["start"])
            b = min(edit["end"], cue["end"])
            if b <= a:
                continue
            start, end = output_time(a, edit), output_time(b, edit)
            if end > start:
                active.append((start, end, len(cue["text"].split())))
    fast = sum(n >= 3 and n / (b - a) > 4.5 for a, b, n in active)
    return active, fast
