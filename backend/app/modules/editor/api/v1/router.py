from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core.db import Session
from app.modules.assets.public import Asset
from app.modules.captions.public import usable_cues
from app.modules.clipping.public import Draft
from app.modules.editor.public import Revision
from app.modules.editor.schemas import Edit, Style
from app.modules.jobs.public import Artifact, submit
from app.modules.projects.public import Project
from app.modules.templates.public import Template

router = APIRouter(tags=["editing"])


@router.patch("/drafts/{did}")
def decide(did: str, decision: Literal["review", "keep", "reject"]):
    with Session.begin() as db:
        d = db.get(Draft, did)
        if not d:
            raise HTTPException(404, "Unknown draft")
        if db.get(Project, d.project, with_for_update=True).deleted_at:
            raise HTTPException(409, "Restore this project first.")
        d.decision = decision
        return d.view()


class Save(BaseModel):
    edit: Edit
    draft: str | None = None
    name: str = Field(min_length=1, max_length=90)


@router.post("/projects/{pid}/revisions")
def save(pid: str, body: Save):
    with Session.begin() as db:
        p = db.get(Project, pid, with_for_update=True)
        if not p or p.deleted_at:
            raise HTTPException(404, "Unknown project")
        asset = db.get(Asset, p.asset) if p and p.asset else None
        if not asset or not asset.info or body.edit.end > asset.info["duration"] + 0.001:
            raise HTTPException(400, "Trim is outside the source")
        if body.draft and not db.scalar(select(Draft).filter_by(id=body.draft, project=pid)):
            raise HTTPException(404, "Unknown draft")
        last = db.scalar(
            select(Revision).filter_by(project=pid).order_by(Revision.created.desc()).limit(1)
        )
        if (
            last
            and last.name == body.name
            and last.draft == body.draft
            and last.edit == body.edit.model_dump()
        ):
            return last.view()
        row = Revision(project=pid, **body.model_dump())
        db.add(row)
        db.flush()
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
        if (p.source or p.link_hash) and p.rights == "Personal review":
            raise HTTPException(409, "Confirm source permissions in the project before exporting.")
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
        if (p.source or p.link_hash) and p.rights == "Personal review":
            raise HTTPException(
                409, "Confirm source permissions in project details before exporting."
            )
        drafts = db.scalars(
            select(Draft).filter_by(project=pid, decision="keep").where(Draft.id.in_(body.drafts))
        ).all()
        if len(drafts) != len(body.drafts) or len({d.job for d in drafts}) != 1:
            raise HTTPException(
                409, "Select kept clips from one run. Refresh if the selection changed."
            )
        transcript = db.scalar(
            select(Artifact.data).filter_by(job=drafts[0].job, step="transcript")
        )
        if not transcript:
            raise HTTPException(
                409, "This run has no transcript record. Open each clip in the editor."
            )
        cues = usable_cues(transcript["cues"])
        revisions = db.scalars(
            select(Revision).where(Revision.project == pid, Revision.draft.in_(body.drafts))
        )
        saved = {r.draft: r for r in revisions if r.name.startswith("As previewed · ")}
        jobs = []
        for draft in drafts:
            info = draft.info
            lines = [c for c in cues if c["start"] < info["end"] and c["end"] > info["start"]]
            edit = Edit(**info, cues=lines).model_dump()
            r = saved.get(draft.id)
            if not r or r.edit != edit:
                r = Revision(
                    project=pid,
                    draft=draft.id,
                    edit=edit,
                    name="As previewed · " + info["title"][:70],
                )
                db.add(r)
                db.flush()
            jobs.append(submit(db, pid, "export", {"revision": r.id, "asset": p.asset}, r.id).id)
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
