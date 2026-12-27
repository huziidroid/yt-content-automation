"""App credentials come from .env. Access grants belong in macOS Keychain."""

import os
import secrets
import ssl
import time
from contextvars import copy_context
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Event, Lock, Thread, Timer
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx
from dotenv import dotenv_values, set_key
from keyring.backends.macOS import Keyring
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.db import INBOX, ROOT, Session, niche_id
from app.modules.jobs.public import TERMINAL, Job
from app.modules.niches.public import Account
from app.modules.settings.public import Setting

SERVICE = "ReelStudio-Publishing"
VERSION = "v27.0"
GRAPH = f"https://graph.facebook.com/{VERSION}"
SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]


class Issue(ValueError):
    """A message suitable for the user, without tokens or provider responses."""


def config():
    return dotenv_values(ROOT / ".env") | dict(os.environ)


def configured(platform):
    env = config()
    if platform == "youtube":
        return bool(env.get("YOUTUBE_CLIENT_ID") and env.get("YOUTUBE_CLIENT_SECRET"))
    return bool(
        env.get("META_APP_ID") and env.get("META_APP_SECRET") and env.get("META_UNIFIED_CONFIG_ID")
    )


def needs_meta_secret():
    env = config()
    return bool(
        env.get("META_APP_ID")
        and env.get("META_UNIFIED_CONFIG_ID")
        and not env.get("META_APP_SECRET")
    )


def save_meta_secret(value):
    if not needs_meta_secret():
        raise Issue("Check the Meta app ID and configuration in .env first.")
    if len(value) != 32 or any(c not in "0123456789abcdefABCDEF" for c in value):
        raise Issue("Enter the 32-character app secret from Meta’s Basic settings.")
    path = ROOT / ".env"
    path.touch(mode=0o600, exist_ok=True)
    set_key(path, "META_APP_SECRET", value)
    path.chmod(0o600)


def profiles(db, platform, *, lock=False):
    """The first account is the default for new posts. Preserve existing connections."""
    if niche_id() != INBOX:
        query = select(Account).filter_by(niche_id=niche_id(), platform=platform)
        if lock:
            query = query.with_for_update()
        item = db.scalar(query)
        return [item.details] if item else []
    row = db.get(Setting, "publish:" + platform, with_for_update=lock)
    if not row:
        return []
    if "accounts" in row.value:
        return row.value["accounts"]
    # Older installations stored a single account and its schedule separately.
    if platform == "instagram" and row.value.get("method") != "direct":
        return []
    schedule = db.get(Setting, "slots:" + platform)
    return [dict(row.value, slots=schedule.value if schedule else None)]


def save_profiles(db, platform, items):
    if niche_id() != INBOX:
        owner = niche_id()
        if len(items) > 1:
            raise Issue("Disconnect the current account before adding a different one.")
        row = db.scalar(
            select(Account).filter_by(niche_id=owner, platform=platform).with_for_update()
        )
        if items:
            if row and row.external_id != items[0]["id"]:
                raise Issue("The selected account changed. Refresh Connectors.")
            if not row:
                from app.modules.analytics.public import claim

                claim(db, platform, items[0]["id"])
                row = Account(niche_id=owner, platform=platform, external_id=items[0]["id"])
                db.add(row)
            row.details = items[0]
        elif row:
            db.delete(row)
        try:
            db.flush()
        except IntegrityError:
            raise Issue(
                "This account or platform is already assigned. Check the unassigned inbox or its current niche."
            ) from None
        return
    db.merge(Setting(id="publish:" + platform, value={"accounts": items}))


def find(items, identifier):
    return next((item for item in items if item["id"] == identifier), None)


def binding(db, platform, identifier):
    """Identify the specific connection approved in this workspace."""
    return db.scalar(
        select(Account.id).filter_by(niche_id=niche_id(), platform=platform, external_id=identifier)
    )


def youtube(env):
    from google_auth_oauthlib.flow import InstalledAppFlow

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
    auth = flow.run_local_server(
        host="127.0.0.1",
        port=0,
        timeout_seconds=110,
        authorization_prompt_message=None,
        success_message="You can return to Reel Studio.",
        prompt="select_account consent",
        access_type="offline",
    )
    if not auth.refresh_token or (
        auth.granted_scopes and not set(SCOPES).issubset(auth.granted_scopes)
    ):
        raise Issue("Reconnect YouTube and allow uploads and channel identification.")
    channels = (
        httpx.get(
            "https://www.googleapis.com/youtube/v3/channels",
            params={"mine": "true", "part": "snippet"},
            headers={"Authorization": "Bearer " + auth.token},
            timeout=12,
        )
        .raise_for_status()
        .json()["items"]
    )
    if len(channels) != 1:
        raise Issue("Choose a single YouTube channel that you manage.")
    channel = channels[0]
    return {"id": channel["id"], "name": channel["snippet"]["title"]}, auth.refresh_token


