"""Compare only source openings. No invented dialogue and no automatic destructive trim."""

import re
from bisect import bisect_left

from .story import DEPENDENT, HOOK, STARTS_WEAK, arc


def opening_quote(lines, moment):
    """A short complete sentence from the first 18 seconds, never across an edit."""
    # The upper pane contains faces and the seam carries the timed captions.
    if moment.get("layout") in ("slides", "stack", "reaction", "stage", "detail"):
        return ""
    stop = min([moment["start"] + 18, moment["end"], *(c["start"] for c in moment.get("cuts", []))])
    kept = []
    for line in lines:
        if line["end"] > stop or (line.get("confidence") is not None and line["confidence"] < 0.5):
            break
        if line["start"] >= moment["start"]:
            kept.append(line["text"].strip(" ->"))
    text = " ".join(kept)
    if "�" in text or (re.search(r"[\u0900-\u097f]", text) and re.search(r"[\u4e00-\u9fff]", text)):
        return ""
    choices = []
    for sentence in re.split(r"(?<=[!?।؟۔])\s+|(?<!\bMr)(?<!\bDr)(?<=\.)\s+", text):
        words = sentence.split()
        if (
            not 4 <= len(words) <= 11
            or len(sentence) > 59
            or not sentence.endswith((".", "?", "!", "।", "؟", "۔"))
        ):
            continue
        if (
            sentence.endswith("..")
            or DEPENDENT.search(sentence)
            or STARTS_WEAK.search(sentence)
            or sentence[:1].islower()
            or len(set(words)) < len(words) * 0.7
        ):
            continue
        score = 5 * bool(re.search(r"\d", sentence)) + 3 * sentence.endswith(("?", "؟"))
        score += 2 * bool(re.search(r"\s[A-Z][a-z]{3,}", sentence))
        score += int(len(words) >= 6)
        if score >= 2:
            choices.append((score, sentence))
    return max(choices, key=lambda pair: pair[0])[1] if choices else ""


def compare(moment, frames, cues):
    story = moment.get("story")
    if (
        not story
        and not cues
        and moment.get("genre") == "Gaming"
        and moment.get("outcome") in {"IMPACT", "REACTION"}
    ):
        peak = moment["peak"]
        if peak - moment["start"] >= 2 and moment["end"] - peak >= 3:
            alternatives = [dict(start=peak - 0.6, text="Immediate action")]
            if peak - moment["start"] >= 3:
                alternatives.insert(0, dict(start=peak - 2, text="Short setup"))
            story = moment["story"] = dict(
                kind="Gameplay sequence",
                hook="Action",
                opening="Show the approach",
                turn="",
                ending="Keep the reaction",
                alternatives=alternatives,
            )
    if not story or not story.get("alternatives"):
        return
    variants = [
        dict(start=moment["start"], text=story["opening"]),
        *[dict(o) for o in story["alternatives"]],
    ]

    def start_of(c):
        return c["start"]

    for choice in variants:
        t = choice["start"]
        index = bisect_left(cues, t - 0.001, key=start_of)
        group = cues[index : bisect_left(cues, t + 3, key=start_of)]
        if moment.get("cuts"):
            group = [
                line
                for line in group
                if not any(
                    c["start"] <= line["start"] and line["end"] <= c["end"] for c in moment["cuts"]
                )
            ]
        text = arc(group, True)[1]["opening"] if group else choice["text"]
        choice["text"] = text
        opening = frames[int(t) : int(t) + 3]
        active = sum(f["level"] > 0.012 or f["motion"] > 12 for f in opening)
        relies = bool(DEPENDENT.search(text) or STARTS_WEAK.search(text))
        question = "?" in text
        specific = bool(HOOK.search(text))
        # Retain the setup if two openings perform similarly.
        value = active + 3 * specific + 2 * question - 5 * relies
        if choice is variants[0]:
            value += 1
            if story["kind"] == "Question & answer":
                value += 3
        choice["points"] = value
        choice["reason"] = (
            "Needs earlier context"
            if relies
            else "Opens with a question"
            if question
            else "Specific opening"
            if specific
            else "Active first seconds"
            if active >= 2
            else "Slow start"
        )
    if story["kind"] == "Gameplay sequence":
        for choice in variants:
            lead = moment["peak"] - choice["start"]
            choice["points"] += 4 if 1 <= lead <= 2.5 else 0
            choice["reason"] = f"{lead:.1f}s before the action"
    best = max(variants, key=lambda x: x["points"])
    variants = [variants[0], *sorted(variants[1:], key=lambda v: -v["points"])[:2]]
    selected = {v["start"] for v in variants[1:]}
    story["alternatives"] = [item for item in story["alternatives"] if item["start"] in selected]
    story["recommendedStart"] = best["start"]
    story["comparison"] = [
        {"start": v["start"], "reason": v["reason"], "text": v["text"]} for v in variants
    ]
