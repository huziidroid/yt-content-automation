import asyncio
import contextlib
import os
import shutil
import signal
import sys

from sqlalchemy import select, text
from temporalio import activity
from temporalio.exceptions import ApplicationError

from app.core.db import DATA, Session, engine, uid
from app.modules.jobs.public import TERMINAL, Artifact, Job, job_workspace, update
from app.modules.jobs.workflows import STEPS

LABELS = {
    "fetch": "Downloading source video",
    "inspect": "Reading footage",
    "proxy": "Preparing playback",
    "signals": "Detecting scenes and motion",
    "transcript": "Transcribing locally",
    "rank": "Choosing moments",
    "previews": "Building previews",
    "revision": "Updating clip preview",
    "encode": "Rendering revision",
    "validate": "Verifying video and audio",
}


@activity.defn
async def mark_failed(job_id: str):
    with job_workspace(job_id, Session):
        with Session.begin() as db:
            job = db.get(Job, job_id, with_for_update=True)
            if job.state not in TERMINAL:
                if job.kind == "external":
                    from app.modules.providers.public import Operation

                    op = db.scalar(select(Operation).filter_by(job=job.id).with_for_update())
                    if op and op.state == "reserved":
                        op.state = "released"
                        job.error = "The worker stopped before submission. Approval released."
                    elif op:
                        op.state = "review"
                        job.error = (
                            "Check provider history and charges before approving another request."
                        )
                job.error = (
                    job.error
                    or "Worker interrupted too many times. Retry when the engine is available."
                )
                update(db, job, "failed", "Needs attention", job.progress)


def stopped(job_id, token):
    with Session() as db:
        job = db.execute(select(Job.state, Job.token).filter_by(id=job_id)).one()
        # A successful child commits "done" just before exiting. Let the OS
        # reap it normally instead of racing its exit with a group signal.
        return job.state in ("cancelled", "failed") or job.token != token


@activity.defn
async def stage(job_id: str, step: str) -> str:
    with job_workspace(job_id, Session):
        token = uid()
        light = step in ("inspect", "fetch")
        with Session.begin() as db:
            job = db.get(Job, job_id, with_for_update=True)
            if job.state in TERMINAL:
                return job.state
            if db.scalar(select(Artifact).filter_by(job=job_id, step=step)):
                return "ok"
            label = LABELS[step]
            if step == "rank" and job.params.get("editorial"):
                label = "Reviewing context and framing locally"
            if step == "transcript" and job.params.get("language") == "hi":
                label = "Transcribing Hindi on this Mac"
            job.token = token
            job.attempt = activity.info().attempt
            job.error = None
            steps = STEPS[job.kind]
            update(
                db,
                job,
                "running" if light else "queued",
                label if light else "Waiting for processing slot",
                int(100 * steps.index(step) / len(steps)),
            )
        if light:
            return await execute(job_id, step, token)
        # A session-scoped lock serializes heavy work across worker restarts and processes.
        with engine.connect() as conn:
            while not conn.scalar(text("select pg_try_advisory_lock(635076)")):
                conn.commit()
                activity.heartbeat(step)
                if stopped(job_id, token):
                    return "cancelled"
                await asyncio.sleep(0.5)
            try:
                conn.commit()
                with Session.begin() as db:
                    job = db.get(Job, job_id, with_for_update=True)
                    if job.state in TERMINAL or job.token != token:
                        return "cancelled"
                    update(db, job, "running", label, job.progress)
                return await execute(job_id, step, token)
            finally:
                conn.execute(text("select pg_advisory_unlock(635076)"))
                conn.commit()


async def execute(job_id, step, token):
    log = DATA / "jobs" / job_id
    log.mkdir(parents=True, exist_ok=True)
    with (log / (token + ".log")).open("wb") as out:
        child = await asyncio.create_subprocess_exec(
            sys.executable,
            "-m",
            "app.entrypoints.worker.runner",
            job_id,
            step,
            token,
            stdin=asyncio.subprocess.PIPE,
            stdout=out,
            stderr=out,
            start_new_session=True,
        )
        try:
            while child.returncode is None:
                activity.heartbeat(step)
                if stopped(job_id, token):
                    break
                with contextlib.suppress(asyncio.TimeoutError):
                    await asyncio.wait_for(child.wait(), 0.65)
        finally:
            if child.returncode is None:
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(child.pid, signal.SIGTERM)
                try:
                    await asyncio.wait_for(child.wait(), 3)
                except TimeoutError:
                    with contextlib.suppress(ProcessLookupError):
                        os.killpg(child.pid, signal.SIGKILL)
                    await child.wait()
    with Session.begin() as db:
        job = db.get(Job, job_id, with_for_update=True)
        if job.state == "cancelled" or job.token != token:
            shutil.rmtree(log / token, ignore_errors=True)
            if job.state == "cancelled" and step == "previews":
                for preview in log.glob("preview-*"):
                    with contextlib.suppress(OSError):
                        preview.unlink()
            return "cancelled"
        if job.state in TERMINAL:
            return job.state
        if child.returncode:
            if step == "fetch":
                shutil.rmtree(log / token, ignore_errors=True)
            job.error = job.error or "Worker failed. Check disk space and retry."
            message = job.error
        else:
            return "ok"
    raise ApplicationError(message, non_retryable=child.returncode == 2)
