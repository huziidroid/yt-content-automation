"""Run against independently transcribed, local 16 kHz mono PCM16 excerpts."""

import argparse
import json
import re
import time
import unicodedata
import wave
from pathlib import Path

import numpy as np
from hindi_speech import distance

from app.modules.transcription import public as speech
from app.modules.transcription.corrections import fix_lines
from app.modules.transcription.hindi import recognize, utterances


def tokens(text):
    text = unicodedata.normalize("NFC", text.casefold())
    return re.sub(r"[।?!,.…–—-]", " ", text).split()


def read(path):
    with wave.open(str(path)) as f:
        assert (f.getnchannels(), f.getsampwidth(), f.getframerate()) == (1, 2, 16000)
        return np.frombuffer(f.readframes(f.getnframes()), "<i2").astype("float32") / 32768


def benchmark(ref, paths):
    texts = json.loads(ref.read_text())
    samples = [read(path) for path in paths]

    def test(name, decode):
        begin = time.monotonic()
        errors = total = 0
        for clip, expected in zip(samples, texts, strict=True):
            predicted = " ".join(c["text"] for c in decode(clip))
            wrong = distance(tokens(expected), tokens(predicted))
            errors += wrong
            total += len(tokens(expected))
            print(name, wrong, predicted)
        print(
            name, errors, total, round(100 * errors / total, 1), round(time.monotonic() - begin, 2)
        )

    model = speech.whisper_model("hi")
    test("Whisper", lambda x: speech.decode(model, x, 0, len(x) / 16000))
    del model
    from mlx_audio.stt.utils import load

    model = load(str(speech.HINDI.folder))
    test("Qwen", lambda x: recognize(model, x, 0))
    test(
        "Qwen+pauses",
        lambda x: fix_lines([c for t, a in utterances(x) for c in recognize(model, a, t)], ""),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("references", type=Path)
    parser.add_argument("files", nargs="+", type=Path)
    args = parser.parse_args()
    benchmark(args.references, args.files)
