import hashlib
import os
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field, ValidationError, model_validator
from sqlalchemy import case, func, literal_column, select, text
from sqlalchemy.dialects.postgresql import insert

from app.core.db import DATA, Session, now, uid
from app.modules.assets.public import Asset
from app.modules.captions.public import usable_cues
from app.modules.clipping.brief import snapshot
from app.modules.clipping.public import Draft
from app.modules.editor.public import Revision
from app.modules.editor.schemas import CaptionTheme, Cue
from app.modules.explore.public import Source
from app.modules.jobs.public import TERMINAL, Artifact, Job, submit
from app.modules.media.links import host, recording_link
from app.modules.media.public import space
from app.modules.media.sound import youtube_url
from app.modules.projects.public import Project, Rights

router = APIRouter(prefix="/projects", tags=["projects"])


class NewProject(BaseModel):
    title: str = Field(min_length=1, max_length=180)
    source: str | None = None
    rights: Rights = "Personal review"
    credit: str = ""


class Change(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=180)
    rights: Rights | None = None
    audio_cleared: bool | None = None
    credit: str | None = None
    archived: bool | None = None


class ClipOptions(BaseModel):
    language: Literal["auto", "en", "hi", "off"] = "auto"
    quality: Literal["fast", "balanced", "studio"] = "balanced"
    storyMode: bool = False
    fresh: bool = False
    personalize: bool = True
    feedbackTarget: str = Field("auto", pattern=r"^(auto|off|[0-9a-f]{32})$")
    destination: str = Field("auto", pattern=r"^(auto|[0-9a-f]{32})?$")
    master: bool = False
    genre: Literal[
        "Auto",
        "Gaming",
        "Challenge",
        "Commentary",
        "Interview",
        "Podcast",
        "Comedy",
        "Sport",
        "Demonstration",
        "Music",
    ] = "Auto"
    length: int = Field(60, ge=5, le=180)
    limit: int = Field(3, ge=1, le=10)
    theme: CaptionTheme = "classic"
    tighten: bool = False
    captionLanguage: Literal["source", "en", "roman"] = "source"
    captions: bool = True
    words: bool = True
    prompt: str = Field("", max_length=240)
    speaker: bool = True
    ratio: Literal["9:16", "4:5", "1:1"] = "9:16"
    motion: Literal["pop", "none", "reveal", "pulse"] = "pop"
    framing: Literal["auto", "blur", "fill", "stage", "fit"] = "auto"
    creator: str = Field("", max_length=48)
    editorial: bool = False
    vision: bool = False
    vocabulary: str = Field("", max_length=240)
    corrected: list[Cue] = Field(default_factory=list, max_length=10000)

    @model_validator(mode="after")
    def visible_options(self):
        if self.quality == "fast":
            self.editorial = self.vision = self.speaker = False
        if self.genre == "Music":
            self.language = "off"
        if self.language == "off":
            self.master = self.storyMode = self.tighten = False
            self.editorial = False
            self.captions = False
            self.corrected = []
        if not self.captions or self.language == "en":
            self.captionLanguage = "source"
        if self.corrected and self.captionLanguage != "source":
            raise ValueError(
                "Use the language of the corrected SRT, or remove the SRT for automatic English translation."
            )
        if self.language not in ("hi", "auto") or self.corrected:
            self.vocabulary = ""
        previous = 0
        for cue in self.corrected:
            if cue.start < previous or not cue.text.strip():
                raise ValueError("Subtitles must be ordered, nonempty and non-overlapping.")
            previous = cue.end
        if self.captionLanguage == "en":
            self.storyMode = False
        if self.genre == "Sport":
            self.editorial = False
        if (
            self.framing in ("fit", "blur")
            or self.ratio != "9:16"
            or self.genre not in ("Auto", "Interview", "Podcast")
        ):
            self.speaker = False
        return self


