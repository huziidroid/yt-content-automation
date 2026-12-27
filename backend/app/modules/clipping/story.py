"""Compare openings, developments and endings using only material inside a cut."""

import re
from collections import Counter

TURN = re.compile(
    r"\b(but|until|except|instead|however|finally|because|so|then)\b|लेकिन|मगर|फिर|इसलिए|क्योंकि|आखिर",
    re.I,
)
HOOK = re.compile(
    r"\?|\d|(?:^|\s)(?:never|why|how|imagine|what if|nobody|mistake|secret)\b|कैसे|क्यों|अगर|कभी|नहीं|गलती",
    re.I,
)
STARTS_WEAK = re.compile(r"^(?:so,|well,|yeah|um\b|uh\b|okay|i mean|you know|और |मतलब )", re.I)


DEPENDENT = re.compile(
    r"^(?:(?:and|it|he|she|they|them|that|this|because|but|हाँ|उसने|उन्होंने|वो|तो|लेकिन|क्योंकि)(?:\s|,|$))",
    re.I,
)


def openings(group, extended=False):
    """Offer only real sentence starts that leave the original payoff intact."""
    options = []
    horizon = (
        min(18, max(8, (group[-1]["end"] - group[0]["start"]) * 0.4)) if extended and group else 8
    )
    for prior, cue in zip(group, group[1:]):
        offset = cue["start"] - group[0]["start"]
        if offset > horizon or group[-1]["end"] - cue["start"] < 8:
            break
        text = cue["text"].lstrip(" ->").strip()
        if not sentence_end(prior["text"]) or prior["text"].rstrip().endswith("?"):
            continue
        if (
            offset < 1
            or len(text.split()) < 3
            or STARTS_WEAK.search(text)
            or DEPENDENT.search(text)
        ):
            continue
        start = round(cue["start"], 3)
        options.append(dict(start=start, text=text[:100]))
    return sorted(options, key=lambda o: not HOOK.search(o["text"]))[: 4 if extended else 2]


def arc(group, clean):
    """Use timestamps for the hook so late questions cannot boost an empty opening."""
    stop = group[0]["start"] + 3
    words = []
    for cue in group:
        if cue["start"] >= stop:
            break
        tokens = cue["text"].split()
        starts = cue.get("words", [])
        if len(starts) != len(tokens):
            starts = [
                cue["start"] + (cue["end"] - cue["start"]) * i / len(tokens)
                for i in range(len(tokens))
            ]
        words.extend(token for token, t in zip(tokens, starts) if t < stop)
    opening = " ".join(words).lstrip(" ->")
    first = opening.split("?")[0]
    text = " ".join(c["text"] for c in group)
    question = "?" in group[0]["text"] or "?" in opening
    # Evaluate the reply to the last question, even when a speaker asks several.
    reply = text.rsplit("?", 1)[-1].strip(" ->")
    answer = question and len(reply.split()) >= 4 and sentence_end(reply)
    pivot = next((c for c in group[1:] if TURN.search(c["text"])), None)
    strong = bool(HOOK.search(opening)) and not STARTS_WEAK.search(opening)
    score = (6 if strong else 0) - (6 if STARTS_WEAK.search(opening) else 0)
    if answer:
        kind = "Question & answer"
        score += 5
    elif question:
        kind = "Open question"
        score -= 10
    elif pivot and clean:
        kind = "Story turn"
        score += 5
    else:
        kind = "Statement"
    ending = group[-1]["text"]
    for earlier in reversed(group[:-1]):
        if sentence_end(earlier["text"]) or len(ending) >= 140:
            break
        ending = earlier["text"] + " " + ending
    return score, dict(
        kind=kind,
        alternatives=openings(group),
        opening=opening[:150],
        turn=pivot["text"][:140] if pivot else "",
        ending=ending[-140:],
        hook="Question"
        if "?" in opening
        else "Specific opening"
        if strong
        else "Direct start"
        if clean and first
        else "Check opening",
    )


def visual(frames):
    labels = Counter(label for f in frames for label in f.get("labels", []))
    peak = max(
        range(len(frames)),
        key=lambda i: frames[i]["motion"] + 15 * frames[i]["cut"] + 50 * frames[i]["level"],
    )
    return [k for k, _ in labels.most_common(4)], peak


def sentence_end(text):
    # Some Hindi ASR results omit punctuation. Treat common sentence-final verbs as soft breaks.
    if text.rstrip().endswith(("...", "…", "..")):
        return False
    return text.rstrip().endswith(
        (
            ".",
            "!",
            "?",
            "।",
            "۔",
            "؟",
            " ہے",
            " ہیں",
            " تھا",
            " تھی",
            " تھے",
            " گیا",
            " گئی",
            " گئے",
            " है",
            " हैं",
            " था",
            " थी",
            " थे",
            " गया",
            " गए",
            " गई",
            " होगा",
        )
    )


def boundary(cues, i, length):
    """Choose a complete end near the requested length, allowing a short answer to finish."""
    start = cues[i]["start"]
    best = complete = None
    choices = []
    has_question = False
    for j in range(i, len(cues)):
        c = cues[j]
        duration = c["end"] - start
        if j != i and (duration > length * 1.35 or c["start"] - cues[j - 1]["end"] > 2.5):
            break
        best = j + 1
        has_question |= "?" in c["text"]
        if duration >= 8 and sentence_end(c["text"]) and not c["text"].endswith(("?", "؟")):
            complete = best
        if duration < length * 0.55 or not sentence_end(c["text"]):
            continue
        penalty = abs(duration / length - 1) + (0.02 if duration < length else 0)
        if c["text"].rstrip().endswith("?"):
            penalty += 0.8
        elif has_question and "?" in c["text"] and len(c["text"].rsplit("?", 1)[1].split()) < 4:
            penalty += 0.36
        if j + 1 < len(cues) and TURN.match(cues[j + 1]["text"].strip()) and duration < length:
            penalty += 0.22
        if has_question and not c["text"].endswith("?"):
            penalty -= 0.12
        choices.append((penalty, j + 1))
    stop = min(choices)[1] if choices else best
    if complete and (not choices or cues[stop - 1]["text"].endswith(("?", "؟"))):
        stop = complete
    return cues[i:stop]


VERDICT = re.compile(
    r"\b(?:worth it|takeaway|verdict|bottom line|deal breaker|(?:big|huge|clear) win|"
    r"worked well|better than|cheaper than|has an edge|recommend|that's (?:it|my experience))\b",
    re.I,
)
NEW_TEST = re.compile(
    r"^(?:now |next |while |moving on|since |as for |let's (?:also )?(?:try|talk|test)|"
    r"but where |another |want to |one more |switching to |the next )",
    re.I,
)


def demonstration_end(group):
    """End after a verdict before the presenter changes subjects, at cue boundaries."""
    start = group[0]["start"]
    sentence = []
    for i, cue in enumerate(group[:-1]):
        sentence.append(cue["text"])
        if not sentence_end(cue["text"]):
            continue
        statement = " ".join(sentence)
        sentence.clear()
        if cue["end"] - start < 12 or cue["text"].endswith("?"):
            continue
        lead = " ".join(c["text"] for c in group[i + 1 : i + 4])
        if NEW_TEST.search(lead) and VERDICT.search(statement):
            return group[: i + 1]
        if re.match(
            r"^(?:as for|moving on to|let's (?:also )?(?:talk|test)|but where .*?shines|switching to|the next test)\b",
            lead,
            re.I,
        ):
            return group[: i + 1]
    return group
