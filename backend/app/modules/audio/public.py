"""Local audio tracks. Only opaque IDs cross the API, never file paths."""

import hashlib
import os
import re
import subprocess
import tempfile
import wave
from pathlib import Path

import imageio_ffmpeg
import numpy as np

from app.core.db import DATA

ROOT = DATA / "sound-library"
SCORE = "https://imslp.org/wiki/Prelude_and_Fugue_in_C_major,_BWV_846_(Bach,_Johann_Sebastian)"
SOURCES = {
    "bach-keys": (SCORE, 1866),
    "bach-bells": (SCORE, 1866),
    "grieg": ("https://imslp.org/wiki/Peer_Gynt_Suite_No.1,_Op.46_(Grieg,_Edvard)", 1888),
    "beethoven": ("https://imslp.org/wiki/Symphony_No.9,_Op.125_(Beethoven,_Ludwig_van)", 1867),
}
TRACKS = {
    "bach-keys": "Bach · Prelude in C · Soft keys",
    "bach-bells": "Bach · Prelude in C · Bells",
    "grieg": "Grieg · Mountain King · Suspense",
    "beethoven": "Beethoven · Ode to Joy · Uplifting",
    "sweep": "Effect · Air sweep",
}
RATE = 24000


def public_theme(key):
    if key == "grieg":
        # Peer Gynt Op. 46, IV, opening motif, 1888 manuscript. Pizzicato.
        notes = [
            (47, 1),
            (49, 1),
            (50, 1),
            (52, 1),
            (54, 1),
            (50, 1),
            (54, 2),
            (53, 1),
            (49, 1),
            (53, 2),
            (52, 1),
            (48, 1),
            (52, 2),
        ]
        step = round(RATE * 0.22)
    else:
        # Symphony 9, Schott 1867, IV, first eight bars of the D-major theme.
        notes = [(n, 2) for n in [66, 66, 67, 69, 69, 67, 66, 64, 62, 62, 64, 66]] + [
            (66, 3),
            (64, 1),
            (64, 4),
        ]
        notes += notes[:12] + [(64, 3), (62, 1), (62, 4)]
        step = round(RATE * 0.25)
    out = np.zeros(sum(length for _, length in notes) * step)
    pos = 0
    for pitch, length in notes:
        n = length * step
        t = np.arange(n) / RATE
        phase = 2 * np.pi * 440 * 2 ** ((pitch - 69) / 12) * t
        wavelet = np.sin(phase) + 0.22 * np.sin(phase * 2) + 0.09 * np.sin(phase * 3)
        envelope = (1 - np.exp(-220 * t)) * np.minimum(1, (n / RATE - t) * 24)
        out[pos : pos + n] = wavelet * envelope * np.exp(-t * (9 if key == "grieg" else 2))
        pos += n
    return out


def synthesize(key, path):
    """Bach, BWV 846, mm. 1–4. Kroll, Bach-Gesellschaft XIV, Leipzig 1866, p.1."""
    if key in {"grieg", "beethoven"}:
        samples = public_theme(key)
    elif key == "sweep":
        t = np.arange(RATE // 2) / RATE
        noise = np.random.default_rng(42).normal(size=t.size)
        samples = np.convolve(noise, np.ones(14) / 14, "same") * np.sin(2 * np.pi * t) ** 3
    else:
        chords = [
            (60, 64, 67, 72, 76),
            (60, 62, 69, 74, 77),
            (59, 62, 67, 74, 77),
            (60, 64, 67, 72, 76),
        ]
        bell = key == "bach-bells"
        step = round(RATE * 15 / (90 if bell else 72))
        samples = np.zeros(64 * step)
        for bar, pitches in enumerate(chords):
            for beat, part in enumerate([0, 1, 2, 3, 4, 2, 3, 4] * 2):
                start = (16 * bar + beat) * step
                n = min((8 if part == 0 else 7 if part == 1 else 3) * step, len(samples) - start)
                t = np.arange(n) / RATE
                phase = 2 * np.pi * 440 * 2 ** ((pitches[part] - 69) / 12) * t
                tone = np.sin(phase) + 0.28 * np.sin((2.7 if bell else 2) * phase) * np.exp(-6 * t)
                env = (1 - np.exp(-260 * t)) * np.exp(-(6 if bell else 3.5) * t)
                samples[start : start + n] += tone * env * np.minimum(1, (n / RATE - t) * 40)
    with wave.open(str(path), "wb") as file:
        file.setparams((1, 2, RATE, 0, "NONE", ""))
        file.writeframes(np.int16(samples * 12500 / max(0.001, np.max(np.abs(samples)))).tobytes())


def check_access(key):
    if key in TRACKS or not key:
        return
    from sqlalchemy import select

    from app.core.db import INBOX, Session, niche_id
    from app.modules.niches.public import SoundAccess

    if niche_id() != INBOX:
        with Session() as db:
            if not db.scalar(select(SoundAccess.id).filter_by(niche_id=niche_id(), digest=key)):
                raise ValueError("Import this audio into the current niche first.")


def track(key):
    check_access(key)
    if key not in TRACKS and not re.fullmatch("[a-f0-9]{64}", key):
        raise ValueError("Select a local audio track.")
    ROOT.mkdir(exist_ok=True)
    path = ROOT / (key + ".wav")
    if not path.is_file():
        if key not in TRACKS:
            raise ValueError("The selected audio file is missing. Import it again.")
        with tempfile.TemporaryDirectory(dir=ROOT) as folder:
            temporary = Path(folder) / "sound.wav"
            synthesize(key, temporary)
            os.replace(temporary, path)
    return path


def store_audio(source):
    """Decode only a standalone local file. Never open playlists or network protocols."""
    ROOT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT) as folder:
        path = Path(folder) / "sound.wav"
        proc = subprocess.run(
            [
                imageio_ffmpeg.get_ffmpeg_exe(),
                "-v",
                "error",
                "-nostdin",
                "-threads",
                "2",
                "-protocol_whitelist",
                "file",
                "-format_whitelist",
                "wav,aiff,mp3,flac,ogg,mov,mp4,m4a,3gp,3g2,mj2",
                "-i",
                source,
                "-map",
                "0:a:0",
                "-t",
                "601",
                "-ac",
                "2",
                "-ar",
                "44100",
                "-c:a",
                "pcm_s16le",
                path,
            ],
            capture_output=True,
            timeout=40,
        )
        if proc.returncode:
            raise ValueError("Use an audio file such as WAV, MP3, FLAC or M4A.")
        with wave.open(str(path), "rb") as wav:
            duration = wav.getnframes() / wav.getframerate()
            if not 0.1 <= duration <= 600:
                raise ValueError("Choose audio between 0.1 seconds and 10 minutes.")
        with path.open("rb") as stream:
            key = hashlib.file_digest(stream, "sha256").hexdigest()
        os.replace(path, ROOT / (key + ".wav"))
        from sqlalchemy.dialects.postgresql import insert

        from app.core.db import INBOX, Session, niche_id
        from app.modules.niches.public import SoundAccess

        if niche_id() != INBOX:
            with Session.begin() as db:
                db.execute(
                    insert(SoundAccess)
                    .values(niche_id=niche_id(), digest=key)
                    .on_conflict_do_nothing()
                )
        return key


