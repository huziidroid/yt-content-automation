import hashlib
import json
import math
import os
import re
from tempfile import NamedTemporaryFile

import numpy as np

from app.core.db import niche_id
from app.modules.media.public import DATA, ffmpeg, relative
from app.modules.runtime.install import MODEL, SHA, TURBO, TURBO_SHA, verified
from app.modules.runtime.local_models import HINDI

from . import hindi


def word_starts(ctx, index, offset, text):
    import _pywhispercpp as whisper

    starts = []
    for i in range(whisper.whisper_full_n_tokens(ctx, index)):
        token = whisper.whisper_full_get_token_data(ctx, index, i)
        if token.id >= whisper.whisper_token_eot(ctx) or token.t0 < 0:
            continue
        value = whisper.whisper_token_to_bytes(ctx, token.id)
        if value.strip() and (not starts or value.startswith(b" ")):
            starts.append(offset + token.t0 / 100)
    return starts if len(starts) == len(text.split()) else []


def whisper_model(lang, turbo=False):
    path_model, digest = (TURBO, TURBO_SHA) if turbo or lang in ("hi", "ur") else (MODEL, SHA)
    if not path_model.is_file() or not verified(path_model, digest):
        raise ValueError("Whisper is missing or incomplete. Run make models, then retry.")
    from pywhispercpp.model import Model

    hindi = (
        {
            "params_sampling_strategy": 1,
            "beam_search": {"beam_size": 4, "patience": -1.0},
            "initial_prompt": "नमस्ते। ये बातचीत हिंदी में है।",
            "no_context": True,
            "temperature_inc": 0.0,
        }
        if lang == "hi"
        else {}
    )
    return Model(
        str(path_model),
        **({"no_context": True, "temperature_inc": 0.0} if turbo else hindi),
        n_threads=4,
        token_timestamps=True,
        split_on_word=True,
        max_len=72 if lang in ("hi", "ur") else 36,
        language=lang,
        print_progress=False,
        print_realtime=False,
    )


def decode(model, samples, start, duration, *, translated=False):
    batch = []
    segments = model.transcribe(samples, extract_probability=True)
    for index, seg in enumerate(segments):
        a = start + seg.t0 / 100
        b = min(duration, start + seg.t1 / 100)
        text = seg.text.strip()
        if not text or b <= a or text.startswith(("[", "(")):
            continue
        conf = float(seg.probability)
        batch.append(
            dict(
                start=a,
                end=b,
                text=text,
                words=[] if translated else word_starts(model._ctx, index, start, text),
                confidence=None if translated else round(conf, 2) if math.isfinite(conf) else 0,
            )
        )
    return batch


def read_audio(src, start, seconds):
    raw = ffmpeg(
        src,
        "-vn",
        "-t",
        str(seconds),
        "-ac",
        "1",
        "-ar",
        "16000",
        "-f",
        "f32le",
        "-",
        seek=start,
        capture=True,
    )
    return np.frombuffer(raw, dtype="<f4").copy()


def speech_language(src, root, duration):
    """Keep a stable script through a recording. Sample later turns for ambiguous speech."""
    path = root / "language-v4.json"
    if path.exists():
        return json.loads(path.read_text())
    samples = read_audio(src, 0, 30)
    if samples.size < 16000 or np.max(np.abs(samples)) < 0.004:
        return "auto"
    detector = whisper_model("auto")
    (lang, prob), scores = detector.auto_detect_language(samples)
    detected = lang if lang in ("hi", "ur") and prob >= 0.75 else "auto"
    if detected == "auto" and scores["hi"] + scores["ur"] > 0.5:
        votes = [lang] if prob > 0.5 else []
        for offset in (60, 180):
            if duration < offset + 20:
                break
            follow = read_audio(src, offset, 30)
            if len(follow) >= 20 * 16000 and np.max(np.abs(follow)) > 0.004:
                (language, confidence), _ = detector.auto_detect_language(follow)
                if confidence > 0.55:
                    votes.append(language)
        for language in ("hi", "ur"):
            if votes.count(language) >= 2:
                detected = language
    save(path, detected)
    return detected


def save(path, data):
    with NamedTemporaryFile(dir=path.parent, delete=False, mode="w") as temp:
        json.dump(data, temp, ensure_ascii=False)
    os.replace(temp.name, path)


