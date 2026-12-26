"""Mac-only controlled speech probe. This is not a natural-conversation accuracy test."""

import re
import subprocess
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from app.modules.transcription import public as speech
from app.modules.transcription.corrections import fix_lines
from app.modules.transcription.hindi import recognize

LINES = [
    "मेरा नाम अक्षय कुमार है। आप सुबह कितने बजे उठते हैं?",
    "प्रधानमंत्री नरेंद्र मोदी ने गुजरात के बारे में एक कहानी सुनाई।",
    "आज हम अपने पॉडकास्ट में वीडियो एडिटिंग और गेमिंग की बात करेंगे।",
    "हमारी टीम ने आखिरी मैच कैसे जीता और उस दिन क्या हुआ?",
    "मैंने पहली बार मुंबई में एक फ़िल्म की शूटिंग देखी थी।",
    "आपने अपने करियर की पहली नौकरी के लिए इंटरव्यू कहाँ दिया था?",
]
VOCABULARY = "अक्षय कुमार, नरेंद्र मोदी, गुजरात, पॉडकास्ट, वीडियो एडिटिंग, गेमिंग, मुंबई, इंटरव्यू"


def tokens(s):
    return re.sub(r"[।?!,.]", "", s.lower()).split()


def distance(a, b):
    row = list(range(len(b) + 1))
    for i, left in enumerate(a, 1):
        new = [i]
        for j, right in enumerate(b, 1):
            new.append(min(row[j] + 1, new[-1] + 1, row[j - 1] + int(left != right)))
        row = new
    return row[-1]


def samples():
    with TemporaryDirectory() as d:
        path = Path(d) / "sample.aiff"
        for line in LINES:
            subprocess.run(["say", "-v", "Lekha", "-o", path, line], check=True)
            raw = subprocess.check_output(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-i",
                    path,
                    "-ar",
                    "16000",
                    "-ac",
                    "1",
                    "-f",
                    "f32le",
                    "-",
                ]
            )
            yield np.frombuffer(raw, "<f4").copy()


def run(audio, label, recognize_line):
    start = time.perf_counter()
    errors = 0
    for reference, samples_ in zip(LINES, audio, strict=True):
        lines = recognize_line(samples_)
        text = " ".join(c["text"] for c in lines)
        errors += distance(tokens(reference), tokens(text))
        print(label, text)
    count = sum(len(tokens(s)) for s in LINES)
    print(
        label, errors, count, round(100 * errors / count, 1), round(time.perf_counter() - start, 2)
    )


if __name__ == "__main__":
    audio = list(samples())
    print("speech seconds", sum(len(s) for s in audio) / 16000)
    model = speech.whisper_model("hi")
    run(audio, "Whisper turbo", lambda x: speech.decode(model, x, 0, len(x) / 16000))
    del model
    from mlx_audio.stt.utils import load

    model = load(str(speech.HINDI.folder))
    run(audio, "Qwen", lambda x: recognize(model, x, 0))
    run(audio, "Qwen hints", lambda x: fix_lines(recognize(model, x, 0, VOCABULARY), VOCABULARY))
