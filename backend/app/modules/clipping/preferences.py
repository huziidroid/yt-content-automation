"""Local review decisions only. Read a small projection, never transcripts or videos."""

from collections import defaultdict

from sqlalchemy import select

from app.modules.projects.public import Project

from .public import Draft


def history(asset, same_source):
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
            Project.asset == asset if same_source else Project.asset != asset,
            Draft.decision.in_(["keep", "reject"]) if not same_source else Draft.decision == "keep",
        )
        .order_by(Draft.created.desc())
        .limit(None if same_source else 250)
    )


def preferences(db, asset, params):
    result = {}
    if params.get("fresh"):
        result["avoid"] = [
            (a, b)
            for _, _, a, b, *_ in db.execute(history(asset, True))
            if a is not None and b is not None
        ]
    if params.get("personalize"):
        votes = defaultdict(dict)
        known = set()
        for source, decision, _, _, hook, payoff, genre in db.execute(history(asset, False)):
            if hook and genre:
                votes[genre, hook].setdefault(source, 1 if decision == "keep" else -1)
            if payoff and decision == "keep":
                known.add(payoff)
        result["preferences"] = {
            key: round(5 * sum(v.values()) / len(v)) for key, v in votes.items() if len(v) >= 3
        }
        result["known"] = known
    return result
