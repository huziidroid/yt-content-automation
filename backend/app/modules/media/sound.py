"""Audio checks on a local input. Keep the recording and the editor's mute independent."""

import re
import subprocess

import imageio_ffmpeg
import numpy as np

from .public import ffmpeg, probe


def health(path, info):
    if not info["audio"]:
        return "missing"
    args = [
        imageio_ffmpeg.get_ffmpeg_exe(),
        "-v",
        "error",
        "-nostdin",
        "-protocol_whitelist",
        "file",
        "-format_whitelist",
        "mov,matroska,webm,avi,ogg,mov,mp4,m4a,3gp,3g2,mj2",
        "-i",
        path,
        "-map",
        "0:a:0",
        "-ar",
        "8000",
        "-ac",
        "2",
        "-f",
        "f32le",
        "-",
    ]
    with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as process:
        while data := process.stdout.read(65536):
            if np.max(np.abs(np.frombuffer(data, "<f4"))) > 0.001:
                process.terminate()
                return "audible"
        if process.wait():
            raise ValueError("Cannot decode the audio track. Try another copy of this recording.")
    return "silent"


def youtube_url(text):
    match = re.search(
        r"https://(?:www\.)?(?:youtube\.com/watch\?v=|youtu\.be/)([\w-]{11})(?![\w-])",
        text or "",
        re.ASCII,
    )
    if match:
        return "https://www.youtube.com/watch?v=" + match[1]


def verify_recovery(original, replacement):
    """Verify identity before associating a public link with an imported file."""
    before, after = probe(original), probe(replacement)
    if health(replacement, after) != "audible":
        raise ValueError(
            "No usable original sound was available. Your silent project is unchanged."
        )
    if abs(before["duration"] - after["duration"]) > 0.25:
        raise ValueError("The recording length has changed. Your original is unchanged.")
    if (
        abs(after["audioStart"] - after["videoStart"]) > 0.15
        or abs(after["audioDuration"] - after["duration"]) > 0.35
    ):
        raise ValueError("This recording's sound and picture do not line up.")
    matches = 0
    for fraction in (0.12, 0.37, 0.63, 0.88):

        def picture(path):
            raw = ffmpeg(
                path,
                "-an",
                "-frames:v",
                "1",
                "-vf",
                "scale=48:27",
                "-pix_fmt",
                "gray",
                "-f",
                "rawvideo",
                "-",
                seek=before["duration"] * fraction,
                capture=True,
            )
            return np.frombuffer(raw, np.uint8).astype(float)

        a, b = picture(original), picture(replacement)
        if a.size == b.size == 48 * 27 and a.std() > 5 and np.mean(abs(a - b)) < 12:
            matches += 1
    if matches < 3:
        raise ValueError("These frames do not match the silent project. The original was kept.")
