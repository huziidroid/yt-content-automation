"""Check the published canonical URL and portrait dimensions. Read HTML only."""

import csv
import re
import sys
from concurrent.futures import ThreadPoolExecutor

import httpx


def verify(url):
    if not re.fullmatch(r"https://www\.youtube\.com/shorts/[\w-]{11}", url):
        raise ValueError("Unexpected reference URL")
    try:
        page = httpx.get(url, timeout=12)
        if page.status_code != 200 or f'<link rel="canonical" href="{url}">' not in page.text:
            return url, 0, 0, "unconfirmed"
        tags = dict(
            re.findall(r'<meta property="og:video:(width|height)" content="(\d+)"', page.text)
        )
        w, h = int(tags.get("width", 0)), int(tags.get("height", 0))
        return url, w, h, "portrait" if h > w > 0 else "unconfirmed"
    except httpx.HTTPError:
        return url, 0, 0, "unavailable"


if __name__ == "__main__":
    out = csv.writer(sys.stdout, lineterminator="\n")
    out.writerow(["url", "width", "height", "format"])
    with ThreadPoolExecutor(max_workers=3) as pool:
        for row in pool.map(verify, [r["url"] for r in csv.DictReader(sys.stdin)]):
            out.writerow(row)
            sys.stdout.flush()
