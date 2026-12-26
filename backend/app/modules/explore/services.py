"""Only provider metadata is requested. Users supply their own local footage."""

import re
import time
from concurrent.futures import Future
from datetime import UTC, datetime
from threading import Lock
from urllib.parse import parse_qs, urlparse

import httpx

from .youtube import ExpiredPage, api_key, fetch, fetch_page

_cache = {}
_pending = {}
_pages = Lock()
TOPICS = {
    "Gaming": "20",
    "Music": "10",
    "Sport": "17",
    "Science": "28",
    "Education": "27",
    "Comedy": "23",
    "Entertainment": "24",
    "News": "25",
    "People": "22",
}


def canonical(url):
    u = urlparse(url)
    if u.hostname in ("youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"):
        vid = parse_qs(u.query).get("v", [u.path.split("/")[-1]])[0]
        if not re.fullmatch(r"[\w-]{11}", vid):
            raise ValueError("Paste a YouTube video link.")
        return "https://www.youtube.com/watch?v=" + vid
    if u.hostname == "archive.org" and re.fullmatch(r"/details/[\w.\-]+", u.path):
        return "https://archive.org" + u.path
    raise ValueError("Use a YouTube video or Internet Archive item URL.")


def lookup(url):
    url = canonical(url)
    if "archive.org/" in url:
        return dict(url=url, title=url.split("/")[-1], creator="Internet Archive")
    if api_key():
        try:
            items = fetch("videos", part="snippet,statistics,contentDetails", id=url.split("=")[-1])
        except (httpx.HTTPError, ValueError):
            pass  # Preserve link imports via public oEmbed during quota outages.
        else:
            if not items:
                raise ValueError("Video unavailable. Check that the link is public or unlisted.")
            return video_cards(items)[0]
    response = httpx.get(
        "https://www.youtube.com/oembed", params={"url": url, "format": "json"}, timeout=12
    )
    response.raise_for_status()
    data = response.json()
    return dict(
        url=url,
        title=data["title"],
        creator=data["author_name"],
        channel=data["author_url"],
        image=data["thumbnail_url"],
    )


def archive(query, topic, cursor):
    if cursor and not re.fullmatch(r"[1-9][0-9]{0,5}", cursor):
        raise ValueError("Invalid Internet Archive page.")
    page = int(cursor or "1")
    terms = " ".join(re.findall(r"[\w-]+", query))[:120]
    q = "mediatype:movies AND (collection:prelinger OR collection:opensource_movies OR collection:nasa)"
    if not terms and not topic:
        q = "mediatype:movies AND collection:prelinger"
    if topic:
        q += " AND subject:" + topic
    if terms:
        q += f" AND (title:({terms}) OR creator:({terms}))"
    params = {
        "q": q,
        "fl[]": "identifier,title,creator,downloads,date",
        "sort[]": ["downloads desc", "identifier asc"],
        "page": page,
        "rows": 24,
        "output": "json",
    }
    response = httpx.get("https://archive.org/advancedsearch.php", params=params, timeout=25)
    response.raise_for_status()
    items = []
    data = response.json()["response"]
    for d in data["docs"]:
        key = d["identifier"]
        if not re.fullmatch(r"[\w.\-]+", key):
            continue
        creator = d.get("creator") or "Internet Archive"
        if isinstance(creator, list):
            creator = ", ".join(creator)
        items.append(
            dict(
                url="https://archive.org/details/" + key,
                title=d.get("title") or key,
                creator=creator,
                channel=creator,
                image="https://archive.org/services/img/" + key,
                date=d.get("date", "")[:10],
                count=d.get("downloads"),
                metric="downloads",
            )
        )
    more = data["docs"] and page * params["rows"] < data["numFound"]
    return items, str(page + 1) if more else None


def regional_picks(items):
    """Feature chart entries near ten minutes, then preserve the remaining chart order."""
    seen = set()
    eligible = []
    for item in items:
        if not item.get("duration") or item["url"] in seen:
            continue
        seen.add(item["url"])
        eligible.append(item)
    near = [v for v in eligible if 480 <= v["duration"] <= 720]
    # Keep the top chart entries prominent while favoring the target length.
    ordered = sorted(
        enumerate(near), key=lambda pair: abs(pair[1]["duration"] - 600) + pair[0] * 12
    )
    # Include a ten-minute-or-longer option even if the closest matches are just under.
    first = [v for _, v in ordered[:6]]
    longer = next((v for _, v in ordered if v["duration"] >= 600), None)
    if longer and longer not in first[:3]:
        first = [longer] + [v for v in first if v != longer][:5]
    urls = {v["url"] for v in first}
    return first + [v for v in eligible if v["url"] not in urls]


