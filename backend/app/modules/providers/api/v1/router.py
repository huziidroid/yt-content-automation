from datetime import timedelta
from decimal import InvalidOperation
from typing import Literal

import httpx
from fastapi import APIRouter, Body, HTTPException
from pydantic import BaseModel, Field, SecretStr
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from app.core.db import Session, now
from app.modules.clipping.public import Draft
from app.modules.jobs.public import Artifact, submit
from app.modules.projects.public import Project
from app.modules.providers import services as api
from app.modules.providers.public import Operation
from app.modules.settings.public import Setting

router = APIRouter(prefix="/providers", tags=["optional providers"])
BUDGET = "external-budget"
Name = Literal["Google", "fal"]


def reserved(db):
    # The spending cap covers the entire Mac. Only the aggregate is shared.
    from app.core.db import ADMIN, INBOX, niche_id, workspace

    if niche_id() not in (INBOX, ADMIN):
        with workspace(ADMIN), Session() as totals:
            return reserved(totals)
    return (
        db.scalar(
            select(func.sum(func.coalesce(Operation.billed_cents, Operation.cents))).where(
                Operation.job.is_not(None), Operation.state != "released"
            )
        )
        or 0
    )


@router.get("")
def status():
    connected = [n for n in ("Google", "fal") if api.key(n)]
    with Session() as db:
        budget = db.get(Setting, BUDGET)
        return dict(
            connected=connected,
            shots=list(api.SHOTS),
            activity=[
                dict(o)
                for o in db.execute(
                    select(
                        Operation.id,
                        Operation.model,
                        Operation.created,
                        Operation.state,
                        Operation.cents.label("estimate"),
                        Operation.billed_cents.label("billed"),
                        Operation.remote,
                    )
                    .where(Operation.job.is_not(None), Operation.state != "released")
                    .order_by(Operation.billed_cents.is_not(None), Operation.created.desc())
                    .limit(50)
                ).mappings()
            ],
            reviewer=api.GOOGLE,
            budget=budget.value["cents"] if budget else 0,
            reserved=reserved(db),
        )


class Budget(BaseModel):
    cents: int = Field(ge=0, le=100000)


@router.put("/operations/{oid}/invoice")
def invoice(oid: str, body: Budget):
    with Session.begin() as db:
        op = db.get(Operation, oid, with_for_update=True)
        if not op or op.state not in ("done", "review") or not op.job:
            raise HTTPException(409, "Only completed or uncertain charges can be reconciled.")
        db.get(Setting, BUDGET, with_for_update=True)
        op.billed_cents = body.cents
        return {"billed": body.cents}


@router.put("/budget")
def budget(body: Budget):
    with Session.begin() as db:
        db.execute(
            insert(Setting)
            .values(id=BUDGET, value=body.model_dump())
            .on_conflict_do_update(index_elements=["id"], set_={"value": body.model_dump()})
        )
        return body


def estimate(model, secret):
    if not secret:
        raise HTTPException(409, "Connect a provider in Models first.")
    try:
        return api.price(model, secret)
    except (
        httpx.HTTPError,
        ValueError,
        TypeError,
        KeyError,
        OverflowError,
        IndexError,
        InvalidOperation,
    ) as e:
        raise HTTPException(
            422, "No verified USD estimate. Check model access or select another model."
        ) from e


@router.put("/connection/{name}")
def connect(name: Name, key: SecretStr = Body(embed=True)):
    value = key.get_secret_value().strip()
    estimate(api.GOOGLE if name == "Google" else "Seedance Pro", value)
    api.Keyring().set_password(api.SERVICE, name, value)
    return {"connected": True}


@router.delete("/connection/{name}")
def disconnect(name: Name):
    if api.key(name):
        api.Keyring().delete_password(api.SERVICE, name)
    return {"connected": False}


class Quote(BaseModel):
    model: str
    project: str
    drafts: list[str] = Field(default_factory=list, max_length=10)
    prompt: str = Field("", max_length=1200)


def passages(db, body):
    rows = db.execute(
        select(Draft, Artifact.data)
        .join(Artifact, Artifact.job == Draft.job)
        .where(
            Draft.project == body.project, Draft.id.in_(body.drafts), Artifact.step == "transcript"
        )
    )
    results = []
    for draft, data in rows:
        start, end = draft.info["start"], draft.info["end"]
        text = " ".join(
            c["text"]
            for c in data["cues"]
            if c["start"] >= start
            and c["end"] <= end
            and not any(
                c["start"] >= cut["start"] and c["end"] <= cut["end"]
                for cut in draft.info.get("cuts", [])
            )
        )
        if text:
            results.append(dict(id=draft.id, start=start, end=end, text=text))
    if not results or len(results) != len(body.drafts):
        raise HTTPException(422, "Select one to ten local clips with speech.")
    return results


@router.post("/quotes")
def quote(body: Quote):
    model = body.model
    with Session() as db:
        p = db.get(Project, body.project)
        if not p or p.deleted_at:
            raise HTTPException(404, "Project unavailable.")
        if model == api.GOOGLE:
            try:
                payload = api.review_payload(passages(db, body), body.prompt.strip()[:240])
            except ValueError as e:
                raise HTTPException(422, str(e)) from e
        elif model in api.SHOTS and body.prompt.strip():
            payload = api.SHOTS[model][2] | {
                "prompt": "Silent video only. No sound or music. " + body.prompt.strip()
            }
        else:
            raise HTTPException(422, "Choose a supported model and enter a prompt.")
    provider = api.provider(model)
    secret = api.key(provider)
    cents = estimate(model, secret)
    with Session.begin() as db:
        op = Operation(
            model=model,
            project=p.id,
            cents=cents,
            payload=payload,
            account=api.fingerprint(secret, model),
        )
        db.add(op)
        db.flush()
        return dict(
            id=op.id,
            cents=cents,
            payload=payload,
            provider=provider,
            endpoint=model if provider == "Google" else api.SHOTS[model][0],
        )


@router.post("/quotes/{qid}/approve")
def approve(qid: str):
    with Session.begin() as db:
        op = db.get(Operation, qid, with_for_update=True)
        if not op:
            raise HTTPException(404, "Quote unavailable.")
        if op.job:
            return {"job": op.job}
        if now() - op.created > timedelta(minutes=10):
            raise HTTPException(409, "Quote expired. Preview again.")
        if db.get(Project, op.project, with_for_update=True).deleted_at:
            raise HTTPException(409, "Restore your project first.")
        budget = db.get(Setting, BUDGET, with_for_update=True)
        if not budget or reserved(db) + op.cents > budget.value["cents"]:
            raise HTTPException(409, "Insufficient allowance. Check your limit in Models.")
        op.state = "reserved"
        op.job = submit(db, op.project, "external", {"operation": qid}, qid).id
        return {"job": op.job}
