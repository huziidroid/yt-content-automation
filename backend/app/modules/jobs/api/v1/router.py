import asyncio
import json

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from app.core.db import InactiveWorkspace, Session, niche_id
from app.modules.jobs.public import LEGACY_DOWNLOAD_ERROR, TERMINAL, Event, Job, submit, update
from app.modules.projects.public import Project

router = APIRouter(prefix="/jobs", tags=["queue"])


@router.get("")
def recent():
    with Session() as db:
        ids = select(Job.id).join(Project).where(Project.deleted_at.is_(None))
        rows = db.execute(Job.recent(ids, 100, Project.title))
        return [job.brief() | {"title": title} for job, title in rows]


@router.get("/events")
async def stream():
    async def generate():
        last = None
        while True:
            try:
                rows = await asyncio.to_thread(changes)
            except InactiveWorkspace:
                return
            if rows != last:
                yield f"data: {json.dumps(rows)}\n\n"
                last = rows
            else:
                yield ": heartbeat\n\n"
            await asyncio.sleep(1.2 if rows and rows[1] else 4)

    return StreamingResponse(
        generate(), media_type="text/event-stream", headers={"Cache-Control": "no-store"}
    )


def changes():
    with Session() as db:
        latest = db.execute(
            select(Job.updated, Job.state)
            .where(Job.niche_id == niche_id())
            .order_by(Job.updated.desc())
            .limit(1)
        ).first()
        return [latest.updated.isoformat(), latest.state not in TERMINAL] if latest else []


@router.get("/{jid}/history")
def history(jid: str):
    with Session() as db:
        return [
            e.view() for e in db.scalars(select(Event).filter_by(job=jid).order_by(Event.created))
        ]


@router.post("/{jid}/{action}")
def action(jid: str, action: str):
    with Session.begin() as db:
        j = db.get(Job, jid, with_for_update=True)
        if not j:
            raise HTTPException(404, "Unknown job")
        project = db.get(Project, j.project, with_for_update=True)
        if project.deleted_at:
            raise HTTPException(409, "Restore this project first.")
        if j.kind == "publish":
            raise HTTPException(409, "Manage scheduled uploads in Automations.")
        if j.kind == "external":
            from app.modules.providers.public import Operation

            op = db.scalar(select(Operation).filter_by(job=jid))
            if action == "cancel" and op and op.state == "reserved" and j.state not in TERMINAL:
                op.state = "released"
                update(db, j, "cancelled", "Approval released", j.progress)
                return j.brief()
            raise HTTPException(
                409, "Check provider history. A paid request cannot be retried automatically."
            )
        if action == "cancel" and j.state not in TERMINAL:
            update(db, j, "cancelled", "Cancelled", j.progress)
            return j.brief()
        if action == "retry" and j.state in ("failed", "cancelled"):
            if j.kind == "export":
                from app.modules.assets.public import Asset
                from app.modules.editor.public import Revision

                edit = db.get(Revision, j.params["revision"]).edit
                if issue := project.export_issue(db.get(Asset, j.params["asset"]), edit):
                    raise HTTPException(409, issue)
            if j.brief().get("retryable") is False:
                raise HTTPException(409, j.error)
            kind = j.kind
            if kind == "download":
                if project.asset:
                    if j.params.get("asset") != project.asset:
                        raise HTTPException(409, "Video already imported.")
                    kind = "import"
                elif db.scalar(
                    select(Job.id)
                    .filter_by(project=j.project, kind=kind)
                    .where(Job.state.not_in(TERMINAL))
                ):
                    raise HTTPException(409, "Download already running.")
            params = j.params
            if kind == "download" and j.error == LEGACY_DOWNLOAD_ERROR:
                params = params | {"videoOnly": True}
            retry = submit(db, j.project, kind, params, "retry-" + j.id)
            if kind == "preview":
                from app.modules.clipping.public import Draft

                draft = db.get(Draft, params["draft"], with_for_update=True)
                if not draft or draft.info.get("previewJob") not in {j.id, retry.id}:
                    raise HTTPException(409, "This preview was replaced by a newer edit.")
                draft.info = draft.info | {"previewJob": retry.id}
            return retry.brief()
        raise HTTPException(409, "Job status changed. Refresh the queue.")
