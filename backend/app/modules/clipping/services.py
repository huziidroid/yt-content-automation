"""Shortlist coherent source intervals, then compare distinct stories."""

import re
from bisect import bisect_right
from itertools import product

from app.modules.captions.public import confidence_of
from app.modules.captions.public import unreliable as unreliable_cues
from app.modules.reframing.public import framing

from . import narrative, program, strategy
from .hooks import compare
from .quality import assess, guest_column, publishable
from .story import arc, boundary, demonstration_end, openings, sentence_end, visual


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
        pending.sort(key=lambda item: (bool(item[0].get("checks")), item[1] - item[0]["score"]))
        for index, (chosen, _) in enumerate(pending):
            if not repeated_story(chosen["passage"], stories):
                break
        else:
            break
        picks.append(chosen)
        remaining = []
        for other, penalty in pending[index + 1 :]:
            if min(other["end"], chosen["end"]) > max(other["start"], chosen["start"]):
                continue
            if chosen.get("payoff") and chosen["payoff"] == other.get("payoff"):
                continue
            if chosen.get("strategy") and abs(chosen["start"] - other["start"]) < 90:
                penalty = max(penalty, 8)
            if chosen.get("chapter") and other.get("chapter") == chosen["chapter"]:
                penalty = max(penalty, 5)
            if "_vector" in chosen and "_vector" in other:
                similarity = float(chosen["_vector"] @ other["_vector"])
                if similarity >= 0.96:
                    continue
                penalty = max(penalty, 70 * (similarity - 0.78))
            remaining.append((other, penalty))
        pending = remaining
    return picks


def picture_end(frames, duration):
    """Ignore sustained black at the end, even if audio or the final subtitle continues."""
    stop = len(frames)
    while stop and frames[stop - 1].get("black"):
        stop -= 1
    if stop >= 8 and len(frames) - stop >= 3:
        return min(duration, stop)
    return duration


