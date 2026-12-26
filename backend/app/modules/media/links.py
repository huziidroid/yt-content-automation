"""Download one public, authorized source in an isolated workflow subprocess."""

import hashlib
import ipaddress
import os
import re
import socket
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlsplit

import httpx

from app.modules.media.public import DATA, NO_PICTURE_STREAM, probe, space

SITES = (
    "youtube.com",
    "youtu.be",
    "vimeo.com",
    "archive.org",
    "tiktok.com",
    "instagram.com",
    "facebook.com",
    "twitter.com",
    "x.com",
    "reddit.com",
    "twitch.tv",
    "kick.com",
    "dailymotion.com",
)
MAX_SIZE = 8 * 1024**3


def public_ip(address):
    ip = ipaddress.ip_address(address.split("%")[0])
    return ip.is_global and not ip.is_multicast and not ip.is_reserved


def recording_link(url):
    parts = urlsplit(url)
    if parts.hostname in ("kick.com", "www.kick.com") and re.fullmatch(r"/[\w-]+/?", parts.path):
        clips = parse_qs(parts.query).get("clip", [])
        if len(clips) == 1 and re.fullmatch(r"clip_[\w-]+", clips[0]):
            return parts._replace(
                path=parts.path.rstrip("/") + "/clips/" + clips[0], query="", fragment=""
            ).geturl()
    return url


def host(url):
    parsed = urlsplit(recording_link(url))
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.port not in (None, 443)
        or "\\" in url
    ):
        raise ValueError("Use a public HTTPS video link, without a password or custom port.")
    name = parsed.hostname.removeprefix("www.")
    paths = {
        "twitch.tv": r"/(?:videos/[0-9]+|[\w-]+/clip/[\w-]+)",
        "clips.twitch.tv": r"/[\w-]+",
        "kick.com": r"/[\w-]+/(?:videos/[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}|clips/clip_[\w-]+)",
        "dailymotion.com": r"/video/[\w-]+",
    }
    if name in paths and not re.fullmatch(paths[name], parsed.path.rstrip("/")):
        raise ValueError(
            "Paste a finished video or clip link. Live channels and playlists are unsupported."
        )
    return parsed.hostname


def site(url):
    hostname = host(url)
    if hostname == "archive.org" and urlsplit(url).path.startswith("/download/"):
        return None
    return next((s for s in SITES if hostname == s or hostname.endswith("." + s)), None)


@contextmanager
def public_network():
    # Only in the dedicated fetch process. Check resolved addresses on every connection.
    resolver = socket.getaddrinfo

    def resolve(*args, **kwargs):
        rows = resolver(*args, **kwargs)
        if not rows or any(not public_ip(row[4][0]) for row in rows):
            raise ValueError("Private network addresses aren't supported.")
        return rows

    socket.getaddrinfo = resolve
    try:
        yield
    finally:
        socket.getaddrinfo = resolver


def direct(url, folder, progress):
    with httpx.Client(timeout=30, trust_env=False) as client:
        for _ in range(6):
            host(url)
            with client.stream("GET", url) as r:
                if r.is_redirect:
                    url = urljoin(url, r.headers["location"])
                    continue
                r.raise_for_status()
                if "text/" in r.headers.get("content-type", ""):
                    raise ValueError("That site returned a web page. Use its direct video link.")
                expected = int(r.headers.get("content-length", 0))
                if expected > MAX_SIZE:
                    raise ValueError("The download exceeds 8 GB.")
                space(expected)
                dest = folder / "source.mp4"
                with dest.open("wb") as f:
                    for chunk in r.iter_bytes(1024**2):
                        if f.tell() + len(chunk) > MAX_SIZE:
                            raise ValueError("The download exceeds 8 GB.")
                        space(len(chunk))
                        f.write(chunk)
                        progress(f.tell() / (expected or MAX_SIZE))
                return dest, Path(urlsplit(url).path).stem[:160]
    raise ValueError("Too many redirects from the video host.")


class Silent:
    def debug(self, *args):
        pass

    error = debug

    def warning(self, message):
        # Only the native downloader uses this worker's guarded network and byte limit.
        if "delegated to" in message.lower():
            raise ValueError("The stream requires an unsupported external downloader.")


def picture_stream(formats):
    # Only an explicitly separate, non-DRM video stream is eligible.
    choices = [
        f
        for f in formats
        if f.get("protocol") == "https"
        and f.get("acodec") == "none"
        and f.get("vcodec") not in (None, "none", "unknown")
        and not f.get("has_drm")
        and 0 < (f.get("height") or 0) <= 1080
        and not f.get("requested_formats")
    ]
    if not choices:
        raise ValueError(NO_PICTURE_STREAM)
    return max(
        choices, key=lambda f: (f["height"], f["vcodec"].startswith("avc"), f.get("fps") or 0)
    )


def credited_music(info):
    return bool(
        info.get("track")
        or "Music" in (info.get("categories") or [])
        or re.search(
            r"(?im)^\s*[-• ]*(?:outro song!|(?:music|song|soundtrack)\s*(?:by\s|:| - ))",
            info.get("description") or "",
        )
    )


