"""Schedule a reviewed clip. The same local render can feed both platforms."""

from datetime import UTC, datetime, time, timedelta
from hashlib import sha256
from threading import Lock
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, HTTPException, Request
from pydantic import AwareDatetime, BaseModel, Field, SecretStr
from sqlalchemy import select

from app.core.db import DATA, INBOX, Session, niche_id, now
from app.modules.assets.public import Asset
from app.modules.automations import accounts
from app.modules.automations.publishers import digest
from app.modules.clipping.public import Draft
from app.modules.editor.public import resolve_edits
from app.modules.jobs.public import TERMINAL, Job, submit, update
from app.modules.projects.public import Project

router = APIRouter(prefix="/automations", tags=["publishing"])
Platform = Literal["youtube", "instagram"]
PLATFORMS = ("youtube", "instagram")
AUTH = Lock()


class Slots(BaseModel):
    zone: str = Field(max_length=80)
    days: list[int] = Field(min_length=1, max_length=7)
    time: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")


class Destination(BaseModel):
    platform: Platform
    account: str = Field(min_length=1, max_length=100)
    caption: str = Field(max_length=5000)
    title: str = Field(min_length=1, max_length=100)
    privacy: Literal["private", "unlisted", "public"] = "private"
    kids: bool | None = None
    synthetic: bool = False
    notify: bool = False
    thumbnail: bool = False
    frame: int = Field(default=0, ge=0)
    feed: bool = True


class Publish(BaseModel):
    reviewed: bool = False
    request: UUID
    revision: str | None = None
    mode: Literal["now", "schedule", "slot"]
    at: AwareDatetime | None = None
    targets: list[Destination] = Field(min_length=1)


def zone(value):
    try:
        return ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError):
        raise HTTPException(422, "Select a valid time zone.") from None


def next_slot(slots, after, used):
    tz = zone(slots.zone)
    start = after.astimezone(tz).date()
    for offset in range(366):
        day = start + timedelta(days=offset)
        if day.weekday() in slots.days:
            local = datetime.combine(day, time.fromisoformat(slots.time), tz)
            stamp = local.astimezone(UTC)
            if stamp.astimezone(tz) != local:
                continue
            if stamp > after and stamp.isoformat() not in used:
                return stamp
    raise HTTPException(409, "All slots are filled for the next year. Choose a date instead.")


@router.get("/connectors")
def connectors():
    with Session() as db:
        return {
            p: dict(
                configured=accounts.configured(p),
                needsSecret=p == "instagram" and accounts.needs_meta_secret(),
                accounts=accounts.profiles(db, p),
                **(accounts.instagram_status() if p == "instagram" else {}),
            )
            for p in PLATFORMS
        }


class MetaSecret(BaseModel):
    secret: SecretStr


@router.put("/meta-secret")
def save_meta_secret(body: MetaSecret):
    try:
        with AUTH:
            accounts.save_meta_secret(body.secret.get_secret_value().strip())
    except accounts.Issue as exc:
        raise HTTPException(400, str(exc)) from None
    return {"configured": True}


@router.put("/slots/{platform}")
def save_slots(platform: Platform, account: str, body: Slots):
    zone(body.zone)
    if any(not 0 <= d <= 6 for d in body.days):
        raise HTTPException(422, "Choose the weekdays for this schedule.")
    with Session.begin() as db:
        items = accounts.profiles(db, platform, lock=True)
        if not accounts.find(items, account):
            raise HTTPException(409, "Reconnect this account before changing its schedule.")
        accounts.save_profiles(
            db,
            platform,
            [
                item | {"slots": body.model_dump()} if item["id"] == account else item
                for item in items
            ],
        )
    return body


@router.post("/instagram/cancel-login")
def cancel_login(attempt: str):
    return {"cancelled": accounts.cancel_login(attempt)}


class AccountChoice(BaseModel, extra="forbid"):
    choice: str | None = Field(default=None, min_length=1, max_length=64)
    account: str | None = Field(default=None, min_length=1, max_length=100)


@router.post("/connectors/{platform}/{action}")
def connect(
    platform: Platform,
    action: Literal["connect", "disconnect", "default"],
    body: AccountChoice | None = None,
    request: Request = None,
):
    body = body or AccountChoice()
    if body.choice and (platform != "instagram" or action != "connect"):
        raise HTTPException(400, "Choose a profile only when connecting Instagram.")
    if (action == "connect") == bool(body.account):
        raise HTTPException(400, "Choose the account you want to manage.")
    if not AUTH.acquire(blocking=False):
        raise HTTPException(409, "A connection is already in progress.")
    try:
        if platform == "instagram" and accounts.instagram_status()["connecting"]:
            raise HTTPException(409, "An Instagram connection is already in progress.")
        if action == "connect" and platform == "instagram" and not body.choice:
            return accounts.start_instagram(request.headers.get("origin") if request else None)
        if action != "connect":
            return accounts.manage(platform, body.account, action)
        return accounts.connect(platform, body.choice)
    except HTTPException:
        raise
    except accounts.Issue as e:
        raise HTTPException(400, str(e)) from None
    except Exception:
        raise HTTPException(
            400, "Could not connect. Check app credentials, account access and macOS Keychain."
        ) from None
    finally:
        AUTH.release()