def rank(frames, cues, duration, params, describe=None):
    if not params.get("personalize"):
        params = params | {"preferences": {}, "known": set()}
    from .brief import fit, guidance, interests
    from .brief import focus as brief_focus

    brief = params.get("brief", {})
    profile = interests(brief)
    length = params["length"]
    kind = params["genre"]
    windows = []
    unreliable = unreliable_cues(cues)
    if unreliable:
        cues = []
    if kind == "Auto":
        kind = program.classify(params.get("sourceTitle", ""), cues, frames)
        if (
            brief.get("category") == "Technology"
            and kind in ("Interview", "Visual", "Commentary")
            and sum(bool(strategy.TECH.search(c["text"])) for c in cues) >= 3
        ):
            kind = "Demonstration"
        if brief.get("category") == "Gaming" and (
            kind in ("Visual", "Commentary", "Challenge")
            or kind == "Interview"
            and sum(bool(strategy.PLAY.search(c["text"])) for c in cues) >= 4
        ):
            kind = "Gaming"
    profile_kind = strategy.strategy(kind, brief)
    studio = params.get("quality") == "studio"
    if studio and profile_kind and (end_of_picture := picture_end(frames, duration)) < duration:
        duration = end_of_picture
        frames = frames[: int(duration)]
        cues = [c | {"end": min(c["end"], duration)} for c in cues if c["start"] < duration]
    chapters, chapter_index = program.topics(cues)
    story_mode = params.get("storyMode", False)
    topic = params.get("prompt", "").strip()
    if topic and not describe and not cues and not any(f.get("labels") for f in frames):
        raise ValueError(
            "Topic matching needs speech or recognizable visual subjects. Try another topic or clear the search."
        )
    arcs = {}
    if cues:
        # Give short complete plays a chance before long windows suppress them.
        lengths = [length]
        if studio and profile_kind and length >= 35 and not story_mode:
            lengths.append(round(length * (0.38 if profile_kind == "Gaming" else 0.6)))
        seen_windows = set()
        for i, target in product(range(len(cues)), lengths):
            cue = cues[i]
            prior = cues[i - 1] if i else None
            start = max(0, cue["start"] - 0.15)
            if prior:
                start = max(start, min(prior["end"], cue["start"]))
            clean = not prior or sentence_end(prior["text"]) or start - prior["end"] > 0.25
            if not clean and i % 3:
                continue
            group = boundary(cues, i, target)
            if studio and profile_kind == "Technology" and not story_mode and not topic:
                group = demonstration_end(group)
            if (i, len(group)) in seen_windows:
                continue
            seen_windows.add((i, len(group)))
            cuts = []
            if story_mode:
                joined = program.rejoin(cues, i, group, length, frames)
                if joined:
                    group, gap = joined
                    cuts = [gap]
            next_cue = i + len(group)
            end = min(duration, group[-1]["end"] + 0.2)
            if studio and story_mode:
                group, cuts, next_cue = narrative.assemble(cues, i, group, frames, length)
                end = min(duration, group[-1]["end"] + 0.2)
            if next_cue < len(cues):
                end = min(end, cues[next_cue]["start"])
            retained = end - start - sum(c["end"] - c["start"] for c in cuts)
            if cuts and retained > length * 1.35 + 0.4:
                continue
            if retained < min(8, length * 0.7, duration * 0.5):
                continue
            if story_mode and not studio and not cuts and (aside := program.story_cut(group)):
                omit, cut = aside
                if end - start - (cut["end"] - cut["start"]) >= min(8, length * 0.65):
                    group = group[:omit] + group[omit + 1 :]
                    cuts = [cut]
            text = " ".join(c["text"].lstrip(" ->") for c in group)
            arc_score, detail = arc(group, clean)
            if params.get("quality") == "studio":
                detail["alternatives"] = openings(group, extended=True)
            if group[0]["text"].strip(" ->")[:1].islower() and not clean:
                arc_score -= 12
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
            unresolved = text.rstrip().endswith(("?", "؟", "…")) or (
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
            if studio:
                audible, _ = narrative.retained_frames(frames, start, end, cuts)
                delta, evidence = narrative.evidence(group, audible)
                score += delta + narrative.opening_score(detail["opening"], text)
                if evidence:
                    reason += " " + evidence + "."
            if confidence is not None and confidence < 0.4:
                continue
            if kind in ("Comedy", "Challenge", "Gaming"):
                # Preserve activity immediately following the line, without cutting into a reply.
                stop = cues[next_cue]["start"] if next_cue < len(cues) else duration
                tail = frames[int(end) : int(end) + 2]
                if any(f["level"] > 0.04 or f["motion"] > 12 for f in tail):
                    end = max(end, min(end + 1.25, stop, duration))
                    score += 3
            if cuts:
                detail["alternatives"] = [
                    a for a in detail["alternatives"] if a["start"] < cuts[0]["start"]
                ]
                reason += " Joined source sections in order. Review the cut in Pacing."
                score += 5
            arcs[start, end] = (detail, chapters[chapter_index[i]], cuts)
            score += arc_score
            text = text.lstrip(" ->")
            title = f"{kind} · {int(start) // 60}:{int(start) % 60:02d}"
            windows.append((start, end, score, title, reason, text))
    if not cues or kind in ("Sport", "Demonstration", "Gaming", "Challenge"):
        anchors = set(range(0, max(1, len(frames)), max(1, length // 3)))
        # Preserve a short lead-in before the strongest visual changes in each region.
        for i in range(0, len(frames), length):
            region = frames[i : i + length]
            _, peak = visual(region)
            if region[peak]["motion"] > 15:
                anchors.add(max(0, i + peak - min(4, length // 4)))
        impacts = set()
        if studio and kind == "Gaming":
            for i in range(2, len(frames) - 2):
                if narrative.flash(frames, i):
                    impacts.add(max(0, i - min(4, length // 4)))
            anchors.update(impacts)
        # An action window must not bypass the dialogue editor mid-sentence.
        speech_edges = (
            [c["start"] for c in cues]
            if params.get("quality") == "studio"
            and (profile_kind or kind in ("Gaming", "Challenge"))
            else []
        )

        speech_candidates = bool(windows)
        for i in sorted(anchors):
            start = min(i, max(0, duration - length))
            if i in impacts and duration - i >= max(8, length * 0.5):
                start = i
            end = min(duration, start + length)
            # A visual candidate with speech would skip sentence boundaries and the story review.
            if speech_edges:
                next_line = bisect_right(speech_edges, start)
                if (
                    next_line
                    and cues[next_line - 1]["end"] > start
                    and cues[next_line - 1]["start"] < start
                ):
                    continue
                last = bisect_right(speech_edges, end - 0.001) - 1
                if last >= 0 and cues[last]["end"] > start:
                    # Sparse commentary can be too short for its own window.
                    if speech_candidates or cues[last]["end"] > end:
                        continue
            action = frames[int(start) : int(end)]
            if not action or (
                kind != "Music" and not any(f["motion"] > 2 or f["level"] > 0.015 for f in action)
            ):
                continue
            if kind in ("Challenge", "Gaming"):
                score = program.action_strength(action)
            else:
                score = min(55, max(f["motion"] + f["level"] * 120 for f in action))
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
        if any(min(b, end) - max(a, start) > 2 for a, b in params.get("avoid", [])):
            continue
        detail, chapter, cuts = (
            arcs.get((start, end), (None, None, [])) if passage else (None, None, [])
        )
        portion, source_times = narrative.retained_frames(frames, start, end, cuts)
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
        score += program.event_score(kind, portion, peak)
        if not passage and cues and kind in ("Gaming", "Challenge"):
            score -= 12
            if kind == "Challenge":
                # A loud interruption should not displace an understandable narrative.
                score -= 14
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
            if kind in ("Challenge", "Gaming", "Sport"):
                title = f"{kind} highlight · {int(start + peak) // 60}:{int(start + peak) % 60:02d}"
        # Search the visible subjects without treating label lists as spoken dialogue.
        subjects = (
            list(dict.fromkeys(label for f in portion for label in f.get("labels", [])))
            if topic or brief
            else []
        )
        impact = False
        if studio and not passage and kind in ("Gaming", "Challenge"):
            if any(f.get("soft") or f.get("black") for f in portion[:2]):
                score -= 16
            if kind == "Gaming":
                flashes = [
                    t for t in range(2, min(9, len(portion) - 2)) if narrative.flash(portion, t)
                ]
                if flashes:
                    peak = max(flashes, key=lambda t: portion[t]["red"])
                    impact = True
                    # Verify the aftermath without rewarding color changes alone.
                    reason = "A brief color change interrupts the action. Check the result."
                    title = (
                        f"Gaming highlight · {int(start + peak) // 60}:{int(start + peak) % 60:02d}"
                    )
        if studio and not passage and kind in ("Interview", "Podcast"):
            # Prefer visible conversation over titles, introductions and fast montages.
            visible = sum(bool(f["faces"]) for f in portion) / len(portion)
            score += 35 * (visible - 0.65)
            if duration > 600 and start < 35:
                score -= 18
        retained = end - start - sum(c["end"] - c["start"] for c in cuts)
        length_fit = max(0, 1 - abs(retained - length) / length)
        score += 8 * sound + 9 * motion + 10 * length_fit
        layout, x, note, focus = framing(portion, kind, start)
        if cuts:
            for point in focus:
                point["time"] = source_times[point["time"] - int(start)]
        if kind == "Music" and (layout == "fit" or (not sound and params.get("wide"))):
            layout, note = "blur", "Full video retained above a blurred background"
        panel = False
        column = None
        if (
            kind in ("Interview", "Podcast")
            and params.get("ratio") == "9:16"
            and params.get("wide")
        ):
            if studio and params.get("framing", "auto") == "auto":
                column = guest_column(portion)
            if column is not None:
                layout, x, note, focus = "slides", column, "Two guests above the shared screen", []
            elif stable_pair(portion):
                layout, x, note, focus = "stack", 50, "Two speakers • stacked portrait", []
            elif sum(2 <= len(f["faces"]) <= 4 for f in portion) >= 0.6 * len(portion):
                panel = True
                layout, x, note, focus = "fit", 50, "Panel · full scene", []
        if not passage and kind != "Music":
            score *= 0.76
            if kind == "Gaming":
                layout, x, focus, note = "fit", 50, [], "Full gameplay retained"
        relevance = fit(profile, passage, subjects)
        if relevance:
            score += relevance
            reason += " Matches this niche’s topics or goal."
        if (
            brief.get("category") in {"Technology", "Gaming", "Education"}
            and params.get("framing", "auto") == "auto"
            and kind in {"Demonstration", "Gaming"}
        ):
            layout, x, focus, note = (
                "fit",
                50,
                [],
                "Keep the full demonstration or gameplay in view",
            )
        # Preserve differences between strong stories before applying the score ceiling.
        if studio and passage and score > 75:
            score = 75 + (score - 75) * 0.6
        results.append(
            dict(
                genre=kind,
                chapter=chapter,
                cuts=cuts,
                start=round(start, 3),
                end=round(end, 3),
                score=min(100, round(score)),
                passage=passage,
                visual_terms=", ".join(subjects[:18]),
                impact=impact,
                panel=panel,
                guestColumn=column is not None,
                story=detail,
                subjects=labels,
                peak=round(max(start, min(end, source_times[peak])), 3),
                title=title,
                reason=reason,
                layout=layout,
                x=x,
                note=note,
                focus=focus,
            )
        )
        assess(results[-1], portion, params)
        strategy.weigh(results[-1], profile_kind)
        # Leave headroom for local review and compare unclipped scores within the shortlist.
        if passage and kind in (
            "Gaming",
            "Challenge",
            "Comedy",
            "Podcast",
            "Interview",
            "Commentary",
        ):
            results[-1]["score"] = round(results[-1]["score"] * 0.92)
    if params.get("fresh") and params.get("avoid") and not results:
        raise ValueError(
            "No new moments outside your kept clips. Turn off Skip kept moments or choose a shorter duration."
        )
    if params.get("semantic") and (cues or topic):
        from .context import rerank

        ranked = [c for c in results if c["passage"] or c["visual_terms"]]
        if topic and not ranked and not describe:
            raise ValueError(
                "No visual labels or speech found. Clear the moment search and try again."
            )
        if brief and not topic:
            rerank(ranked, topic, brief_focus(brief))
        else:
            rerank(ranked, topic)
        if topic and not describe:
            results = ranked
    from .preferences import adjust

    for c in results:
        delta = adjust(c, params.get("creatorRules", [])) if params.get("personalize") else 0
        if delta:
            c["ruleBonus"] = delta
            c["score"] = min(100, max(0, c["score"] + delta))
            c["reason"] += f" Your editorial preferences {delta:+d}."
    if params.get("quality") == "studio":
        resolved = [c for c in results if publishable(c) and not c["checks"]]
        if cues and any(c["passage"] for c in results) and not any(c["passage"] for c in resolved):
            resolved = [c for c in results if publishable(c)]
        if resolved:
            results = resolved
    limit = params.get("limit", 3) + params.get("reserve", 0)
    deep = params.get("editorial") and cues and kind != "Sport"
    # Bound MLX inference on long podcasts. Keep alternatives for the final review.
    budget = max(7, limit + 3) if deep else limit + 3 if describe and topic else limit
    if describe and params.get("quality") == "studio":
        budget = max(budget, limit + (6 if kind == "Gaming" else 2))
    if profile_kind and deep:
        budget = max(budget, 9)
    # A spare contender must not increase the vision or local model budget.
    if kind in params.get("extraGenres", ()):
        limit += 1
        if not describe and not deep:
            budget = max(budget, limit)
    top = shortlist(results, budget)
    if profile_kind == "Gaming":
        # Rules may appear much earlier than the decisive play. Keep them separate from clip speech.
        rules = [
            m.group().split()[0] + " per " + m.group().split()[-1].lower()
            for m in strategy.RULE.finditer(" ".join(c["text"] for c in cues))
        ]
        if len(rules) >= 2 and len(set(rules)) == 1:
            rule = rules[0]
            for c in top:
                if strategy.PLAY.search(c["passage"]):
                    c["gameRule"] = rule
    if describe and top:
        describe(top)
        for c in top:
            if studio and kind == "Gaming" and not c["passage"] and c.get("observation"):
                delta = narrative.play_evidence(c)
                if (
                    c["impact"]
                    and delta > 0
                    and c.get("outcome") in {"IMPACT", "REACTION"}
                    and not cues
                ):
                    # Keep the second beat and a short reaction instead of a long trailing walk.
                    if c["end"] - c["peak"] >= 6:
                        c["start"] = max(c["start"], c["peak"] - 2)
                    c["end"] = min(c["end"], c["peak"] + 11)
                    c["reason"] = "The encounter is followed by visible action. Review the outcome."
                elif c["impact"] and delta > 0 and narrative.gameplay(c["observation"]) <= 0:
                    c["checks"].append("Possible encounter. Check for a visible action and result.")
                    delta = 4
                if c["impact"] and delta < 0:
                    c["reason"] = (
                        "Motion changed, but the local scene review found no clear encounter."
                    )
                if c.get("outcome") in {"ROUTINE", "MENU"}:
                    c["checks"].append("The action leads into routine play or a menu.")
                if c.get("darkScene"):
                    c["checks"].append("Very dark action. Check visibility on a phone.")
                    delta -= 5
                c["score"] = max(0, min(100, c["score"] + delta))
                if delta > 0:
                    c["reason"] += " The local scene review suggests a play or encounter."
            if studio and kind == "Gaming" and c["passage"] and c.get("observation"):
                # Combat is optional. Tutorials and builds can have a payoff too.
                observation = c["observation"]
                if not strategy.mechanic_score(c["passage"]) and re.search(
                    r"\b(?:crafting table|inventory|menu|crafting screen)\b", observation, re.I
                ):
                    c["score"] = max(0, c["score"] - 14)
                elif narrative.gameplay(observation) > 0:
                    c["score"] = min(100, c["score"] + 6)
            if c.get("promo"):
                c["score"] = max(0, c["score"] - 22)
                c["checks"].append("Possible promotional card. Check the scene before sharing.")
        if studio and kind == "Gaming" and not cues and not topic:
            # Avoid filling the quota with menus or ordinary travel when we have a clear event.
            events = [
                c
                for c in top
                if c.get("outcome") in {"IMPACT", "REACTION"} and narrative.play_evidence(c) > 0
            ]
            if events:
                top = events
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

        spoken = [c for c in top if c["passage"]]
        review(spoken, cues, topic or guidance(brief))
        if params.get("quality") == "studio" and any(
            c.get("review", "").endswith("standalone") for c in top
        ):
            top = [c for c in top if not c.get("review", "").endswith("check context")]
        if profile_kind:
            for c in top:
                strategy.verify(c, profile_kind)
                c["strategy"] = profile_kind
            # On equal evidence prefer the more concise cut, preserving the original sequence.
            top.sort(key=lambda c: c["end"] - c["start"])
        top = shortlist(top, limit)
    for order, candidate in enumerate(top, 1):
        if not publishable(candidate):
            candidate["score"] = min(59, candidate["score"])
            candidate["review"] = "Review ending · check context"
        elif candidate.get("checks"):
            candidate["score"] = min(79, candidate["score"])
        if profile_kind:
            candidate["strategy"] = profile_kind
        candidate["editorialOrder"] = order
        candidate.pop("impact")
        candidate.pop("passage")
        candidate.pop("visual_terms")
        candidate.pop("_vector", None)
    return top[:limit]
