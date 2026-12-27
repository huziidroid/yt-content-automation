"""Small, inspectable checks. Scores describe the edit, never predicted views."""

import hashlib
import re
from statistics import median

from .narrative import retained_frames
from .story import DEPENDENT, sentence_end


def payoff(text):
    words = re.findall(r"[\w\u0900-\u097f]+", text.casefold())
    if len(words) < 12:
        return None
    return hashlib.sha256(" ".join(words[-10:]).encode()).hexdigest()[:24]


def assess(c, portion, params):
    speech, story = c["passage"], c["story"]
    checks = []
    if speech:
        if re.search(r"[\u0900-\u097f]", speech) and re.search(r"[\u4e00-\u9fff]", speech):
            checks.append("Unexpected script change. Check transcript language.")
        if DEPENDENT.search(speech):
            checks.append("Opening may refer to an earlier speaker or subject.")
        if (
            not sentence_end(speech)
            or speech.endswith(("?", "؟"))
            or story["kind"] == "Open question"
        ):
            checks.append("Check the ending for a complete answer.")
        c["payoff"] = payoff(speech)
        if c["payoff"] and c["payoff"] in params.get("known", set()):
            c["score"] -= 15
            checks.append("A kept clip from another recording has the same ending.")
        delta = params.get("preferences", {}).get((c["genre"], story["hook"]), 0)
        if delta:
            c["score"] += delta
            c["reason"] += f" Local keep and reject history {delta:+d}."
    if speech and speech[:1].islower():
        checks.append("Check whether the first words need an earlier sentence.")
    if portion and all(f.get("black", False) for f in portion[:2]):
        checks.append("Dark opening. Check the first frames.")
        c["score"] -= 16
    c["checks"] = checks
    c["score"] = min(100, max(0, round(c["score"] - 6 * len(checks))))


def publishable(c):
    """Reject a false standalone verdict on speech with a visibly unfinished ending."""
    if not c["passage"]:
        return True
    text = c["passage"].rstrip()
    return (
        sentence_end(text)
        and not text.endswith(("?", "؟"))
        and c["story"]["kind"] != "Open question"
    )


def facecam(frames):
    """Require a persistent small reaction camera in one lower corner."""
    if len(frames) < 6:
        return None
    for left in (True, False):
        matches = 0
        for frame in frames:
            faces = list(zip(frame["faces"], frame.get("bands", [])))
            if faces and all(
                (x < 0.41 if left else x > 0.59) and 0.48 < top and bottom - top < 0.34
                for x, (top, bottom) in faces
            ):
                matches += 1
        if matches >= 0.68 * len(frames):
            return 0 if left else 100
    return None


def guest_column(frames):
    """Both guests share a narrow side panel, so horizontal speaker cuts add nothing."""
    centers = [
        (a + b) / 2
        for f in frames
        if len(f["faces"]) == 2
        for a, b in [f["faces"]]
        if abs(a - b) < 0.15
    ]
    if len(centers) < max(4, len(frames) * 0.8) or max(centers) - min(centers) > 0.15:
        return None
    x = median(centers)
    return round(100 * x) if x < 0.25 or x > 0.75 else None


def presenter(frames):
    """A large moving face alongside static poster faces or a small inset."""
    centers = []
    for f in frames:
        pairs = zip(f["faces"], f.get("bands", []))
        foreground = [x for x, (top, bottom) in pairs if bottom - top >= 0.27]
        if len(foreground) == 1:
            centers.append(foreground[0])
    if len(centers) < max(6, 0.72 * len(frames)):
        return None
    if 0.025 < max(centers) - min(centers) < 0.29:
        return round(100 * median(centers))
    return None


