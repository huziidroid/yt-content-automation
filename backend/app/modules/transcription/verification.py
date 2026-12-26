"""Cross-check local English ASR and preserve timing on rapid phrases."""

import re
from bisect import bisect_left

AMOUNT = re.compile(
    r"[$£€₹]\s?\d+(?:[.,]\d+)*|\b\d+(?:\.\d+)?\s?(?:GB|MB|TB|MHz|GHz|fps|HP|%)", re.I
)


def english(cues):
    words = re.findall(r"[\w']+", " ".join(c["text"] for c in cues[:80]).lower())
    return (
        len(
            set(words)
            & set(
                "the and that this with there are but you have will from what it's your just for how was they going".split()
            )
        )
        >= 6
    )


def disagreements(primary, alternate):
    return sorted(set(missing(primary, alternate) + missing(alternate, primary)))


def missing(primary, alternate):
    """An extra decimal point or wrong unit warrants review even at high confidence."""
    starts = [c["start"] for c in alternate]
    warnings = []
    for cue in primary:
        amounts = AMOUNT.findall(cue["text"])
        if not amounts:
            continue
        lo = max(0, bisect_left(starts, cue["start"] - 2) - 1)
        hi = bisect_left(starts, cue["end"] + 2)
        heard = " ".join(c["text"] for c in alternate[lo:hi] if c["end"] > cue["start"] - 2)

        def normalize(s):
            return s.lower().replace(" ", "").replace(",", "")

        if {normalize(v) for v in amounts} - {normalize(v) for v in AMOUNT.findall(heard)}:
            warnings.append((cue["start"], cue["end"]))
    return warnings


def pace(cues, duration):
    """Use real pause space and join rapid fragments without shifting word onsets."""
    out = []
    for i, c in enumerate(cues):
        limit = cues[i + 1]["start"] if i + 1 < len(cues) else duration
        n = len(c["text"].split())
        stop = min(limit, c["end"] + 0.36, c["start"] + n / 4)
        row = c | {"end": max(c["end"], stop)}
        if out:
            prev = out[-1]
            words = prev["text"].split()
            fast = n > 4.5 * (row["end"] - c["start"]) or len(words) > 4.5 * (
                prev["end"] - prev["start"]
            )
            if (
                fast
                and 0 <= c["start"] - prev["end"] <= 0.12
                and not prev["text"].endswith((".", "?", "!"))
                and len(words) + n <= 7
                and len(prev["text"]) + len(c["text"]) <= 40
                and len(prev.get("words", [])) == len(words)
                and len(c.get("words", [])) == n
            ):
                prev.update(
                    text=prev["text"] + " " + c["text"],
                    words=prev["words"] + c["words"],
                    end=row["end"],
                )
                if prev.get("confidence") is not None and c.get("confidence") is not None:
                    prev["confidence"] = min(prev["confidence"], c["confidence"])
                continue
        out.append(row)
    # Borrow at most 180 ms of spare display time from an adjacent phrase.
    # Never move a measured word start, bridge silence or trim the last word.
    for left, right in zip(out, out[1:]):
        if (
            abs(right["start"] - left["end"]) > 0.001
            or not left.get("words")
            or not right.get("words")
        ):
            continue
        split = left["end"]
        low = max(
            left["words"][-1] + 0.08, split - 0.18, left["start"] + len(left["text"].split()) / 4.45
        )
        high = min(
            right["words"][0], split + 0.18, right["end"] - len(right["text"].split()) / 4.45
        )
        if low <= high:
            left["end"] = right["start"] = min(high, max(split, low))
    return out