def entry(j, has_receipt=False):
    p = j.params
    return dict(
        id=j.id,
        project=j.project,
        created=j.created,
        state=j.state,
        stage=j.stage,
        error=j.error,
        result=j.result,
        hasReceipt=has_receipt,
        platform=p["platform"],
        account=p["name"],
        accountId=p["account"],
        title=p["title"],
        at=p["at"],
        mode=p["mode"],
        draft=p["draft"],
        revision=p["revision"],
        export=p["export"],
    )


@router.get("")
def recent():
    with Session() as db:
        history = (
            select(Job.id)
            .where(Job.kind == "publish", Job.state.in_(TERMINAL))
            .order_by(Job.created.desc())
            .limit(200)
        )
        from app.modules.analytics.public import Publication

        has_receipt = (
            select(Publication.id)
            .join(Project, Project.id == Job.project)
            .where(Publication.job == Job.id, Project.deleted_at.is_(None))
            .correlate(Job)
            .exists()
        )
        jobs = db.execute(
            select(Job, has_receipt)
            .where(Job.kind == "publish")
            .where(Job.state.not_in(TERMINAL) | Job.id.in_(history))
            .order_by(Job.created.desc())
        )
        connected = {
            (p, a["id"]) for p in ("instagram", "youtube") for a in accounts.profiles(db, p)
        }
        return [
            entry(j, linked)
            for j, linked in jobs
            if not j.params.get("legacyReceipt")
            or (j.params["platform"], j.params["account"]) in connected
        ]


