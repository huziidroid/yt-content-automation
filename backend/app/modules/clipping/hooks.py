"""Compare only source openings. No invented dialogue and no automatic destructive trim."""

from bisect import bisect_left

from .story import DEPENDENT, HOOK, STARTS_WEAK, arc


def compare(moment, frames, cues):
    story = moment.get("story")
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
    best = max(variants, key=lambda x: x["points"])
    story["recommendedStart"] = best["start"]
    story["comparison"] = [
        {"start": v["start"], "reason": v["reason"], "text": v["text"]} for v in variants
    ]