@router.get("")
def projects(trash: bool = False):
    with Session() as db:
        rows = db.execute(
            select(Project, Asset)
            .outerjoin(Asset, Project.asset == Asset.id)
            .where(Project.deleted_at.is_not(None) if trash else Project.deleted_at.is_(None))
            .order_by(Project.created.desc())
        )
        return [p.view() | {"media": a.info if a else None} for p, a in rows]


@router.post("")
def create(body: NewProject):
    with Session.begin() as db:
        if body.source:
            if not db.get(Source, body.source, with_for_update=True):
                raise HTTPException(404, "Unknown source")
            prior = db.scalar(select(Project).filter_by(source=body.source, deleted_at=None))
            if prior:
                return prior.view()
        p = Project(**body.model_dump())
        db.add(p)
        db.flush()
        return p.view()


@router.delete("/{pid}")
def trash_project(pid: str):
    with Session.begin() as db:
        project = db.get(Project, pid, with_for_update=True)
        if not project:
            raise HTTPException(404, "Project not found.")
        if db.scalar(select(Job.id).where(Job.project == pid, Job.state.not_in(TERMINAL)).limit(1)):
            raise HTTPException(
                409, "Cancel active jobs in Queue or Automations before deleting this project."
            )
        project.deleted_at = now()
        return {"deleted": True}


@router.post("/{pid}/restore")
def restore_project(pid: str):
    with Session.begin() as db:
        project = db.get(Project, pid, with_for_update=True)
        if not project:
            raise HTTPException(404, "Project not found.")
        if project.source:
            db.get(Source, project.source, with_for_update=True)
            if db.scalar(
                select(Project.id)
                .filter_by(source=project.source, deleted_at=None)
                .where(Project.id != pid)
            ):
                raise HTTPException(
                    409, "Another active project uses this link. Move it to Trash first."
                )
        project.deleted_at = None
        project.archived = False
        return project.view()


@router.patch("/{pid}")
def patch(pid: str, body: Change):
    with Session.begin() as db:
        p = db.get(Project, pid, with_for_update=True)
        if not p or p.deleted_at:
            raise HTTPException(404, "Unknown project")
        for k, v in body.model_dump(exclude_none=True).items():
            setattr(p, k, v)
        if p.rights == "Personal review":
            p.audio_cleared = False
        return p.view()


def ready(asset):
    return bool(
        asset
        and asset.info
        and (DATA / "originals" / asset.digest).is_file()
        and all((DATA / asset.info[name]).is_file() for name in ("playback", "cover"))
    )


@router.post("/{pid}/attach/{asset_id}")
def attach(pid: str, asset_id: str, options: ClipOptions | None = None):
    """Reuse the indexed original without copying or re-encoding it."""
    with Session.begin() as db:
        p = db.get(Project, pid, with_for_update=True)
        asset = db.get(Asset, asset_id)
        if not p or p.deleted_at or not ready(asset):
            raise HTTPException(404, "Choose a recording that finished importing.")
        if (
            p.link_hash
            or p.source
            and db.get(Source, p.source).url.startswith("https://www.youtube.com/")
        ):
            raise HTTPException(409, "Use Get clips on the source video.")
        if p.asset and p.asset != asset_id:
            raise HTTPException(409, "Start another project to use different footage.")
        p.asset = asset_id
        if options:
            generate(db, p, options)
        return p.view()


def generate(db, project, options):
    return submit(
        db,
        project.id,
        "clip",
        snapshot(db, options) | {"asset": project.asset},
        "first-" + project.asset,
    )


class Link(BaseModel):
    url: str = Field(max_length=4096)
    options: ClipOptions


def download(db, p, url, options, key):
    prior = db.scalar(
        select(Job).filter_by(project=p.id, kind="download").where(Job.state.not_in(TERMINAL))
    )
    if prior:
        return prior.brief()
    return submit(
        db, p.id, "download", {"url": url, "generate": snapshot(db, options)}, key
    ).brief()


