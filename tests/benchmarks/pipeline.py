"""Measure local API latency, memory and idempotency with real pilot assets.
Run from the repo after importing the four pilots with pilots.py.
"""

import json
import time
from concurrent.futures import ThreadPoolExecutor

import httpx
import psutil

api = httpx.Client(base_url="http://127.0.0.1:8310/api/v1/", timeout=90)


def post(path, body=None):
    r = api.post(path, json=body)
    r.raise_for_status()
    return r.json()


def rss():
    for p in psutil.process_iter(["cmdline", "memory_info"]):
        if "app.entrypoints.worker.main" in (p.info["cmdline"] or []):
            total = p.info["memory_info"].rss
            for child in p.children(recursive=True):
                try:
                    total += child.memory_info().rss
                except psutil.NoSuchProcess:
                    pass
            return round(total / 2**20, 1)
    return 0


def bench(job_id, stop=False):
    samples = []
    peak = 0
    swap = psutil.swap_memory().used
    start = time.monotonic()
    for _ in range(1800):
        job = next(j for j in api.get("jobs").json() if j["id"] == job_id)
        if job["state"] in ("done", "failed", "cancelled"):
            break
        peak = max(peak, rss())
        t = time.perf_counter()
        api.get("projects").raise_for_status()
        samples.append((time.perf_counter() - t) * 1000)
        if stop and job["state"] == "running":
            time.sleep(1.3)
            post("jobs/" + job_id + "/cancel")
            stop = False
        time.sleep(0.25)
    if job["state"] == "failed":
        raise RuntimeError(job["error"])
    return {
        "job": job_id,
        "kind": job["kind"],
        "state": job["state"],
        "result": job["result"],
        "seconds": round(time.monotonic() - start, 2),
        "peak_worker_tree_mib": peak,
        "system_swap_delta_mib": round((psutil.swap_memory().used - swap) / 2**20, 1),
        "api_samples": len(samples),
        "api_p95_ms": round(sorted(samples or [0])[int(0.95 * len(samples))], 2),
    }


def main():
    print(json.dumps({"idle_worker_mib": rss()}), flush=True)
    items = api.get("projects").json()
    p = next(p for p in items if p["title"] == "The art of storytelling")
    pid = p["id"]
    key = "warm-" + str(time.time_ns())

    def clip(_):
        return post(
            "projects/" + pid + "/clip?key=" + key,
            {"genre": "Podcast", "language": "en", "length": 30},
        )["id"]

    with ThreadPoolExecutor(6) as pool:
        ids = set(pool.map(clip, range(12)))
    assert len(ids) == 1
    print(json.dumps(bench(ids.pop())), flush=True)
    for end, cancel in [(70, True), (12, False)]:
        cues = api.get("projects/" + pid + "/transcript").json()
        rev = post(
            "projects/" + pid + "/revisions",
            {
                "name": "Pipeline check " + key,
                "edit": {
                    "start": 4,
                    "end": end,
                    "layout": "fill",
                    "x": 30,
                    "captions": "burn",
                    "cues": cues,
                },
            },
        )
        path = "revisions/" + rev["id"] + "/export"
        job = post(path)
        metric = bench(job["id"], cancel)
        print(json.dumps(metric), flush=True)
        assert metric["state"] == ("cancelled" if cancel else "done")
        if cancel:
            assert not metric["result"]
        else:
            assert post(path)["id"] == job["id"]


if __name__ == "__main__":
    main()
