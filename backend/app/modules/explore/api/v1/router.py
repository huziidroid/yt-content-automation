from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field, SecretStr
from sqlalchemy import case, select
from sqlalchemy.dialects.postgresql import insert

from app.core.db import Session, now
from app.modules.explore.public import Creator, Source
from app.modules.explore.services import browse, canonical, lookup
from app.modules.explore.youtube import ExpiredPage, connect

router = APIRouter(prefix="/explore", tags=["discovery"])


class Connection(BaseModel):
    key: SecretStr = SecretStr("")


@router.post("/connect")
def connect_youtube(data: Connection):
    try:
        connect(data.key.get_secret_value())
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    except httpx.HTTPError as e:
        raise HTTPException(503, "Could not reach YouTube. Check your connection and retry.") from e
    except OSError as e:
        raise HTTPException(500, "Could not save the key in Application Support.") from e
    return {"connected": True}


@router.get("")
def explore(
    provider: Literal["archive", "youtube"] = "archive",
    q: str = "",
    topic: str = "",
    region: str = "US",
    language: str = "",
    channel: str = "",
    cursor: Annotated[str, Query(max_length=512)] = "",
):
    try:
        return browse(provider, q, topic, region, language, channel, cursor)
    except ExpiredPage as e:
        raise HTTPException(410, str(e)) from e
    except httpx.HTTPError as e:
        raise HTTPException(
            503, "Discovery unavailable. Check your connection or provider quota."
        ) from e
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@router.get("/library")
def library():
    with Session() as db:
        return {
            "videos": [
                s.view() for s in db.scalars(select(Source).order_by(Source.created.desc()))
            ],
            "creators": [c.view() for c in db.scalars(select(Creator))],
        }


class Chapter(BaseModel):
    title: str = Field(max_length=160)
    start: int = Field(ge=0)


class Reference(BaseModel):
    url: str
    title: str = Field("", max_length=500)
    creator: str = ""
    music: bool = False
    channel: str = ""
    image: str = ""
    date: str = ""
    count: int | None = None
    metric: str = ""
    duration: int | None = None
    chapters: list[Chapter] = Field(default_factory=list, max_length=80)


@router.post("/save")
def save(item: Reference, saved: bool = True):
    try:
        url = canonical(item.url)
        data = item.model_dump() if item.title else lookup(url)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    except httpx.HTTPError as e:
        raise HTTPException(422, "Could not read this video. Check the link and connection.") from e
    if data.get("image") and not data["image"].startswith(
        ("https://i.ytimg.com/", "https://archive.org/services/img/")
    ):
        data.pop("image")
    data["url"] = url
    with Session.begin() as db:
        stmt = insert(Source).values(url=url, info=data, saved=saved)
        # A partial response (for example oEmbed) cannot remove a known music flag.

        updated = case(
            (
                Source.info["music"].as_boolean().is_(True),
                stmt.excluded.info.op("||")(dict(music=True)),
            ),
            else_=stmt.excluded.info,
        )
        return db.scalar(
            stmt.on_conflict_do_update(
                index_elements=["niche_id", "url"],
                set_=dict(info=updated, saved=saved, refreshed=now()),
            ).returning(Source)
        ).view()


@router.post("/creator")
def creator(name: str, channel: str):
    with Session.begin() as db:
        existing = db.scalar(select(Creator).filter_by(channel=channel))
        if existing:
            db.delete(existing)
        else:
            db.add(Creator(name=name, channel=channel))
        return {"saved": not existing}


@router.get("/performance")
def tracked_performance(source: str | None = None):
    from app.modules.explore.performance import history

    return history(source)


@router.post("/performance/refresh")
def refresh_performance(source: str | None = None):
    from app.modules.explore.performance import sync

    return {"message": sync(force=True, source=source)}
