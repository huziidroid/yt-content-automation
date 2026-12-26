"""Niche-specific evidence, evaluated before deduplication and again after visual review."""

import re

TECH = re.compile(
    r"\b(?:laptops?|software|hardware|phones?|processors?|ram|displays?|cpu|gpu|devices?|apps?|code|features?|upgrade|linux|windows|benchmark|battery|keyboard|install)\b",
    re.I,
)
EXPLANATION = re.compile(
    r"\b(?:because|instead|except|compared|than|which means|so that|allows?|makes?|can|easier|costs?|better|worse|without|but|result)\b",
    re.I,
)
PLAY = re.compile(
    r"\b(?:elims?|eliminations?|kills?|shots?|hits?|fight|enemy|enemies|attack|push(?:ing)?|behind|hp|save|survive|loot|craft|build|defend|escape|chase|finish|boss|level|left|zone|target|match|goal)\b",
    re.I,
)
RESULT = re.compile(
    r"\b(?:won|lost|win|finished|down|out|eliminated|defeated|escaped|got (?:it|him|her|them)|saved|victory|no way|oh my|nice (?:shot|job)|amazing|finally|let's go|did it)\b",
    re.I,
)
HOUSEKEEPING = re.compile(
    r"\b(?:subscribe|donat\w*|super ?chat|thanks? (?:you )?(?:so much )?for (?:the|watching)|thank you so much|next video|follow me|in the chat|link in|watch (?:that|this) (?:right )?here|signing off|see you next)\b",
    re.I,
)
RULE = re.compile(
    r"[$£₹€]\d+(?:\.\d+)?\s+(?:a|for (?:each|a)|per|for every)\s+(?:kill|elimination|goal|win|point|round)\b",
    re.I,
)


def strategy(kind, brief):
    if kind == "Gaming" and brief.get("category") == "Gaming":
        return "Gaming"
    if kind == "Demonstration" and brief.get("category") == "Technology":
        return "Technology"


