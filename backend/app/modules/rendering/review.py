"""Screen the actual export during its decode pass. Findings are advisory."""

import os

import numpy as np

from app.modules.captions.public import output_time
from app.modules.media.public import ffmpeg
from app.modules.media.sound import health


def inspect_export(path, meta, edit):
    duration = meta["duration"]
    # Keep two frames per second near the opening, then sample a bounded storyboard.
    stride = max(0.5, duration / 30)
    select = f"isnan(prev_selected_t)+gte(t-prev_selected_t,if(lt(t,3),0.49,{stride}))+gte(t,{max(0, duration - 0.2)})*gte(t-prev_selected_t,0.15)"
    audio = ["-map", "0:a:0", "-f", "null", os.devnull] if meta["audio"] else []
    raw = ffmpeg(
        path,
        "-xerror",
        "-map",
        "0:v:0",
        "-vf",
        f"select='{select}',scale=90:160,format=gray",
        "-fps_mode",
        "passthrough",
        "-f",
        "rawvideo",
        "-",
        *audio,
        capture=True,
    )
    frames = np.frombuffer(raw, np.uint8).reshape(-1, 160, 90)
    if not len(frames):
        raise ValueError("The export has no decoded frames.")
    flags = []
    opening = frames[:6, 24:-24, 9:-9].astype(np.float32)
    if np.percentile(opening, 90) < 43:
        flags.append("Opening is very dark. Check visibility on a phone.")
    sound = health(path, meta)
    if sound == "missing":
        flags.append("No audio track in this export.")
    elif sound == "silent":
        flags.append("The exported audio track is silent.")
    static = len(opening) >= 4 and np.mean(np.abs(np.diff(opening, axis=0))) < 1.2
    if static and sound != "audible":
        flags.append("Opening has very little movement or sound.")
    if (
        len(frames) > 4
        and duration > 6
        and np.mean(np.abs(np.diff(frames[-3:].astype(float), axis=0))) < 0.7
    ):
        flags.append("Nearly static ending. Check for a freeze or end card.")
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
    if fast:
        flags.append(f"Fast captions in {fast} passage(s). Check reading time.")
    if active and active[0][0] > 3:
        flags.append("First caption appears after three seconds.")
    if active and active[-1][1] >= duration - 0.02:
        flags.append("Last caption reaches the cut. Check the final word.")
    if static and sound == "audible" and not active and not edit.get("headline"):
        flags.append("Little movement or text in the opening. Check the first spoken line.")
    return dict(frames=len(frames), sound=sound, fastCaptions=fast, notes=flags)
