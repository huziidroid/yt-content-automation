import re
from datetime import timedelta
from zoneinfo import ZoneInfo

from . import Access, Unsupported, get, number, result, timestamp

DATA = "https://www.googleapis.com/youtube/v3/"
REPORTS = "https://youtubeanalytics.googleapis.com/v2/reports"
PACIFIC = ZoneInfo("America/Los_Angeles")
FIELDS = "views,engagedViews,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,likes,comments,shares,subscribersGained,subscribersLost"


def verify(client, identity):
    channels = get(client, DATA + "channels", mine="true", part="id").get("items", [])
    if [item["id"] for item in channels] != [identity]:
        raise Access()


def read(client, identity, remote, now):
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", remote):
        raise Access()
    verify(client, identity)
    items = get(client, DATA + "videos", id=remote, part="snippet,status,statistics").get("items")
    if not items:
        return result("unavailable")
    video = items[0]
    if video["id"] != remote or video["snippet"]["channelId"] != identity:
        raise Access()
    if video["status"].get("uploadStatus") in ("failed", "rejected", "deleted"):
        return result("unavailable")
    if video["status"]["privacyStatus"] != "public":
        return result("private")
    if video["status"]["uploadStatus"] != "processed":
        return result("processing")
    published = timestamp(video["snippet"].get("publishedAt"), now)
    if not published:
        return result("unavailable")
    # Studio's Analytics reports can lag the public counters for a new Short.
    # Label the two sources separately and never infer retention from counters.
    counters = {}
    for field, key in (
        ("viewCount", "publicViews"),
        ("likeCount", "publicLikes"),
        ("commentCount", "publicComments"),
    ):
        raw = video.get("statistics", {}).get(field)
        if isinstance(raw, str) and raw.isdecimal():
            counters[key] = int(raw)
    start = published.astimezone(PACIFIC).date()
    end = now.astimezone(PACIFIC).date() - timedelta(days=1)
    if start > end:
        return result("verified", published, counters)

    def report(fields, dimension=None):
        params = dict(
            ids="channel==" + identity,
            filters="video==" + remote,
            startDate=str(start),
            endDate=str(end),
            metrics=fields,
        )
        if dimension:
            params["dimensions"] = dimension
        data = get(client, REPORTS, **params)
        keys = [item["name"] for item in data.get("columnHeaders", [])]
        return [dict(zip(keys, row, strict=True)) for row in data.get("rows", [])]

    fields = FIELDS
    try:
        daily = report(fields, "day")
    except Unsupported:
        fields = "views,averageViewDuration,averageViewPercentage"
        daily = report(fields, "day")
    if not daily:
        return result("verified", published, counters)
    end = max(row["day"] for row in daily)
    try:
        summary = report(fields)
    except Unsupported:
        summary = report("views,averageViewDuration,averageViewPercentage")
    metrics = {
        k: v
        for k, v in (summary[0] if summary else {}).items()
        if k in FIELDS.split(",") and number(v)
    }
    metrics.update(
        start=str(start),
        through=end,
        daily=[[row["day"], row["views"]] for row in daily if number(row.get("views"))],
    )
    try:
        curve = report("audienceWatchRatio", "elapsedVideoTimeRatio")
        metrics["retention"] = [
            [r["elapsedVideoTimeRatio"], r["audienceWatchRatio"]]
            for r in curve
            if number(r.get("elapsedVideoTimeRatio"))
            and r["elapsedVideoTimeRatio"] <= 1
            and number(r.get("audienceWatchRatio"))
        ]
    except Unsupported:
        pass
    return result("verified", published, metrics)