def enabled(info, edit):
    return bool(
        (info["audio"] and edit["volume"])
        or (edit.get("bed") and edit.get("bedVolume", 20))
        or edit.get("voice")
        or edit.get("sweep")
    )


def trim_filters(edit):
    if not edit.get("cuts"):
        return ""
    keep = "+".join(
        f"gte(t,{cut['start'] - edit['start']})*lt(t,{cut['end'] - edit['start']})"
        for cut in edit["cuts"]
    )
    return f"aresample=48000,asetnsamples=n=48:p=0,aselect='not({keep})',asetpts=N/SR/TB,"


def mix(info, edit, filters, duration, preview=False):
    """Trim original sound in source time, then mix extra tracks in output time."""
    inputs, graph, foreground = [], [], []
    if info["audio"] and edit["volume"]:
        if edit.get("denoise"):
            filters += "afftdn=nr=9:nf=-42,"
        if edit.get("master"):
            filters += "highpass=f=65,acompressor=threshold=0.125:ratio=2:attack=12:release=170,loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000,"
        graph.append(
            f"[0:a:0]{filters}volume={edit['volume'] / 100},apad,atrim=duration={duration}[original]"
        )
        foreground.append("[original]")
    next_input = 1
    for label, key, gain in [
        ("voice", edit.get("voice"), 1),
        ("fx", "sweep" if edit.get("sweep") else "", 0.4),
    ]:
        if key:
            inputs.extend(["-i", track(key)])
            graph.append(f"[{next_input}:a]volume={gain},apad,atrim=duration={duration}[{label}]")
            foreground.append(f"[{label}]")
            next_input += 1
    if not enabled(info, edit):
        return [], ["-an"]
    if foreground:
        graph.append("".join(foreground) + f"amix=inputs={len(foreground)}:normalize=0[front]")
    output = "[front]"
    if edit.get("bed") and edit.get("bedVolume", 20):
        inputs.extend(["-stream_loop", "-1", "-i", track(edit["bed"])])
        graph.append(
            f"[{next_input}:a]atrim=duration={duration},volume={edit.get('bedVolume', 20) / 100},afade=t=out:st={max(0, duration - 0.4)}:d=0.4[bed]"
        )
        output = "[bed]"
        if foreground:
            if edit.get("duck", True) and ("[original]" in foreground or "[voice]" in foreground):
                graph.extend(
                    [
                        "[front]asplit=2[voicekey][main]",
                        "[bed][voicekey]sidechaincompress=threshold=0.025:ratio=6:attack=15:release=400[quiet]",
                        "[main][quiet]amix=inputs=2:duration=first:normalize=0[mix]",
                    ]
                )
            else:
                graph.append("[front][bed]amix=inputs=2:duration=first:normalize=0[mix]")
            output = "[mix]"
    graph.append(output + "alimiter=limit=0.95:level=false:latency=true,aresample=48000[outa]")
    return inputs, [
        "-filter_complex",
        ";".join(graph),
        "-map",
        "[outa]",
        "-c:a",
        "libmp3lame" if preview else "aac",
        "-b:a",
        "160k",
    ]
