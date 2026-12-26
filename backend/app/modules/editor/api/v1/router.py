from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core.db import Session
from app.modules.assets.public import Asset
from app.modules.clipping.public import Draft
from app.modules.editor.public import Revision, resolve_edits
from app.modules.editor.schemas import Edit, Style
from app.modules.jobs.public import submit
from app.modules.projects.public import Project
from app.modules.templates.public import Template

router = APIRouter(tags=["editing"])


@router.patch("/drafts/{did}")
def decide(
    did: str,
    decision: Literal["review", "keep", "reject"],
    reason: Literal[
        "", "opening", "context", "ending", "captions", "framing", "pace", "repeat", "audience"
    ] = "",
):
    with Session.begin() as db:
        pid = db.scalar(select(Draft.project).filter_by(id=did))
        if not pid:
            raise HTTPException(404, "Unknown draft")
        if db.get(Project, pid, with_for_update=True).deleted_at:
            raise HTTPException(409, "Restore this project first.")
        d = db.get(Draft, did, with_for_update=True)
        from app.modules.analytics.public import capture

        if reason and d.decision != decision:
            raise HTTPException(409, "This clip decision changed. Refresh before adding a reason.")
        if d.decision != decision or d.info.get("reviewReason", "") != reason:
            capture(db, d, "reason" if d.decision == decision else decision, reason)
        d.info = d.info | {"reviewReason": reason}
        d.decision = decision
        return d.view()


class Save(BaseModel):
    edit: Edit
    draft: str | None = None
    name: str = Field(min_length=1, max_length=90)


@router.post("/projects/{pid}/revisions")
def save(pid: str, body: Save):
    from app.modules.audio.public import check_access

    try:
        check_access(body.edit.voice)
        check_access(body.edit.bed)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    with Session.begin() as db:
        p = db.get(Project, pid, with_for_update=True)
        if not p or p.deleted_at:
            raise HTTPException(404, "Unknown project")
        asset = db.get(Asset, p.asset) if p and p.asset else None
        if not asset or not asset.info or body.edit.end > asset.info["duration"] + 0.001:
            raise HTTPException(400, "Trim is outside the source")
        draft = db.get(Draft, body.draft, with_for_update=True) if body.draft else None
        if body.draft and (not draft or draft.project != pid):
            raise HTTPException(404, "Unknown draft")
        if draft and draft.info.get("revision"):
            last = db.get(Revision, draft.info["revision"])
        else:
            last = db.scalar(
                select(Revision)
                .filter_by(project=pid, draft=body.draft)
                .order_by(Revision.created.desc())
                .limit(1)
            )
        if last and last.name == body.name and last.edit == body.edit.model_dump():
            row = last
        else:
            row = Revision(project=pid, **body.model_dump())
            db.add(row)
            db.flush()
        if draft and draft.info.get("revision") != row.id:
            job = submit(
                db,
                pid,
                "preview",
                {"asset": p.asset, "revision": row.id, "draft": draft.id},
                row.id,
            )
            draft.info = draft.info | {"revision": row.id, "previewJob": job.id}
        return row.view()


@router.get("/revisions/{rid}")
def get_revision(rid: str):
    with Session() as db:
        r = db.get(Revision, rid)
        if not r or db.get(Project, r.project).deleted_at:
            raise HTTPException(404, "Unknown revision")
        return r.view()


@router.post("/revisions/{rid}/export")
def export(rid: str):
    with Session.begin() as db:
        r = db.get(Revision, rid)
        if not r or db.get(Project, r.project).deleted_at:
            raise HTTPException(404, "Unknown revision")
        p = db.get(Project, r.project, with_for_update=True)
        if p.deleted_at:
            raise HTTPException(409, "Restore this project first.")
        if issue := p.export_issue(db.get(Asset, p.asset), r.edit):
            raise HTTPException(409, issue)
        return submit(db, r.project, "export", {"revision": rid, "asset": p.asset}, rid).brief()


class Kept(BaseModel):
    drafts: list[str] = Field(min_length=1, max_length=10)


@router.post("/projects/{pid}/export-kept")
def export_kept(pid: str, body: Kept):
    """Export the kept previews exactly as framed. Repeated clicks reuse their revisions."""
    with Session.begin() as db:
        p = db.get(Project, pid, with_for_update=True)
        if not p or p.deleted_at or not p.asset:
            raise HTTPException(404, "Project unavailable.")
        media = db.get(Asset, p.asset)
        drafts = db.scalars(
            select(Draft).filter_by(project=pid, decision="keep").where(Draft.id.in_(body.drafts))
        ).all()
        if len(drafts) != len(body.drafts) or len({d.job for d in drafts}) != 1:
            raise HTTPException(
                409, "Select kept clips from one run. Refresh if the selection changed."
            )
        revisions = resolve_edits(db, p, media, drafts)
        jobs = [
            submit(db, pid, "export", {"revision": r.id, "asset": p.asset}, r.id).id
            for r in revisions
        ]
        return {"jobs": jobs}


@router.get("/templates")
def templates():
    with Session() as db:
        return [r.view() for r in db.scalars(select(Template).order_by(Template.created.desc()))]


@router.post("/templates")
def template(name: str, style: Style):
    with Session.begin() as db:
        row = Template(name=name, style=style.model_dump())
        db.add(row)
        db.flush()
        return row.view()
