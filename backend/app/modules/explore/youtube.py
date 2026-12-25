"""Keep credentials out of the media tree, URLs and frontend responses."""

import os
import re
from pathlib import Path
from tempfile import NamedTemporaryFile

import httpx

KEY_FILE = Path.home() / "Library/Application Support/ReelStudio/youtube.key"


def api_key():
    try:
        return KEY_FILE.read_text().strip()
    except FileNotFoundError:
        return os.getenv("YOUTUBE_API_KEY", "")


def fetch(endpoint, *, key=None, timeout=15, **params):
    key = key or api_key()
    if not key:
        raise ValueError("Connect YouTube in Settings to browse videos.")
    if not re.fullmatch(r"[A-Za-z0-9_-]{20,128}", key):
        raise ValueError("Check the API key and paste it again.")
    response = httpx.get(
        "https://youtube.googleapis.com/youtube/v3/" + endpoint,
        params=params,
        headers={"X-Goog-Api-Key": key},
        timeout=timeout,
    )
    if response.status_code == 429:
        raise ValueError("YouTube quota reached. Try again later or open Saved.")
    if response.status_code in (400, 403):
        try:
            errors = response.json().get("error", {}).get("errors") or [{}]
            reason = errors[0].get("reason")
        except (ValueError, AttributeError, KeyError, TypeError):
            reason = None
        if reason in ("quotaExceeded", "dailyLimitExceeded", "rateLimitExceeded"):
            raise ValueError("YouTube quota reached. Try again later or open Saved.")
        if reason == "accessNotConfigured":
            raise ValueError(
                "Enable YouTube Data API v3 in Google Cloud and retry in a few minutes."
            )
        raise ValueError(
            "YouTube rejected the request. Check the API key, restrictions and filters."
        )
    response.raise_for_status()
    try:
        return response.json()["items"]
    except (KeyError, ValueError, TypeError) as exc:
        raise ValueError("YouTube returned an incomplete response. Retry in a moment.") from exc


def connect(key):
    key = key.strip()
    fetch("videos", key=key, part="id", chart="mostPopular", regionCode="US", maxResults=1)
    if not key:
        return
    KEY_FILE.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", dir=KEY_FILE.parent, delete=False) as f:
        f.write(key)
    os.replace(f.name, KEY_FILE)
