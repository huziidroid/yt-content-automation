"""Build one source-wide topic map before evaluating individual windows."""

import re
from collections import Counter
from statistics import median

from .story import sentence_end

GENRES = {
    "Gaming": r"\b(minecraft|fortnite|gameplay|speedrun|respawn|boss fight|roblox|hermitcraft)\b",
    "Challenge": r"\b(mrbeast|challenge|last to leave|survive|prize money|eliminated)\b",
    "Comedy": r"\b(standup|stand-up|punchline|comedy)\b|कॉमेडी",
    "Podcast": r"\b(podcast|interview|conversation with)\b|इंटरव्यू|पॉडकास्ट",
    "Demonstration": r"\b(tutorial|step by step|how to install|demonstration|recipe)\b",
    "Sport": r"\b(match highlights|touchdown|penalty kick|wicket|hat trick)\b",
}
STOP = set(
    """their them they then there that this these what when where which would should
could about really more going your from with have just like know think don't it's also because
right well very only some यहाँ नहीं लेकिन उनका मैंने उन्होंने काफी क्या आपके मुझे""".split()
)


def classify(title, cues, frames):
    words = " ".join(c["text"] for c in cues)
    for genre, pattern in GENRES.items():
        if re.search(pattern, title, re.I):
            return genre
    counts = {g: len(re.findall(p, words, re.I)) for g, p in GENRES.items()}
    genre = max(counts, key=counts.get)
    if counts[genre] >= 3:
        return genre
    if not cues:
        return "Visual"
    if words.count("?") >= 3 or sum(len(f["faces"]) >= 2 for f in frames) > len(frames) / 5:
        return "Interview"
    return "Commentary"


def topics(cues):
    """Map every cue to a chapter. Prefer questions, pauses and natural endings."""
    chapters, indexes = [], []
    text = []
    for i, cue in enumerate(cues):
        if text:
            age = cue["start"] - cues[i - len(text)]["start"]
            pause = cue["start"] - cues[i - 1]["end"]
            question = "?" in cue["text"] and sentence_end(text[-1])
            if (
                pause > 5
                or age >= 120
                or (age >= 35 and (pause > 1 or question or (age >= 75 and sentence_end(text[-1]))))
            ):
                chapters.append(chapter(text, cues[i - len(text)]["start"], cues[i - 1]["end"]))
                text = []
        indexes.append(len(chapters))
        text.append(cue["text"])
    if text:
        chapters.append(chapter(text, cues[-len(text)]["start"], cues[-1]["end"]))
    return chapters, indexes


def chapter(lines, start, end):
    words = Counter(
        w for w in re.findall(r"[\w\u0900-\u097f]{4,}", " ".join(lines).casefold()) if w not in STOP
    )
    return dict(
        start=start,
        end=end,
        terms=[w for w, _ in words.most_common(5)],
        question=next((s[:140] for s in lines if "?" in s), ""),
    )


def event_score(kind, frames, peak):
    """Keep the build-up and aftermath of an event instead of a cut on the peak."""
    if len(frames) < 5:
        return 0
    before = frames[max(0, peak - 3) : peak]
    after = frames[peak + 1 : peak + 4]
    if not before or len(after) < 2:
        return -7
    if kind in ("Gaming", "Sport", "Challenge"):
        action = sum(f["motion"] > 10 for f in before + after)
        return action + 4 * any(f["cut"] for f in after)
    if kind == "Demonstration":
        return 6 if any(f["motion"] < 8 for f in after) else 0
    return 0


def action_strength(frames):
    """Separate a distinct event from constant camera movement on a busy screen."""
    energy = [f["motion"] + 120 * f["level"] for f in frames]
    peak = max(energy)
    # Absolute motion saturates during fast gameplay. Compare the peak with
    # the clip's normal activity, while still rewarding sustained action.
    baseline = median(energy)
    at = energy.index(peak)
    # Prefer action near the opening with enough room for the outcome.
    timing = max(0, 6 - abs(at - 4)) if len(energy) - at > 2 else 0
    return min(30, peak * 0.55) + 19 * (peak - baseline) / max(20, peak) + timing


def story_cut(group):
    """Only omit a complete, identifiable aside or exact restart between complete thoughts."""
    for i in range(1, len(group) - 1):
        prev, cue, following = group[i - 1 : i + 2]
        if not sentence_end(prev["text"]) or not sentence_end(cue["text"]):
            continue
        text = cue["text"].strip().casefold()
        repeat = text == following["text"].strip().casefold()
        aside = re.fullmatch(
            r"(?:please )?(?:like and subscribe|subscribe to (?:our|my|the) channel|we.ll be right back|चैनल को सब्सक्राइब करें)[.!।]?",
            text,
        )
        if not (repeat or aside):
            continue
        if not prev["end"] <= cue["start"] < cue["end"] <= following["start"]:
            continue
        if cue["end"] - cue["start"] > 8:
            continue
        return i, dict(start=cue["start"], end=cue["end"], reason="story")
    return None


def rejoin(cues, i, group, length, frames):
    """Recover a delayed answer across an empty gap. Never skip intervening dialogue."""
    j = i + len(group)
    if j >= len(cues) or not group[-1]["text"].strip().endswith("?"):
        return
    a, b = group[-1]["end"], cues[j]["start"]
    gap = frames[int(a) + 1 : int(b)]
    if not 2.5 < b - a < 12 or any(f["level"] > 0.012 or f["motion"] > 12 for f in gap):
        return
    for k in range(j, min(j + 8, len(cues))):
        if cues[k]["end"] - group[0]["start"] - (b - a) > length * 1.35:
            return
        if k > j and cues[k]["start"] - cues[k - 1]["end"] > 2.5:
            return
        if sentence_end(cues[k]["text"]):
            if "?" not in " ".join(c["text"] for c in cues[j : k + 1]):
                return cues[i : k + 1], dict(
                    start=round(a + 0.25, 3), end=round(b - 0.25, 3), reason="story"
                )
            return