@router.post("/from-link")
def from_link(body: Link, key: str):
    try:
        body.url = recording_link(body.url)
        title = host(body.url)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    digest = hashlib.sha256(body.url.encode()).hexdigest()
    with Session.begin() as db:
        db.execute(text("SELECT pg_advisory_xact_lock(:n)"), {"n": int(digest[:15], 16)})
        p = db.scalar(
            select(Project).filter_by(link_hash=digest, deleted_at=None).with_for_update()
        )
        if p is None:
            p = Project(title=title, credit=youtube_url(body.url) or title, link_hash=digest)
            db.add(p)
            db.flush()
        prior = db.scalar(select(Job).filter_by(key=f"{p.id}/download/{key}"))
        if prior:
            return prior.brief()
        if p.asset:
            return queue_clip(db, p, body.options, key)
        return download(db, p, body.url, body.options, key)


@router.post("/upload")
def new_upload(file: UploadFile, options: str = Form(...)):
    return upload_file(None, file, options)


@router.post("/{pid}/upload")
def upload(pid: str, file: UploadFile, options: str = Form("")):
    return upload_file(pid, file, options)


def upload_file(pid, file, options):
    try:
        settings = ClipOptions.model_validate_json(options) if options else None
    except ValidationError as exc:
        raise HTTPException(422, "Check clip settings and try again.") from exc
    directory = DATA / "originals"
    directory.mkdir(exist_ok=True)
    temp = directory / (uid() + ".part")
    name = Path(file.filename or "source").name
    if Path(name).suffix.lower() not in {".mp4", ".webm", ".mov", ".avi", ".mkv", ".m4v", ".ogv"}:
        raise HTTPException(415, "Choose an MP4, MOV, WebM, MKV, M4V, AVI or OGV video.")
    sha = hashlib.sha256()
    try:
        space(file.size or 0)
        with temp.open("xb") as output:
            while chunk := file.file.read(4 * 1024**2):
                sha.update(chunk)
                output.write(chunk)
        if not temp.stat().st_size:
            raise HTTPException(400, "Empty file")
        digest = sha.hexdigest()
        with Session.begin() as db:
            if pid is None:
                p = Project(title=Path(name).stem.replace("_", " ")[:180])
                db.add(p)
                db.flush()
                pid = p.id
            else:
                p = db.get(Project, pid, with_for_update=True)
            if not p or p.deleted_at:
                raise HTTPException(404, "Unknown project")
            linked = p.link_hash or (
                p.source and db.get(Source, p.source).url.startswith("https://www.youtube.com/")
            )
            if linked:
                raise HTTPException(409, "Use Get clips on the source video.")
            if db.scalar(
                select(Job.id)
                .filter_by(project=pid, kind="download")
                .where(Job.state.not_in(TERMINAL))
            ):
                raise HTTPException(409, "This project uses the selected URL.")
            stmt = (
                insert(Asset)
                .values(name=name, size=temp.stat().st_size, digest=digest)
                .on_conflict_do_nothing()
                .returning(Asset)
            )
            asset = db.scalar(stmt) or db.scalar(select(Asset).filter_by(digest=digest))
            if p.asset and p.asset != asset.id:
                raise HTTPException(409, "Start a new project to use different footage.")
            if not (directory / digest).exists():
                os.replace(temp, directory / digest)
            p.asset = asset.id
            prior = db.scalar(
                select(Project.id).where(Project.asset == asset.id, Project.id != pid)
            )
            if ready(asset):
                clip = generate(db, p, settings) if settings else None
                return {"project": pid, "job": clip.id if clip else None, "duplicate": prior}
            prior_job = db.scalar(
                select(Job)
                .filter_by(project=pid, kind="import")
                .order_by(Job.created.desc())
                .limit(1)
            )
            key = digest if not prior_job else "repair-" + prior_job.id
            job = (
                prior_job
                if prior_job and prior_job.state not in TERMINAL
                else submit(
                    db,
                    pid,
                    "import",
                    {"asset": asset.id, "generate": snapshot(db, settings) if settings else None},
                    key,
                )
            )
            return {"project": pid, "job": job.id, "duplicate": prior}
    except (OSError, ValueError) as e:
        raise HTTPException(507, str(e)) from e
    finally:
        temp.unlink(missing_ok=True)