_login_owner = INBOX
_login_lock = Lock()
_connecting = Event()
_waiting: tuple[str, Event] | None = None


def cancel_login(attempt):
    with _login_lock:
        if niche_id() != _login_owner or not _waiting or _waiting[0] != attempt:
            return False
        _waiting[1].set()
        return True


def start_instagram(origin, analytics_callback=None):
    """Bind the one-shot listener before sending the current browser to Meta."""
    global _waiting, _login_owner
    if _connecting.is_set() or (_pending and niche_id() != _login_owner):
        raise Issue("Finish the current Instagram sign-in first or wait five minutes.")
    env = config()
    if not configured("instagram"):
        raise Issue("Configure Instagram in Connectors first.")
    if origin not in ("http://127.0.0.1:4310", "http://localhost:4310"):
        raise Issue("Start sign-in from Reel Studio on this Mac.")
    state = secrets.token_urlsafe(32)
    redirect = env.get("META_UNIFIED_REDIRECT") or "https://reel-studio.localhost:4312/callback"
    if redirect != "https://reel-studio.localhost:4312/callback":
        raise Issue("Use the registered local Instagram callback in .env.")
    params = {
        "client_id": env["META_APP_ID"],
        "config_id": env["META_UNIFIED_CONFIG_ID"],
        "response_type": "code",
        "redirect_uri": redirect,
        "state": state,
    }
    params.update(prompt="login", display="popup", override_default_response_type="true")
    result = {}

    class Callback(BaseHTTPRequestHandler):
        timeout = 3

        def log_message(self, *args):
            pass

        def do_GET(self):
            url = urlsplit(self.path)
            query = parse_qs(url.query)
            if url.path != "/callback" or query.get("state") != [state]:
                self.send_error(400)
                return
            if query.get("error") == ["access_denied"]:
                result["cancelled"] = True
            elif "error" in query or len(query.get("code", [])) != 1:
                result["issue"] = "Meta couldn’t authorize sign-in. Check app access and try again."
            else:
                result["code"] = query["code"][0]
            self.send_response(303)
            self.send_header("Location", origin + "/settings/connectors")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()

    try:
        server = HTTPServer(("127.0.0.1", urlsplit(redirect).port), Callback)
    except OSError:
        raise Issue(
            "The local Instagram sign-in port is busy. Finish the other sign-in and retry."
        ) from None
    try:
        certs = Path.home() / "Library/Application Support/ReelStudio"
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        try:
            context.load_cert_chain(
                certs / "reel-studio.localhost.pem", certs / "reel-studio.localhost-key.pem"
            )
        except OSError:
            raise Issue("Set up the local HTTPS certificate before signing in.") from None
        server.socket = context.wrap_socket(
            server.socket, server_side=True, do_handshake_on_connect=False
        )
        server.timeout = 0.5
        clear_choices()
        _login_owner = niche_id()
        _connecting.set()
        pending = Event()
        with _login_lock:
            _waiting = (secrets.token_urlsafe(12), pending)
        Thread(
            target=copy_context().run,
            args=(_finish_instagram, server, pending, result, env, redirect, analytics_callback),
            daemon=True,
        ).start()
    except Exception:
        server.server_close()
        _waiting = None
        _connecting.clear()
        raise
    return {"url": "https://www.facebook.com/dialog/oauth?" + urlencode(params)}


def _finish_instagram(server, pending, result, env, redirect, analytics_callback=None):
    global _last_issue, _cancelled
    delivered = False
    try:
        grant = instagram_code(server, pending, result, env, redirect)
        if analytics_callback:
            delivered = True
            analytics_callback(grant)
        elif grant:
            connect("instagram", grant=grant)
        else:
            _cancelled = True
    except Issue as exc:
        _last_issue = str(exc)
    except httpx.HTTPError:
        _last_issue = "Meta couldn’t complete sign-in. Check your app access and try again."
    except Exception:
        _last_issue = "Couldn’t save Instagram access. Check macOS Keychain and try again."
    finally:
        _connecting.clear()
        if analytics_callback and not delivered:
            analytics_callback(None)


