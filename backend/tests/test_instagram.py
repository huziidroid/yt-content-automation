"""Exercise the Meta sign-in boundary without network traffic or actual Keychain writes."""

import json
import os

import httpx
import pytest

from app.modules.automations import accounts
from app.modules.automations.api.v1 import router as api


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    monkeypatch.setattr(accounts, "_pending", {})
    monkeypatch.setattr(accounts, "_last_issue", "")
    monkeypatch.setattr(accounts, "configured", lambda platform: True)
    monkeypatch.setattr(accounts, "config", lambda: {})
    yield
    accounts.clear_choices()


def direct_graph(monkeypatch, profiles, publishing=True):
    env = dict(META_APP_ID="1", META_APP_SECRET="fake", META_UNIFIED_CONFIG_ID="3")
    monkeypatch.setattr(accounts, "config", lambda: env)
    paths = []

    def respond(req):
        assert req.url.host == "graph.facebook.com"
        assert req.headers["Authorization"] == "Bearer test-system-grant"
        assert "test-system-grant" not in str(req.url)
        path = req.url.path.split("/")[-1]
        paths.append(path)
        if path == "me":
            assert req.url.params["fields"] == "client_business_id"
            return httpx.Response(200, json={"client_business_id": "456"})
        if path == "assigned_instagram_accounts":
            return httpx.Response(200, json={"data": profiles})
        if path == "content_publishing_limit":
            return httpx.Response(200 if publishing else 403, json={"data": [{"quota_usage": 0}]})
        assert path.isdigit()
        return httpx.Response(200, json={"id": path, "username": "user" + path})

    cls = httpx.Client
    monkeypatch.setattr(
        httpx, "Client", lambda **kw: cls(transport=httpx.MockTransport(respond), **kw)
    )

    def get(url, **kw):
        with cls(transport=httpx.MockTransport(respond)) as client:
            return client.get(url, **kw)

    monkeypatch.setattr(httpx, "get", get)
    return env, paths


def test_unified_no_pages_profile_selection_and_publishing(monkeypatch):
    env, paths = direct_graph(
        monkeypatch, [{"id": "7", "username": "user7"}, {"id": "8", "username": "user8"}]
    )
    result = accounts.connect("instagram", grant="test-system-grant")
    assert "test-system-grant" not in json.dumps(result)
    assert [row["label"] for row in result["choices"]] == ["@user7", "@user8"]
    identity, token = accounts.instagram(env, result["choices"][1]["key"])
    assert token == "test-system-grant" and identity == dict(
        id="8", name="@user8", business="456", method="direct", configuration="3"
    )
    assert paths == ["me", "assigned_instagram_accounts", "8", "content_publishing_limit"]


def test_unified_no_eligible_profiles(monkeypatch):
    env, _ = direct_graph(monkeypatch, [])
    with pytest.raises(accounts.Issue, match="No Instagram profile"):
        accounts.instagram(env, grant="test-system-grant")


def test_unified_read_only_and_expiry(monkeypatch):
    env, _ = direct_graph(monkeypatch, [{"id": "7", "username": "user7"}], publishing=False)
    with pytest.raises(accounts.Issue, match="publishing access"):
        accounts.instagram(env, grant="test-system-grant")
    with pytest.raises(accounts.Issue, match="expired"):
        accounts.instagram(env, choice="stale")


@pytest.mark.skipif(
    not os.getenv("STUDIO_TEST_INSTAGRAM_LOOPBACK"),
    reason="Requires the registered local certificate",
)
@pytest.mark.parametrize(
    "outcome", ["code=fake-once", "error=access_denied", "error=provider_error", "missing=code"]
)
def test_direct_callback_on_mac(monkeypatch, outcome):
    import http.client
    import socket
    import ssl
    import time
    from urllib.parse import parse_qs, urlsplit

    from starlette.requests import Request

    env = dict(META_APP_ID="1", META_APP_SECRET="test-secret", META_UNIFIED_CONFIG_ID="3")
    cert = accounts.Path.home() / "Library/Application Support/ReelStudio/reel-studio.localhost.pem"
    context = ssl.create_default_context(cafile=str(cert))

    # An in-progress live sign-in can be using the registered callback port.
    # Bind the test listener on its own ephemeral port, preserving the OAuth URL.
    from http.server import HTTPServer

    listeners = []

    def test_listener(address, handler):
        assert address == ("127.0.0.1", 4312)
        listener = HTTPServer((address[0], 0), handler)
        listeners.append(listener)
        return listener

    monkeypatch.setattr(accounts, "HTTPServer", test_listener)

    def request(path):
        with socket.create_connection(listeners[0].server_address, timeout=4) as raw:
            with context.wrap_socket(raw, server_hostname="reel-studio.localhost") as sock:
                sock.sendall(
                    f"GET {path} HTTP/1.1\r\nHost: reel-studio.localhost:4312\r\nConnection: close\r\n\r\n".encode()
                )
                response = http.client.HTTPResponse(sock)
                response.begin()
                return response.status, response.getheader("Location"), response.read()

    def exchange(url, data, timeout):
        assert url == accounts.GRAPH + "/oauth/access_token"
        assert data["code"] == "fake-once" and data["client_secret"] == "test-secret"
        return httpx.Response(
            200, request=httpx.Request("POST", url), json={"access_token": "test-grant"}
        )

    connected = []
    monkeypatch.setattr(accounts, "config", lambda: env)
    monkeypatch.setattr(
        accounts, "connect", lambda platform, grant: connected.append((platform, grant))
    )
    monkeypatch.setattr(httpx, "post", exchange)
    origin = "http://localhost:4310"
    req = Request({"type": "http", "headers": [(b"origin", origin.encode())]})
    url = api.connect("instagram", "connect", request=req)["url"]
    query = parse_qs(urlsplit(url).query)
    assert query["config_id"] == ["3"] and query["prompt"] == ["login"]
    assert query["redirect_uri"] == ["https://reel-studio.localhost:4312/callback"]
    assert query["override_default_response_type"] == ["true"] and "test-secret" not in url
    state = query["state"][0]
    assert state not in json.dumps(accounts.instagram_status())
    with pytest.raises(api.HTTPException, match="progress"):
        api.connect("instagram", "connect", request=req)
    assert request("/callback?code=wrong&state=wrong")[0] == 400
    valid = request("/callback?" + outcome + "&state=" + state)
    assert valid == (303, origin + "/settings/connectors", b"")
    deadline = time.monotonic() + 3
    while accounts.instagram_status()["connecting"] and time.monotonic() < deadline:
        time.sleep(0.01)
    status = accounts.instagram_status()
    assert not status["connecting"] and not status["waiting"]
    assert status["cancelled"] == (outcome == "error=access_denied")
    if outcome == "code=fake-once":
        assert connected == [("instagram", "test-grant")]
        assert not status["issue"]
    else:
        assert not connected
        assert ("authorize" in status["issue"]) == (outcome != "error=access_denied")


def test_cannot_redirect_to_another_site():
    with pytest.raises(accounts.Issue, match="on this Mac"):
        accounts.start_instagram("https://other.example")


def test_closed_popup_can_cancel_without_persisting_a_grant(monkeypatch):
    from threading import Event

    waiting = Event()
    monkeypatch.setattr(accounts, "_waiting", ("active", waiting))
    assert accounts.instagram_status()["waiting"] == "active"
    assert not api.cancel_login("previous")["cancelled"] and not waiting.is_set()
    assert api.cancel_login("active")["cancelled"] and waiting.is_set()
    monkeypatch.setattr(accounts, "_waiting", None)
    assert not api.cancel_login("active")["cancelled"]
