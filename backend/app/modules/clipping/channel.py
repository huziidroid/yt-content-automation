"""Local endpoints for read-only channel metrics."""

import json

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, SecretStr
from sqlalchemy.exc import IntegrityError

from app.modules.explore.services import canonical

from . import analytics

router = APIRouter(prefix="/analytics", tags=["analytics"])


class Client(BaseModel):
    desktop: SecretStr = Field(max_length=16384)


class Published(BaseModel):
    url: str = Field(max_length=512)


def run(operation, *args):
    if not analytics.LOCK.acquire(blocking=False):
        raise HTTPException(409, "Channel update in progress. Try again when it finishes.")
    try:
        operation(*args)
        return analytics.status()
    except analytics.UserError as error:
        raise HTTPException(400, str(error)) from None
    except HTTPException:
        raise
    except IntegrityError:
        raise HTTPException(409, "That video already belongs to a different clip.") from None
    except Exception:
        raise HTTPException(
            400,
            "Could not update YouTube Analytics. Check the Desktop client, channel permissions and connection.",
        ) from None
    finally:
        analytics.LOCK.release()


def authorize(raw):
    if analytics.status():
        raise HTTPException(409, "Disconnect the current channel first.")
    analytics.connect(json.loads(raw))


@router.get("")
def channel():
    return analytics.status()


@router.post("/connect")
def connect(data: Client):
    return run(authorize, data.desktop.get_secret_value())


@router.post("/disconnect")
def disconnect():
    return run(analytics.disconnect)


@router.post("/refresh")
def refresh():
    return run(analytics.sync, True)


@router.post("/clips/{draft}")
def published(draft: str, data: Published):
    video = None
    if data.url:
        try:
            url = canonical(data.url)
            if not url.startswith("https://www.youtube.com/watch?v="):
                raise ValueError()
            video = url.split("=")[-1]
        except ValueError:
            raise HTTPException(400, "Paste the YouTube link to your published clip.") from None
    return run(analytics.link, draft, video)