def transcribe(src, info, lang, progress, vocabulary="", *, turbo=False):
    if not info["audio"] or lang == "off":
        return {"cues": []}
    root = DATA / "analysis" / niche_id() / src.name
    root.mkdir(parents=True, exist_ok=True)
    if lang == "auto":
        lang = speech_language(src, root, info["duration"])
    use_qwen = lang == "hi" and HINDI.ready()
    digest = HINDI.digest if use_qwen else TURBO_SHA if turbo or lang in ("hi", "ur") else SHA
    version = "pauses-v7" if lang == "hi" else "words-v3"
    hints = ",".join(w.split("=", 1)[-1].strip() for w in vocabulary.split(",") if w.strip())
    if turbo:
        version = "short-en-v1"
    if use_qwen:
        version = "utterances-v2"
    if use_qwen and hints:
        version += "-" + hashlib.sha256(hints.encode()).hexdigest()[:16]
    if info.get("loopSeconds"):
        version += f"-loop-{info['loopSeconds']}"
    cache = root / f"{digest[:12]}-{lang}-{version}"
    cache.mkdir(parents=True, exist_ok=True)
    duration = info["duration"]
    model = None
    cues = []
    for start in range(0, math.ceil(duration), 120):
        path = cache / f"{start}.json"
        if path.exists():
            batch = json.loads(path.read_text())
        else:
            if model is None:
                if use_qwen:
                    os.environ["HF_HUB_OFFLINE"] = "1"
                    from mlx_audio.stt.utils import load

                    model = load(str(HINDI.folder))
                else:
                    model = whisper_model(lang, turbo)
            samples = read_audio(src, start, min(120, duration - start))
            batch = []
            split = hindi.utterances if use_qwen else hindi.chunks
            parts = split(samples) if turbo or lang in ("hi", "ur") else [(0, samples)]
            for offset, part in parts:
                if len(part) <= 1600 or np.max(np.abs(part)) <= 0.004:
                    continue
                t = start + offset
                if use_qwen:
                    rows = hindi.recognize(model, part, t, vocabulary)
                else:
                    rows = decode(model, part, t, min(duration, t + len(part) / 16000))
                for row in rows:
                    if lang == "hi" and re.search(r"(.{6,}?)\1{2,}", row["text"]):
                        continue
                    row["end"] = min(row["end"], duration)
                    if row["end"] > row["start"]:
                        batch.append(row)
                progress(min(1, (t + len(part) / 16000) / duration))
            save(path, batch)
        cues.extend(batch)
        progress(min(1, (start + 120) / duration))
    if lang == "hi":
        from .corrections import fix_lines

        cues = fix_lines(cues, vocabulary)
    return {
        "cues": cues,
        "file": relative(cache),
        "engine": "Qwen3-ASR" if use_qwen else "Whisper large v3 Turbo" if turbo else "Whisper",
        "language": lang,
    }


def english_captions(src, duration, language, progress):
    """Translate speech directly from audio. Caption timestamps follow the source."""
    from pywhispercpp.model import Model

    if not MODEL.is_file() or not verified(MODEL, SHA):
        raise ValueError("Install the local multilingual Whisper model to translate captions.")
    cache = (
        DATA / "analysis" / niche_id() / src.name / f"english-v1-{SHA[:12]}-{language}-{duration}"
    )
    cache.mkdir(parents=True, exist_ok=True)
    cues = []
    model = None
    for start in range(0, math.ceil(duration), 120):
        path = cache / f"{start}.json"
        if not path.exists():
            if model is None:
                model = Model(
                    str(MODEL),
                    n_threads=4,
                    language=language,
                    translate=True,
                    token_timestamps=False,
                    max_len=0,
                    no_context=True,
                    print_progress=False,
                    print_realtime=False,
                )
            end = min(duration, start + 120)
            batch = decode(model, read_audio(src, start, end - start), start, end, translated=True)
            save(path, batch)
        cues.extend(json.loads(path.read_text()))
        progress(min(1, (start + 120) / duration))
    if not cues:
        raise ValueError(
            "English translation found no speech. Try original captions or a corrected English SRT."
        )
    return cues
