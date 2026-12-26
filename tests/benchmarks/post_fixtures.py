import argparse
import json
import subprocess
from pathlib import Path

from app.modules.captions.public import usable_cues
from app.modules.clipping.vision import describe
from app.modules.media.public import DATA, probe, relative
from app.modules.runtime.local_models import STUDIO_VISION
from app.modules.transcription.public import transcribe

root = DATA / "analysis" / "post-trial"
root.mkdir(exist_ok=True, parents=True)
parser = argparse.ArgumentParser(
    description="Prepare neutral three-frame proxies and local pilot cues."
)
parser.add_argument("refs", type=Path)
parser.add_argument("--pilots", type=Path)
args = parser.parse_args()
refs = args.refs
if len(list(refs.glob("*0.35.jpg"))) != 7:
    raise ValueError("Expected seven public reference samples")
inputs = []
for jpg in sorted(refs.glob("*0.35.jpg")):
    name = jpg.name[:-9]
    folder = root / name
    folder.mkdir(exist_ok=True)
    src = folder / (name + ".mp4")
    # A three-image test fixture, not a re-creation of the demo or a motion test.
    for i, t in enumerate(["0.35", "1.5", "2.9"]):
        (folder / f"{i}.jpg").write_bytes((refs / f"{name}-{t}.jpg").read_bytes())
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-framerate",
            "1",
            "-i",
            str(folder / "%d.jpg"),
            "-vf",
            "fps=10,format=yuv420p",
            src,
        ],
        check=True,
    )
    inputs.append((name, src, name.split("-")[0], "off"))
for genre, filename, lang in [
    ("Demonstration", "The-Moon-Drop", "en"),
    ("Interview", "Mera-Dance-Dekh-Lo", "hi"),
    ("Sport", "Red-or-Black", "off"),
    ("Comedy", "Pit-Pals", "off"),
]:
    if not args.pilots:
        break
    src = args.pilots / (filename + ".mp4")
    folder = root / filename
    folder.mkdir(exist_ok=True)
    proxy = folder / (filename + ".mp4")
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-i", src, "-an", "-vf", "scale=360:640,setsar=1", proxy],
        check=True,
    )
    inputs.append((filename, src, genre, lang))
records = []
for name, src, genre, lang in inputs:
    info = probe(src)
    print(name, info["duration"], flush=True)
    draft = dict(
        genre=genre,
        start=0,
        end=info["duration"],
        layout="fill",
        ratio="9:16",
        x=50,
        peak=info["duration"] / 2,
        title=genre,
        preview=relative(root / name / (name + ".mp4")),
        wholeClip=True,
    )
    cues = usable_cues(transcribe(src, info, lang, lambda n: None)["cues"])
    if not cues:
        describe(src, [draft], lambda n: None, bundle=STUDIO_VISION)
    records.append(dict(name=name, src=str(src), draft=draft, cues=cues))
    (root / "trials.json").write_text(json.dumps(records))
