"""Shortlist coherent source intervals, then compare distinct stories."""

import re

from app.modules.captions.public import confidence_of
from app.modules.captions.public import unreliable as unreliable_cues
from app.modules.reframing.public import framing

from .hooks import compare
from .story import arc, boundary, sentence_end, visual


def stable_pair(frames):
    # Each half of a portrait crop needs a reliably visible subject.
    pairs = sum(
        len(f["faces"]) == 2
        and any(0.15 < x < 0.42 for x in f["faces"])
        and any(0.58 < x < 0.85 for x in f["faces"])
        for f in frames
    )
    return pairs >= 0.65 * len(frames)


def repeated_story(passage, stories):
    # A replay or a repeated passage can occur at unrelated timestamps.
    words = re.sub(r"[^\w\u0900-\u097f ]+", " ", passage.casefold()).split()
    if len(words) < 8:
        return False
    phrases = set(zip(words, words[1:], words[2:]))
    for previous in stories:
        if len(phrases & previous) >= 0.58 * min(len(phrases), len(previous)):
            return True
    stories.append(phrases)
    return False


def shortlist(results, limit):
    """Prefer independent stories. Update each remaining similarity only once per pick."""
    picks, stories = [], []
    pending = [(c, 0.0) for c in results]
    while pending and len(picks) < limit:
        pending.sort(key=lambda item: item[1] - item[0]["score"])
        for index, (chosen, _) in enumerate(pending):
            if not repeated_story(chosen["passage"], stories):
                break
        else:
            break
        picks.append(chosen)
        remaining = []
        for other, penalty in pending[index + 1 :]:
            if min(other["end"], chosen["end"]) - max(other["start"], chosen["start"]) > 2:
                continue
            if "_vector" in chosen and "_vector" in other:
                similarity = float(chosen["_vector"] @ other["_vector"])
                if similarity >= 0.96:
                    continue
                penalty = max(penalty, 70 * (similarity - 0.78))
            remaining.append((other, penalty))
        pending = remaining
    return picks


