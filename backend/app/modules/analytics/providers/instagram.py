from app.modules.automations.accounts import GRAPH

from . import Access, Unsupported, get, number, result, timestamp


def member(client, path, identity):
    params = {"fields": "id", "limit": 100}
    for _ in range(10):
        page = get(client, GRAPH + "/" + path, **params)
        if any(str(item["id"]) == identity for item in page.get("data", [])):
            return
        paging = page.get("paging", {})
        if not paging.get("next") or not paging.get("cursors", {}).get("after"):
            break
        params["after"] = paging["cursors"]["after"]
    if path.endswith("/media"):
        raise Unsupported()
    raise Access()


def verify(client, identity):
    if not identity.isdigit():
        raise Access()
    member(client, "me/assigned_instagram_accounts", identity)


def read(client, identity, remote, now):
    verify(client, identity)
    if not remote.isdigit():
        raise Access()
    url = GRAPH + "/" + remote
    try:
        try:
            media = get(client, url, fields="id,owner,timestamp,media_type,media_product_type")
        except Unsupported:
            media = get(client, url, fields="id,owner,timestamp,media_type")
    except Unsupported:
        return result("unavailable")
    if str(media["id"]) != remote:
        raise Access()
    owner = (media.get("owner") or {}).get("id")
    if owner is None:
        try:
            member(client, identity + "/media", remote)
        except Unsupported:
            return result("unavailable")
    elif str(owner) != identity:
        raise Access()
    if media.get("media_type") != "VIDEO" or media.get("media_product_type", "REELS") != "REELS":
        return result("unavailable")
    at = timestamp(media.get("timestamp"), now)
    if not at:
        return result("unavailable")
    values = {}

    def fetch(fields):
        try:
            rows = get(client, url + "/insights", metric=",".join(fields)).get("data", [])
        except Unsupported:
            if len(fields) > 5:
                fetch(["views", "reach", "likes", "comments", "shares"])
                fetch(["saved", "ig_reels_avg_watch_time", "ig_reels_video_view_total_time"])
            elif "views" in fields and len(fields) > 1:
                fetch(["views"])
            return
        for row in rows:
            if row.get("name") in fields and row.get("period") == "lifetime" and row.get("values"):
                value = row["values"][0].get("value")
                if number(value):
                    values[row["name"]] = value

    fetch(
        [
            "views",
            "reach",
            "likes",
            "comments",
            "shares",
            "saved",
            "ig_reels_avg_watch_time",
            "ig_reels_video_view_total_time",
            "viewers",
            "reels_skip_rate",
        ]
    )
    return result("verified", at, values)
