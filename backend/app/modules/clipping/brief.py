"""Use a frozen local audience brief. Manual clip settings always take priority."""

import re
import unicodedata

from app.core.db import INBOX, niche_id
from app.modules.niches.public import Niche

from .voices import read

INTERESTS = {
    "Gaming": "gameplay boss respawn loot victory clutch survival level win minecraft roblox",
    "Technology": "benchmark code screen software device app hardware feature performance model api demo laptop",
    "Education": "explain example steps lesson method learn tutorial",
    "Podcast": "interview conversation guest experience question story",
    "Business": "sales profit revenue growth investment startup costs",
    "Sports": "goal match score win champion tournament",
    "Entertainment": "challenge reaction reveal surprise twist",
    "Comedy": "joke funny punchline laugh prank",
}
OBJECTIVES = {
    "Education": "how why steps tutorial example install fix click",
    "Action": "win saved beat escape defeat score battle",
    "Story": "before after because finally instead until",
    "Comedy": "joke laugh funny prank",
}


def snapshot(db, options):
    settings = options.model_dump()
    if niche_id() == INBOX:
        return settings
    if settings.get("destination"):
        from fastapi import HTTPException

        from app.modules.niches.public import Account

        if not db.get(Account, settings["destination"]):
            raise HTTPException(404, "Select a connected account in this niche.")
    if not settings.get("personalize"):
        settings["destination"] = ""
    niche = db.get(Niche, niche_id())
    if "language" not in options.model_fields_set:
        settings["language"] = niche.profile.get("language", "auto")
    return settings | {
        "brief": niche.profile | {"version": niche.version},
        "creatorStyle": read(db, settings.get("creator")),
    }


def focus(brief):
    return " ".join(brief.get(k, "") for k in ("category", "topics", "audience")).strip()


def guidance(brief):
    if not brief:
        return ""
    return f"Audience preferences only. {focus(brief)}. Goal {brief.get('objective', 'Balanced')}. {brief.get('instructions', '')} Never add facts from the preferences."


def tokens(text):
    return set(re.findall(r"[\w+#\u0900-\u0963]+", unicodedata.normalize("NFC", text).casefold()))


def interests(brief):
    if not brief:
        return None
    category = brief["category"]
    return (
        tokens(INTERESTS.get(category, category)),
        tokens(brief.get("topics", "")),
        tokens(OBJECTIVES.get(brief.get("objective"), "")),
    )


def fit(profile, passage, labels):
    """Bound the boost so an isolated keyword never decides editorial quality."""
    if not profile:
        return 0
    category, topics, goal = profile
    terms = tokens(passage + " " + " ".join(labels))
    matches = terms & category
    objective = terms & goal
    return min(12, 2 * len(matches) + 4 * len(terms & topics) + 2 * len(objective))