@router.post("/clips/{did}")
def publish(did: str, body: Publish):
    with Session.begin() as db:
        draft = db.get(Draft, did)
        if not draft:
            raise HTTPException(404, "This clip no longer exists.")
        project = db.get(Project, draft.project, with_for_update=True)
        if project.deleted_at or not project.asset:
            raise HTTPException(409, "Restore the project and its recording first.")
        db.refresh(draft, with_for_update=True)
        if (
            draft.decision == "reject"
            or draft.info.get("previewJob")
            or draft.info.get("revision") != body.revision
        ):
            raise HTTPException(
                409, "The clip changed or is still rendering. Review the latest preview first."
            )
        destinations = {(t.platform, t.account) for t in body.targets}
        if len(destinations) != len(body.targets):
            raise HTTPException(422, "Select each destination once.")
        request = str(body.request)
        # A lost response can be retried, but a change in visibility or timing
        # must never be presented as a successful change to an approved job.
        ordered = sorted(body.targets, key=lambda t: (t.platform, t.account))
        approval = sha256(
            body.model_copy(update={"targets": ordered})
            .model_dump_json(exclude=set() if body.reviewed else {"reviewed"})
            .encode()
        ).hexdigest()
        previous = db.scalars(
            select(Job)
            .filter_by(project=project.id, kind="publish")
            .where(Job.key.startswith(f"{project.id}/publish/{request}-"))
        ).all()
        if previous:
            if (
                any(j.params.get("legacyReceipt") for j in previous)
                or len(previous) != len(ordered)
                or any(
                    j.params["draft"] != did or j.params.get("approval") != approval
                    for j in previous
                )
            ):
                raise HTTPException(
                    409,
                    "The previous upload was already approved with different settings. Check Automations before submitting another upload.",
                )
            return [entry(j) for j in previous]
        flagged = any(
            draft.info.get(key)
            for key in ("checks", "postNotice", "visualWarning", "speakerWarning")
        )
        if flagged and not body.reviewed:
            raise HTTPException(
                409,
                "Review the flagged clip and confirm its post details before scheduling or uploading.",
            )
        asset = db.get(Asset, project.asset)
        revision = resolve_edits(db, project, asset, [draft])[0]
        source_job = db.get(Job, draft.job)
        source_params = (
            source_job.params or {} if source_job and source_job.project == project.id else {}
        )
        from app.modules.analytics.feedback import control_group, publication_context

        context = (
            publication_context(
                source_params,
                (source_job.result or {}).get("rankLanguage")
                or (source_job.result or {}).get("spoken"),
                draft.info,
            )
            if source_params
            else None
        )
        export = submit(
            db, project.id, "export", {"revision": revision.id, "asset": asset.id}, revision.id
        )
        stale = export.state == "done" and (
            not export.result.get("sha256")
            or digest(DATA / export.result["video"]) != export.result["sha256"]
        )
        if stale or export.state in ("failed", "cancelled"):
            export = submit(db, project.id, "export", export.params, "publish-" + request)
        # Lock in a stable order. Concurrent bookings and changes to the same
        # accounts wait until the complete set of destinations has been saved.
        profiles = {
            p: accounts.profiles(db, p, lock=True)
            for p in sorted({t.platform for t in body.targets})
        }
        active_jobs = db.execute(
            select(
                *(Job.params[key].astext for key in ("platform", "account", "revision", "at"))
            ).where(Job.kind == "publish", Job.state.not_in(TERMINAL))
        )
        bookings = {}
        for platform, identifier, revision_id, stamp in active_jobs:
            bookings.setdefault((platform, identifier), []).append((revision_id, stamp))
        created = now()
        result = []
        for target in body.targets:
            platform = target.platform
            account = accounts.find(profiles[platform], target.account)
            if not account:
                raise HTTPException(
                    409, "The publishing account changed. Reconnect and check the destination."
                )
            if not target.title.strip():
                raise HTTPException(422, "Enter a title before uploading.")
            if platform == "instagram":
                if target.privacy != "public":
                    raise HTTPException(422, "Confirm public visibility for the Instagram Reel.")
                if len(target.caption) > 2200:
                    raise HTTPException(422, "Shorten the Instagram caption to 2,200 characters.")
                edit = revision.edit
                duration = (
                    edit["end"]
                    - edit["start"]
                    - sum(c["end"] - c["start"] for c in edit.get("cuts", []))
                )
                if duration < 3 or duration > 900 or target.frame >= duration * 1000:
                    raise HTTPException(
                        422, "Check Reel length and choose a cover frame within the clip."
                    )
            elif target.kids is None:
                raise HTTPException(422, "Choose the YouTube audience.")
            elif (
                "<" in target.title + target.caption
                or ">" in target.title + target.caption
                or len(target.caption.encode()) > 5000
            ):
                raise HTTPException(
                    422, "Remove angle brackets and keep the YouTube description under 5,000 bytes."
                )
            if target.thumbnail and (platform != "youtube" or not draft.info.get("thumbnail")):
                raise HTTPException(422, "The selected thumbnail is unavailable.")
            active = bookings.get((platform, target.account), [])
            if any(rev == revision.id for rev, _ in active):
                raise HTTPException(
                    409, "This cut is already queued for that account. Check Automations."
                )
            at = created
            if body.mode == "schedule":
                if not body.at or body.at <= created:
                    raise HTTPException(422, "Choose a future upload time.")
                at = body.at.astimezone(UTC)
            if body.mode == "slot":
                slots = account.get("slots")
                if not slots:
                    raise HTTPException(409, "Set posting days and time in Automations first.")
                at = next_slot(Slots(**slots), created, {stamp for _, stamp in active})
            binding = accounts.binding(db, platform, target.account)
            if niche_id() != INBOX and not binding:
                raise HTTPException(409, "The destination changed. Check Connectors and try again.")
            pin = source_params.get("feedbackScope") or {}
            same_audience = (
                source_params.get("destination") in ("", binding)
                and pin.get("account", binding) == binding
                and pin.get("owner", niche_id()) == niche_id()
            )
            params = target.model_dump() | dict(
                approval=approval,
                binding=binding,
                editorial={
                    k: draft.info.get(k)
                    for k in (
                        "story",
                        "genre",
                        "layout",
                        "start",
                        "end",
                        "theme",
                        "position",
                        "headline",
                        "outputSeconds",
                        "strategy",
                        "editorialOrder",
                        "fastCaptions",
                        "checks",
                        "captionLanguage",
                    )
                }
                | {
                    "context": context if same_audience else None,
                    "trial": (
                        "Without watch feedback"
                        if control_group(asset.digest)
                        else "Feedback eligible"
                    )
                    if context and same_audience and pin.get("account") == binding
                    else None,
                    "briefVersion": (source_params.get("brief") or {}).get("version"),
                    "format": source_params.get("genre", "Auto"),
                },
                reviewed=body.reviewed,
                reviewedFast=draft.info.get("fastCaptions", 0) if flagged and body.reviewed else 0,
                reviewedSilent=bool(
                    body.reviewed and "The audio track is silent." in draft.info.get("checks", [])
                ),
                at=at.isoformat(),
                mode=body.mode,
                name=account["name"],
                revision=revision.id,
                draft=did,
                asset=asset.id,
                export=export.id,
                cover=draft.info.get("thumbnail") if target.thumbnail else None,
            )
            if params["cover"]:
                params["coverDigest"] = digest(DATA / params["cover"])
                if not params["coverDigest"]:
                    raise HTTPException(
                        422, "The selected cover is missing. Choose the platform default."
                    )
            job = submit(
                db, project.id, "publish", params, f"{request}-{platform}-{target.account}"
            )
            update(
                db,
                job,
                "scheduled" if at > created else "queued",
                "Scheduled" if at > created else "Preparing clip",
                0,
            )
            result.append(entry(job))
        return result


@router.post("/{jid}/cancel")
def cancel(jid: str):
    with Session.begin() as db:
        job = db.get(Job, jid, with_for_update=True)
        if not job or job.kind != "publish":
            raise HTTPException(404, "Unknown upload.")
        if job.state not in {"queued", "scheduled"}:
            raise HTTPException(409, "Upload already started or finished. Refresh Automations.")
        update(db, job, "cancelled", "Cancelled", job.progress)
        return entry(job)
