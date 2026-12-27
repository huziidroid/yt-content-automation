"""Local review decisions only. Read a small projection, never transcripts or videos."""

from collections import defaultdict
from datetime import datetime

from sqlalchemy import and_, func, select

from app.core.db import niche_id
from app.modules.jobs.public import Job
from app.modules.niches.public import Account, Niche
from app.modules.projects.public import Project

from .public import Draft


def same_audience(destination):
    """Legacy jobs could set the watch account separately from the review account."""
    saved = func.nullif(Job.params["destination"].astext, "")
    pinned = func.nullif(Job.params["feedbackScope"]["account"].astext, "")
    owner = Job.params["feedbackScope"]["owner"].astext
    return and_(
        func.coalesce(saved, pinned, "") == destination,
        pinned.is_(None) | (pinned == destination),
        owner.is_(None) | (owner == niche_id()),
    )


def history(asset, same_source, since=None, destination="", genre="Auto", personal=True):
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
                select(Job.id)
                .correlate(Draft)
                .where(
                    Job.niche_id == niche_id(),
                    Job.project == Draft.project,
                    Job.kind == "clip",
                    Job.params["personalize"].as_boolean().is_(personal),
                    Job.params["brief"]["learnFrom"].astext == since,
                    same_audience(destination),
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
        personal = bool(params.get("personalize"))
        target = params.get("destination") or (params.get("feedbackScope") or {}).get("account", "")
        result["avoid"] = [
            (a, b)
            for _, _, a, b, *_ in db.execute(
                history(asset, True, since, target, params.get("genre", "Auto"), personal)
            )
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
        and (
            not destination
            or db.scalar(select(Account.id).filter_by(id=destination, niche_id=niche_id()))
        )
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
        niche = db.get(Niche, niche_id())
        audience = params.get("destination") or (params.get("feedbackScope") or {}).get("account")
        if (
            niche
            and frozen.get("period") == niche.profile.get("learnFrom")
            and (not audience or db.get(Account, audience))
        ):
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


def apply_examples(moments, examples, limit, *, models=None, votes=None):
    """Combine the audience rule and the local preference model in one ranking."""
    from .ranker import checked, score

    if not examples or len(moments) < 2:
        return False

    def matches(c, pattern):
        feature = (
            (c.get("story") or {}).get("hook") if pattern.feature == "hook" else c.get("layout")
        )
        return feature == pattern.value

    def quality(c, pattern):
        # The general editor awards 18 points for a question or specific detail.
        # Offset it by nine comparison points for an audience that prefers direct openings.
        hook = (c.get("story") or {}).get("hook")
        if (
            pattern.feature == "hook"
            and pattern.value == "Direct start"
            and hook in ("Question", "Specific opening")
        ):
            return c["score"] - 9
        return c["score"]

    def value(c, pattern):
        hook = (c.get("story") or {}).get("hook")
        model = (models or {}).get(c["genre"])
        vote = (votes or {}).get((c["genre"], hook), 0)
        preference = float(score(model, c)) * 2 if model and model.weights else 0
        # Do not undo votes already included in quality scores.
        bonus = min(3, max(-3, preference)) if not vote else 0
        return quality(c, pattern) + bonus + (9 if matches(c, pattern) else 0)

    initial = moments.copy()
    for index in range(min(limit, len(moments))):
        base = moments[index]
        pattern = examples.get(base.get("genre"))
        if not pattern or not checked(base) or not pattern.comparable(base.get("outputSeconds")):
            continue
        if matches(base, pattern):
            continue
        winner = index
        for j in range(index + 1, len(moments)):
            other = moments[j]
            if (
                not checked(other)
                or other["genre"] != base["genre"]
                or not pattern.comparable(other.get("outputSeconds"))
            ):
                break
            if not matches(other, pattern):
                continue
            if any(
                c.get("ruleBonus", 0) > other.get("ruleBonus", 0)
                or quality(c, pattern) - quality(other, pattern) > 8
                for c in moments[index:j]
            ):
                continue
            if value(other, pattern) > value(moments[winner], pattern):
                winner = j
        if winner != index:
            moments.insert(index, moments.pop(winner))
    if initial == moments:
        return False
    for order, c in enumerate(moments, 1):
        c.setdefault("originalOrder", c["editorialOrder"])
        c["editorialOrder"] = order
    return True
