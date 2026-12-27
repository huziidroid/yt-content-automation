"""Fit a small pairwise model in the local worker. Nothing is cached between jobs."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from math import isfinite

import numpy as np
from sqlalchemy import func, select

from app.core.db import niche_id
from app.modules.analytics.public import EditorialEvent
from app.modules.jobs.public import Job
from app.modules.niches.public import Account
from app.modules.projects.public import Project

from .preferences import eligible, same_audience
from .public import Draft

MIN_SOURCES = 12
HOLDOUT = 4
MARGIN = 0.5
MAX_GAP = 5


def valid_number(value):
    return type(value) in (int, float) and isfinite(value)


def spoken_language(transcript, setting):
    from app.modules.transcription.verification import english

    detected = transcript.get("language") or setting
    if detected == "auto" and english(transcript.get("speech", transcript.get("cues", []))):
        return "en"
    return detected


def checked(item):
    return item.get("status") == "Checked" and not any(
        item.get(key) for key in ("checks", "revision", "speakerWarning", "visualWarning", "promo")
    )


def features(item):
    """Only bounded editing features. Never learn a source identity, rank or score."""
    seconds = item["outputSeconds"]
    span = item["end"] - item["start"]
    progress = (
        (item["peak"] if item.get("peak") is not None else item["end"]) - item["start"]
    ) / max(1, span)
    return np.array(
        [
            item.get("hook") == "Question",
            item.get("hook") == "Specific opening",
            item.get("hook") == "Direct start",
            item.get("hook") == "Action",
            item.get("kind") == "Story turn",
            item.get("kind") == "Question & answer",
            item.get("layout") == "fill",
            item.get("layout") in ("stage", "stack", "detail"),
            item.get("layout") == "blur",
            bool(item.get("trackedSpeaker")),
            min(1, seconds / 90),
            min(1, max(0, progress)),
            min(1, max(0, 1 - seconds / max(1, span))),
        ],
        dtype=float,
    )


def projection():
    info = Draft.info
    keys = (
        "genre",
        "start",
        "end",
        "outputSeconds",
        "peak",
        "layout",
        "trackedSpeaker",
        "editorialOrder",
        "originalOrder",
        "score",
    )
    return func.jsonb_build_object(
        *(v for key in keys for v in (key, info[key])),
        "hook",
        info["story"]["hook"],
        "kind",
        info["story"]["kind"],
    )


def history(params, spoken, before, project):
    owner = niche_id()
    # Only the current decision counts. An undo or re-vote after submission
    # removes the draft from this run, even when Temporal retries it.
    decision_time = (
        select(EditorialEvent.created)
        .where(
            EditorialEvent.niche_id == owner,
            EditorialEvent.draft == Draft.id,
            EditorialEvent.action.in_(["keep", "reject", "review"]),
        )
        .order_by(EditorialEvent.created.desc())
        .limit(1)
        .scalar_subquery()
    )
    return (
        select(
            Project.asset,
            Project.source,
            Project.link_hash,
            Draft.job,
            Draft.decision,
            projection(),
        )
        .select_from(Draft)
        .join(Project, Project.id == Draft.project)
        .join(Job, Job.id == Draft.job)
        .where(
            Draft.niche_id == owner,
            Project.niche_id == owner,
            Job.niche_id == owner,
            Project.deleted_at.is_(None),
            Project.asset != params["asset"],
            Project.source.is_distinct_from(project.source) if project.source else True,
            Project.link_hash.is_distinct_from(project.link_hash) if project.link_hash else True,
            Job.project == Project.id,
            Job.kind == "clip",
            Job.state == "done",
            Job.params["asset"].astext == Project.asset,
            Job.params["brief"]["learnFrom"].astext == params["brief"]["learnFrom"],
            Job.params["personalize"].as_boolean().is_(True),
            same_audience(params["destination"]),
            Job.params["genre"].astext == params["genre"],
            Job.params["ratio"].astext == params["ratio"],
            Job.params["framing"].astext == params["framing"],
            Job.params["prompt"].astext == "",
            func.coalesce(
                Job.result["rankLanguage"].astext,
                Job.result["spoken"].astext,
                Job.params["language"].astext,
            )
            == spoken,
            Draft.decision.in_(["keep", "reject"]),
            Draft.created < before,
            decision_time < before,
            Draft.info["status"].astext == "Checked",
            Draft.info["revision"].astext.is_(None),
            Draft.info["checks"].astext.in_(["[]", "null"]) | Draft.info["checks"].astext.is_(None),
            *(
                Draft.info[key].astext.is_(None) | (Draft.info[key].astext.in_(["false", ""]))
                for key in ("visualWarning", "speakerWarning", "promo")
            ),
        )
        .order_by(Job.created.desc(), Job.id, Draft.created.desc(), Draft.id)
        .limit(400)
    )


def pairs(rows):
    """One pair per recording, from its latest generation with both judgments."""
    grouped = defaultdict(dict)
    for asset, source, link, job, decision, item in rows:
        order = item.get("originalOrder") or item.get("editorialOrder")
        if (
            not isinstance(item.get("genre"), str)
            or not item.get("genre")
            or (item.get("peak") is not None and not valid_number(item["peak"]))
            or not isinstance(order, int)
            or not all(
                valid_number(item.get(key)) for key in ("start", "end", "outputSeconds", "score")
            )
        ):
            continue
        group = grouped[asset, source, link, job, item["genre"]]
        if decision not in group or order < group[decision][0]:
            group[decision] = order, item
    seen = set()
    result = defaultdict(list)
    for (asset, source, link, _, genre), group in grouped.items():
        identities = {asset, source, link} - {None}
        if len(group) != 2 or seen.intersection(identities):
            continue
        seen.update(identities)
        keep_order, keep = group["keep"]
        reject_order, reject = group["reject"]
        result[genre].append(
            (
                features(keep) - features(reject),
                keep_order < reject_order,
                abs(keep["score"] - reject["score"]),
            )
        )
    return result


@dataclass(frozen=True)
class Model:
    count: int
    weights: tuple = ()


def fit(examples):
    """L2-regularized pairwise logistic regression. Hold out the newest four recordings."""
    n = len(examples)
    if n < MIN_SOURCES:
        return Model(n)
    train = np.stack([row[0] for row in examples[HOLDOUT:]])
    weights = np.zeros(train.shape[1])
    for _ in range(40):
        gradient = train.T @ (1 / (1 + np.exp(train @ weights))) / len(train)
        weights += 0.4 * (gradient - 0.15 * weights)
    # Replay the same confidence and quality limits used at inference.
    baseline = wins = 0
    for diff, first, gap in examples[:HOLDOUT]:
        margin = float(diff @ weights)
        baseline += int(first)
        wins += int(first if gap > MAX_GAP or abs(margin) < MARGIN else margin > 0)
    if wins < 3 or wins <= baseline:
        return Model(n)
    return Model(n, tuple(weights.tolist()))


def in_scope(db, job, *, lock=False):
    p = job.params
    frozen = p.get("reviewHistory") or {}
    if (
        job.niche_id != niche_id()
        or job.kind != "clip"
        or not p.get("rankBefore")
        or frozen.get("owner") != niche_id()
        or frozen.get("period") != p["brief"]["learnFrom"]
        or frozen.get("destination") != p["destination"]
        or frozen.get("genre") != p["genre"]
        or not eligible(db, p)
    ):
        return False
    if p["destination"]:
        account = select(Account.id).filter_by(id=p["destination"], niche_id=niche_id())
        if not db.scalar(account.with_for_update(read=True) if lock else account):
            return False
    project = db.get(Project, job.project)
    if not project or project.asset != p["asset"] or project.deleted_at:
        return False
    return True


def for_job(db, job, language, *, lock=False):
    p = job.params
    if p.get("prompt") or not language or language == "auto" or not in_scope(db, job, lock=lock):
        return {}
    project = db.get(Project, job.project)
    before = min(job.created, datetime.fromisoformat(p["rankBefore"]))
    query = history(p, language, before, project)
    if lock:
        query = query.with_for_update(read=True, of=[Project, Draft])
    return {genre: fit(rows) for genre, rows in pairs(db.execute(query)).items()}


def score(model, item):
    story = item.get("story") or {}
    return features(item | {"hook": story.get("hook"), "kind": story.get("kind")}) @ model.weights


def apply(moments, models, limit):
    """Promote at most one checked candidate. Preserve the existing score and guardrails."""
    genre = moments[0]["genre"] if moments else None
    model = models.get(genre, Model(0))
    report = dict(
        recordings=model.count, minimum=MIN_SOURCES, ready=bool(model.weights), changed=False
    )
    if not model.weights:
        return report
    for i, base in enumerate(moments[:limit]):
        if base["genre"] != genre or not checked(base):
            continue
        for j in range(i + 1, len(moments)):
            other = moments[j]
            if not checked(other) or other["genre"] != genre:
                break
            if any(
                x.get("ruleBonus", 0) > other.get("ruleBonus", 0)
                or abs(other["score"] - x["score"]) > MAX_GAP
                for x in moments[i:j]
            ):
                continue

            if score(model, other) >= max(score(model, c) for c in moments[i:j]) + MARGIN:
                moments.insert(i, moments.pop(j))
                for order, candidate in enumerate(moments, 1):
                    candidate["originalOrder"] = candidate["editorialOrder"]
                    candidate["editorialOrder"] = order
                report["changed"] = True
                return report
    return report
