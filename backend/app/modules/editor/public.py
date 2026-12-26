from sqlalchemy import ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import mapped_column as col

from app.core.db import Base, Scoped


class Revision(Scoped, Base):
    __tablename__ = "revisions"
    project = col(ForeignKey("projects.id"), index=True, nullable=False)
    name = col(String, nullable=False)
    edit = col(JSONB, nullable=False)
    draft = col(ForeignKey("drafts.id"))


def resolve_edits(db, p, media, drafts):
    """Freeze the exact same cut for local export and platform upload."""
    from fastapi import HTTPException
    from sqlalchemy import select
    from sqlalchemy.dialects.postgresql import distinct_on

    from app.modules.captions.public import usable_cues
    from app.modules.editor.schemas import Edit
    from app.modules.jobs.public import Artifact

    pid = p.id
    cues = []
    if any(not d.info.get("revision") for d in drafts):
        transcript = db.scalar(
            select(Artifact.data).filter_by(job=drafts[0].job, step="transcript")
        )
        if not transcript:
            raise HTTPException(
                409, "This run has no transcript record. Open each clip in the editor."
            )
        cues = usable_cues(transcript["cues"])
    manual = [d.info["revision"] for d in drafts if d.info.get("revision")]
    untouched = [d.id for d in drafts if not d.info.get("revision")]
    current = (
        {
            r.id: r
            for r in db.scalars(
                select(Revision).where(Revision.project == pid, Revision.id.in_(manual))
            )
        }
        if manual
        else {}
    )
    latest = (
        select(Revision)
        .where(
            Revision.project == pid,
            Revision.draft.in_(untouched),
            Revision.name.startswith("As previewed · "),
        )
        .ext(distinct_on(Revision.draft))
        .order_by(Revision.draft, Revision.created.desc())
    )
    saved = {r.draft: r for r in db.scalars(latest)} if untouched else {}
    resolved = []
    for draft in drafts:
        info = draft.info
        if info.get("revision"):
            r = current.get(info["revision"])
            if not r or r.draft != draft.id:
                raise HTTPException(409, "Saved edit unavailable. Open the clip and save again.")
            edit = r.edit
        else:
            r = saved.get(draft.id)
            lines = [c for c in cues if c["start"] < info["end"] and c["end"] > info["start"]]
            edit = Edit(**info, cues=lines).model_dump()
        if issue := p.export_issue(media, edit):
            raise HTTPException(409, issue)
        if not r or r.edit != edit:
            r = Revision(
                project=pid,
                draft=draft.id,
                edit=edit,
                name="As previewed · " + info["title"][:70],
            )
            db.add(r)
            db.flush()
        resolved.append(r)
    return resolved