def rank(frames, cues, duration, params, describe=None):
    length = params["length"]
    kind = params["genre"]
    windows = []
    unreliable = unreliable_cues(cues)
    if unreliable:
        cues = []
    topic = params.get("prompt", "").strip()
    if topic and not describe and not cues and not any(f.get("labels") for f in frames):
        raise ValueError(
            "Topic matching needs speech or recognizable visual subjects. Try another topic or clear the search."
        )
    arcs = {}
    if cues:
        for i, cue in enumerate(cues):
            prior = cues[i - 1] if i else None
            start = max(0, cue["start"] - 0.15)
            if prior:
                start = max(start, min(prior["end"], cue["start"]))
            clean = not prior or sentence_end(prior["text"]) or start - prior["end"] > 0.25
            if not clean and i % 3:
                continue
            group = boundary(cues, i, length)
            end = min(duration, group[-1]["end"] + 0.2)
            if i + len(group) < len(cues):
                end = min(end, cues[i + len(group)]["start"])
            if end - start < min(8, length * 0.7, duration * 0.5):
                continue
            text = " ".join(c["text"].lstrip(" ->") for c in group)
            arc_score, detail = arc(group, clean)
            hook = detail["hook"] in ("Question", "Specific opening")
            payoff = sentence_end(text)
            confidence = confidence_of(group)
            opening = text.lower().lstrip(" ->")
            filler = opening.startswith(
                (
                    "fair enough",
                    "yeah,",
                    "okay,",
                    "i mean",
                    "right,",
                    "and ",
                    "than ",
                    "so, ",
                    "well, ",
                )
            )
            intro = opening.startswith(
                (
                    "welcome ",
                    "sitting here with ",
                    "today we have ",
                    "joining us ",
                    "hello everyone",
                    "नमस्कार दोस्तों",
                )
            )
            interruption = "- >>" in opening[:60]
            # A question without its answer and a dangling pronoun are poor standalone cuts.
            unresolved = text.rstrip().endswith(("?", "…")) or (
                "?" in text and len(text.rsplit("?", 1)[1].strip(" ->").split()) < 4
            )
            depends = opening.startswith(
                ("it ", "that ", "them ", "this is ", "he ", "she ", "they ", "उसके ", "उन्होंने ")
            )
            if "?" in opening[:60]:
                question = opening.split("?", 1)[0]
                if len(question.split()) < 8 and re.search(
                    r"\b(it|that|they|them|those|this|वो|उसे)\b", question
                ):
                    depends = True
            score = (
                16 * clean
                + 16 * payoff
                + 18 * hook
                + (15 * confidence if confidence is not None else 10)
                - 14 * filler
            )
            score -= 20 * unresolved + 18 * depends + 18 * intro + 10 * interruption
            if not clean:
                score -= 7
            if (
                kind in ("Interview", "Podcast")
                and "?" in opening[:50]
                and len(opening.split("?", 1)[1]) >= 65
            ):
                score += 6
            reason = (
                "A question or specific detail opens this passage"
                if hook
                else "Starts at a speech break"
                if clean
                else "Continuous dialogue"
            )
            reason += (
                " and ends on a complete sentence." if payoff else ". Check the ending in context."
            )
            if filler:
                reason = "Opens mid-conversation. Check the lead-in."
            if unresolved:
                reason = "Check whether the question or thought is resolved."
            if intro:
                reason = "Opens with an introduction. Check that the story follows."
            if depends:
                reason = "May need the preceding sentence for context."
            if confidence is not None and confidence < 0.4:
                continue
            if kind == "Comedy":
                # Leave room for the reaction after a punchline.
                end = min(end + 1.25, duration)
            arcs[start, end] = detail
            score += arc_score
            text = text.lstrip(" ->")
            title = text if len(text) <= 70 else text[:67].rsplit(" ", 1)[0] + "…"
            windows.append((start, end, score, title, reason, text))
    if not cues or kind in ("Sport", "Demonstration"):
        anchors = set(range(0, max(1, len(frames)), max(1, length // 3)))
        # Preserve a short lead-in before the strongest visual changes in each region.
        for i in range(0, len(frames), length):
            region = frames[i : i + length]
            _, peak = visual(region)
            if region[peak]["motion"] > 15:
                anchors.add(max(0, i + peak - min(4, length // 4)))
        for i in sorted(anchors):
            start = min(i, max(0, duration - length))
            end = min(duration, start + length)
            action = frames[int(start) : int(end)]
            if not action or (
                kind != "Music" and not any(f["motion"] > 2 or f["level"] > 0.015 for f in action)
            ):
                continue
            peak = max(action, key=lambda f: f["motion"] + f["level"] * 120)
            score = min(55, peak["motion"] + peak["level"] * 120)
            if kind == "Music":
                # Prefer sustained energy to a single loud transient. Favor a visual cut at the opening.
                level = sum(min(1, f["level"] / 0.12) for f in action) / len(action)
                movement = sum(min(1, f["motion"] / 24) for f in action) / len(action)
                score = 36 * level + 22 * movement + 10 * int(action[0]["cut"])
                windows.append(
                    (
                        start,
                        end,
                        score,
                        "Music highlight" if level else "Visual highlight",
                        "Selected from sustained audio energy, movement and scene changes."
                        if level
                        else "Video only · ranked by movement and scene changes.",
                        "",
                    )
                )
                continue
            windows.append(
                (
                    start,
                    end,
                    score,
                    "Action highlight",
                    "Speech recognition was uncertain. Check the audio and import corrected captions."
                    if unreliable
                    else "Selected from motion and sound. Check the outcome.",
                    "",
                )
            )
    results = []
    for start, end, score, title, reason, passage in windows:
        portion = frames[int(start) : int(end)]
        if not portion:
            continue
        sound = sum(f["level"] > 0.007 for f in portion) / len(portion)
        motion = sum(min(1, f["motion"] / 14) for f in portion) / len(portion)
        if kind == "Sport":
            # Preserve action that continues through the end of the recording.
            score += 10 * (end / duration)
        if kind == "Demonstration":
            score += min(8, sum(f["cut"] for f in portion) * 2)
        labels, peak = visual(portion)
        detail = arcs.get((start, end))
        if not passage:
            if kind != "Music" and len(portion) >= 6:
                # Leave time to see both the build-up and outcome of a visual event.
                if 1 <= peak < len(portion) - 2:
                    score += 6
                else:
                    score -= 5
                movement = sum(f["motion"] > 8 for f in portion[max(0, peak - 2) : peak + 3])
                score += 2 * min(3, movement)
            distinct = sum(1 for f in portion if f["cut"])
            score += min(8, 2 * distinct) + min(5, portion[0]["motion"] / 6)
            if labels:
                # Reward visible changes in subject, even when the camera is static.
                observations = [set(f["labels"]) for f in portion if f.get("labels")]
                changes = sum(a.isdisjoint(b) for a, b in zip(observations, observations[1:]))
                score += min(8, changes * 4)
                title = " · ".join(labels[:3]).capitalize()
        # Search the visible subjects without treating label lists as spoken dialogue.
        subjects = (
            list(dict.fromkeys(label for f in portion for label in f.get("labels", [])))
            if topic
            else []
        )
        length_fit = max(0, 1 - abs(end - start - length) / length)
        score += 8 * sound + 9 * motion + 10 * length_fit
        layout, x, note, focus = framing(portion, kind, start)
        if kind == "Music" and (layout == "fit" or (not sound and params.get("wide"))):
            layout, note = "blur", "Full video retained above a blurred background"
        panel = False
        if (
            kind in ("Interview", "Podcast")
            and params.get("ratio") == "9:16"
            and params.get("wide")
        ):
            if stable_pair(portion):
                layout, x, note, focus = "stack", 50, "Two speakers • stacked portrait", []
            elif sum(2 <= len(f["faces"]) <= 4 for f in portion) >= 0.6 * len(portion):
                panel = True
                layout, x, note, focus = "fit", 50, "Panel · full scene", []
        results.append(
            dict(
                start=round(start, 3),
                end=round(end, 3),
                score=min(100, round(score)),
                passage=passage,
                visual_terms=", ".join(subjects[:18]),
                panel=panel,
                story=detail,
                subjects=labels,
                peak=round(max(start, min(end, int(start) + peak)), 3),
                title=title,
                reason=reason,
                layout=layout,
                x=x,
                note=note,
                focus=focus,
            )
        )
    if params.get("semantic") and (cues or topic):
        from .context import rerank

        ranked = [c for c in results if c["passage"] or c["visual_terms"]]
        if topic and not ranked and not describe:
            raise ValueError(
                "No visual labels or speech found. Clear the moment search and try again."
            )
        rerank(ranked, topic)
        if topic and not describe:
            results = ranked
    for c in results:
        delta = params.get("feedback", {}).get((c["story"] or {}).get("hook"), 0)
        if delta:
            c["score"] = min(100, max(0, c["score"] + delta))
            c["reason"] += f" Audience history {delta:+d} for this opening."
    limit = params.get("limit", 3)
    deep = params.get("editorial") and cues and kind not in ("Sport", "Demonstration")
    budget = max(12, limit + 4) if deep else limit + 3 if describe and topic else limit
    top = shortlist(results, budget)
    if describe and top:
        describe(top)
        if topic and any(c.get("observation") for c in top):
            from .context import vectors

            rows = vectors([topic] + [c.get("observation", "") for c in top])
            for c, vector in zip(top, rows[1:], strict=True):
                if c.get("observation"):
                    c["score"] = round(0.8 * c["score"] + 20 * max(0.0, float(rows[0] @ vector)))
                    c["reason"] += " Compared the scene with your search."
            if not deep:
                top = shortlist(top, limit)

    for c in top:
        compare(c, frames, cues)
    if deep:
        from .editorial import review

        review(top, cues, params.get("prompt", "").strip())
        top = shortlist(top, limit)
    for order, candidate in enumerate(top, 1):
        candidate["editorialOrder"] = order
        candidate.pop("passage")
        candidate.pop("visual_terms")
        candidate.pop("_vector", None)
    return top[:limit]
