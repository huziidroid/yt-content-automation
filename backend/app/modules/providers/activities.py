"""One provider submission per approval, even on activity redelivery."""

import asyncio
import hashlib
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from temporalio import activity

from app.core.db import DATA, Session, now
from app.modules.assets.public import Asset
from app.modules.jobs.public import TERMINAL, Job, job_workspace, submit, update
from app.modules.media.public import ffmpeg, probe, space
from app.modules.projects.public import Project

from . import services as api
from .public import Operation


def save_shot(url, op):
    space(200 * 1024**2)
    originals = DATA / "originals"
    originals.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=originals) as temp:
        src = Path(temp) / "input.mp4"
        out = Path(temp) / "shot.mp4"
        api.download(url, src)
        if probe(src)["duration"] > 10:
            raise ValueError("Unexpected duration")
        ffmpeg(src, "-map", "0:v:0", "-map_metadata", "-1", "-an", "-c:v", "copy", out)
        info = probe(out)
        if (
            info["width"] > 4096
            or info["height"] > 4096
            or info["video"] not in {"h264", "hevc", "vp9", "av1"}
        ):
            raise ValueError("Unexpected video format")
        ffmpeg(out, "-frames:v", "1", "-f", "null", "-")
        if info["audio"]:
            raise ValueError("Expected silent video")
        with out.open("rb") as f:
            digest = hashlib.file_digest(f, "sha256").hexdigest()
        size = out.stat().st_size
        if not (originals / digest).exists():
            os.replace(out, originals / digest)
    return dict(digest=digest, name=op.model + " shot.mp4", size=size)


def import_shot(db, op, file):
    asset = db.scalar(insert(Asset).values(**file).on_conflict_do_nothing().returning(Asset))
    if not asset:
        asset = db.scalar(select(Asset).filter_by(digest=file["digest"]))
    p = Project(
        title=op.model + " · " + op.payload["prompt"][:90],
        asset=asset.id,
        credit=f"fal · {op.model} · {op.remote} · operation {op.id}",
    )
    db.add(p)
    db.flush()
    submit(db, p.id, "import", {"asset": asset.id}, op.id)
    return {"shot": p.id}


class PreflightError(Exception):
    """A delivery that has not yet claimed the right to submit."""


def checked_key(op):
    secret = api.key(api.provider(op.model))
    if not secret or api.fingerprint(secret, op.model) != op.account:
        raise ValueError("Account changed")
    return secret


def step(jid):
    with Session.begin() as db:
        job = db.get(Job, jid, with_for_update=True)
        if job.state in TERMINAL:
            return "done"
        op = db.scalar(select(Operation).filter_by(job=jid))
        if op.state == "submitting":
            # A concurrent delivery may arrive while the first worker is still sending.
            if (now() - job.updated).total_seconds() < 300:
                return "waiting"
            raise ValueError("Unknown submission outcome")
        if op.state == "reserved":
            update(db, job, "running", "Checking approved request", 10)
    if op.remote:
        secret = checked_key(op)
        if (now() - op.created).total_seconds() > 3600:
            raise ValueError("Provider timeout")
        url = api.poll(op.model, secret, op.remote)
        if not url:
            return "waiting"
        file = save_shot(url, op)
    else:
        try:
            secret = checked_key(op)
            if (now() - op.created).total_seconds() > 600 or api.price(
                op.model, secret
            ) != op.cents:
                raise ValueError("Price or time changed")
            if checked_key(op) != secret:
                raise ValueError("Account changed")
        except Exception as exc:
            raise PreflightError from exc
        with Session.begin() as db:
            job = db.get(Job, jid, with_for_update=True)
            if job.state in TERMINAL:
                return "done"
            row = db.get(Operation, op.id)
            if row.state != "reserved":
                return "waiting"
            if (now() - row.created).total_seconds() > 600:
                raise ValueError("Quote expired")
            row.state = "submitting"
            update(db, job, "running", "Sending approved request", 25)
        if op.model == api.GOOGLE:
            result = api.review(op.payload, secret)
        else:
            remote = api.enqueue(op.model, secret, op.payload)
            with Session.begin() as db:
                job = db.get(Job, jid, with_for_update=True)
                row = db.get(Operation, op.id)
                row.remote = remote
                if job.state in TERMINAL:
                    return "done"
                row.state = "waiting"
                update(db, job, "running", "Waiting for " + op.model, 50)
            return "waiting"
    with Session.begin() as db:
        job = db.get(Job, jid, with_for_update=True)
        if job.state in TERMINAL:
            return "done"
        job.result = import_shot(db, op, file) if op.remote else result
        db.get(Operation, op.id).state = "done"
        update(db, job, "done", op.model + " · billing pending verification", 100)
    return "done"


def check(jid):
    try:
        return step(jid)
    except Exception as exc:
        with Session.begin() as db:
            job = db.get(Job, jid, with_for_update=True)
            if job.state not in TERMINAL:
                op = db.scalar(select(Operation).filter_by(job=jid))
                if op.state == "reserved":
                    op.state = "released"
                    job.error = "Nothing sent for inference. Check the key, price and quote expiry."
                    update(db, job, "failed", "Approval released", job.progress)
                    return "done"
                if isinstance(exc, PreflightError):
                    # Another delivery already claimed this reservation.
                    return "waiting"
                if op.remote and isinstance(exc, httpx.HTTPError) and job.attempt < 4:
                    job.attempt += 1
                    update(db, job, "running", "Retrying result retrieval", 60)
                    return "waiting"
                op.state = "review"
                job.error = (
                    "Check provider history and charges before a new approval. No automatic resubmission. "
                    + (op.remote or "")
                )
                update(db, job, "failed", "Needs review", job.progress)
        return "done"


@activity.defn
async def provider_step(jid: str) -> str:
    with job_workspace(jid, Session):
        return await asyncio.to_thread(check, jid)
