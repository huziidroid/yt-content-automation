"""Compare local H.264 encoders with a matched 8s vertical trim of a supplied recording."""

import json, subprocess, sys, time, tempfile
from pathlib import Path
from app.modules.media.public import probe

src = Path(sys.argv[1])
with tempfile.TemporaryDirectory() as tmp:
    for encoder, args in [
        ("libx264", ["-preset", "veryfast", "-crf", "18", "-threads", "4"]),
        ("h264_videotoolbox", ["-b:v", "8M", "-allow_sw", "0"]),
    ]:
        path = Path(tmp) / (encoder + ".mp4")
        vf = "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,format=yuv420p"
        start = time.perf_counter()
        cmd = [
            "ffmpeg",
            "-v",
            "error",
            "-ss",
            "4",
            "-i",
            src,
            "-t",
            "8",
            "-vf",
            vf,
            "-c:v",
            encoder,
            *args,
            "-map_metadata",
            "-1",
            "-c:a",
            "aac",
            path,
        ]
        result = subprocess.run(cmd, capture_output=True)
        elapsed = round(time.perf_counter() - start, 3)
        if result.returncode:
            print(encoder, result.stderr.decode()[-300:])
            continue
        info = probe(path)
        print(
            json.dumps(
                dict(
                    codec=encoder,
                    seconds=elapsed,
                    bytes=path.stat().st_size,
                    duration=info["duration"],
                    fps=info["fps"],
                )
            )
        )
