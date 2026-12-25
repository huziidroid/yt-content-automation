"""Read-only YouTube Analytics. Only explicitly matched uploads supply training signals."""

import asyncio
import json
import logging
from datetime import timedelta
from threading import Lock

import httpx
from keyring.backends.macOS import Keyring
from sqlalchemy import select, update

from app.core.db import Session, now
from app.modules.projects.public import Project
from app.modules.settings.public import Setting

from .public import Draft

ACCOUNT = "youtube-analytics"
SERVICE = "ReelStudio"
SCOPES = [
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]
LOCK = Lock()
logging.getLogger("google_auth_oauthlib.flow").setLevel(logging.WARNING)
DATA = "https://www.googleapis.com/youtube/v3/"
REPORTS = "https://youtubeanalytics.googleapis.com/v2/reports"


class UserError(ValueError):
    """A message that is safe to show without exposing an upstream response."""


def status():
    with Session() as db:
        row = db.get(Setting, ACCOUNT)
        return row.value if row else {}


def client(token):
    return httpx.Client(headers={"Authorization": "Bearer " + token}, timeout=15)


def connect(config):
    from google_auth_oauthlib.flow import InstalledAppFlow

    installed = config["installed"]
    # Never accept authorization or token endpoints from a configuration file.
    google = {
        "client_id": installed["client_id"],
        "client_secret": installed["client_secret"],
        "auth_uri": "https://accounts.google.com/o/oauth2/auth",
        "token_uri": "https://oauth2.googleapis.com/token",
    }
    if not google["client_id"].endswith(".apps.googleusercontent.com"):
        raise UserError("Choose the downloaded Google Desktop client JSON.")
    flow = InstalledAppFlow.from_client_config(
        {"installed": google}, SCOPES, autogenerate_code_verifier=True
    )
    auth = flow.run_local_server(
        host="127.0.0.1",
        port=0,
        timeout_seconds=150,
        authorization_prompt_message=None,
        success_message="Return to Reel Studio to check the connection.",
        prompt="consent",
        access_type="offline",
    )
    if not auth.refresh_token:
        raise UserError("Google did not grant offline access. Reconnect the channel.")
    with client(auth.token) as api:
        entries = (
            api.get(DATA + "channels", params={"part": "snippet", "mine": "true"})
            .raise_for_status()
            .json()["items"]
        )
    if len(entries) != 1:
        raise UserError("Choose one YouTube channel you manage.")
    channel = entries[0]
    Keyring().set_password(SERVICE, ACCOUNT, auth.to_json(strip=["token"]))
    try:
        with Session.begin() as db:
            db.merge(
                Setting(
                    id=ACCOUNT,
                    value={"channel": channel["id"], "name": channel["snippet"]["title"]},
                )
            )
    except Exception:
        Keyring().delete_password(SERVICE, ACCOUNT)
        raise


def authorized():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    info = Keyring().get_password(SERVICE, ACCOUNT)
    if not info:
        raise UserError("Reconnect YouTube Analytics in Settings.")
    auth = Credentials.from_authorized_user_info(json.loads(info), SCOPES)
    auth.refresh(Request())
    return client(auth.token)


def report(api, ids, day):
    result = (
        api.get(
            REPORTS,
            params={
                "ids": "channel==MINE",
                "startDate": str(day - timedelta(days=28)),
                "endDate": str(day - timedelta(days=1)),
                "filters": "video==" + ",".join(ids),
                **({"dimensions": "video"} if len(ids) > 1 else {}),
                "metrics": "views,averageViewPercentage",
            },
        )
        .raise_for_status()
        .json()
    )
    columns = [item["name"] for item in result["columnHeaders"]]
    rows = {}
    for values in result.get("rows", []):
        row = dict(zip(columns, values, strict=True))
        if len(ids) == 1:
            row.setdefault("video", ids[0])
        if (
            row["video"] in ids
            and row.get("averageViewPercentage") is not None
            and row["views"] > 0
        ):
            rows[row["video"]] = (int(row["views"]), float(row["averageViewPercentage"]))
    return rows


def link(draft, video):
    stamp = now()
    views = retention = None
    if video:
        channel = status().get("channel")
        if not channel:
            raise UserError("Connect YouTube Analytics first.")
        with authorized() as api:
            items = (
                api.get(DATA + "videos", params={"id": video, "part": "snippet"})
                .raise_for_status()
                .json()["items"]
            )
            if not items or items[0]["snippet"]["channelId"] != channel:
                raise UserError("Choose a published video from the connected channel.")
            views, retention = report(api, [video], stamp.date()).get(video, (None, None))
    with Session.begin() as db:
        record = db.get(Draft, draft, with_for_update=True)
        if not record or db.get(Project, record.project).deleted_at:
            raise UserError("This clip is unavailable.")
        record.youtube_video = video
        record.views = views
        record.retention = retention
        record.analytics_at = stamp if video else None


def disconnect():
    if Keyring().get_password(SERVICE, ACCOUNT):
        Keyring().delete_password(SERVICE, ACCOUNT)
    with Session.begin() as db:
        db.execute(
            update(Draft)
            .where(Draft.youtube_video.is_not(None))
            .values(youtube_video=None, views=None, retention=None, analytics_at=None)
        )
        row = db.get(Setting, ACCOUNT)
        if row:
            db.delete(row)


def sync(force=False):
    account = status()
    stamp = now()
    if not account or (
        (account.get("error") or not force) and account.get("next", 0) > stamp.timestamp()
    ):
        return
    if force and account.get("last", 0) > stamp.timestamp() - 60:
        return
    with Session() as db:
        videos = list(
            db.scalars(
                select(Draft.youtube_video)
                .join(Project)
                .where(Draft.youtube_video.is_not(None), Project.deleted_at.is_(None))
            )
        )
    if not videos:
        return
    error = None
    try:
        with authorized() as api:
            for i in range(0, len(videos), 100):
                batch = videos[i : i + 100]
                rows = report(api, batch, stamp.date())
                with Session.begin() as db:
                    for video in batch:
                        views, retention = rows.get(video, (None, None))
                        db.execute(
                            update(Draft)
                            .where(Draft.youtube_video == video)
                            .values(analytics_at=stamp, views=views, retention=retention)
                        )
    except Exception:
        # Never include OAuth responses, video IDs or refresh credentials in logs.
        error = "No YouTube Analytics update. Check both APIs and reconnect if access expired."
    with Session.begin() as db:
        row = db.get(Setting, ACCOUNT)
        row.value = account | {
            "last": stamp.timestamp(),
            "error": error,
            "next": (stamp + timedelta(hours=2 if error else 24)).timestamp(),
        }


def scheduled():
    if LOCK.acquire(blocking=False):
        try:
            sync()
        finally:
            LOCK.release()


async def monitor():
    while True:
        try:
            await asyncio.to_thread(scheduled)
        except Exception:
            logging.warning("Channel metrics refresh interrupted")
        await asyncio.sleep(900)
