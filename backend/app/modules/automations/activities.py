"""Durable waiting and one externally visible delivery attempt per approval."""

import asyncio
from datetime import datetime

import httpx
from temporalio import activity

from app.core.db import DATA, Session, now
from app.modules.assets.public import Asset
from app.modules.editor.public import Revision
from app.modules.jobs.public import TERMINAL, Job, update
from app.modules.projects.public import Project

from . import accounts, publishers

UNCERTAIN = "Upload status unknown. Check the channel before uploading again."


def error(db, j, message):
    j.error = message
    update(db, j, "failed", "Needs attention", j.progress)
    return 0


def deliver(job_id):
    with Session.begin() as db:
        j = db.get(Job, job_id, with_for_update=True)
        if j.state in TERMINAL:
            return 0
        if j.state == "running":
            # A previous attempt could already have published. Never send a second copy.
            return error(db, j, UNCERTAIN)
        p = j.params
        export = db.get(Job, p["export"])
        if export.state in ("failed", "cancelled"):
            return error(db, j, "The clip export stopped. Review it in Queue, then upload again.")
        due = (datetime.fromisoformat(p["at"]) - now()).total_seconds()
        if due > 0:
            return due
        if due < -900:
            return error(db, j, "Missed the upload time by over 15 minutes. Choose a new time.")
        if export.state != "done":
            return 4
        project = db.get(Project, j.project)
        if project.deleted_at or project.asset != p["asset"]:
            return error(db, j, "The project or recording changed. Review the clip again.")
        if not accounts.find(accounts.profiles(db, p["platform"]), p["account"]):
            return error(db, j, "The connected account changed. Check Connectors before uploading.")
        revision = db.get(Revision, p["revision"])
        issue = project.export_issue(db.get(Asset, p["asset"]), revision.edit)
        if issue:
            return error(db, j, issue)
        video = DATA / export.result["video"]
        cover = DATA / p["cover"] if p.get("cover") else None
        if (
            not video.is_file()
            or video.stat().st_size != export.result["bytes"]
            or (cover and not cover.is_file())
        ):
            return error(db, j, "Missing or changed export. Check the clip and export again.")
        update(db, j, "running", "Uploading", 50)
    result = None
    failure = "Reconnect the account in Connectors and try again."
    try:
        if (
            not export.result.get("sha256")
            or publishers.digest(video) != export.result["sha256"]
            or (cover and publishers.digest(cover) != p["coverDigest"])
        ):
            raise accounts.Issue(
                "Files changed after approval. Review this clip before uploading again."
            )
        token = accounts.token(p["platform"], p["account"])
        failure = UNCERTAIN
        with httpx.Client(headers={"Authorization": "Bearer " + token}, timeout=90) as client:
            if p["platform"] == "youtube":
                result = publishers.youtube(client, p, video, cover)
            else:
                result = publishers.instagram(client, p, video, token)
    except accounts.Issue as exc:
        failure = str(exc)
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code in (401, 403):
            failure = "Check upload permissions, API quota and account access in Connectors."
        elif exc.response.status_code in (400, 422):
            failure = "Platform rejected the upload. Check the clip format and post settings."
        elif exc.response.status_code == 429:
            failure = "Platform limit reached. Try again later."
    except Exception:
        # Exceptions can contain credentials, media or resumable upload URLs.
        pass
    with Session.begin() as db:
        j = db.get(Job, job_id, with_for_update=True)
        if not result:
            return error(db, j, failure)
        j.result = result
        update(db, j, "done", "Uploaded" if p["platform"] == "youtube" else "Published", 100)
    return 0


@activity.defn
async def publish_step(job_id: str) -> float:
    return await asyncio.to_thread(deliver, job_id)