def repair_loops(primary, alternate):
    """Replace decoder loops with the other model's time-matched cues only."""
    spans = []
    for i, c in enumerate(primary):
        text = c["text"].lower().strip()
        if not (
            re.search(r"\b(\w+)(?:[ .,!]+\1){6,}\b", text)
            or (i >= 4 and all(x["text"] == c["text"] for x in primary[i - 4 : i]))
        ):
            continue
        start = (
            primary[i - 4]["start"]
            if i >= 4 and primary[i - 4]["text"] == c["text"]
            else c["start"]
        )
        if spans and spans[-1][1] >= start - 0.2:
            spans[-1][1] = c["end"]
        else:
            spans.append([start, c["end"]])
    if not spans:
        return primary, []
    fixed = []
    i = j = 0
    for start, end in spans:
        while i < len(primary) and primary[i]["end"] <= start:
            fixed.append(primary[i])
            i += 1
        first = i
        size = len(fixed)
        while i < len(primary) and primary[i]["start"] < end:
            i += 1
        while j < len(alternate) and alternate[j]["start"] < end:
            row = alternate[j]
            j += 1
            a, b = max(row["start"], start), min(row["end"], end)
            if b - a >= 0.5 * (row["end"] - row["start"]):
                fixed.append(row | {"start": a, "end": b})
        if len(fixed) == size:
            fixed.extend(primary[first:i])
    return fixed + primary[i:], spans


def retained_warnings(transcript, moment):
    from app.modules.captions.public import output_time

    if transcript.get("verificationWarning"):
        yield transcript["verificationWarning"]
    for key, reason in (
        ("loopAt", "Repeated words detected. Verify against the audio."),
        ("verifyAt", "Speech models disagree on an amount or unit."),
    ):
        for span in transcript.get(key, []):
            start, end = span if isinstance(span, (list, tuple)) else (span, span + 0.01)
            a, b = max(start, moment["start"]), min(end, moment["end"])
            if b > a and output_time(b, moment) > output_time(a, moment) + 0.001:
                yield f"Source {int(a) // 60}:{int(a) % 60:02d} · {reason}"
                break


def vocabulary(cues, category):
    """Resolve noisy spellings only when a recurring word supports the correction."""
    from collections import Counter
    from difflib import get_close_matches

    tokens = re.compile(r"\b[A-Za-z][a-zA-Z-]{4,}\b")
    counts = Counter(tokens.findall(" ".join(c["text"] for c in cues)))
    names = {w.lower(): w for w, n in counts.items() if n >= 3 and re.search("[a-z][A-Z]", w)}
    elims = category == "Gaming" and sum(n for w, n in counts.items() if w.lower() == "elims") >= 2

    def correct(m):
        word = m.group()
        if (
            elims
            and re.fullmatch(r"e-?li(?:bs|ps|ns|ms)", word, re.I)
            and re.search(r"\d+\s+$", m.string[: m.start()])
        ):
            return "elims"
        if word[0].isupper() and counts[word] <= 1 and word not in names.values():
            matches = get_close_matches(word.lower(), names, n=2, cutoff=0.87)
            if len(matches) == 1 and word[-3:] == names[matches[0]][-3:]:
                return names[matches[0]]
        return names.get(word.lower(), word)

    return [c | {"text": tokens.sub(correct, c["text"])} for c in cues]


def bridge_sentences(cues, alternate):
    """At a decoder reset, restore a missed sentence end only when following words match."""
    starts = {round(c["start"], 3): c["text"] for c in alternate}
    result = []
    for cue in cues:
        at = round(cue["start"], 3)
        if (
            result
            and at % 120 == 0
            and at
            and result[-1]["end"] == at
            and not result[-1]["text"].endswith((".", "!", "?"))
        ):
            match = re.match(r"^([a-z][a-z-]{2,}[.!?]) (.+)", starts.get(at, ""))
            following = match[2].split() if match else []
            previous = result[-1]["text"].lower().strip().split()
            if (
                match
                and len(following) >= 3
                and cue["text"].split()[: len(following)] == following
                and previous
                and previous[-1].strip(".,:;") != match[1][:-1]
            ):
                cue = cue | {"text": match[1] + " " + cue["text"], "words": []}
        result.append(cue)
    return result