def instagram_code(server, pending, result, env, redirect):
    global _waiting
    with server:
        try:
            deadline = time.monotonic() + 180
            while not result and not pending.is_set() and time.monotonic() < deadline:
                server.handle_request()
        finally:
            with _login_lock:
                _waiting = None
    if pending.is_set() or result.get("cancelled"):
        return None
    if "issue" in result:
        raise Issue(result["issue"])
    if not result.get("code"):
        raise Issue("Sign-in timed out. Try again with a public Business or Creator profile.")
    return (
        httpx.post(
            GRAPH + "/oauth/access_token",
            data={
                "client_id": env["META_APP_ID"],
                "client_secret": env["META_APP_SECRET"],
                "redirect_uri": redirect,
                "code": result["code"],
            },
            timeout=12,
        )
        .raise_for_status()
        .json()["access_token"]
    )


@dataclass(frozen=True)
class Profile:
    label: str
    identifier: str
    grant: str = field(repr=False)
    business: str = ""
    configuration: str = ""


# A single local API handles one login at a time. Keep unselected grants
# in memory only. An old timer clears only its own batch, never a newer login.
_pending = {}
_last_issue = ""
_cancelled = False


def instagram_status():
    if niche_id() != _login_owner:
        return dict(choices=[], waiting=None, connecting=False, issue="", cancelled=False)
    waiting = _waiting
    profiles = _pending.copy()
    return {
        "choices": [{"key": key, "label": profile.label} for key, profile in profiles.items()],
        "waiting": waiting[0] if waiting else None,
        "connecting": _connecting.is_set(),
        "issue": _last_issue,
        "cancelled": _cancelled,
    }


def clear_choices():
    global _last_issue, _cancelled
    _cancelled = False
    _pending.clear()
    _last_issue = ""


def meta_list(client, path, **params):
    rows = []
    params["limit"] = 100
    for _ in range(10):
        batch = client.get(path, params=params).raise_for_status().json()
        rows.extend(batch["data"])
        paging = batch.get("paging", {})
        if not paging.get("next"):
            return rows
        cursor = paging.get("cursors", {}).get("after")
        if not cursor or cursor == params.get("after"):
            raise Issue("Meta returned an incomplete list. Reconnect and select fewer profiles.")
        params["after"] = cursor
    raise Issue("Too many results. Reconnect and select fewer profiles.")


def assigned_profiles(env, grant):
    with httpx.Client(
        base_url=GRAPH + "/", headers={"Authorization": "Bearer " + grant}, timeout=12
    ) as client:
        business = (
            client.get("me", params={"fields": "client_business_id"})
            .raise_for_status()
            .json()
            .get("client_business_id")
        )
        if not business:
            raise Issue("Choose an Instagram-compatible business portfolio in Meta and reconnect.")
        profiles = meta_list(client, "me/assigned_instagram_accounts", fields="id,username")
    eligible = {
        str(row["id"]): Profile(
            "@" + row["username"],
            str(row["id"]),
            grant,
            str(business),
            env["META_UNIFIED_CONFIG_ID"],
        )
        for row in profiles
        if row.get("id") and row.get("username")
    }
    if not eligible:
        raise Issue(
            "No Instagram profile was shared. Choose the portfolio that owns your Business or Creator account and select the profile."
        )
    return list(eligible.values())


def instagram(env, choice=None, grant=None):
    global _pending
    if choice is not None:
        selected = _pending.get(choice) if niche_id() == _login_owner else None
        if not selected:
            raise Issue("This selection expired or changed. Connect Instagram again.")
    else:
        clear_choices()
        if not grant:
            raise Issue("Start Instagram sign-in again.")
        options = assigned_profiles(env, grant)
        if not options:
            return None
        if len(options) > 1:
            _pending = {secrets.token_urlsafe(16): option for option in options}
            expiry = Timer(300, _pending.clear)
            expiry.daemon = True
            expiry.start()
            return None
        selected = options[0]
    account, token = selected.identifier, selected.grant
    if not account.isdigit():
        raise Issue("Check the Instagram professional account ID.")
    user = (
        httpx.get(
            GRAPH + "/" + account,
            headers={"Authorization": "Bearer " + token},
            params={"fields": "id,username"},
            timeout=12,
        )
        .raise_for_status()
        .json()
    )
    if user["id"] != account or not user.get("username"):
        raise Issue("Meta could not confirm the selected profile. Reconnect Instagram.")
    details = {"id": user["id"], "name": "@" + user["username"]}
    quota = httpx.get(
        GRAPH + "/" + account + "/content_publishing_limit",
        headers={"Authorization": "Bearer " + token},
        params={"fields": "quota_usage"},
        timeout=12,
    )
    if not quota.is_success or not quota.json().get("data"):
        raise Issue(
            "Meta confirmed the Instagram profile but couldn’t verify publishing access. Allow content publishing, then reconnect."
        )
    details.update(
        method="direct", business=selected.business, configuration=selected.configuration
    )
    return details, token


