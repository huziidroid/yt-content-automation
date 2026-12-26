import asyncio
import os
import shutil
import uuid
from contextlib import asynccontextmanager, suppress
from datetime import timedelta

import psutil
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import select
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.core.db import (
    ADMIN,
    DATA,
    INBOX,
    InactiveWorkspace,
    Session,
    niche_id,
    now,
    preference_key,
    verify_isolation,
    workspace,
)
from app.core.registry import metadata as metadata
from app.modules.analytics.api.v1 import router as analytics
from app.modules.assets.public import Asset
from app.modules.audio.api.v1 import router as audio
from app.modules.automations.api.v1 import router as automations
from app.modules.clipping import voices
from app.modules.editor.api.v1 import router as editor
from app.modules.explore import performance
from app.modules.explore.api.v1 import router as explore
from app.modules.explore.youtube import api_key
from app.modules.jobs.api.v1 import router as jobs
from app.modules.jobs.public import Job
from app.modules.niches.api.v1 import router as niches
from app.modules.niches.public import Niche
from app.modules.projects.api.v1 import router as projects
from app.modules.providers.api.v1 import router as providers
from app.modules.reframing.active import WEIGHTS
from app.modules.runtime.install import MODEL, ready
from app.modules.runtime.local_models import EDITOR, HINDI, STUDIO_VISION, VISION
from app.modules.settings.public import Setting


@asynccontextmanager
async def lifespan(app):
    await asyncio.to_thread(verify_isolation)
    task = asyncio.create_task(performance.monitor())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


app = FastAPI(title="Reel Studio", lifespan=lifespan)


@app.exception_handler(InactiveWorkspace)
async def inactive(request, exc):
    return JSONResponse({"detail": "Niche unavailable. Choose an active niche."}, status_code=404)


def available(owner):
    with workspace(ADMIN), Session() as db:
        row = db.get(Niche, owner)
        return row and not row.archived


app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])
for module in (
    projects,
    jobs,
    editor,
    explore,
    providers,
    niches,
    audio,
    voices,
    automations,
    analytics,
):
    app.include_router(module.router, prefix="/api/v1")


@app.middleware("http")
async def guard(request: Request, call_next):
    origin = request.headers.get("origin")
    if origin and origin not in {
        "http://127.0.0.1:4310",
        "http://localhost:4310",
        "http://127.0.0.1:8310",
        os.environ.get("STUDIO_TEST_ORIGIN"),
    }:
        return JSONResponse({"detail": "Local studio only"}, status_code=403)
    if request.url.path == "/api/v1/sound/upload" and request.method == "POST":
        size = request.headers.get("content-length", "")
        if not size.isdecimal() or len(size) > 10 or int(size) > 81 * 1024**2:
            return JSONResponse({"detail": "Choose an audio file under 80 MB."}, status_code=413)
    path = request.url.path
    public = path in {
        "/api/v1/niches",
        "/api/v1/explore",
        "/api/v1/explore/connect",
        "/api/v1/status",
        "/openapi.json",
        "/docs",
        "/docs/oauth2-redirect",
        "/redoc",
    } or path.startswith("/api/v1/niches/")
    if (
        len(request.headers.getlist("x-studio-niche")) > 1
        or len(request.query_params.getlist("niche")) > 1
    ):
        return JSONResponse(
            {"detail": "Ambiguous workspace."},
            status_code=400,
            headers={"Cache-Control": "no-store"},
        )
    header = request.headers.get("x-studio-niche")
    query = request.query_params.get("niche")
    if header and query and header != query:
        return JSONResponse({"detail": "Conflicting workspaces."}, status_code=400)
    owner = header or query
    if not public or owner:
        if not owner or len(owner) != 32 or not all(c in "0123456789abcdef" for c in owner):
            return JSONResponse(
                {"detail": "Choose a niche first."},
                status_code=404 if path.startswith("/media/") else 409,
            )
        if path.startswith("/api/v1/niches/") and path.split("/")[4] not in (owner, "inbox"):
            return JSONResponse({"detail": "Conflicting workspaces."}, status_code=400)
        if not await asyncio.to_thread(available, owner):
            return await inactive(request, None)
    with workspace(owner or INBOX):
        response = await call_next(request)
    response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["X-Request-ID"] = uuid.uuid4().hex
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.get("/api/v1/status")
def status():
    with Session() as db:
        worker = db.get(Setting, "worker")
        prefs = db.get(Setting, preference_key("preferences")) if niche_id() != INBOX else None
        niche = db.get(Niche, niche_id()) if niche_id() != INBOX else None
        return dict(
            niche=niche.view() if niche else None,
            worker=bool(worker and now() - worker.created < timedelta(seconds=30)),
            model=ready(),
            editorial=EDITOR.ready(),
            hindi=HINDI.ready(),
            vision=VISION.ready(),
            studioVision=STUDIO_VISION.ready(),
            speaker=WEIGHTS.is_file(),
            modelPath=str(MODEL),
            storage=str(DATA),
            free=shutil.disk_usage(DATA).free,
            memory=psutil.virtual_memory()._asdict(),
            ffmpeg=bool(shutil.which("ffprobe") and shutil.which("ffmpeg")),
            youtube=bool(api_key()),
            settings=prefs.value if prefs else {},
        )


@app.put("/api/v1/settings")
def settings(data: dict[str, str]):
    with Session.begin() as db:
        db.merge(Setting(id=preference_key("preferences"), value=data))
    return data


@app.get("/media/{name:path}")
def media(name: str, download: bool = False):
    path = (DATA / name).resolve()
    if (
        not path.is_relative_to(DATA)
        or not path.is_file()
        or name != path.relative_to(DATA).as_posix()
    ):
        raise HTTPException(404)
    parts = path.relative_to(DATA).parts
    with Session() as db:
        if len(parts) == 2 and parts[0] == "originals":
            allowed = db.scalar(select(Asset.id).where(Asset.digest == parts[1]))
        elif len(parts) >= 3 and parts[0] == "jobs":
            allowed = db.get(Job, parts[1])
        else:
            allowed = False
    if not allowed:
        raise HTTPException(404)
    types = {".mp4": "video/mp4", ".jpg": "image/jpeg", ".srt": "application/x-subrip"}
    mime = types.get(path.suffix)
    if path.parent == DATA / "originals" and len(path.name) == 64:
        mime = "video/mp4"
    if not mime:
        raise HTTPException(404)
    return FileResponse(path, media_type=mime, filename=path.name if download else None)
