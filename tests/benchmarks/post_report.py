"""Build an offline comparison from a complete post replay. No network or database access."""

import csv
import json
import statistics
import sys
from html import escape
from pathlib import Path

import cv2

from app.modules.media.public import DATA

folder = Path(sys.argv[1]).resolve()
rows = json.loads((folder / "results.json").read_text())
references = Path(__file__).resolve().parents[2] / "docs/automatic/review.csv"
links = {}
with references.open() as f:
    for index, source, genre, url, *_ in csv.reader(f):
        if source == "Kixy":
            links[f"{genre}-{index}"] = url

times = [r["seconds"] for r in rows]
timing = "Replay"
if (folder / "cold.json").exists():
    cold = json.loads((folder / "cold.json").read_text())
    if [r["name"] for r in cold] != [r["name"] for r in rows]:
        raise ValueError("Different cold and replay cohorts")
    times = [r["seconds"] for r in cold]
    timing = "Cold run before the silent-caption check"
multiple = distinct = covers = notices = 0
cards = []
for r in rows:
    name = r["name"]
    post = r["post"]
    titles = post.get("headlines", [])
    multiple += len(titles) >= 2
    captions = post.get("captionsByPlatform", {})
    distinct += len(set(captions.values())) == 3
    notices += bool(post.get("postNotice"))
    images = ""
    if name in links:
        still = DATA / "analysis" / "post-trial" / name / "0.jpg"
        if still.is_file():
            images += f'<figure><img src="{still.as_uri()}"><figcaption><a href="{escape(links[name])}">Kixy • 0.35 s</a></figcaption></figure>'
    if post.get("thumbnail"):
        cover = DATA / post["thumbnail"]
        poster = DATA / post["poster"]
        if cv2.imread(str(cover)).shape[1] == 1080 and cv2.imread(str(poster)).shape[1] == 360:
            covers += 1
        images += f'<figure><a href="{cover.as_uri()}"><img src="{poster.as_uri()}"></a><figcaption>Studio • {escape(post["coverStyle"])}</figcaption></figure>'
    copy = "".join(
        f"<h3>{platform}</h3><p>{escape(captions[key])}</p>"
        for key, platform in (("youtube", "Shorts"), ("instagram", "Reels"), ("tiktok", "TikTok"))
        if key in captions
    )
    choices = "".join(f"<li>{escape(t['title'])}</li>" for t in titles)
    notice = escape(post.get("postNotice", ""))
    cohort = "Kixy sample • three frames" if name in links else "Local recording"
    cards.append(f"""<article><section>{images}</section><div>
    <small>{cohort} · {escape(r["genre"])} · {escape(name)} · {r["duration"]:.1f} s cut</small>
    <h2>{escape(post["title"])}</h2><strong>{notice}</strong>{copy}
    <details><summary>Ranked headlines ({len(titles)})</summary><ol>{choices}</ol></details>
    </div></article>""")

summary = f"{len(rows)} posts · {multiple} with alternatives · {distinct} with three distinct captions · {covers} cover pairs · {notices} notices"
performance = f"{sum(times):.2f} s total · {statistics.median(times):.2f} s median · {max(times):.2f} s slowest"
print(summary, performance)
(folder / "report.html").write_text(f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Automatic clip posts • Reel Studio</title>
<style>
*{{box-sizing:border-box}}body{{margin:4vw auto;max-width:1100px;padding:18px;color:#f5f3ff;background:#0e0f16;font:16px/1.5 system-ui}}
h1,h2{{line-height:1.17;letter-spacing:-.03em}}h2{{margin:10px 0}}
h3,small,figcaption{{font-size:13px;color:#c5b5ff}}h3{{margin:13px 0 2px}}p{{white-space:pre-line;margin:0 0 10px;color:#d5d4e2}}
article{{display:grid;grid-template-columns:40% 1fr;gap:24px;margin:22px 0;padding:20px;background:#191923;border-radius:18px}}
section{{display:flex;justify-content:center;align-items:flex-start;gap:8px}}figure{{margin:0;max-width:50%}}
img{{border-radius:9px;width:100%}}strong{{color:#ffbd82}}summary,a{{color:#90eada;cursor:pointer}}
@media(max-width:720px){{article{{display:block}}section{{margin-bottom:20px}}}}
</style><h1>Automatic clip posts</h1><p>{summary}<br>{timing} · {performance}</p>
<p>Local post generation and JPEG rendering only. Copy and images show the latest automated replay. No manual corrections. Each public sample uses three silent frames at 0.35, 1.5 and 2.9 seconds. The left image is an opening frame from the public demo. Kixy’s exported title, social captions and thumbnail were unavailable. No reach or retention is measured.</p>
<p>Click a Studio cover to open its full JPEG. Kixy links open the public samples online.</p>
{"".join(cards)}</html>""")