def connect(platform, choice=None, *, grant=None):
    global _last_issue
    if not configured(platform):
        raise Issue("Add the missing application settings to .env first.")
    if platform == "instagram":
        if niche_id() != _login_owner:
            raise Issue("Start Instagram sign-in in this niche first.")
        try:
            result = instagram(config(), choice, grant)
        except Issue as exc:
            _last_issue = str(exc)
            raise
        except httpx.HTTPError:
            _last_issue = "Could not verify your Instagram profile. Check the login configuration and account access in Meta."
            raise Issue(_last_issue) from None
        if result is None:
            return instagram_status() if _pending else {"cancelled": True}
        selected, token = result
    else:
        selected, token = youtube(config())
    key = platform + ":" + selected["id"]
    with Session.begin() as db:
        items = profiles(db, platform, lock=True)
        current = find(items, selected["id"])
        if current:
            items = [item | selected if item is current else item for item in items]
        else:
            items = [*items, dict(selected, slots=None)]
        save_profiles(db, platform, items)
        if current:
            from app.core.db import uid
            from app.modules.analytics.public import Grant, clear_reports

            binding = db.scalar(
                select(Account.id).filter_by(platform=platform, external_id=selected["id"])
            )
            active = db.scalar(select(Grant).filter_by(account=binding).with_for_update())
            if active:
                from app.modules.analytics.access import retire

                retire(db, active.credential)
                active.credential = None
                active.enabled = False
                active.generation = uid()
                active.status = "reconnect"
                clear_reports(db, binding)
        db.flush()
        Keyring().set_password(SERVICE, key, token)
    if platform == "instagram":
        clear_choices()
    return selected


def manage(platform, identifier, action):
    with Session.begin() as db:
        items = profiles(db, platform, lock=True)
        selected = find(items, identifier)
        if not selected:
            raise Issue("This account is no longer connected. Refresh and try again.")
        others = [item for item in items if item is not selected]
        if action == "default":
            save_profiles(db, platform, [selected, *others])
            return {"default": identifier}
        if action != "disconnect":
            raise Issue("Choose an account action.")
        if niche_id() != INBOX and db.scalar(
            select(Job.id)
            .where(
                Job.kind == "publish",
                Job.params["platform"].astext == platform,
                Job.params["account"].astext == identifier,
                Job.state.not_in(TERMINAL),
            )
            .limit(1)
        ):
            raise Issue("Finish or cancel uploads for this account before disconnecting.")
        if niche_id() != INBOX:
            from app.modules.analytics.access import retire
            from app.modules.analytics.public import Grant

            binding = db.scalar(
                select(Account.id).filter_by(platform=platform, external_id=identifier)
            )
            retire(db, db.scalar(select(Grant.credential).filter_by(account=binding)))
        save_profiles(db, platform, others)
        db.flush()
        key = platform + ":" + identifier
        ring = Keyring()
        if ring.get_password(SERVICE, key):
            ring.delete_password(SERVICE, key)
        return {"disconnected": True}


def token(platform, account):
    grant = Keyring().get_password(SERVICE, platform + ":" + account)
    if not grant:
        raise Issue("Reconnect this account in Connectors.")
    if platform == "instagram":
        return grant
    return google_token(grant)


def google_token(grant):
    env = config()
    response = httpx.post(
        "https://oauth2.googleapis.com/token",
        data={
            "client_id": env["YOUTUBE_CLIENT_ID"],
            "client_secret": env["YOUTUBE_CLIENT_SECRET"],
            "refresh_token": grant,
            "grant_type": "refresh_token",
        },
        timeout=15,
    )
    if not response.is_success:
        if response.json().get("error") != "invalid_grant":
            response.raise_for_status()
        raise Issue("Reconnect YouTube in Connectors. The upload grant has expired.")
    return response.json()["access_token"]
