"""Bound the influence of authorized 28-day average percentage viewed."""

from collections import defaultdict
from datetime import timedelta
from statistics import mean

from sqlalchemy import select

from app.core.db import now
from app.modules.projects.public import Project

from .public import Draft


def measurements(asset):
    return (
        select(Draft.info["story"]["hook"].as_string(), Draft.retention, Project.asset)
        .join(Project, Project.id == Draft.project)
        .where(
            Project.deleted_at.is_(None),
            Project.asset != asset,
            Draft.youtube_video.is_not(None),
            Draft.analytics_at >= now() - timedelta(hours=48),
            Draft.retention.is_not(None),
            Draft.views >= 100,
            Draft.info["story"]["hook"].as_string().is_not(None),
        )
        .order_by(Draft.created.desc())
        .limit(300)
    )


def adjustments(rows):
    # Average repeats within each recording. One prolific recording gets one vote per hook.
    samples = defaultdict(list)
    for hook, retention, asset in rows:
        if hook:
            samples[hook, asset].append(min(retention, 100))
    groups = defaultdict(dict)
    for (hook, asset), values in samples.items():
        groups[hook][asset] = mean(values)
    changes = {}
    for hook, group in groups.items():
        if len(group) < 3:
            continue
        others = defaultdict(list)
        for name, alternative in groups.items():
            if name != hook:
                for asset, value in alternative.items():
                    others[asset].append(value)
        if len(others) >= 3:
            baseline = mean(mean(values) for values in others.values())
            changes[hook] = max(-4, min(4, round((mean(group.values()) - baseline) / 6)))
    return changes
