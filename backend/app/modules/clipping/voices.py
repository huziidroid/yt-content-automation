"""Opt-in writing preferences. Store bounded style observations, never example text."""

import hashlib
import re
from collections import Counter
from statistics import median
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.core.db import Session, preference_key
from app.modules.settings.public import Setting

router = APIRouter(prefix="/creator-voices", tags=["editing"])


class Example(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=48)
    title: str = Field(min_length=4, max_length=85)
    caption: str = Field(min_length=8, max_length=600)
    cover: Literal["auto", "studio", "arcade", "impact"] = "auto"


def key(name):
    return preference_key("creator:") + hashlib.sha256(name.strip().casefold().encode()).hexdigest()


def observe(example):
    title, text = example.title, example.caption
    return dict(
        digest=hashlib.sha256(f"{title}\n{text}\n{example.cover}".encode()).hexdigest(),
        titleWords=len(title.split()),
        words=len(text.split()),
        question=title.endswith(("?", "？", "؟")),
        direct=bool(re.search(r"\b(you|your|आप|तुम|aap|tum)\b", text, re.I)),
        exclaim="!" in text,
        breaks="\n" in text,
        cover=example.cover,
    )


def profile(value):
    items = value["samples"]

    def mode(k):
        return Counter(s[k] for s in reversed(items)).most_common(1)[0][0]

    return dict(
        name=value["name"],
        count=len(items),
        titleWords=round(median(s["titleWords"] for s in items)),
        words=round(median(s["words"] for s in items)),
        **{k: mode(k) for k in ("question", "direct", "exclaim", "breaks", "cover")},
    )


def read(db, name):
    row = db.get(Setting, key(name)) if name else None
    return profile(row.value) if row else {}


@router.get("")
def voices():
    with Session() as db:
        rows = db.scalars(
            select(Setting.value).where(Setting.id.startswith(preference_key("creator:")))
        )
        return sorted((profile(value) for value in rows), key=lambda p: p["name"].casefold())


@router.post("")
def learn(example: Example):
    ident = key(example.name)
    with Session.begin() as db:
        db.execute(
            insert(Setting)
            .values(id=ident, value={"name": example.name, "samples": []})
            .on_conflict_do_update(index_elements=[Setting.id], set_={"id": ident})
        )
        row = db.get(Setting, ident, with_for_update=True)
        sample = observe(example)
        items = [x for x in row.value["samples"] if x["digest"] != sample["digest"]]
        row.value = row.value | {"samples": items[-19:] + [sample]}
        return profile(row.value)


@router.delete("")
def reset(name: str):
    with Session.begin() as db:
        row = db.get(Setting, key(name), with_for_update=True)
        if not row:
            raise HTTPException(404, "This creator voice was already removed.")
        db.delete(row)
        return {"removed": True}
