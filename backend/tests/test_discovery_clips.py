from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from app.entrypoints.api.main import app
from app.modules.captions.public import usable_cues
from app.modules.clipping.services import rank
from app.modules.explore import youtube
from app.modules.explore.services import video_cards


def test_private_connection(monkeypatch, tmp_path):
    key = "fixture-key-for-regression-testing"
    path = tmp_path / "youtube.key"
    monkeypatch.setattr(youtube, "KEY_FILE", path)
    client = TestClient(app)

    def get(url, **options):
        assert key not in url and "key" not in options["params"]
        assert options["headers"]["X-Goog-Api-Key"] == key
        return httpx.Response(
            200, json={"items": [{"id": "example"}]}, request=httpx.Request("GET", url)
        )

    monkeypatch.setattr(youtube.httpx, "get", get)
    result = client.post("/api/v1/explore/connect", json={"key": key})
    assert result.json() == {"connected": True}
    assert path.stat().st_mode & 0o777 == 0o600
    assert youtube.api_key() == key
    for status in (403, 429):
        monkeypatch.setattr(
            youtube.httpx,
            "get",
            lambda *args, **kwargs: httpx.Response(status, json={"error": {"errors": []}}),
        )
        response = client.post("/api/v1/explore/connect", json={"key": key + "invalid"})
        assert response.status_code == 400 and key not in response.text
        assert youtube.api_key() == key


def test_sparse_provider_metadata():
    item = {
        "id": "abcdefghijk",
        "snippet": {
            "channelTitle": "Channel",
            "channelId": "id",
            "title": "Title",
            "publishedAt": "2025-01-01",
        },
        "contentDetails": {"duration": "PT1H2M3S"},
    }
    card = video_cards([item])[0]
    assert card["duration"] == 3723 and card["count"] is None and not card["image"]


def test_ten_short_interview_clips():
    frames = [dict(cut=False, faces=[0.3, 0.68], level=0.04, motion=4)] * 240
    cues = [
        dict(start=i, end=i + 4, text="How did this happen?", confidence=0.85)
        for i in range(0, 240, 5)
    ]
    options = dict(genre="Interview", length=5, limit=10, wide=True, ratio="9:16")
    clips = rank(frames, cues, 240, options)
    assert len(clips) == 10
    assert all(c["layout"] == "stack" for c in clips)
    assert rank(frames, cues, 240, options | {"ratio": "4:5"})[0]["layout"] == "fit"
    a, b = cues[:2]
    assert usable_cues([a | {"end": 6}, b])[0]["end"] == 5
    assert not usable_cues([a | {"confidence": 0.1}])


def test_resume_after_ninth_preview(tmp_path, monkeypatch):
    from app.modules.media import services
    from app.modules.rendering import public

    monkeypatch.setattr(services, "DATA", tmp_path)
    monkeypatch.setattr(services, "source", lambda asset: tmp_path)
    monkeypatch.setattr(services, "relative", lambda p: p.name)
    monkeypatch.setattr(services, "probe", lambda p: None)
    rendered = []

    def render(src, info, edit, target, preview):
        rendered.append(edit["start"])
        (target / "clip.mp4").write_bytes(b"preview")
        return {"video": str(target / "clip.mp4")}

    monkeypatch.setattr(public, "render", render)
    prior = {
        "rank": {"moments": [dict(start=i, end=i + 1) for i in range(10)]},
        "transcript": {"cues": []},
    }

    def attempt(name, progress):
        folder = tmp_path / name
        folder.mkdir()
        return services.process(
            "previews", SimpleNamespace(info={}), {"ratio": "9:16"}, prior, folder, progress
        )

    def interrupt(value):
        if value >= 0.9:
            raise InterruptedError

    with pytest.raises(InterruptedError):
        attempt("first", interrupt)
    assert len(rendered) == 9
    assert len(attempt("retry", lambda value: None)["drafts"]) == 10
    assert rendered == list(range(10))
