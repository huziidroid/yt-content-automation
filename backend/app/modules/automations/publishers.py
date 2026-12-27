"""Only send an approved export to the selected provider. Never follow an arbitrary upload URL."""

import hashlib
import time
from urllib.parse import urlsplit

import httpx

from .accounts import GRAPH, VERSION, Issue


def digest(path):
    try:
        with path.open("rb") as f:
            return hashlib.file_digest(f, "sha256").hexdigest()
    except OSError:
        return None


def chunks(path):
    with path.open("rb") as stream:
        while data := stream.read(1024 * 1024):
            yield data


def youtube(client, p, video, cover):
    # Verify the refreshed token before sending even the post title or caption.
    try:
        response = client.get(
            "https://www.googleapis.com/youtube/v3/channels",
            params={"part": "id", "mine": "true"},
            timeout=12,
        )
        channels = response.raise_for_status().json()
        identities = [c["id"] for c in channels["items"]]
    except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
        raise Issue("Could not verify the YouTube channel. Nothing was uploaded.") from exc
    if channels.get("nextPageToken") or identities != [p["account"]]:
        raise Issue("YouTube channel changed. Reconnect the approved channel in Connectors.")
    size = video.stat().st_size
    response = client.post(
        "https://www.googleapis.com/upload/youtube/v3/videos",
        params={
            "part": "snippet,status",
            "uploadType": "resumable",
            "notifySubscribers": str(p["notify"]).lower(),
        },
        headers={"X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(size)},
        json={
            "snippet": {"title": p["title"], "description": p["caption"]},
            "status": {
                "privacyStatus": p["privacy"],
                "selfDeclaredMadeForKids": p["kids"],
                "containsSyntheticMedia": p["synthetic"],
            },
        },
    )
    response.raise_for_status()
    session = response.headers["location"]
    url = urlsplit(session)
    if url.scheme != "https" or url.hostname not in {
        "www.googleapis.com",
        "youtube.googleapis.com",
        "upload.youtube.com",
    }:
        raise Issue("YouTube returned an unexpected upload endpoint.")
    response = client.put(
        session,
        content=chunks(video),
        headers={"Content-Length": str(size), "Content-Type": "video/mp4"},
    )
    response.raise_for_status()
    remote = response.json()["id"]
    result = {"remote": remote, "url": "https://youtu.be/" + remote}
    if cover:
        try:
            response = client.post(
                "https://www.googleapis.com/upload/youtube/v3/thumbnails/set",
                params={"videoId": remote, "uploadType": "media"},
                headers={"Content-Type": "image/jpeg"},
                content=cover.read_bytes(),
            )
            response.raise_for_status()
        except (httpx.HTTPError, OSError):
            result["warning"] = (
                "Uploaded. YouTube did not confirm the custom thumbnail. Check it in YouTube Studio."
            )
    return result


def instagram(client, p, video, token):
    user = GRAPH + "/" + p["account"]
    response = client.post(
        user + "/media",
        data={
            "media_type": "REELS",
            "upload_type": "resumable",
            "caption": p["caption"],
            "share_to_feed": str(p["feed"]).lower(),
            "thumb_offset": str(p["frame"]),
        },
    )
    response.raise_for_status()
    container = response.json()["id"]
    if not container.isdigit():
        raise Issue("Instagram returned an invalid upload ID.")
    size = str(video.stat().st_size)
    client.post(
        f"https://rupload.facebook.com/ig-api-upload/{VERSION}/{container}",
        headers={
            "Authorization": "OAuth " + token,
            "offset": "0",
            "file_size": size,
            "Content-Length": size,
            "Content-Type": "application/octet-stream",
        },
        content=chunks(video),
    ).raise_for_status()
    for _ in range(35):
        status = (
            client.get(GRAPH + "/" + container, params={"fields": "status_code"})
            .raise_for_status()
            .json()["status_code"]
        )
        if status == "FINISHED":
            break
        if status in ("ERROR", "EXPIRED"):
            raise Issue("Instagram could not process the video. Check Reel specifications.")
        time.sleep(10)
    else:
        raise Issue("Instagram took too long to process the video. No publish request was sent.")
    response = client.post(user + "/media_publish", data={"creation_id": container})
    remote = response.raise_for_status().json()["id"]
    result = {"remote": remote}
    try:
        url = (
            client.get(GRAPH + "/" + remote, params={"fields": "permalink"})
            .raise_for_status()
            .json()["permalink"]
        )
        if url.startswith("https://www.instagram.com/"):
            result["url"] = url
    except (httpx.HTTPError, KeyError, ValueError):
        pass
    return result
