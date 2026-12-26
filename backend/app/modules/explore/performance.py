"""Poll public counters for saved and project sources, even with the browser closed."""

import asyncio
import logging
from datetime import timedelta
from threading import Lock

import httpx
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert

from app.core.db import InactiveWorkspace, Session, now, workspace
from app.modules.niches.public import Niche
from app.modules.projects.public import Project

from .public import Source, YouTubeHistory
from .youtube import api_key, fetch

LOCK = Lock()
retry_after = None
PREFIX = "https://www.youtube.com/watch?v="


def tracked():
    active = (
        select(Project.id).where(Project.source == Source.id, Project.deleted_at.is_(None)).exists()
    )
    return select(Source.id, Source.url).where(
        Source.url.startswith(PREFIX), Source.saved.is_(True) | active
    )


def collect(ids):
    items = fetch("videos", part="statistics", id=",".join(ids), timeout=10)
    stats = {}
    for row in items:
        raw = row.get("statistics") or {}
        stats[row["id"]] = {
            name: int(raw[key]) if key in raw else None
            for name, key in (
                ("views", "viewCount"),
                ("likes", "likeCount"),
                ("comments", "commentCount"),
            )
        }
    return stats


def append_sample(previous, stats, stamp):
    # One observation per UTC hour. Keep seven days of source counts.
    samples = [row for row in previous if row["at"] > (stamp - timedelta(days=7)).isoformat()]
    if stats is not None:
        if samples and samples[-1]["at"][:13] == stamp.isoformat()[:13]:
            samples.pop()
        samples.append({"at": stamp.isoformat(), **stats})
    return samples[-168:]


def sync(force=False, source=None):
    global retry_after
    if not LOCK.acquire(blocking=False):
        return "A YouTube refresh is already running."
    try:
        stamp = now()
        if retry_after and stamp < retry_after:
            return "YouTube refresh is paused after a connection or quota error. Retrying automatically."
        with Session.begin() as db:
            db.execute(
                delete(YouTubeHistory).where(YouTubeHistory.created < stamp - timedelta(days=7))
            )
            if not api_key():
                return "Connect YouTube in Settings."
            query = (
                tracked()
                .add_columns(YouTubeHistory.created, YouTubeHistory.error)
                .outerjoin(YouTubeHistory, YouTubeHistory.id == Source.id)
            )
            if source:
                query = query.where(Source.id == source)
            sources = {}
            for sid, url, created, error in db.execute(query):
                minutes = 1 if force else 15 if error else 60
                if not created or stamp - created >= timedelta(minutes=minutes):
                    sources[sid] = url
        due = list(sources)
        if not due:
            return "YouTube counts are up to date."
        for start in range(0, len(due), 50):
            batch = due[start : start + 50]
            error = None
            try:
                results = collect([sources[sid][len(PREFIX) :] for sid in batch])
            except (ValueError, httpx.HTTPError, KeyError, TypeError):
                results = {}
                error = "YouTube refresh failed. Check the connection and quota in Settings."
            with Session.begin() as db:
                known = {
                    row.id: row
                    for row in db.scalars(
                        select(YouTubeHistory).where(YouTubeHistory.id.in_(batch))
                    )
                }
                for sid in batch:
                    counters = results.get(sources[sid][len(PREFIX) :])
                    old = known[sid].samples if sid in known else []
                    samples = append_sample(old, counters, stamp)
                    message = error or (
                        "Video unavailable on YouTube." if counters is None else None
                    )
                    values = dict(created=stamp, samples=samples, error=message)
                    db.execute(
                        insert(YouTubeHistory)
                        .values(id=sid, **values)
                        .on_conflict_do_update(index_elements=["id"], set_=values)
                    )
            if error:
                retry_after = stamp + timedelta(minutes=15)
                return error
        return "YouTube refresh complete."
    finally:
        LOCK.release()


def history(source=None):
    with Session() as db:
        query = (
            tracked()
            .add_columns(Source.info, YouTubeHistory.samples, YouTubeHistory.error)
            .outerjoin(YouTubeHistory, YouTubeHistory.id == Source.id)
        )
        if source:
            query = query.where(Source.id == source)
        return [
            dict(
                id=sid,
                url=url,
                title=info.get("title", url),
                video=info | {"url": url},
                samples=samples or [],
                error=error,
            )
            for sid, url, info, samples, error in db.execute(query)
        ]


def refresh_sources():
    from app.core.db import ADMIN

    with workspace(ADMIN), Session() as db:
        owners = list(db.scalars(select(Niche.id).where(Niche.archived.is_(False))))
    for owner in owners:
        try:
            with workspace(owner):
                sync()
        except InactiveWorkspace:
            continue


async def monitor():
    while True:
        try:
            await asyncio.to_thread(refresh_sources)
        except Exception:
            logging.exception("YouTube counter refresh interrupted")
        await asyncio.sleep(60)
