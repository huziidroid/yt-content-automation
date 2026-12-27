"""Read-only, short-lived references for the local editor. Never pool destinations."""

import os
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta

from dotenv import dotenv_values
from sqlalchemy import func, select

from app.core.db import ADMIN, INBOX, ROOT, niche_id, now
from app.modules.jobs.public import Job
from app.modules.niches.public import Account, Niche
from app.modules.projects.public import Project

from .providers import number
from .public import Grant, Observation, Publication

MIN_RECORDINGS = 6
METRIC = {"youtube": "averageViewPercentage", "instagram": "ig_reels_avg_watch_time"}


@dataclass(frozen=True)
class Example:
    feature: str
    value: str
    shortest: float
    longest: float

    def comparable(self, seconds):
        return number(seconds) and self.longest / 1.25 <= seconds <= self.shortest * 1.25


def learning_allowed(platform):
    """Reporting credentials alone do not grant YouTube derived-data approval."""
    if platform == "instagram":
        return True
    if platform != "youtube":
        return False
    key = "YOUTUBE_WATCH_RANKING_APPROVED"
    return os.environ.get(key, dotenv_values(ROOT / ".env").get(key)) == "1"


def control_group(digest):
    return int(digest[:8], 16) % 5 == 0


def pin_audience(db, options):
    """Resolve Auto once. Both signals must belong to the same audience."""
    from fastapi import HTTPException

    owner = niche_id()
    accounts = dict(
        db.execute(select(Account.id, Account.platform).filter_by(niche_id=owner)).all()
    )
    target = options["feedbackTarget"]
    audience = options["destination"]
    if target not in ("auto", "off"):
        # Older clients selected the reporting account in a separate dropdown.
        if audience not in ("auto", "", target):
            raise HTTPException(422, "Choose the same audience for reviews and analytics.")
        audience = target
    if audience == "auto":
        audience = next(iter(accounts)) if len(accounts) == 1 else ""
    if audience and audience not in accounts:
        raise HTTPException(404, "Choose an account connected to this niche.")
    options["destination"] = audience
    options["feedbackScope"] = None
    if not audience or target == "off" or options.get("prompt"):
        return
    if not learning_allowed(accounts[audience]):
        return
    grant = db.scalar(select(Grant).filter_by(niche_id=owner, account=audience, enabled=True))
    if grant:
        options["feedbackScope"] = dict(owner=owner, account=audience, generation=grant.generation)


def publication_context(params, spoken, info):
    """Record local editing facts on new approvals only. Old uploads remain reports only."""
    if (
        params.get("feedbackTarget", "off") == "off"
        or not (params.get("brief") or {}).get("learnFrom")
        or params.get("prompt")
        or not {"length", "ratio", "language", "captions", "tighten", "framing"} <= params.keys()
        or info.get("revision")
        or info.get("checks")
        or info.get("visualWarning")
        or info.get("speakerWarning")
    ):
        return None
    return dict(
        period=params["brief"]["learnFrom"],
        language=spoken or params["language"],
        ratio=params["ratio"],
        length=params["length"],
        pacing=params["tighten"],
        captions=params["captions"],
        framing=params["framing"],
    )


def native_value(platform, metrics):
    views = metrics.get("views")
    value = metrics.get(METRIC[platform])
    if not number(views) or views < 100 or not number(value):
        return None
    if platform == "youtube":
        # Three actual Pacific calendar dates. Never use public counters as substitutes.
        try:
            span = date.fromisoformat(metrics["through"]) - date.fromisoformat(metrics["start"])
        except (ValueError, TypeError, KeyError):
            return None
        if span.days != 2:
            return None
    return value


