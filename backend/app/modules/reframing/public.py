from statistics import median


def framing(frames, kind, start=0):
    if kind in ("Sport", "Demonstration", "Gaming"):
        return "fit", 50, "Wide view keeps the action in frame", []
    faces = [f["faces"] for f in frames if f["faces"]]
    if not faces or len(faces) < len(frames) * 0.25:
        return "fit", 50, "Wide view • check subject position", []
    if sum(max(xs) - min(xs) > 0.22 for xs in faces) > len(faces) * 0.1:
        return "fit", 50, "Multiple subjects • wide view", []
    # Ignore brief detection jitter. Move only after a cut or sustained change.
    first = round(100 * median(faces[0]))
    current = first
    focus = []
    for i, f in enumerate(frames):
        if not f["faces"]:
            continue
        x = round(100 * median(f["faces"]))
        if abs(current - x) < 9:
            continue
        following = frames[i + 1]["faces"] if i + 1 < len(frames) else []
        if f["cut"] or (following and abs(100 * median(following) - x) < 10):
            point = {"time": int(start) + i, "x": x}
            if not f["cut"] and abs(current - x) < 30:
                point["glide"] = True
            focus.append(point)
            current = x
        if len(focus) > 16:
            return "fit", 50, "Fast changes • wide view", []
    note = "Following the detected subject" if focus else "Centered on the detected subject"
    return "fill", first, note, focus


def crop_center(edit):
    """An FFmpeg expression in normalized source coordinates. All inputs are typed numbers."""
    x = edit["x"]
    changes = []
    for point in edit.get("focus", []):
        if point["time"] <= edit["start"]:
            x = point["x"]
        elif point["time"] < edit["end"]:
            changes.append(point)
    expression = str(x / 100)
    previous = x
    for point in changes:
        t = point["time"] - edit["start"]
        delta = (point["x"] - previous) / 100
        if point.get("glide"):
            expression += f"+({delta})*clip((t-{t:.3f})/0.38\\,0\\,1)"
        else:
            expression += f"+({delta})*gte(t\\,{t:.3f})"
        previous = point["x"]
    return f"({expression})"