def current_generation(db, pid):
    # The job is the durable record. Do not ship source URLs or corrected subtitle text with settings.
    options = case((Job.kind == "clip", Job.params), else_=Job.params["generate"])
    row = db.execute(
        select(
            Job.id,
            Job.state,
            options.op("-")(literal_column("'corrected'")),
            func.jsonb_array_length(options.op("->")(literal_column("'corrected'"))) > 0,
        )
        .where(
            Job.project == pid,
            (Job.kind == "clip")
            | (Job.kind.in_(["download", "import"]) & (Job.params["generate"].astext.is_not(None))),
        )
        .order_by(Job.created.desc())
        .limit(1)
    ).first()
    if not row:
        return None
    job, state, params, corrected = row
    visible = {
        k: v for k, v in params.items() if k in ClipOptions.model_fields and k != "corrected"
    }
    if visible.get("feedbackTarget", "auto") not in ("auto", "off"):
        visible["destination"] = visible["feedbackTarget"]
        visible["feedbackTarget"] = "auto"
    spoken = db.scalar(
        select(Artifact.data["language"].astext).where(
            Artifact.job == job, Artifact.step == "transcript"
        )
    )
    return dict(
        id=job,
        state=state,
        profileVersion=params.get("brief", {}).get("version"),
        options=visible,
        corrected=bool(corrected),
        spoken=spoken,
    )


@router.get("/{pid}")
def details(pid: str):
    with Session() as db:
        p = db.get(Project, pid)
        if not p or p.deleted_at:
            raise HTTPException(404, "Unknown project")
        a = db.get(Asset, p.asset) if p.asset else None
        ids = select(Job.id).where(Job.project == pid)
        jobs = db.scalars(Job.recent(ids, 60)).all()
        drafts = db.scalars(
            select(Draft).filter_by(project=pid).order_by(Draft.created.desc())
        ).all()
        revisions = db.execute(
            select(Revision.id, Revision.name, Revision.created, Revision.draft)
            .filter_by(project=pid)
            .order_by(Revision.created.desc())
        )
        source = db.get(Source, p.source) if p.source else None
        generation = current_generation(db, pid)
        return p.view() | dict(
            generation=generation,
            linked=bool(p.source or p.link_hash or (a and a.downloaded)),
            canRecover=bool(
                a
                and ready(a)
                and (not a.info["audio"] or a.info.get("sound") == "silent")
                and recoverable_url(db, p, source, generation)
            ),
            media=a.info if ready(a) else None,
            filename=a.name if a else None,
            origin=source.view() if source else None,
            jobs=[j.brief() for j in jobs],
            drafts=[d.view() for d in drafts],
            revisions=[dict(r._mapping) for r in revisions],
        )


def recoverable_url(db, project, origin, generation):
    if generation and generation["options"].get("genre") == "Music":
        return None
    # Only use immutable import provenance. Credits can be edited freely.
    if origin and origin.info.get("music"):
        return None
    record = db.scalar(
        select(Artifact.data)
        .join(Job, Job.id == Artifact.job)
        .where(Job.project == project.id, Artifact.step.in_(["fetch", "origin"]))
        .order_by(Job.created.desc())
        .limit(1)
    )
    if not record or record.get("asset") != project.asset or record.get("videoOnly", True):
        return None
    return youtube_url(record.get("sourceVideo"))