def youtube(query, topic, region, language, channel, cursor):
    params = {"regionCode": region, "maxResults": 50}
    if cursor:
        params["pageToken"] = cursor
    if topic:
        params["videoCategoryId"] = TOPICS[topic]
    if query or channel or language:
        if channel:
            params["channelId"] = channel
        if language:
            params["relevanceLanguage"] = language
        items, next_cursor = fetch_page(
            "search",
            part="id",
            type="video",
            q=query,
            order="relevance" if query else "viewCount",
            videoEmbeddable="true",
            **params,
        )
        if not items:
            return [], next_cursor
        ids = ",".join(x["id"]["videoId"] for x in items)
        details = fetch("videos", part="snippet,statistics,contentDetails", id=ids)
        return video_cards(details), next_cursor

    params["chart"] = "mostPopular"
    items, next_cursor = fetch_page("videos", part="snippet,statistics,contentDetails", **params)
    cards = video_cards(items)
    if not topic and not cursor:
        # Some country charts skew heavily toward very short music or long gaming uploads.
        deadline = time.monotonic() + 3
        for category in ("Entertainment", "People", "Education"):
            remaining = deadline - time.monotonic()
            if remaining < 0.2:
                break
            if len({v["url"] for v in cards if 480 <= v["duration"] <= 720}) >= 6:
                break
            try:
                extra = fetch(
                    "videos",
                    part="snippet,statistics,contentDetails",
                    videoCategoryId=TOPICS[category],
                    timeout=remaining,
                    **params,
                )
                cards.extend(v for v in video_cards(extra) if 480 <= v["duration"] <= 720)
            except (ValueError, httpx.HTTPError):
                break
    return regional_picks(cards), next_cursor


def chapters(description, duration):
    result = []
    for line in description.splitlines():
        match = re.match(r"^\s*(?:(\d{1,2}):)?(\d{1,2}):(\d{2})\s+(.+)", line)
        if not match:
            continue
        h, m, s, label = match.groups()
        start = int(h or 0) * 3600 + int(m) * 60 + int(s)
        if start >= duration or (result and start <= result[-1]["start"]):
            continue
        result.append({"start": start, "title": label.strip(" -–|")[:140]})
    return result[:80]


def video_cards(items):
    out = []
    for v in items:
        s = v["snippet"]
        images = s.get("thumbnails", {})
        seconds = sum(
            int(n) * {"H": 3600, "M": 60, "S": 1}[unit]
            for n, unit in re.findall(r"(\d+)([HMS])", v["contentDetails"]["duration"])
        )
        out.append(
            dict(
                url="https://www.youtube.com/watch?v=" + v["id"],
                image=(images.get("medium") or images.get("default") or {}).get("url", ""),
                creator=s["channelTitle"],
                music=s.get("categoryId") == TOPICS["Music"],
                channel=s["channelId"],
                title=s["title"],
                date=s["publishedAt"][:10],
                duration=seconds,
                chapters=chapters(s.get("description", ""), seconds),
                count=v.get("statistics", {}).get("viewCount"),
                metric="views",
                likes=v.get("statistics", {}).get("likeCount"),
                comments=v.get("statistics", {}).get("commentCount"),
            )
        )
    return out


def browse(provider, query, topic, region, language, channel, cursor=""):
    if topic and topic not in TOPICS:
        raise ValueError("Unknown topic")
    key = (provider, query, topic, region, language, channel, cursor)
    # Share a page request across tabs without blocking unrelated searches.
    with _pages:
        cached = _cache.get(key)
        if cached and time.time() - cached["timestamp"] < 3600:
            return cached
        request = Future()
        current = _pending.setdefault(key, request)
    if current is not request:
        return current.result()
    try:
        page = _load_page(key, cached)
        request.set_result(page)
        return page
    except BaseException as error:
        request.set_exception(error)
        raise
    finally:
        with _pages:
            del _pending[key]


def _load_page(key, cached):
    provider, query, topic, region, language, channel, cursor = key
    try:
        items, next_cursor = (
            archive(query, topic, cursor)
            if provider == "archive"
            else youtube(query, topic, region, language, channel, cursor)
        )
    except ExpiredPage:
        with _pages:
            for page in list(_cache):
                if page[:-1] == key[:-1]:
                    del _cache[page]
        raise
    except (httpx.HTTPError, KeyError, ValueError):
        if cached and time.time() - cached["timestamp"] < 86400:
            return cached | {"stale": True}
        raise
    result = dict(
        items=items,
        nextCursor=next_cursor if next_cursor != cursor else None,
        timestamp=time.time(),
        updated=datetime.now(UTC).isoformat(),
        stale=False,
    )
    with _pages:
        _cache.pop(key, None)
        if len(_cache) >= 100:
            del _cache[next(iter(_cache))]
        _cache[key] = result
    return result
