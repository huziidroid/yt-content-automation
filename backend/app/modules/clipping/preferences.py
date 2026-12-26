"""Local review decisions only. Read a small projection, never transcripts or videos."""

from collections import defaultdict
from datetime import datetime

from sqlalchemy import func, select

from app.core.db import niche_id
from app.modules.jobs.public import Job
from app.modules.niches.public import Account, Niche
from app.modules.projects.public import Project

from .public import Draft


def history(asset, same_source, since=None, destination="", genre="Auto"):
    return (
        select(
            Project.asset,
            Draft.decision,
            Draft.info["start"].as_float(),
            Draft.info["end"].as_float(),
            Draft.info["story"]["hook"].as_string(),
            Draft.info["payoff"].as_string(),
            Draft.info["genre"].as_string(),
        )
        .join(Project, Project.id == Draft.project)
        .where(
            Project.deleted_at.is_(None),
            Draft.created >= datetime.fromisoformat(since) if since else True,
            Draft.job.in_(
                select(Job.id).where(
                    Job.params["brief"]["learnFrom"].astext == since,
                    func.coalesce(Job.params["destination"].astext, "") == destination,
                    func.coalesce(Job.params["genre"].astext, "Auto") == genre,
                )
            )
            if since
            else True,
            Project.asset == asset if same_source else Project.asset != asset,
            Draft.decision.in_(["keep", "reject"]) if not same_source else Draft.decision == "keep",
        )
        .order_by(Draft.created.desc())
        .limit(None if same_source else 250)
    )


def preferences(db, asset, params):
    result = {}
    since = params.get("brief", {}).get("learnFrom")
    if params.get("fresh"):
        result["avoid"] = [
            (a, b)
            for _, _, a, b, *_ in db.execute(history(asset, True))
            if a is not None and b is not None
        ]
    if eligible(db, params):
        votes = defaultdict(dict)
        known = set()
        for source, decision, _, _, hook, payoff, genre in db.execute(
            history(asset, False, since, params.get("destination", ""), params.get("genre", "Auto"))
        ):
            if hook and genre:
                votes[genre, hook].setdefault(source, 1 if decision == "keep" else -1)
            if payoff and decision == "keep":
                known.add(payoff)
        result["preferences"] = {
            key: round(5 * sum(v.values()) / len(v)) for key, v in votes.items() if len(v) >= 3
        }
        result["known"] = known
    return result


def freeze(db, params):
    if not params.get("fresh") and not params.get("personalize"):
        return {}
    values = preferences(db, params["asset"], params)
    return dict(
        owner=niche_id(),
        period=params.get("brief", {}).get("learnFrom"),
        destination=params.get("destination", ""),
        genre=params.get("genre", "Auto"),
        creatorRules=rules(db, params),
        avoid=values.get("avoid", []),
        known=sorted(values.get("known", [])),
        votes=[
            [genre, hook, score] for (genre, hook), score in values.get("preferences", {}).items()
        ],
    )


def restored(frozen):
    return dict(
        avoid=frozen.get("avoid", []),
        known=set(frozen.get("known", [])),
        preferences={(genre, hook): score for genre, hook, score in frozen.get("votes", [])},
    )


def eligible(db, params):
    if not params.get("personalize") or niche_id() in ("inbox", "*"):
        return False
    niche = db.get(Niche, niche_id())
    destination = params.get("destination")
    period = params.get("brief", {}).get("learnFrom")
    return bool(
        niche
        and period
        and period == niche.profile.get("learnFrom")
        and (not destination or db.get(Account, destination))
    )


def rules(db, params):
    from app.modules.analytics.public import Rule

    if not eligible(db, params):
        return []
    return sorted(
        db.scalars(
            select(Rule.code).filter_by(
                niche_id=niche_id(),
                period=params["brief"]["learnFrom"],
                account=params.get("destination") or None,
                genre=params.get("genre", "Auto"),
                active=True,
            )
        )
    )


def for_job(db, params):
    """Re-check scope and revocations even on a retry of an immutable job."""
    frozen = params.get("reviewHistory", {})
    values = dict(creatorRules=[], preferences={}, known=set(), avoid=[])
    if (
        frozen.get("owner") != niche_id()
        or frozen.get("destination") != params.get("destination", "")
        or frozen.get("genre") != params.get("genre", "Auto")
        or frozen.get("period") != params.get("brief", {}).get("learnFrom")
    ):
        return values
    if params.get("fresh"):
        values["avoid"] = frozen.get("avoid", [])
    if eligible(db, params):
        saved = restored(frozen)
        values.update(known=saved["known"], preferences=saved["preferences"])
        values["creatorRules"] = sorted(
            set(frozen.get("creatorRules", [])) & set(rules(db, params))
        )
    return values


CODES = ("action", "resolve", "demo", "context", "short")


def adjust(candidate, selected):
    import re

    from .strategy import EXPLANATION, PLAY, RESULT, TECH

    if not selected or not candidate.get("passage") or candidate.get("checks"):
        return 0
    text = candidate["passage"]
    start = " ".join(text.split()[:15])
    threat = re.search(
        r"\b(?:danger|warning|rush|run|hamla|dushman|khatra|goli|bachao)\b|हमला|दुश्मन|खतरा|गोली|बचाओ",
        start,
        re.I,
    )
    outcome = re.search(
        r"\b(?:jeeta|jeeti|jeet|haar|bach gaya|bach gayi)\b|जीत|हार गए|बच निकले",
        text[len(text) // 2 :],
        re.I,
    )
    explanation = EXPLANATION.search(text) or re.search(
        r"\b(?:kyunki|isliye|isiliye|bina|lekin|behtar)\b|क्योंकि|इसलिए|बिना|लेकिन|बेहतर", text, re.I
    )
    technology = TECH.search(start) or re.search(r"बैटरी|स्क्रीन|सॉफ्टवेयर|लैपटॉप|फ़ोन|फोन|प्रोसेसर", start)
    matches = [
        "action" in selected and (PLAY.search(start) or threat),
        "resolve" in selected and (RESULT.search(text[len(text) // 2 :]) or outcome),
        "demo" in selected and technology and explanation,
        "context" in selected
        and ("?" in start or (explanation and explanation.start() < len(start))),
        "short" in selected and candidate.get("end", 999) - candidate.get("start", 0) <= 30,
    ]
    return min(5, 3 * sum(map(bool, matches)))
