"""Run only against the local studio using existing pilot recordings."""

import json
import sys
import time
from pathlib import Path

import httpx

root = Path(sys.argv[1])
client = httpx.Client(base_url="http://127.0.0.1:8310/api/v1/", timeout=120)
cases = [
    ("konya.webm", "Konya drag race", "Sport", "off", "Ali Armağan Çakır, CC BY 3.0"),
    (
        "remo-guest.mkv",
        "Remo D’Souza on dance",
        "Interview",
        "hi",
        "Devang Bhatt, interview excerpt",
    ),
    (
        "rucka.webm",
        "The art of storytelling",
        "Podcast",
        "en",
        "Spencer Fornaciari, Backroom Comics Podcast, CC BY 3.0",
    ),
    (
        "chair.webm",
        "The spinning chair experiment",
        "Demonstration",
        "en",
        "UniServeScienceVIDEO, Spinning Chair",
    ),
]


def post(path, **kwargs):
    r = client.post(path, **kwargs)
    r.raise_for_status()
    return r.json()


def wait(jid):
    last = ""
    for _ in range(1500):
        job = next(j for j in client.get("jobs").json() if j["id"] == jid)
        if job["stage"] != last:
            print(job["stage"], job["updated"], flush=True)
            last = job["stage"]
        if job["state"] in ("done", "failed", "cancelled"):
            print(json.dumps(job), flush=True)
            return job["state"] == "done"
        time.sleep(1)
    raise TimeoutError(jid)


projects = []
for file, title, genre, lang, credit in cases:
    url = (root / (file.split("-")[0].split(".")[0] + ".url")).read_text().splitlines()[0]
    existing = next((p for p in client.get("projects").json() if p["title"] == title), None)
    project = existing or post("projects", json=dict(title=title, credit=credit + " · " + url))
    pid = project["id"]
    print(file, pid, flush=True)
    with (root / file).open("rb") as f:
        job = post(f"projects/{pid}/upload", files={"file": (file, f)})
    if wait(job["job"]):
        projects.append((pid, genre, lang))
for pid, genre, lang in projects:
    while lang != "off" and not client.get("status").json()["model"]:
        time.sleep(4)
    job = post(
        f"projects/{pid}/clip?key=pilot1",
        json=dict(language=lang, genre=genre, length=20 if genre == "Sport" else 30),
    )
    wait(job["id"])