def references(db, account, generation, period, *, before, exclude=None):
    """Take one report per independent source, using only comparable early snapshots."""
    owner = niche_id()
    if owner in (ADMIN, INBOX) or not period or not generation:
        return []
    platform = db.scalar(select(Account.platform).filter_by(niche_id=owner, id=account))
    if not learning_allowed(platform):
        return []
    recent = (
        select(
            Publication.id,
            Publication.job,
            Publication.account,
            Publication.published_at,
            Publication.details["asset"].astext.label("asset"),
            Publication.details["editorial"].label("edit"),
        )
        .where(
            Publication.niche_id == owner,
            Publication.account == account,
            Publication.created <= before,
            Publication.status == "verified",
            Publication.published_at.is_not(None),
        )
        .order_by(Publication.created.desc(), Publication.id.desc())
        .limit(200)
        .subquery()
    )
    # Avoid reading daily results, retention arrays and transcript snippets into the worker.
    edit = recent.c.edit
    fields = func.jsonb_build_object(
        "context",
        edit["context"],
        "format",
        edit["format"],
        "genre",
        edit["genre"],
        "outputSeconds",
        edit["outputSeconds"],
        "layout",
        edit["layout"],
        "hook",
        edit["story"]["hook"],
        "checks",
        edit["checks"],
    )
    metrics = Observation.metrics
    values = func.jsonb_build_object(
        "views",
        metrics["views"],
        "start",
        metrics["start"],
        "through",
        metrics["through"],
        "averageViewPercentage",
        metrics["averageViewPercentage"],
        "ig_reels_avg_watch_time",
        metrics["ig_reels_avg_watch_time"],
    )
    q = (
        select(recent.c.asset, Project.source, Project.link_hash, fields, Account.platform, values)
        .select_from(recent)
        .join(Job, Job.id == recent.c.job)
        .join(Project, Project.id == Job.project)
        .join(Account, Account.id == recent.c.account)
        .join(Grant, Grant.account == Account.id)
        .join(Observation, Observation.publication == recent.c.id)
        .where(
            Account.niche_id == owner,
            Grant.niche_id == owner,
            Grant.enabled,
            Grant.status == "ready",
            Grant.generation == generation,
            Job.kind == "publish",
            Job.state == "done",
            Project.deleted_at.is_(None),
            Project.asset == recent.c.asset,
            Observation.account == account,
            Observation.niche_id == owner,
            Observation.window == "72",
            Observation.observed_at <= before,
            Observation.observed_at > now() - timedelta(days=30),
            Observation.observed_at >= recent.c.published_at + timedelta(hours=72),
            Observation.observed_at < recent.c.published_at + timedelta(hours=96),
        )
        .order_by(recent.c.published_at.desc(), recent.c.id.desc())
    )
    seen = {exclude}
    if exclude:
        for source, link in db.execute(
            select(Project.source, Project.link_hash).filter_by(asset=exclude, niche_id=owner)
        ):
            seen.update({source, link} - {None})
    rows = []
    for asset, source, link, edit, platform, metrics in db.execute(q):
        identities = {asset, source, link} - {None}
        if not asset or not edit or seen.intersection(identities) or platform not in METRIC:
            continue
        context = edit.get("context") or {}
        if not isinstance(context, dict) or context.get("period") != period or edit.get("checks"):
            continue
        value = native_value(platform, metrics)
        if value is None:
            continue
        seen.update(identities)
        rows.append((edit, value))
    return rows


def patterns(rows):
    """Fit one interpretable ranking rule to comparable posts, without saving weights."""
    groups = defaultdict(list)
    for edit, value in rows:
        ctx = edit.get("context")
        if (
            not isinstance(ctx, dict)
            or not all(
                isinstance(v, str) and v
                for v in (
                    edit.get("format"),
                    edit.get("genre"),
                    ctx.get("language"),
                    ctx.get("ratio"),
                    ctx.get("framing"),
                )
            )
            or type(ctx.get("length")) is not int
            or type(ctx.get("pacing")) is not bool
            or type(ctx.get("captions")) is not bool
        ):
            continue
        seconds = edit.get("outputSeconds")
        if not number(seconds) or seconds < 5:
            continue
        key = (
            edit.get("format"),
            edit.get("genre"),
            ctx["language"],
            ctx["ratio"],
            ctx["length"],
            ctx["pacing"],
            ctx["captions"],
            ctx["framing"],
        )
        groups[key].append((edit, value))
    result = {}
    for key, group in groups.items():
        if len(group) < MIN_RECORDINGS:
            continue
        # Compare within a duration band. A lone long clip must not invalidate the cohort.
        recent = group[:24]
        shortest = min(
            (e["outputSeconds"] for e, _ in recent),
            key=lambda low: -sum(low <= e["outputSeconds"] <= low * 1.25 for e, _ in recent),
        )
        recent = [(e, v) for e, v in recent if shortest <= e["outputSeconds"] <= shortest * 1.25]
        if len(recent) < MIN_RECORDINGS:
            continue
        longest = max(e["outputSeconds"] for e, _ in recent)
        best = 0
        for feature in ("hook", "layout"):
            if feature == "layout" and key[-1] != "auto":
                continue
            samples = [
                (e.get(feature), v)
                for e, v in recent
                if isinstance(e.get(feature), str) and e[feature] not in ("", "Check opening")
            ]
            for choice in dict.fromkeys(name for name, _ in samples):
                yes = [v for name, v in samples if name == choice]
                no = [v for name, v in samples if name != choice]
                if min(len(yes), len(no)) < 3:
                    continue
                # A small cohort must be unanimous. With more history tolerate an outlier,
                # but require the newest comparable pair to confirm the direction.
                wins = sum(a > b for a in yes for b in no) / (len(yes) * len(no))
                threshold = 1 if min(len(yes), len(no)) < 5 else 0.8
                if wins >= threshold and wins > best and yes[0] > no[0]:
                    result[key] = Example(feature, choice, shortest, longest)
                    best = wins
    return groups, result


def for_run(db, job, spoken):
    params = job.params
    pin = params.get("feedbackScope")
    if not pin or pin["owner"] != niche_id() or job.niche_id != niche_id() or params.get("prompt"):
        return {}
    if params.get("feedbackTarget") not in ("auto", pin["account"]):
        return {}
    if params.get("destination") != pin["account"]:
        return {}
    period = (params.get("brief") or {}).get("learnFrom")
    niche = db.get(Niche, niche_id())
    if not niche or niche.archived or period != niche.profile.get("learnFrom"):
        return {}
    rows = references(
        db, pin["account"], pin["generation"], period, before=job.created, exclude=params["asset"]
    )
    _, choices = patterns(rows)
    selected = {}
    for key, example in choices.items():
        genre = key[1]
        if key == (
            params["genre"],
            genre,
            spoken or params["language"],
            params["ratio"],
            params["length"],
            params["tighten"],
            params["captions"],
            params["framing"],
        ):
            selected[genre] = example
    return selected