def platform(url, folder, progress, video_only=False, on_music=None, recovery=False):
    import yt_dlp

    blocked = None

    def check(info, *, incomplete=False):
        nonlocal blocked, video_only
        if (
            info.get("live_status") in ("is_live", "is_upcoming", "post_live")
            or info.get("is_live")
            or info.get("_type") == "playlist"
        ):
            blocked = "Select a single finished recording."
        elif info.get("has_drm"):
            blocked = "Protected media can't be imported."
        elif credited_music(info):
            if recovery:
                blocked = "This recording credits a music track. Use an authorized local original for sound."
            if not video_only and on_music:
                on_music()
            video_only = True
        return blocked

    def select_format(ctx):
        if video_only:
            yield picture_stream(ctx["formats"])
        else:
            selected = list(standard(ctx))
            if (
                selected
                and selected[0].get("acodec") == "none"
                and any(
                    f.get("acodec") not in (None, "none") and not f.get("has_drm")
                    for f in ctx["formats"]
                )
            ):
                raise RuntimeError(
                    "An audio stream was listed but could not be paired. Retry the import."
                )
            yield from selected

    streams = {}

    def hook(status):
        total = status.get("total_bytes") or status.get("total_bytes_estimate") or 0
        done = status.get("downloaded_bytes", 0)
        streams[status.get("filename")] = (done, max(done, total))
        size = sum(t for _, t in streams.values())
        received = sum(d for d, _ in streams.values())
        if size > MAX_SIZE:
            raise ValueError("The download exceeds 8 GB.")
        space(size * 2 - received)
        if total:
            progress(min(0.95, received / max(1, size)))

    options = {
        "outtmpl": str(folder / "source.%(ext)s"),
        "quiet": True,
        "logger": Silent(),
        "noplaylist": True,
        "playlistend": 1,
        "proxy": "",
        "socket_timeout": 25,
        "retries": 1,
        "fragment_retries": 2,
        "skip_unavailable_fragments": False,
        "hls_prefer_native": True,
        "js_runtimes": {"node": {}},
        "cachedir": False,
        "match_filter": check,
        "max_filesize": MAX_SIZE,
        "progress_hooks": [hook],
        "format": select_format,
        "check_formats": False,
        "merge_output_format": "mp4/mkv",
        "overwrites": True,
    }
    try:
        with yt_dlp.YoutubeDL(options) as client:
            extra = (
                "/b[protocol=m3u8_native][height<=?1080]"
                if site(url) in ("twitch.tv", "kick.com", "dailymotion.com")
                else ""
            )
            standard = client.build_format_selector(
                "bv[protocol=https][height<=1080][vcodec^=avc]+ba[protocol=https][ext=m4a]/bv[protocol=https][height<=1080]+ba[protocol=https]/b[protocol=https]"
                + extra
                + "/bv[protocol=https]"
            )
            info = client.extract_info(recording_link(url), download=True)
        if blocked or (info and check(info)):
            raise ValueError(blocked)
        if not info:
            raise ValueError("No video was returned. Check the link and source availability.")
        files = [
            f
            for f in folder.glob("source.*")
            if f.suffix in {".mkv", ".webm", ".mp4", ".mov", ".ogv"} and f.name.count(".") == 1
        ]
        if len(files) != 1:
            raise ValueError(
                "No downloadable video was returned. Check source availability and size."
            )
        if (
            not video_only
            and info.get("acodec") not in (None, "none")
            and not probe(files[0])["audio"]
        ):
            raise RuntimeError("The source audio did not merge. Retry the import.")
        if video_only and probe(files[0])["audio"]:
            files[0].unlink()
            raise ValueError("The selected video stream did not pass the silent video check.")
        return files[0], (info.get("title") or host(url))[:175]
    except yt_dlp.utils.DownloadError as e:
        if blocked:
            raise ValueError(blocked) from None
        error = str(e).lower()
        if "not a bot" in error:
            raise RuntimeError(
                "YouTube requested verification. Wait and retry this public video."
            ) from None
        if "sign in" in error or "private" in error or "login" in error:
            raise ValueError(
                "The site requires sign-in or verification. Only publicly downloadable recordings are supported."
            ) from None
        if "fragment" in error:
            raise RuntimeError(
                "A recording segment was unavailable. Retry the complete recording."
            ) from None
        if "403" in error or "unavailable" in error or "format" in error:
            raise ValueError(
                "This video has no accessible public download. The host restricted access or the format isn't supported."
            ) from None
        raise RuntimeError("Video host unavailable. Retry later.") from None


def fetch(url, folder, progress, video_only=False, on_music=None, recovery=False):
    try:
        with public_network():
            if site(url):
                file, title = platform(url, folder, progress, video_only, on_music, recovery)
            else:
                if video_only:
                    raise ValueError(NO_PICTURE_STREAM)
                file, title = direct(url, folder, progress)
        if file.stat().st_size > MAX_SIZE:
            raise ValueError("The download exceeds 8 GB.")
        probe(file)
        with file.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        return {
            "name": title + file.suffix,
            "digest": digest,
            "size": file.stat().st_size,
            "file": file.name,
        }
    except httpx.HTTPStatusError as e:
        raise ValueError(
            f"Video host returned HTTP {e.response.status_code}. Check link access and expiry."
        ) from None
    except ValueError:
        raise
    except Exception:
        raise RuntimeError("Could not retrieve this video. Check the link and network.") from None


def store(folder, result):
    originals = DATA / "originals"
    originals.mkdir(exist_ok=True)
    file = folder / result.pop("file")
    path = originals / result["digest"]
    if path.exists():
        file.unlink()
    else:
        os.replace(file, path)