@router.post("/{pid}/restore-audio")
def restore_audio(pid: str):
    """Keep every edit and render available in the original silent project."""
    with Session.begin() as db:
        project = db.get(Project, pid, with_for_update=True)
        if not project or project.deleted_at or not project.asset:
            raise HTTPException(404, "Project unavailable.")
        asset = db.get(Asset, project.asset)
        if not ready(asset) or (asset.info["audio"] and asset.info.get("sound") != "silent"):
            raise HTTPException(409, "Choose a silent recording that finished importing.")
        origin = db.get(Source, project.source) if project.source else None
        generation = current_generation(db, pid)
        url = recoverable_url(db, project, origin, generation)
        if not url:
            raise HTTPException(409, "No eligible original link is available for sound recovery.")
        digest = hashlib.sha256(("sound:" + pid + url).encode()).hexdigest()
        previous = db.scalar(select(Project).filter_by(link_hash=digest, deleted_at=None))
        if previous:
            return {"project": previous.id}
        preferences = generation["options"] if generation else {}
        if preferences.get("language", "off") == "off":
            preferences.update(
                language="auto",
                captions=True,
                words=True,
                master=True,
            )
        options = ClipOptions(**preferences)
        copy = Project(
            title=project.title[:155] + " · Sound recovery",
            link_hash=digest,
            credit=url,
            rights=project.rights,
            source=None,
        )
        db.add(copy)
        db.flush()
        submit(
            db,
            copy.id,
            "download",
            dict(url=url, generate=snapshot(db, options), restoreAsset=asset.id),
            "restore-" + pid,
        )
        return {"project": copy.id}


@router.post("/{pid}/clip")
def clip(pid: str, params: ClipOptions, key: str):
    with Session.begin() as db:
        p = db.get(Project, pid, with_for_update=True)
        if not p or p.deleted_at:
            raise HTTPException(404, "Project unavailable.")
        if not p.asset and p.source:
            source = db.get(Source, p.source)
            return download(db, p, source.url, params, key)
        return queue_clip(db, p, params, key)


def queue_clip(db, p, params, key):
    pid = p.id
    pending = db.scalar(
        select(Job)
        .filter_by(project=pid)
        .where(Job.kind.in_(["import", "download"]), Job.state.not_in(TERMINAL))
    )
    if pending:
        return pending.brief()
    if not p.asset or not ready(db.get(Asset, p.asset)):
        raise HTTPException(
            409, "The original isn't available for rendering. Retry its import in Queue."
        )
    if params.corrected and params.corrected[-1].end > db.get(Asset, p.asset).info["duration"]:
        raise HTTPException(422, "Subtitles must use timestamps from this recording.")
    settings = snapshot(db, params) | {"asset": p.asset}
    # submit() adds review history and a cutoff after the user settings are frozen.
    requested = Job.params.delete_path(["reviewHistory"]).delete_path(["rankBefore"])
    active = db.scalar(
        select(Job)
        .filter_by(project=pid, kind="clip")
        .where(Job.state.not_in(TERMINAL), requested == settings)
    )
    return (active or submit(db, pid, "clip", settings, key)).brief()


class Trim(BaseModel):
    start: int = Field(ge=0)
    end: int = Field(gt=0)


@router.patch("/{pid}/cuts/{index}")
def trim(pid: str, index: int, body: Trim):
    with Session.begin() as db:
        p = db.get(Project, pid, with_for_update=True)
        if not p or p.deleted_at or not p.cuts or not 0 <= index < len(p.cuts):
            raise HTTPException(404, "Clip unavailable.")
        duration = db.get(Source, p.source).info.get("duration")
        if (
            body.end <= body.start
            or body.end - body.start > 180
            or (duration and body.end > duration)
        ):
            raise HTTPException(
                422, "Keep the clip within the video and between 1 and 180 seconds."
            )
        cuts = list(p.cuts)
        cuts[index] = cuts[index] | body.model_dump()
        p.cuts = cuts
        return cuts[index]


@router.get("/{pid}/transcript")
def transcript(pid: str, job: str | None = None):
    with Session() as db:
        project = db.get(Project, pid)
        if not project or project.deleted_at:
            raise HTTPException(404, "Project unavailable.")
        q = (
            select(Artifact.data)
            .join(Job, Artifact.job == Job.id)
            .where(Job.project == pid, Artifact.step == "transcript")
        )
        if job:
            q = q.where(Job.id == job)
        record = db.scalar(q.order_by(Artifact.created.desc()).limit(1))
        cues = record["cues"] if record else []
        return usable_cues(cues)