def shot_centers(frames, times):
    """Hold the subject between cuts. Require two samples to follow a new close-up."""
    targets = []
    for i, f in enumerate(frames):
        faces = f["faces"]
        if len(faces) != 1:
            continue
        x = faces[0]
        if i + 1 < len(frames):
            following = frames[i + 1]["faces"]
            if len(following) != 1 or abs(following[0] - x) > 0.12:
                continue
            x = (x + following[0]) / 2
        elif not f.get("cut"):
            continue
        center = round(100 * x)
        if not targets or (
            abs(center - targets[-1]["x"]) >= 13 and times[i] - targets[-1]["time"] >= 2
        ):
            target = dict(time=times[i], x=center)
            if targets and not f.get("cut") and abs(targets[-1]["x"] - center) < 30:
                target["glide"] = True
            targets.append(target)
    if not targets or len(targets) > 17 or targets[0]["time"] - times[0] > 4:
        return None
    # Do not choose a side in wide conversations with no reliable close-up.
    if sum(len(f["faces"]) == 1 for f in frames) < len(frames) * 0.4:
        return None
    return targets[0]["x"], targets[1:]


def finish(moment, frames, info, options):
    """Plan framing and caption placement once per clip to prevent jitter."""
    start, end = moment["start"], moment["end"]
    portion, times = retained_frames(frames, start, end, moment.get("cuts", []))
    checks = moment.setdefault("checks", [])
    moment["master"] = bool(
        options.get("master")
        and info["audio"]
        and options.get("language") != "off"
        and moment.get("genre") != "Music"
    )
    if not portion:
        return
    if options.get("framing", "auto") == "auto" and moment["layout"] == "fill":
        if (
            not moment.get("trackedSpeaker")
            and sum(bool(f["faces"]) for f in portion) < len(portion) * 0.3
        ):
            moment.update(
                layout="fit", focus=[], note="Kept the full scene because tracking was uncertain."
            )
        elif (
            sum(len(f["faces"]) > 1 for f in portion) >= len(portion) * 0.45
            and any(f.get("cut") for f in portion)
            and moment.get("focus")
            and moment["genre"] in ("Interview", "Podcast")
            and options.get("wide")
            and options.get("ratio") == "9:16"
        ):
            moment.update(layout="stage", note="Speaker with full scene · " + moment["note"])
    if (
        options.get("framing", "auto") == "auto"
        and options.get("wide")
        and options.get("ratio") == "9:16"
    ):
        side = facecam(portion) if moment["genre"] in ("Gaming", "Challenge") else None
        if moment["layout"] == "fit" and moment["genre"] in ("Interview", "Podcast", "Commentary"):
            center = presenter(portion)
            if center is not None:
                moment.update(
                    layout="stage", x=center, focus=[], note="Main presenter above the full panel"
                )
            else:
                moment.update(layout="blur", note="Full conversation retained · check the speaker")
        if side is not None:
            moment.update(
                layout="reaction",
                x=side,
                focus=[],
                note="Gameplay above the reaction camera · check the sides of the game",
            )
        elif (
            moment["genre"] == "Gaming"
            and moment.get("peakSubject") == "HOSTILE"
            and moment["layout"] == "fit"
            and options.get("quality") == "studio"
        ):
            moment.update(
                layout="night" if moment.get("darkScene") else "fill",
                x=50,
                focus=[],
                note="Lift shadows and keep a wider view of the action"
                if moment.get("darkScene")
                else "Center on the encounter · check the edges of the game",
            )
        elif (
            moment["genre"] == "Gaming"
            and moment.get("observation")
            and moment["layout"] == "fit"
            and options.get("quality") == "studio"
        ):
            # Keep menus and scoreboards readable. First-person action can use more height.
            if re.search(
                r"\b(?:player|first.person|crosshair)\b", moment["observation"], re.I
            ) and not re.search(
                r"\b(?:menu|crafting|inventory|scoreboard|interface|map)\b",
                moment["observation"],
                re.I,
            ):
                moment.update(
                    layout="action",
                    x=50,
                    focus=[],
                    note="Larger central play area · check HUD edges",
                )
            else:
                moment.update(layout="blur", focus=[], note="Full game view with the HUD intact")
        elif (
            (
                moment["genre"] == "Gaming"
                or (
                    moment["genre"] == "Challenge"
                    and sum(bool(f["faces"]) for f in portion) < 0.2 * len(portion)
                )
            )
            and moment["layout"] == "fit"
            and options.get("quality") == "studio"
        ):
            moment.update(
                layout="stage",
                x=50,
                focus=[],
                note="Close-up of the action above the full scene",
            )
        elif moment["layout"] == "fit" and moment["genre"] in (
            "Gaming",
            "Challenge",
            "Visual",
            "Sport",
            "Demonstration",
        ):
            moment.update(layout="blur", note="Full scene retained over a blurred background")
    if options.get("quality") == "studio" and options.get("framing", "auto") == "auto":
        # Keep a cutaway in frame rather than chasing a face through a panel.
        speakers = [f["faces"][0] for f in portion if len(f["faces"]) == 1]
        if moment["genre"] in ("Interview", "Podcast", "Commentary"):
            if (
                moment["layout"] == "fill"
                and not moment.get("trackedSpeaker")
                and len(speakers) < 0.7 * len(portion)
            ):
                if options.get("wide") and options.get("ratio") == "9:16":
                    moment.update(layout="stage", note="Close-up above the full conversation")
                else:
                    moment.update(layout="blur", focus=[], note="Wide shot for changing speakers")
            if (
                options.get("wide")
                and options.get("ratio") == "9:16"
                and moment["layout"] in ("stage", "blur")
                and not moment.get("trackedSpeaker")
                and not moment.get("guestColumn")
                and (plan := shot_centers(portion, times))
            ):
                moment.update(
                    layout="action" if options.get("storyMode") else "stage",
                    x=plan[0],
                    focus=plan[1],
                    note="Follow close-ups in a single wider crop"
                    if options.get("storyMode")
                    else "Follow close-ups above the full conversation",
                )
            if moment["layout"] == "fill" and len(speakers) >= 0.8 * len(portion):
                centered = max(speakers) - min(speakers) < 0.19
                safe = all(0.07 < a and b < 0.93 for f in portion for a, b in f.get("bands", []))
                moment["pushIn"] = centered and safe and end - start >= 6
        if (
            options.get("storyMode")
            and options.get("wide")
            and options.get("ratio") == "9:16"
            and moment["genre"] == "Challenge"
            and moment["layout"] == "blur"
            and (plan := shot_centers(portion, times))
        ):
            moment.update(
                layout="action",
                x=plan[0],
                focus=plan[1],
                note="Follow the main participant between shots",
            )
    if options.get("captions") and options.get("words"):
        moment["position"] = "lower"
    if moment["layout"] == "slides":
        moment["position"] = "middle"
    elif moment["layout"] in ("stage", "reaction"):
        moment["position"] = "middle"
    elif moment["layout"] == "stack":
        moment["position"] = "middle"
    elif moment["layout"] == "fill":
        bottom = sum(any(b > 0.73 for _, b in f.get("bands", [])) for f in portion)
        top = sum(any(a < 0.27 for a, _ in f.get("bands", [])) for f in portion)
        if bottom > len(portion) * 0.2 and top < bottom:
            moment["position"] = "top"
    if (
        options.get("framing", "auto") == "auto"
        and options.get("wide")
        and options.get("ratio") == "9:16"
        and moment["genre"] in ("Gaming", "Demonstration")
        and options.get("brief", {}).get("category") in ("Gaming", "Technology")
    ):
        game = moment["genre"] == "Gaming"
        # Only split the picture for a distinct, persistent reaction camera.
        # Keep controls, text and product edges visible in a single full-width shot.
        if moment["layout"] != "reaction":
            plan = None if game else shot_centers(portion, times)
            screen = re.search(
                r"\b(menu|interface|inventory|settings|text|document|scoreboard|diagram)\b",
                moment.get("observation") or "",
                re.I,
            )
            layout = "action"
            if screen or (not game and not moment.get("observation")):
                layout = "blur"
            elif plan:
                layout = "fill"
            elif moment.get("darkScene"):
                layout = "night"
            moment.update(
                layout=layout,
                x=plan[0] if plan and layout == "fill" else 50,
                focus=plan[1] if plan and layout == "fill" else [],
                position="lower",
                note="Keep the entire screen visible"
                if layout == "blur"
                else "Follow the subject in a single view",
            )
        moment.update(size=16, pushIn=False)
    if moment.get("review", "").endswith("check context"):
        checks.append("The local editor flagged missing context.")
    moment["outputSeconds"] = round(
        end - start - sum(c["end"] - c["start"] for c in moment.get("cuts", [])), 3
    )
    moment["status"] = (
        "Review"
        if checks or moment.get("speakerWarning") or moment.get("visualWarning")
        else "Checked"
    )