def weigh(c, profile):
    text = c["passage"]
    if not text or not profile:
        return
    words = text.split()
    intro = " ".join(words[:16])
    tail = " ".join(words[len(words) // 2 :])
    if profile == "Gaming":
        setup = bool(PLAY.search(intro) or RULE.search(text))
        event = len(set(PLAY.findall(text.lower()))) >= 2
        payoff = bool(RESULT.search(tail))
    else:
        setup = bool(TECH.search(intro) or "?" in intro)
        event = bool(TECH.search(text))
        payoff = bool(EXPLANATION.search(tail))
    delta = 6 * setup + 6 * event + 8 * payoff - 9 * (not event)
    if len(words) > 24 and len(set(w.lower().strip(".,!?") for w in words)) < len(words) * 0.35:
        delta -= 16
    if HOUSEKEEPING.search(intro) or HOUSEKEEPING.search(" ".join(words[-28:])):
        delta -= 35
        c["checks"].append("Possible promotion, donation or sign-off. Check the story.")
    if (
        profile == "Gaming"
        and len(words) > 10
        and text.lower().startswith(("thank", "let's go", "okay", "yeah", "nice job"))
    ):
        delta -= 12
    if profile == "Gaming":
        if re.search(
            r"\b(look out|wait|watch (?:out|it)|be careful|oh no|hurry|help|let's see)[.! ]*$",
            text,
            re.I,
        ):
            delta -= 23
            c["checks"].append("A warning ends this play. Check what happens next.")
        if re.search(
            r"\b(?:won|lost|victory|defeat|finished|eliminated|saved|got him|escaped)\b", tail, re.I
        ):
            delta += 10
        if re.search(r"(.{4,35}?)\1{3,}", text, re.I):
            delta -= 15
    if profile == "Technology":
        # A recurring technical subject should be identifiable near the start and payoff.
        from .headlines import terms

        words = c["passage"].split()
        shared = terms(" ".join(words[:20])) & terms(" ".join(words[-36:]))
        names = {
            w.lower().rstrip("s")
            for w in re.findall(r"\b(?:[A-Z]\w*[a-z][A-Z]\w+|[A-Za-z]+\d+\w*)", c["passage"])
        }
        if any(len(term) >= 4 and c["passage"].lower().count(term) >= 3 for term in shared & names):
            c["score"] += 12
        if re.match(
            r"^(especially|also|and|anyway|now if|then|well|that's|sure|of course)\b", text, re.I
        ):
            delta -= 15
        if re.search(
            r"\b(?:upgrade|buy|install|repair|save|cost|replace|recommend|faster|cheaper)\w*\b",
            tail,
            re.I,
        ):
            delta += 7
    if event and payoff:
        c["reason"] += (
            " Gameplay and a later reaction appear together."
            if profile == "Gaming"
            else " A technical detail leads into an explanation or comparison."
        )
    c["score"] = max(0, round(0.8 * c["score"] + delta))


def verify(c, profile):
    """Keep model votes bounded. A noisy transcript or a single frame cannot prove a win."""
    if not c["passage"]:
        return
    visible = c.get("observation", "")
    if profile == "Gaming":
        action = bool(
            re.search(
                r"\b(?:game|gameplay|player|gun|shoot\w*|aim\w*|enemy|attack\w*|combat|weapon|battle|character|vehicle)\b",
                visible,
                re.I,
            )
        )
        if visible and not action:
            c["score"] -= 14
        if c.get("outcome") in ("IMPACT", "REACTION"):
            c["score"] += 8
        if c.get("outcome") == "MENU":
            c["score"] -= 18
        opening = c["passage"][:90]
        ending = c["passage"][-95:]
        # A warning followed by a change in play beats a cut ending at the warning.
        if re.search(
            r"\b(?:behind you|watch (?:out|your)|look out|incoming|ambush)\b", opening, re.I
        ) and RESULT.search(c["passage"][25:]):
            c["score"] += 12
        if re.search(
            r"\b(?:get (?:this|that|him|her)|look out|don't fight|incoming|hurry|watch out|be careful)\b",
            ending,
            re.I,
        ) and not RESULT.search(ending):
            c["score"] -= 23
            c["checks"].append("Check the outcome after the final call to action.")
    if profile == "Technology":
        # A recurring technical subject should be identifiable near the start and payoff.
        from .headlines import terms

        words = c["passage"].split()
        shared = terms(" ".join(words[:20])) & terms(" ".join(words[-36:]))
        names = {
            w.lower().rstrip("s")
            for w in re.findall(r"\b(?:[A-Z]\w*[a-z][A-Z]\w+|[A-Za-z]+\d+\w*)", c["passage"])
        }
        if any(len(term) >= 4 and c["passage"].lower().count(term) >= 3 for term in shared & names):
            c["score"] += 12
        if re.match(
            r"(?i)^(?:in this (?:episode|video)|today we|let's talk|we're going to)", c["passage"]
        ):
            c["score"] -= 26
        if re.search(
            r"(?i)\b(?:buy|upgrade|cost|install|replace|fix|save|avoid)\b", c["passage"][:300]
        ):
            c["score"] += 7
    if profile == "Gaming":
        # Keep rapid commands with a concrete state change. Repeated commentary is not a hook.
        if re.search(
            r"\b(?:behind you|incoming|watch your|look out)\b", c["passage"][:45], re.I
        ) and re.search(r"\b(?:left|down|finished|escaped|won)\b", c["passage"][45:], re.I):
            c["score"] += 9
        if re.search(r"(.{6,32}?)\1{2,}", c["passage"], re.I):
            c["score"] -= 6
    if not c.get("review") or c["review"].startswith("Unrated"):
        c["checks"].append("Local story review was inconclusive. Check the setup and ending.")
    if c.get("review", "").endswith("check context"):
        c["checks"].append("Check the setup and outcome against the surrounding footage.")
    c["score"] = max(0, min(100, c["score"]))


def game_post(text, rule):
    """Name the stakes from the recording and quote the actual call, never invent a result."""
    if not rule:
        return
    calls = [
        s.strip(" ->")
        for s in re.split(r"(?<=[.!?])\s+", text)
        if 6 <= len(s) <= 100 and s.endswith(("!", "?", "."))
    ]
    if not calls:
        return
    patterns = [
        (r"\b(\d+ seconds?)\b.{0,30}\bzone\b.{0,18}\bmove", r"\1 Before the Zone Moves"),
        (r"\b(\d+|one|two|three|four|five|six|seven|eight|nine|ten) left\b", r"\1 Left"),
        (r"\b(one|1) hp\b", r"\1 HP"),
        (
            r"\b(?:push|fight|shots?)\b.{0,75}\b(stairwell|bridge|rooftop|tower|window|roof|door|hill)\b",
            r"Pressure at the \1",
        ),
        (r"\b(\d+) (elims?|eliminations?|kills?)\b", r"\1 \2"),
    ]
    for pattern, label in patterns:
        m = re.search(pattern, text, re.I)
        if not m:
            continue
        hook = m.expand(label).replace("seconds ", "Seconds ")
        if "elims" in hook.lower():
            hook = hook.replace("elims", "Eliminations")
        hook = hook[:1].upper() + hook[1:]
        title = f"{hook} · {rule.replace(' ', '-')} Challenge"
        line = next(
            (s for s in calls if re.search(r"\b" + re.escape(m.group(1)) + r"\b", s, re.I)), None
        )
        if not line:
            continue
        # Attach a later call when it records a concrete turn rather than generic cheers.
        turn = next(
            (
                s
                for s in reversed(calls)
                if text.find(s) > text.find(line)
                and re.search(
                    r"\b(?:left|won|escaped|both down|finished|eliminated|victory)\b", s, re.I
                )
            ),
            None,
        )
        summary = f"{rule} on the line. “{line}”" + (f" → “{turn}”" if turn else "")
        return dict(
            title=title,
            coverText=hook,
            socialCaption=summary,
            captionsByPlatform={"youtube": summary, "instagram": summary, "tiktok": title},
            headlines=[dict(title=title, score=1)],
        )


def demo_topic(speech):
    """Pair a recurring product with a demonstrated feature, before the first frame."""
    from collections import Counter

    if not re.search(r"\b(?:the|this|they|you|are|with|has|have|that)\b", speech, re.I):
        return None
    products = Counter(re.findall(r"\b[A-Z][a-z]+[A-Z][a-zA-Z0-9]+\b", speech))
    if not products:
        return None
    name, count = products.most_common(1)[0]
    if count < 3:
        return None
    product = name.removesuffix("s") if name.endswith("s") and name[:-1] in products else name
    systems = re.findall(r"\b(?:Android|Windows|Linux|Chrome OS|macOS|iOS)\b", speech)
    system, mentions = Counter(systems).most_common(1)[0] if systems else (None, 0)
    if mentions >= 2 and re.search(
        r"\b(?:runs?|running|install|compatibility|compatible|supports?)\b", speech, re.I
    ):
        return f"{product} + {system}", f"{name} and {system} — How Well Do They Work Together?"
    if not re.search(r"\b(?:modern|older|newer|changed|used to)\b", speech, re.I):
        return None
    if re.search(r"\bupgrad\w+", speech, re.I) and re.search(
        r"\b(?:CPUs?|GPUs?|RAM|storage|battery|SSD|memory)\b", speech, re.I
    ):
        return f"{product} upgrades?", f"{product} Upgrades — What Changed Over Time?"
    return f"{product} then vs now", f"{name} Then and Now — What Changed?"
