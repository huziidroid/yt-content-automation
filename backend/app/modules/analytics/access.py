"""Analytics permission is optional, separate from the publishing credential."""

import logging
import time
from contextvars import copy_context
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
from urllib.parse import parse_qs, urlsplit

import httpx
from keyring.backends.macOS import Keyring
from sqlalchemy import event, select

from app.core.db import Session, now, uid
from app.modules.automations import accounts
from app.modules.niches.public import Account

from .providers import Access, instagram, youtube
from .public import Grant, schedule

# HTTPX logs the full request URL at INFO. Meta's inspection endpoint
# requires the input credential as a query parameter.
logging.getLogger("httpx").addFilter(lambda record: "/debug_token" not in record.getMessage())

SERVICE = "ReelStudio-Analytics"
SCOPES = [
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]


def remove(key):
    if key:
        try:
            ring = Keyring()
            if ring.get_password(SERVICE, key):
                ring.delete_password(SERVICE, key)
        except Exception:
            logging.warning("Unused analytics credential could not be removed from Keychain.")


def retire(db, key):
    if key:
        event.listen(db, "after_commit", lambda session: remove(key), once=True)


def token(platform, key):
    grant = Keyring().get_password(SERVICE, key) if key else None
    if not grant:
        raise Access()
    if platform == "instagram":
        return grant
    try:
        return accounts.google_token(grant)
    except accounts.Issue:
        raise Access() from None


def finish(account, generation, credential):
    key = uid()
    try:
        with Session.begin() as db:
            row = db.get(Account, account, with_for_update=True)
            grant = db.scalar(
                select(Grant).filter_by(account=account, generation=generation).with_for_update()
            )
            if not row or not grant or grant.status != "authorizing":
                return
            if not credential or (grant.checked and grant.checked < now() - timedelta(minutes=4)):
                grant.status = "reconnect"
                return
            Keyring().set_password(SERVICE, key, credential)
            retire(db, grant.credential)
            grant.credential = key
            grant.status = "ready"
            grant.enabled = True
            grant.checked = now()
            db.flush()
            schedule(db, grant)
    except Exception:
        remove(key)
        raise


def begin(account, generation, origin):
    def complete(value):
        try:
            secret = None
            if account.platform == "instagram" and value:
                with httpx.Client(
                    headers={"Authorization": "Bearer " + value}, timeout=10
                ) as client:
                    instagram.verify(client, account.external_id)
                    env = accounts.config()
                    # Inspect the grant without sending the access token in any Studio URL.
                    data = (
                        client.get(
                            accounts.GRAPH + "/debug_token",
                            params={"input_token": value},
                            headers={
                                "Authorization": "Bearer "
                                + env["META_APP_ID"]
                                + "|"
                                + env["META_APP_SECRET"]
                            },
                        )
                        .raise_for_status()
                        .json()["data"]
                    )
                    if (
                        data.get("is_valid")
                        and str(data.get("app_id")) == env["META_APP_ID"]
                        and {"instagram_basic", "instagram_manage_insights"}
                        <= set(data.get("scopes", []))
                    ):
                        secret = value
            elif value:
                with httpx.Client(
                    headers={"Authorization": "Bearer " + value.token}, timeout=10
                ) as client:
                    youtube.verify(client, account.external_id)
                if set(SCOPES) <= set(value.granted_scopes or []):
                    secret = value.refresh_token
            finish(account.id, generation, secret)
        except Exception:
            finish(account.id, generation, None)

    if origin not in ("http://localhost:4310", "http://127.0.0.1:4310"):
        raise accounts.Issue("Open Connectors in the local Studio.")
    if account.platform == "instagram":
        return accounts.start_instagram(origin, complete)
    return google_login(origin, complete)


def google_login(origin, complete):
    from google_auth_oauthlib.flow import InstalledAppFlow

    env = accounts.config()
    flow = InstalledAppFlow.from_client_config(
        {
            "installed": {
                "client_id": env["YOUTUBE_CLIENT_ID"],
                "client_secret": env["YOUTUBE_CLIENT_SECRET"],
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
            }
        },
        SCOPES,
        autogenerate_code_verifier=True,
    )
    result = {}

    class Callback(BaseHTTPRequestHandler):
        timeout = 3

        def log_message(self, *args):
            pass

        def do_GET(self):
            path = urlsplit(self.path)
            query = parse_qs(path.query)
            if path.path != "/" or query.get("state") != [state]:
                self.send_error(400)
                return
            result["code"] = (
                query["code"][0]
                if len(query.get("code", [])) == 1 and "error" not in query
                else None
            )
            self.send_response(303)
            self.send_header("Location", origin + "/settings/connectors")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()

    server = HTTPServer(("127.0.0.1", 0), Callback)
    server.timeout = 1
    flow.redirect_uri = f"http://127.0.0.1:{server.server_port}/"
    url, state = flow.authorization_url(prompt="select_account consent", access_type="offline")

    def listen():
        with server:
            cutoff = time.monotonic() + 180
            while not result and time.monotonic() < cutoff:
                server.handle_request()
        auth = None
        if result.get("code"):
            try:
                flow.fetch_token(code=result["code"], timeout=15)
                auth = flow.credentials
            except Exception:
                pass
        complete(auth)

    Thread(target=copy_context().run, args=(listen,), daemon=True).start()
    return {"url": url}
