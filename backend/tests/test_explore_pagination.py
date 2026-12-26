from concurrent.futures import ThreadPoolExecutor
from time import sleep

import httpx
import pytest
from fastapi.testclient import TestClient

from app.entrypoints.api.main import app
from app.modules.explore import services, youtube

client = TestClient(app)
path = "/api/v1/explore"


@pytest.fixture(autouse=True)
def isolate(monkeypatch):
    monkeypatch.setattr(services, "_cache", {})
    monkeypatch.setattr(youtube, "api_key", lambda: "test-youtube-key-for-pagination")


def response(url, data, status=200):
    return httpx.Response(status, json=data, request=httpx.Request("GET", url))


def test_search_pages_use_search_token_and_keep_filters(monkeypatch):
    calls = []

    def get(url, params, **kwargs):
        calls.append(params)
        if url.endswith("/search"):
            assert params["q"] == "game" and params["videoCategoryId"] == "20"
            assert params["regionCode"] == "PK" and params["relevanceLanguage"] == "hi"
            assert params["channelId"] == "UC1"
            token = params.get("pageToken")
            assert token in (None, "a+/=")
            return response(
                url,
                {
                    "items": [{"id": {"videoId": "second" if token else "first"}}],
                    "nextPageToken": "a+/=",
                },
            )
        assert "pageToken" not in params
        snippet = dict(
            channelTitle="A", channelId="UC1", title=params["id"], publishedAt="2026-01-01"
        )
        return response(
            url,
            {
                "items": [
                    dict(id=params["id"], snippet=snippet, contentDetails={"duration": "PT10M"})
                ],
                "nextPageToken": "wrong",
            },
        )

    monkeypatch.setattr(httpx, "get", get)
    params = dict(
        provider="youtube", q="game", topic="Gaming", region="PK", language="hi", channel="UC1"
    )
    first = client.get(path, params=params).json()
    assert first["nextCursor"] == "a+/="
    last = client.get(path, params={**params, "cursor": first["nextCursor"]}).json()
    assert last["items"][0]["title"] == "second"
    assert last["nextCursor"] is None
    assert client.get(path, params=params).json() == first
    assert len(calls) == 4


def test_archive_pages(monkeypatch):
    def get(url, params, **kwargs):
        assert params["sort[]"] == ["downloads desc", "identifier asc"]
        start = (params["page"] - 1) * params["rows"]
        docs = [{"identifier": str(i)} for i in range(start, min(start + 24, 25))]
        return response(url, {"response": {"numFound": 25, "docs": docs}})

    monkeypatch.setattr(httpx, "get", get)
    assert client.get(path).json()["nextCursor"] == "2"
    end = client.get(path, params={"cursor": "2"}).json()
    assert end["nextCursor"] is None and end["items"][0]["title"] == "24"
    assert client.get(path, params={"cursor": "-1"}).status_code == 400
    assert client.get(path, params={"cursor": "a" * 513}).status_code == 422


def test_expired_chart_token_drops_cached_chain(monkeypatch):
    calls = []

    def get(url, params, **kwargs):
        assert params["chart"] == "mostPopular"
        if params.get("pageToken"):
            return response(url, {"error": {"errors": [{"reason": "invalidPageToken"}]}}, 400)
        calls.append(params)
        return response(url, {"items": [], "nextPageToken": str(len(calls))})

    monkeypatch.setattr(httpx, "get", get)
    params = dict(provider="youtube", topic="Science")
    assert client.get(path, params=params).json()["nextCursor"] == "1"
    assert client.get(path, params={**params, "cursor": "1"}).status_code == 410
    assert client.get(path, params=params).json()["nextCursor"] == "2"


def test_two_tabs_share_chart_page_without_supplements(monkeypatch):
    calls = []

    def get(url, params, **kwargs):
        calls.append(params)
        sleep(0.03)
        return response(url, {"items": []})

    monkeypatch.setattr(httpx, "get", get)
    with ThreadPoolExecutor(2) as pool:
        pages = list(
            pool.map(lambda _: services.browse("youtube", "", "", "US", "", "", "next"), range(2))
        )
    assert pages[0] == pages[1]
    assert len(calls) == 1 and calls[0]["pageToken"] == "next"
