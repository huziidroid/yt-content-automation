"""Read-only, authenticated adapters. Never propagate a remote error body."""

import math


class Access(Exception):
    pass


class Retry(Exception):
    pass


class Unsupported(Exception):
    pass


def get(client, url, **params):
    response = client.get(url, params=params)
    if response.is_success:
        return response.json()
    try:
        error = response.json().get("error", {})
        reasons = {r.get("reason") for r in error.get("errors", [])}
        code = error.get("code")
    except (ValueError, AttributeError, TypeError):
        reasons, code = set(), None
    if reasons & {
        "rateLimitExceeded",
        "userRateLimitExceeded",
        "quotaExceeded",
        "dailyLimitExceeded",
    } or code in (4, 17, 32, 613):
        raise Retry()
    if response.status_code in (401, 403) or code in (190, 10, 200):
        raise Access()
    if response.status_code in (400, 404):
        raise Unsupported()
    raise Retry()


def result(status, published_at=None, metrics=None):
    return dict(status=status, published_at=published_at, metrics=metrics or {})


def number(v):
    return type(v) in (int, float) and math.isfinite(v) and v >= 0


def timestamp(value, now):
    from datetime import datetime

    try:
        at = datetime.fromisoformat(value)
        if at.tzinfo and at <= now:
            return at
    except (ValueError, TypeError):
        pass
    return None
