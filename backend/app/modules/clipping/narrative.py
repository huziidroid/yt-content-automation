"""Select evidence in recorded order. Never generate dialogue or rearrange a reply."""

import re

from .program import story_cut
from .story import DEPENDENT, STARTS_WEAK, boundary, sentence_end

STAKES = re.compile(
    r"\b(risk|lost|lose|failure|failed|scared|afraid|impossible|deadline|danger|last chance|"
    r"survive|eliminated|broke|rejected|problem|mistake|bet)\b|डर|हार|मुश्किल|गलती|नुकसान|खतरा|चुनौती",
    re.I,
)
OUTCOME = re.compile(
    r"\b(finally|instead|realized|turned out|won|saved|survived|worked|learned|solved|"
    r"ended up|the answer|the result|that's why|managed to)\b|आखिर|जीत|सीखा|इसलिए|पता चला|समझ आया|नतीजा",
    re.I,
)
PROMOTION = re.compile(
    r"\b(sponsored by|our sponsor|promo code|use code|link in the description|like and subscribe)\b"
    r"|सब्सक्राइब करें",
    re.I,
)
RETURN = re.compile(
    r"^(?:and |now |so )?(?:back to (?:the |our )?(?:show|story|question|interview)|"
    r"we(?:'re| are) back|welcome back|वापस आते हैं)[.!। ]*$",
    re.I,
)


HOUSEKEEPING = re.compile(
    r"^(?:cool[., ]+|right[., ]+)?(?:what (?:else|do we (?:have|got))|so the question is how\?|"
    r"जी[.?।]|अच्छा |नहीं[.।]|हाँ[.।])|\b(?:in this episode|coming up next|after the break)\b",
    re.I,
)


def retained_frames(frames, start, end, cuts):
    """Keep the source clock for tracking when a story omits an interval."""
    times = range(int(start), min(len(frames), int(end)))
    if not cuts:
        return frames[times.start : times.stop], times
    kept = [t for t in times if not any(c["start"] <= t < c["end"] for c in cuts)]
    return [frames[t] for t in kept], kept


def gameplay(description):
    """Use model observations only as ranking hints, never as factual titles."""
    if re.search(
        r"\b(?:no|without|not|never)\b.{0,25}\b(?:combat|attack|hit|damage|action|enemy|fight)",
        description,
        re.I,
    ):
        return -10
    if re.search(
        r"\b(?:attack|fight|dodge|shoot|chase|explosion|damage|"
        r"strike|defeat|hit|victory|boss|battle|eliminat|destroy|score[sd])",
        description,
        re.I,
    ):
        return 11
    if re.search(
        r"\b(?:enemy|enemies|monster|creature|opponent|zombie|enderman|skeleton|spider)\b",
        description,
        re.I,
    ):
        return 5
    if re.search(
        r"\b(?:inventory|menu|stands?|standing|walking|flowers?|still|grass|crafting|tree|trees|looking)\b",
        description,
        re.I,
    ):
        return -9
    return 0


def play_evidence(candidate):
    detail = gameplay(candidate["observation"])
    if re.search(
        r"\b(?:flowers?|flowerbed|inventory|crafting screen)\b", candidate["observation"], re.I
    ):
        return -22
    if not candidate["impact"]:
        return detail
    subject = candidate.get("peakSubject")
    if candidate.get("outcome") == "MENU":
        return -38
    if candidate.get("outcome") == "ROUTINE":
        return -20
    if subject in {"MENU", "PASSIVE", "TERRAIN"}:
        return -22
    if subject == "HOSTILE" and not re.search(
        r"\b(?:flowers?|crafting|inventory)\b", candidate["observation"], re.I
    ):
        return 18 if candidate.get("outcome") == "IMPACT" else 12
    return detail if detail > 0 else -19


def flash(frames, i):
    """A brief change can mark an impact. Ignore persistent colored overlays."""
    value = frames[i].get("red", 0)
    if value < 0.06 or frames[i]["motion"] < 8:
        return False
    baseline = max(frames[t].get("red", 0) for t in (i - 2, i + 2))
    return value - baseline >= 0.05 and value >= 2 * baseline


BACKCHANNEL = re.compile(
    r"^(?:absolutely|exactly|right|okay|yeah|oh|yep|sure|wow|hmm|हाँ|अच्छा|जी)[.,!?। ]|"
    r"^(?:what|where|why|who|how|really|क्या|क्यों|कहाँ)\?|"
    r"^(?:i (?:love|hate) (?:him|her|it)|it['’]s (?:done|over)|you know|look at (?:it|that))\b",
    re.I,
)


def opening_score(opening, passage):
    """An isolated reply or a question mark is weak evidence of a premise."""
    if BACKCHANNEL.search(opening) or opening.endswith(("...", "…")):
        return -20
    if STARTS_WEAK.search(opening) or DEPENDENT.search(opening):
        return -9
    if STAKES.search(opening) or re.search(r"\d", opening):
        return 6
    if "?" in opening:
        question = opening.split("?", 1)[0]
        if len(question.split()) < 4 or re.search(
            r"\b(?:him|her|it|that|they|them)\b", question, re.I
        ):
            return -12
        if len(passage.rsplit("?", 1)[-1].split()) >= 6:
            return 5
    return 0


