import base64
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import BoundedSemaphore
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.core.db import Session
from app.modules.assets.public import Asset
from app.modules.audio.public import (
    SCORE,
    SOURCES,
    TRACKS,
    enabled,
    mix,
    store_audio,
    track,
    trim_filters,
)
from app.modules.editor.schemas import Edit
from app.modules.media.public import ffmpeg, source
from app.modules.projects.public import Project

slot = BoundedSemaphore(1)


def limit():
    if not slot.acquire(blocking=False):
        raise HTTPException(429, "Another audio operation is running. Try again shortly.")
    try:
        yield
    finally:
        slot.release()


router = APIRouter(prefix="/sound", tags=["audio"])


@router.get("")
def catalog():
    return {"tracks": TRACKS, "source": SCORE, "sources": SOURCES}


@router.get("/{key}")
def listen(key: str):
    try:
        return FileResponse(track(key), media_type="audio/wav")
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


def save(path):
    try:
        return {"key": store_audio(path)}
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except subprocess.TimeoutExpired as exc:
        raise HTTPException(422, "Audio processing timed out. Try a shorter file.") from exc


@router.post("/upload", dependencies=[Depends(limit)])
def upload(file: UploadFile):
    with TemporaryDirectory() as folder:
        path = Path(folder) / "input"
        with path.open("wb") as out:
            while chunk := file.file.read(1024**2):
                if out.tell() + len(chunk) > 80 * 1024**2:
                    raise HTTPException(413, "Choose a file below 80 MB.")
                out.write(chunk)
        return save(path)


class Narration(BaseModel):
    text: str = Field(min_length=1, max_length=1200)
    language: Literal["en", "hi"] = "en"


@router.post("/narration", dependencies=[Depends(limit)])
def narration(request: Narration):
    with TemporaryDirectory() as folder:
        path = Path(folder) / "speech.aiff"
        # stdin avoids interpreting text as command options or paths.
        try:
            subprocess.run(
                [
                    "/usr/bin/say",
                    "-v",
                    "Lekha" if request.language == "hi" else "Samantha",
                    "-o",
                    path,
                ],
                input=request.text.replace("[[", "").encode(),
                check=True,
                timeout=30,
                capture_output=True,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise HTTPException(
                422, "Voice unavailable. Check the installed macOS voices."
            ) from exc
        return save(path)


@router.post("/preview/{pid}", dependencies=[Depends(limit)])
def preview(pid: str, body: Edit):
    with Session() as db:
        p = db.get(Project, pid)
        if not p or p.deleted_at or not p.asset:
            raise HTTPException(404, "Project unavailable.")
        asset = db.get(Asset, p.asset)
        if not asset.info or body.end > asset.info["duration"] + 0.001:
            raise HTTPException(422, "Check the trim against the original recording.")
    edit = body.model_dump()
    if not enabled(asset.info, edit):
        raise HTTPException(422, "Enable a track to preview the mix.")
    duration = body.end - body.start - sum(c.end - c.start for c in body.cuts)
    try:
        inputs, args = mix(asset.info, edit, trim_filters(edit), duration, preview=True)
        raw = ffmpeg(
            source(asset),
            *inputs,
            *args,
            "-t",
            str(min(duration, 12)),
            "-f",
            "mp3",
            "-",
            seek=body.start,
            capture=True,
        )
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(
            422, "Could not mix the selected tracks. Check their availability and timing."
        ) from exc
    return {"src": "data:audio/mpeg;base64," + base64.b64encode(raw).decode()}
