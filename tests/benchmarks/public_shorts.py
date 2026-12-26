"""Public reference cohort. Fetches metadata only, never video or audio."""

import csv
import sys
from datetime import datetime, timezone

from app.modules.explore.services import video_cards
from app.modules.explore.youtube import fetch

QUERIES = {
    "gaming": "minecraft gameplay",
    "interview": "celebrity podcast",
    "challenge": "MrBeast challenge",
    "hindi": "hindi podcast",
    "travel": "travel vlog",
    "business": "business podcast",
}


def cell(value):
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value


def cohort(query, region):
    results = fetch(
        "search",
        part="id",
        type="video",
        q=query + " #shorts",
        videoDuration="short",
        order="viewCount",
        regionCode=region,
        maxResults=50,
    )
    ids = ",".join(row["id"]["videoId"] for row in results)
    if not ids:
        return
    scored = []
    for item in fetch("videos", part="snippet,statistics,contentDetails,status", id=ids):
        meta = item["snippet"]
        stats = item.get("statistics", {})
        views = int(stats.get("viewCount", 0))
        if (
            views < 1_000_000
            or "likeCount" not in stats
            or "commentCount" not in stats
            or meta["categoryId"] == "10"
            or item["status"]["privacyStatus"] != "public"
            or "#shorts" not in (meta["title"] + " " + meta["description"]).lower()
        ):
            continue
        likes, comments = int(stats["likeCount"]), int(stats["commentCount"])
        for card in video_cards([item]):
            seconds = card["duration"]
            if 12 <= seconds <= 60 and (likes + comments) / views >= 0.01:
                scored.append(
                    (
                        (likes + comments) / views,
                        views,
                        likes,
                        comments,
                        seconds,
                        meta["channelId"],
                        meta["channelTitle"],
                        meta["title"],
                        "https://www.youtube.com/shorts/" + item["id"],
                    )
                )
    channels = set()
    for rate, views, likes, comments, seconds, channel, creator, title, url in sorted(
        scored, reverse=True
    ):
        if channel not in channels:
            channels.add(channel)
            yield (
                url,
                seconds,
                views,
                likes,
                comments,
                round(rate * 100, 3),
                cell(creator),
                cell(title),
            )
            if len(channels) == 5:
                break


if __name__ == "__main__":
    out = csv.writer(sys.stdout, lineterminator="\n")
    out.writerow(
        [
            "date_utc",
            "category",
            "region",
            "url",
            "seconds",
            "views",
            "likes",
            "comments",
            "interactions_pct",
            "channel",
            "title",
        ]
    )
    date = datetime.now(timezone.utc).date()
    seen = set()
    for category, query in QUERIES.items():
        region = "IN" if category == "hindi" else "US"
        for row in cohort(query, region):
            if row[0] not in seen:
                out.writerow([date, category, region, *row])
                seen.add(row[0])
        sys.stdout.flush()
