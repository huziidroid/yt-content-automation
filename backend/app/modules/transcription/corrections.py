"""Conservative Hindi/Hinglish corrections. Never replace the raw transcript on disk."""

import re

FINAL = re.compile(r"(?:^|\s)(?:है|थे|थी|हैं|गया|हुआ|था|गई|गए|हूँ|हूं|होंगे|होगा|करेंगे|किया|दिया)$")
QUESTION = re.compile(r"(?:^|\s)(?:कैसे|क्या|क्यों|कौन|कब|कहाँ)(?:\s|$)")


def fix_lines(cues, vocabulary):
    corrections = []
    for entry in vocabulary.split(","):
        wrong, sep, right = entry.strip().partition("=")
        if sep and wrong.strip() and right.strip():
            corrections.append(
                (
                    re.compile(
                        r"(?<![\w\u0900-\u0963])"
                        + re.escape(wrong.strip())
                        + r"(?![\w\u0900-\u0963])",
                        re.I,
                    ),
                    right.strip(),
                )
            )
    # A supplied alias may straddle the recognizer's six-word display boundary.
    # Merge only the two contiguous lines around an explicit glossary match.
    if corrections:
        combined = []
        for c in cues:
            if (
                combined
                and 0 <= c["start"] - combined[-1]["end"] <= 0.18
                and c["end"] - combined[-1]["start"] <= 6
            ):
                prev = combined[-1]
                left = prev["text"]
                joined = left + " " + c["text"]
                if len(joined) <= 200 and any(
                    m.start() < len(left) < m.end()
                    for pattern, _ in corrections
                    for m in pattern.finditer(joined)
                ):
                    combined[-1] = prev | {
                        "end": c["end"],
                        "text": joined,
                        "words": prev.get("words", []) + c.get("words", []),
                    }
                    continue
            combined.append(c)
        cues = combined
    result = []
    for i, cue in enumerate(cues):
        original = cue["text"]
        value = re.sub(r"(?<=[\u0900-\u097f]) +([।?!,])", r"\1", original)
        value = re.sub(r"(?<![\w\u0900-\u0963])हूं(?![\w\u0900-\u0963])", "हूँ", value)
        for pattern, preferred in corrections:
            value = pattern.sub(lambda _: preferred, value)
        value = re.sub(r"(?<![\w\u0900-\u0963])मैने(?![\w\u0900-\u0963])", "मैंने", value)
        value = re.sub(
            r"(?<![\w\u0900-\u0963])(देख|कर|सुन|पढ़)(लो|लें)(?![\w\u0900-\u0963])", r"\1 \2", value
        )
        nxt = cues[i + 1] if i + 1 < len(cues) else None
        pause = not nxt or nxt["start"] - cue["end"] >= 0.28
        if FINAL.search(value) and (
            pause or nxt["text"].startswith(("तो ", "फिर ", "लेकिन ", "और ", "उसके ", "क्या ", "मैं "))
        ):
            phrase = value
            if (
                i
                and cue["start"] - cues[i - 1]["end"] < 0.28
                and not result[-1]["text"].endswith(("।", "?", "!", "."))
            ):
                phrase = result[-1]["text"] + " " + value
            value += "?" if QUESTION.search(phrase) else "।"
        if value != original and len(value) <= 1024:
            cue = cue | {"text": value, "original": original}
            if len(original.split()) != len(value.split()):
                cue["words"] = []
        result.append(cue)
    return result
