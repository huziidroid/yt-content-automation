"""Keep credentials out of the media tree, URLs and frontend responses."""

import os
import re
from pathlib import Path

import httpx
from dotenv import dotenv_values, set_key

from app.core.db import ROOT

KEY_FILE = ROOT / ".env"


def api_key():
    key = dotenv_values(KEY_FILE).get("YOUTUBE_API_KEY") or os.getenv("YOUTUBE_API_KEY")
    if key:
        return key
    legacy = Path.home() / "Library/Application Support/ReelStudio/youtube.key"
    return legacy.read_text().strip() if legacy.exists() else ""


class ExpiredPage(ValueError):
    """YouTube no longer recognizes this search cursor."""


def fetch(endpoint, **params):
    items, _ = fetch_page(endpoint, **params)
    return items


def fetch_page(endpoint, *, key=None, timeout=15, **params):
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
        if reason == "invalidPageToken":
            raise ExpiredPage("These results expired. Start again to load fresh videos.")
        if reason == "accessNotConfigured":
            raise ValueError(
                "Enable YouTube Data API v3 in Google Cloud and retry in a few minutes."
            )
        raise ValueError(
            "YouTube rejected the request. Check the API key, restrictions and filters."
        )
    response.raise_for_status()
    try:
        data = response.json()
        return data["items"], data.get("nextPageToken")
    except (KeyError, ValueError, TypeError) as exc:
        raise ValueError("YouTube returned an incomplete response. Retry in a moment.") from exc


def connect(key):
    key = key.strip()
    fetch("videos", key=key, part="id", chart="mostPopular", regionCode="US", maxResults=1)
    if not key:
        return
    KEY_FILE.parent.mkdir(parents=True, exist_ok=True)
    KEY_FILE.touch(mode=0o600, exist_ok=True)
    set_key(KEY_FILE, "YOUTUBE_API_KEY", key)
    KEY_FILE.chmod(0o600)
