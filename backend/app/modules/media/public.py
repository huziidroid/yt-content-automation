import json
import shutil
import subprocess
from fractions import Fraction
from pathlib import Path

from app.core.db import DATA

NO_PICTURE_STREAM = "This source has no separate video-only stream. No audio was downloaded."


def relative(path):
    return str(path.relative_to(DATA))


def source(asset):
    return DATA / "originals" / asset.digest


def space(required):
    if shutil.disk_usage(DATA).free < required + 256 * 1024**2:
        raise ValueError("Insufficient storage. Free space on your media drive and retry.")


def probe(path: Path):
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-protocol_whitelist",
            "file",
            "-format_whitelist",
            "mov,matroska,webm,avi,ogg,mov,mp4,m4a,3gp,3g2,mj2",
            "-show_streams",
            "-show_format",
            "-of",
            "json",
            path,
        ],
        capture_output=True,
    )
    if result.returncode:
        raise ValueError("Cannot read this recording. Import a standalone video file.")
    info = json.loads(result.stdout)
    streams = info["streams"]
    video = next(
        (
            s
            for s in streams
            if s["codec_type"] == "video" and not s["disposition"].get("attached_pic")
        ),
        None,
    )
    duration = float(info["format"].get("duration", 0))
    if not video or duration <= 0:
        raise ValueError("No playable video stream found")
    duration = float(video.get("duration", duration))
    audio = next((s for s in streams if s["codec_type"] == "audio"), None)
    w, h = video["width"], video["height"]
    if any(side.get("rotation", 0) % 180 for side in video.get("side_data_list", [])):
        w, h = h, w
    rate = video.get("avg_frame_rate", "0/0")
    if rate == "0/0":
        rate = "30/1"
    return dict(
        width=w,
        height=h,
        duration=duration,
        fps=float(Fraction(rate)),
        rate=rate,
        container=info["format"].get("format_name", ""),
        video=video["codec_name"],
        videoStart=float(video.get("start_time", 0)),
        audioStart=float(audio.get("start_time", 0)) if audio else None,
        audio=audio["codec_name"] if audio else None,
        audioDuration=float(audio.get("duration", duration)) if audio else None,
    )


def ffmpeg(src, *args, seek=0, cwd=None, capture=False):
    import imageio_ffmpeg

    cmd = [
        imageio_ffmpeg.get_ffmpeg_exe(),
        "-v",
        "error",
        "-nostdin",
        "-y",
        "-threads",
        "4",
        "-protocol_whitelist",
        "file",
        "-format_whitelist",
        "mov,matroska,webm,avi,ogg,mov,mp4,m4a,3gp,3g2,mj2",
        "-ss",
        str(seek),
        "-i",
        src,
        *args,
    ]
    result = subprocess.run(
        cmd,
        cwd=cwd,
        stdout=subprocess.PIPE if capture else subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    if result.returncode:
        raise RuntimeError("FFmpeg failed. " + result.stderr.decode(errors="replace")[-320:])
    return result.stdout
