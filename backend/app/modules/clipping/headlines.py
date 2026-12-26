"""Rank a small local shortlist. Scores are editorial signals, never predictions of reach."""

import re
from unicodedata import normalize

COMMON = set(
    "will why when where what does that those could should and the are but for with from have this then how you her she him they their was its can has one into your out about more than there here who his now just did then my all other these been must they speaker believes thinks says would while or in it is of as if so at then also really takes vs too and to be into him on he she we were they an are had going make before के को से पर थे किया और गया था थी क्या तो रहा है में एक लिए करके था".split()
)
RISK = re.compile(
    r"\b(?:wins?|winner|dead|dies|died|crash(?:es|ed)?|explosions?|destroyed|record|first|last|only|guarantees?|never|always|actually|billion|million|trillion|secret|faster|slower|beats?|before|ahead|kills?|lands?|earlier|doubles?|defeats?|unexpected|proves?|reaches|reveals?|failed|refused|collapses?|lifts?|crushes|explodes?|takes off|offline|online|hiding|secretly|lied|betrayed|overtakes?|defies|dating|killed|guaranteed|bankrupt|rush(?:es|ed)?|safer|worse|denied|denies|prevented|banned|blocked|approved|permission|allowed|forbidden|stopped|forced|reversed|admits?|caused|causes|thanks to|because|reacts?|reacted|flies|flew|takes flight|rejected|impossible)\b",
    re.I,
)
HOOK = re.compile(
    r"\b(why|how|what|when|until|instead|despite|but|yet|versus|vs|without|after|before|क्यों|कैसे|लेकिन|फिर)\b",
    re.I,
)


def terms(text):
    text = normalize("NFC", text).casefold()
    return {
        (
            word[:-1]
            if len(word) > 4 and word.endswith("s") and not word.endswith(("ss", "us"))
            else word
        )
        for word in re.findall(r"[\w\u0900-\u097f]+", text)
        if len(word) > 1 and word not in COMMON
    }


def grounded(text, evidence):
    if not text or re.search(r"https?://|www\.|[{}=#]|\.{3}|…", text, re.I):
        return False
    numbers = r"\d+(?:[.,]\d+)*"
    if set(re.findall(numbers, text)) - set(re.findall(numbers, evidence)):
        return False
    source = terms(evidence)
    if any(not re.search(r"\b" + re.escape(w) + r"\b", evidence, re.I) for w in RISK.findall(text)):
        return False
    names = re.findall(r"\b(?:[A-Z]{2,}|[A-Z][a-z]+[A-Z]\w*)\b", text)
    if any(
        n.casefold() not in source and n.casefold() not in evidence.lower().replace(" ", "")
        for n in names
    ):
        return False
    words = terms(text)
    return len(words & source) >= max(1, len(words) * 0.30) or bool(
        re.search(r"[\u3400-\u9fff]", text)
    )


def rank(candidates, evidence, previous, style, visual=False):
    choices = []
    subject = terms(evidence)
    payoff = terms(" ".join(evidence.split()[len(evidence.split()) // 2 :]))
    for title, cover in candidates:
        if not 5 <= len(title) <= 85 or not grounded(title, evidence):
            continue
        if (
            not visual and evidence.casefold().startswith(title.casefold())
        ) or title.casefold() in previous:
            continue
        words = terms(title)
        if any(
            len(words & other) / max(1, len(words | other)) >= 0.8
            for other in [terms(c["title"]) for c in choices]
        ):
            continue
        count = len(words & subject)
        if re.search(r"(?i)^(title|headline|clip|option|video|caption)\s*:", title):
            continue
        if len(words - subject) > max(2, len(words) // 2):
            continue
        if (count < min(len(words), 2) and len(subject) > 3) or (
            visual and count < 0.75 * len(words)
        ):
            continue
        question = title.endswith(("?", "？", "؟"))
        if visual and question and words - subject:
            # A speculative verb can turn two visible details into a fictional interaction.
            continue
        detail = min(4, count) * 6 + round(28 * count / max(1, len(words)))
        end = min(2, len(words & payoff)) * 6
        interest = 26 * question + 8 * bool(HOOK.search(title))
        if visual:
            interest += 12 * (len(title) <= 52)
            interest -= 5 * bool(re.search(r"(?i)\b(person|man|people|men)\b", title))
            interest += 12 * bool(re.search(r"\b\w{3,}(?:ing|es|s)\b", title, re.I))
            interest -= 16 * bool(
                re.search(
                    r"\b(background|wearing|shirt|hat|outfit|clothing|camera|text)\b", title, re.I
                )
            )
        if not question and len(words - subject) >= 2:
            interest -= 10
        if not question and re.search(r"\b(will|most|never|every|guaranteed)\b", title, re.I):
            interest -= 15
        if re.search(r"[\u0900-\u097f]", title):
            # Favor a distinct, compact spoken hook over long fragments of automatic ASR.
            interest += 20 * (4 <= len(title.split()) <= 6)
            interest -= 12 * title.endswith(("था", "थे", "थी"))
        length = max(0, 12 - 2 * abs(len(title.split()) - style.get("titleWords", 8)))
        familiar = any(p.split()[:2] == title.casefold().split()[:2] for p in previous)
        fit = 30 if style.get("question") == question else 0
        score = detail + end + interest + length + fit - 4 * familiar
        if len(cover) > 40 or not grounded(cover, evidence) or (visual and terms(cover) - subject):
            cover = ""
        choices.append(dict(title=title, cover=cover, score=score))
    return sorted(choices, key=lambda c: -c["score"])


def alternatives(raw):
    for line in raw.splitlines()[:6]:
        text = re.sub(r"^(?:\d+[.)]\s*|[-*]\s*)", "", line.strip()).strip('"“” *')
        text = re.sub(r"^(?:clip|video|title|headline)\s*:\s*", "", text, flags=re.I)
        if text and not text.endswith(":"):
            yield text, ""


def cover_phrase(title, proposal, evidence):
    """Keep a useful short hook, otherwise lift a complete phrase from the title."""
    subject = terms(title)
    if (
        2 <= len(proposal) <= 38
        and len(terms(proposal) & subject) >= 2
        and terms(proposal) <= terms(evidence) | subject
        and grounded(proposal, evidence)
    ):
        return proposal
    if len(title) <= 34:
        return title
    parts = re.split(r"\s+(?:on|with|at|in|across|from|to|of|for|by|through)\s+", title, flags=re.I)
    phrases = [p.strip(" .?!") for p in parts if len(p) <= 36 and len(terms(p)) >= 2]
    if phrases:
        best = max(reversed(phrases), key=lambda p: len(terms(p) & terms(evidence)))
        return best + ("?" if title.endswith("?") else "")
    if len(title) <= 48:
        return title
    return ""