def evidence(group, frames):
    """Score ordered evidence and a short burst of speech energy relative to this moment."""
    lines = [c["text"].strip(" ->") for c in group]
    signals = []
    delta = 0
    if STARTS_WEAK.search(lines[0]) or DEPENDENT.search(lines[0]):
        delta -= 6
    passage = " ".join(lines)
    if HOUSEKEEPING.search(passage) or re.search(r"(?:^| )(\S+)(?: \1){2}(?: |$)", passage):
        delta -= 19
    if "?" in passage and len(passage.rsplit("?", 1)[-1].split()) < 6:
        delta -= 9
    if re.search(r"\d+(?:,\d+)* (?:a day|daily|per |times|million|लाख|करोड़)", passage, re.I):
        signals.append("A concrete figure anchors the story")
        delta += 6
    if any(PROMOTION.search(line) for line in lines):
        delta -= 22
    setup = next((i for i, s in enumerate(lines) if STAKES.search(s) or "?" in s), None)
    if setup is not None:
        resolution = next(
            (i for i in range(setup + 1, len(lines)) if OUTCOME.search(lines[i])), None
        )
        if resolution is not None and sentence_end(lines[-1]):
            signals.append("A question or challenge leads to a stated outcome")
            delta += 10
        elif STAKES.search(lines[setup]) and setup < max(1, len(lines) // 3):
            signals.append("The stakes come early")
            delta += 4
    levels = [f["level"] for f in frames]
    if len(levels) >= 6:
        peak = max(levels)
        index = levels.index(peak)
        if peak > max(0.045, 2 * sum(levels) / len(levels)) and 0 < index < len(levels) - 2:
            signals.append("An audio peak leaves room for the reaction")
            delta += 3
        # A quiet lead-in followed by sustained energy is stronger than a single spike.
        floor = sorted(levels)[len(levels) // 2]
        if floor > 0.003 and any(
            levels[i - 1] < floor * 0.45 and min(levels[i : i + 2]) > floor * 1.55
            for i in range(1, len(levels) - 2)
        ):
            signals.append("Speech or sound builds after a pause")
            delta += 4
    closing = re.split(r"[!?।.]\s+", passage.rstrip(".!?। "))[-1].strip()
    if len(closing.split()) <= 4 and BACKCHANNEL.search(closing + "."):
        delta -= 12
    elif len(lines) > 1 and lines[-1].rstrip(".!। ").casefold() in {
        "yeah",
        "okay",
        "right",
        "yes",
        "hmm",
        "हाँ",
        "जी",
    }:
        delta -= 9
    return delta, ". ".join(signals)


def assemble(cues, i, group, frames, length):
    """Join an interrupted story across explicit intermissions or quiet pauses."""
    kept, cuts = [], []
    start = cues[i]["start"]
    stop = i + len(group)
    j = i
    while j < stop:
        cue = cues[j]
        # An ad needs both an explicit opening and an explicit return to the show.
        if (
            kept
            and len(cuts) < 3
            and sentence_end(kept[-1]["text"])
            and PROMOTION.search(cue["text"])
        ):
            for k in range(j + 1, min(j + 20, len(cues) - 1)):
                if cues[k]["end"] - cue["start"] > 45:
                    break
                if not RETURN.fullmatch(cues[k]["text"].strip(" ->")):
                    continue
                resume = cues[k + 1]
                if (
                    kept[-1]["end"] > cue["start"]
                    or not 0 <= resume["start"] - cues[k]["end"] <= 2.5
                ):
                    break
                # Never discard the actual answer or an intervening question.
                if any("?" in c["text"] or OUTCOME.search(c["text"]) for c in cues[j:k]):
                    break
                remaining = (
                    length - (cue["start"] - start) + sum(c["end"] - c["start"] for c in cuts)
                )
                if remaining < 5:
                    break
                reply = boundary(cues, k + 1, remaining)
                if not sentence_end(reply[-1]["text"]) or reply[-1]["text"].rstrip().endswith("?"):
                    break
                if reply[-1]["end"] - resume["start"] > 1.35 * remaining:
                    break
                cuts.append(dict(start=cue["start"], end=cues[k]["end"], reason="story"))
                stop = k + 1 + len(reply)
                j = k + 1
                cue = resume
                break
        kept.append(cue)
        j += 1
    while len(cuts) < 3 and (aside := story_cut(kept)):
        omit, cut = aside
        if any(f["motion"] > 30 for f in frames[int(cut["start"]) : int(cut["end"]) + 1]):
            break
        kept.pop(omit)
        cuts.append(cut)
    for a, b in zip(kept, kept[1:]):
        if len(cuts) >= 3:
            break
        if not 1.8 < b["start"] - a["end"] <= 12 or not sentence_end(a["text"]):
            continue
        if any(c["start"] < b["start"] and c["end"] > a["end"] for c in cuts):
            continue
        gap = frames[int(a["end"]) + 1 : int(b["start"])]
        if gap and all(f["level"] <= 0.012 and f["motion"] <= 12 for f in gap):
            cuts.append(
                dict(
                    start=round(a["end"] + 0.25, 3), end=round(b["start"] - 0.25, 3), reason="story"
                )
            )
    return kept, sorted(cuts, key=lambda c: c["start"]), stop
