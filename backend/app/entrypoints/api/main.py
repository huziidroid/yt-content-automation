import asyncio
import shutil
import uuid
from contextlib import asynccontextmanager, suppress
from datetime import timedelta

import psutil
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.core.db import DATA, Session, now
from app.core.registry import metadata as metadata
from app.modules.audio.api.v1 import router as audio
from app.modules.automations.api.v1 import router as automations
from app.modules.clipping import channel, voices
from app.modules.editor.api.v1 import router as editor
from app.modules.explore.api.v1 import router as explore
from app.modules.explore.youtube import api_key
from app.modules.jobs.api.v1 import router as jobs
from app.modules.projects.api.v1 import router as projects
from app.modules.providers.api.v1 import router as providers
from app.modules.reframing.active import WEIGHTS
from app.modules.runtime.install import MODEL, ready
from app.modules.runtime.local_models import EDITOR, HINDI, STUDIO_VISION, VISION
from app.modules.settings.public import Setting


@asynccontextmanager
async def lifespan(app):
    from app.modules.clipping import analytics
    from app.modules.explore.performance import monitor

    tasks = [asyncio.create_task(fn()) for fn in (monitor, analytics.monitor)]
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task


app = FastAPI(title="Reel Studio", lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])
for module in (projects, jobs, editor, explore, providers, channel, audio, voices, automations):
    app.include_router(module.router, prefix="/api/v1")


@app.middleware("http")
async def guard(request: Request, call_next):
    origin = request.headers.get("origin")
    if origin and origin not in {
        "http://127.0.0.1:4310",
        "http://localhost:4310",
        "http://127.0.0.1:8310",
    }:
        return JSONResponse({"detail": "Local studio only"}, status_code=403)
    if request.url.path == "/api/v1/sound/upload" and request.method == "POST":
        size = request.headers.get("content-length", "")
        if not size.isdecimal() or len(size) > 10 or int(size) > 81 * 1024**2:
            return JSONResponse({"detail": "Choose an audio file under 80 MB."}, status_code=413)
    response = await call_next(request)
    response.headers["X-Request-ID"] = uuid.uuid4().hex
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.get("/api/v1/status")
def status():
    with Session() as db:
        worker = db.get(Setting, "worker")
        prefs = db.get(Setting, "preferences")
        return dict(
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
        db.merge(Setting(id="preferences", value=data))
    return data


@app.get("/media/{name:path}")
def media(name: str, download: bool = False):
    path = (DATA / name).resolve()
    if not path.is_relative_to(DATA) or not path.is_file():
        raise HTTPException(404)
    types = {".mp4": "video/mp4", ".jpg": "image/jpeg", ".srt": "application/x-subrip"}
    mime = types.get(path.suffix)
    if path.parent == DATA / "originals" and len(path.name) == 64:
        mime = "video/mp4"
    if not mime:
        raise HTTPException(404)
    return FileResponse(path, media_type=mime, filename=path.name if download else None)
