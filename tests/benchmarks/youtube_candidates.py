"""List candidates for a manual benchmark with public YouTube data. No media transfers."""

import argparse
import json

from app.modules.explore.services import video_cards
from app.modules.explore.youtube import fetch

SAMPLE = ["0AY4GMDVm6g", "CTDqkOPZkmY", "W2afl71B7t8", "GcJ_z_6BK2U"]


def candidates(items):
    for item in items:
        status = item["status"]
        if (
            status["license"] != "creativeCommon"
            or status["privacyStatus"] != "public"
            or not status["embeddable"]
            or item["snippet"]["categoryId"] == "10"
        ):
            continue
        stats = item.get("statistics", {})
        views = int(stats.get("viewCount", 0))
        likes = int(stats.get("likeCount", 0))
        comments = int(stats.get("commentCount", 0))
        if views < 10000 or 100 * (likes + comments) < views:
            continue
        for card in video_cards([item]):
            if 600 <= card["duration"] <= 1200:
                yield dict(
                    video=item["id"],
                    title=card["title"],
                    channel=card["creator"],
                    seconds=card["duration"],
                    views=views,
                    likes=likes,
                    comments=comments,
                    interactions_pct=round(100 * (likes + comments) / views, 2),
                )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--search", help="Optional new search. Defaults to rechecking the four public examples."
    )
    parser.add_argument("--region", default="US")
    parser.add_argument("--language", default="en")
    args = parser.parse_args()
    ids = SAMPLE
    if args.search:
        rows = fetch(
            "search",
            part="id",
            type="video",
            q=args.search,
            regionCode=args.region,
            relevanceLanguage=args.language,
            videoLicense="creativeCommon",
            videoDuration="medium",
            videoEmbeddable="true",
            order="viewCount",
            maxResults=50,
        )
        ids = [row["id"]["videoId"] for row in rows]
    if ids:
        items = fetch("videos", part="snippet,statistics,contentDetails,status", id=",".join(ids))
        print(json.dumps(list(candidates(items)), indent=2, ensure_ascii=False))
    else:
        print("[]")
