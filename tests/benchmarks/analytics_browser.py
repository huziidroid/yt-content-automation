"""Run from backend with STUDIO_TEST_POSTGRES=1. Expose only disposable fixtures."""

import os
import signal
import sys
import tempfile
from datetime import timedelta
from pathlib import Path

import uvicorn

sys.path.insert(0, str(Path("tests").resolve()))
from sqlalchemy import select
from test_analytics_isolation import (
    Account,
    Job,
    analytics,
    connect,
    db,
    isolated_studio,
    main,
    publish_reel,
    seed,
)


def rehearsal():
    # Uvicorn forwards SIGTERM after shutdown. Let the context remove the test schema.
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    os.environ["STUDIO_TEST_ORIGIN"] = "http://127.0.0.1:4317"
    with tempfile.TemporaryDirectory() as temp, isolated_studio() as client:
        main.DATA = Path(temp)
        for niche, platform, marker in [
            ("Gaming", "youtube", "Last second save"),
            ("Technology", "instagram", "Battery benchmark"),
        ]:
            result = client.post("/api/v1/niches", json={"name": niche, "category": niche})
            result.raise_for_status()
            owner = result.json()["id"]
            account, post = seed(owner, marker, platform)
            with db.workspace(owner), db.Session.begin() as session:
                a = session.get(Account, account)
                a.details = a.details | {"name": niche + " creator"}
                p = session.get(analytics.Publication, post)
                p.details = p.details | {
                    "sha256": "a" * 64,
                    "editorial": {"genre": "Gaming" if niche == "Gaming" else "Demonstration"},
                }
                j = session.get(Job, p.job)
                j.params = dict(
                    platform=platform,
                    name=niche,
                    account=marker,
                    title=marker,
                    at=db.now().isoformat(),
                    mode="now",
                    draft="example",
                    revision=p.revision,
                    export="example",
                    binding=account,
                )
                j.result = {"remote": "example"}
                session.scalar(select(analytics.Grant)).status = "ready"
                session.scalar(select(analytics.Observation)).metrics = (
                    dict(
                        views=0,
                        retention=[[0.1, 1.23], [0.3, 0.88], [0.6, 0.69], [0.9, 0.2]],
                        daily=[["2026-12-01", 0], ["2026-12-02", 0]],
                        start="2026-12-01",
                        through="2026-12-02",
                    )
                    if niche == "Gaming"
                    else dict(views=237, saved=17, reach=150)
                )
            if niche == "Gaming":
                ig = connect(owner, "gaming-instagram", "instagram")
                with db.workspace(owner), db.Session.begin() as session:
                    a = session.get(Account, ig)
                    a.details = a.details | {"name": "Gaming Reels"}
                    session.add(
                        analytics.Grant(
                            account=ig, enabled=True, credential="fixture", status="ready"
                        )
                    )
                    session.flush()
                    for index, (title, count) in enumerate(
                        [
                            ("Overtime", 311),
                            ("The comeback", 813),
                            ("Final whistle", 542),
                            ("A last second rescue", 1290),
                        ]
                    ):
                        reel = publish_reel(
                            session, post, ig, title, ("a" if index == 3 else str(index)) * 64
                        )
                        for hours, views in [(24, 18), (12, 130), (0, count)]:
                            session.add(
                                analytics.Observation(
                                    account=ig,
                                    publication=reel.id,
                                    window=str(hours),
                                    observed_at=db.now() - timedelta(hours=hours),
                                    metrics=dict(
                                        views=views,
                                        reach=17 if hours else 243,
                                        saved=7,
                                        ig_reels_avg_watch_time=12400,
                                    ),
                                )
                            )
        uvicorn.run(main.app, host="127.0.0.1", port=8317, lifespan="off")


if __name__ == "__main__":
    rehearsal()
