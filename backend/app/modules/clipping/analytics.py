"""Legacy report parser. No saved authorization or background sync."""

from datetime import timedelta

REPORTS = "https://youtubeanalytics.googleapis.com/v2/reports"


def report(api, ids, day):
    result = (
        api.get(
            REPORTS,
            params={
                "ids": "channel==MINE",
                "startDate": str(day - timedelta(days=28)),
                "endDate": str(day - timedelta(days=1)),
                "filters": "video==" + ",".join(ids),
                **({"dimensions": "video"} if len(ids) > 1 else {}),
                "metrics": "views,averageViewPercentage",
            },
        )
        .raise_for_status()
        .json()
    )
    columns = [item["name"] for item in result["columnHeaders"]]
    rows = {}
    for values in result.get("rows", []):
        row = dict(zip(columns, values, strict=True))
        if len(ids) == 1:
            row.setdefault("video", ids[0])
        if (
            row["video"] in ids
            and row.get("averageViewPercentage") is not None
            and row["views"] > 0
        ):
            rows[row["video"]] = (int(row["views"]), float(row["averageViewPercentage"]))
    return rows
