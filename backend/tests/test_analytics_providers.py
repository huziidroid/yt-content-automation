"""Read-only analytics contracts. All provider traffic stays in MockTransport."""

from datetime import UTC, datetime

import httpx
import pytest

from app.modules.analytics.providers import Access, Retry, instagram, youtube

CHANNEL = "UCabcdefghijklmnopqrstuv"
VIDEO = "abcdefghijk"
PROFILE = "17841400000000001"
SIBLING = "17841400000000002"
REEL = "17900000000000001"
# Just before midnight Pacific, followed by a daylight saving transition.
PUBLISHED = datetime(2026, 3, 8, 7, 55, tzinfo=UTC)
NOW = datetime(2026, 3, 11, 0, 30, tzinfo=UTC)


def read(provider, respond):
    def transport(request):
        assert request.method == "GET" and request.url.scheme == "https"
        assert request.headers["Authorization"] == "Bearer offline-test"
        assert "offline-test" not in str(request.url)
        assert "access_token" not in request.url.params
        return respond(request.url)

    identity, remote = (CHANNEL, VIDEO) if provider is youtube else (PROFILE, REEL)
    with httpx.Client(
        transport=httpx.MockTransport(transport), headers={"Authorization": "Bearer offline-test"}
    ) as client:
        return provider.read(client, identity, remote, NOW)


def channel_report(
    *,
    channel=CHANNEL,
    owner=CHANNEL,
    video=VIDEO,
    privacy="public",
    upload="processed",
    statistics=None,
    stamp=PUBLISHED.isoformat(),
    report=None,
):
    def respond(url):
        if url.path == "/v2/reports":
            assert url.host == "youtubeanalytics.googleapis.com" and report is not None
            assert url.params["filters"] == f"video=={VIDEO}"
            assert url.params["ids"] in {f"channel=={CHANNEL}", "channel==MINE"}
            return report(url.params)
        assert url.host in {"www.googleapis.com", "youtube.googleapis.com"}
        if url.path == "/youtube/v3/channels":
            assert url.params["mine"] == "true"
            return httpx.Response(200, json={"items": [{"id": channel}]})
        assert url.path == "/youtube/v3/videos" and url.params["id"] == VIDEO
        item = {
            "id": video,
            "statistics": statistics or {},
            "snippet": {"channelId": owner, "publishedAt": stamp},
            "status": {"privacyStatus": privacy, "uploadStatus": upload},
        }
        return httpx.Response(200, json={"items": [item] if video else []})

    return read(youtube, respond)


@pytest.mark.parametrize("mismatch", [{"channel": "other"}, {"owner": "other"}, {"video": "other"}])
def test_youtube_wrong_grant_channel_or_video_never_reads_reports(mismatch):
    with pytest.raises(Access):
        channel_report(**mismatch)


@pytest.mark.parametrize(
    "options, expected",
    [
        ({"privacy": "private"}, "private"),
        ({"privacy": "unlisted"}, "private"),
        ({"upload": "uploaded"}, "processing"),
        ({"upload": "failed"}, "unavailable"),
        ({"upload": "rejected"}, "unavailable"),
        ({"upload": "deleted"}, "unavailable"),
        ({"video": None}, "unavailable"),
    ],
)
def test_youtube_ineligible_video_has_no_audience_clock(options, expected):
    result = channel_report(**options)
    assert result["status"] == expected
    assert result["published_at"] is None and not result["metrics"]


def reel_report(
    *,
    assigned=(PROFILE, SIBLING),
    owner=PROFILE,
    media=REEL,
    product="REELS",
    stamp=PUBLISHED.isoformat(),
    profile_media=(),
    insights=None,
):
    def respond(url):
        assert url.host == "graph.facebook.com" and url.path.startswith("/v27.0/")
        path = url.path.removeprefix("/v27.0/")
        if path == "me/assigned_instagram_accounts":
            return httpx.Response(200, json={"data": [{"id": i} for i in assigned]})
        if path == PROFILE:
            return httpx.Response(200, json={"id": PROFILE, "username": "studio"})
        if path == f"{PROFILE}/media":
            return httpx.Response(200, json={"data": [{"id": i} for i in profile_media]})
        if path == REEL:
            item = {"id": media, "media_type": "VIDEO", "timestamp": stamp}
            if owner:
                item["owner"] = {"id": owner}
            if "media_product_type" in url.params["fields"].split(","):
                item["media_product_type"] = product
            return httpx.Response(200, json=item)
        assert path == f"{REEL}/insights" and insights is not None
        return insights(url.params["metric"].split(","))

    return read(instagram, respond)


@pytest.mark.parametrize("mismatch", [{"assigned": (SIBLING,)}, {"owner": SIBLING}, {"media": "9"}])
def test_instagram_portfolio_does_not_authorize_siblings_or_other_media(mismatch):
    with pytest.raises(Access):
        reel_report(**mismatch)


def test_instagram_missing_owner_requires_exact_membership_in_selected_profile():
    assert reel_report(owner=None, profile_media=("1234",))["status"] == "unavailable"
    result = reel_report(
        owner=None,
        profile_media=("1234", REEL),
        insights=lambda fields: httpx.Response(200, json={"data": []}),
    )
    assert result["status"] == "verified"


def test_instagram_non_reel_video_never_requests_reel_insights():
    result = reel_report(product="STORY")
    assert result["status"] == "unavailable" and not result["metrics"]


@pytest.mark.parametrize("reader", [channel_report, reel_report])
@pytest.mark.parametrize("stamp", [None, "2026-03-08T07:55:00", "2026-03-12T00:00:00Z"])
def test_missing_ambiguous_or_future_publication_times_do_not_start_reports(reader, stamp):
    result = reader(stamp=stamp)
    assert result["status"] == "unavailable"
    assert result["published_at"] is None and not result["metrics"]


@pytest.mark.parametrize("provider", [instagram, youtube])
@pytest.mark.parametrize("status", [401, 403])
def test_revocation_stops_reads_and_keeps_provider_details_private(provider, status):
    def revoked(url):
        return httpx.Response(status, json={"error": {"message": "private-provider-detail"}})

    with pytest.raises(Access) as error:
        read(provider, revoked)
    assert "private-provider-detail" not in str(error.value)
    assert "offline-test" not in str(error.value)


def test_youtube_quota_does_not_revoke_a_valid_grant():
    def quota(params):
        return httpx.Response(403, json={"error": {"errors": [{"reason": "quotaExceeded"}]}})

    with pytest.raises(Retry):
        channel_report(report=quota)


@pytest.mark.parametrize("unsupported", [None, "audienceWatchRatio", "engagedViews"])
def test_youtube_uses_pacific_dates_and_keeps_replays_above_one(unsupported):
    dimensions = set()

    def report(params):
        dimension = params.get("dimensions")
        dimensions.add(dimension)
        assert params["startDate"] == "2026-03-07"
        # Only the 8th has been returned, even though the 9th is complete.
        assert params["endDate"] == ("2026-03-09" if dimension == "day" else "2026-03-08")
        fields = params["metrics"].split(",")
        if unsupported in fields:
            return httpx.Response(400, json={"error": {"code": 400}})
        values = {
            "day": "2026-03-08",
            "views": 19,
            "engagedViews": 14,
            "averageViewPercentage": 108.0,
            "elapsedVideoTimeRatio": 0.15,
            "audienceWatchRatio": 1.23,
        }
        if dimension:
            fields.insert(0, dimension)
        return httpx.Response(
            200,
            json={
                "columnHeaders": [{"name": name} for name in fields],
                "rows": [[values.get(name, 0) for name in fields]],
            },
        )

    result = channel_report(report=report)
    assert dimensions == {"day", None, "elapsedVideoTimeRatio"}
    assert result["status"] == "verified" and result["published_at"] == PUBLISHED
    metrics = result["metrics"]
    assert metrics["start"] == "2026-03-07" and metrics["through"] == "2026-03-08"
    assert metrics["daily"] == [["2026-03-08", 19]]
    assert metrics["views"] == 19
    if unsupported == "engagedViews":
        assert "engagedViews" not in metrics
    else:
        assert metrics["engagedViews"] == 14
    assert metrics["averageViewPercentage"] == 108
    if unsupported != "audienceWatchRatio":
        assert metrics["retention"] == [[0.15, 1.23]]
    else:
        assert not metrics.get("retention")


def test_youtube_withheld_reports_do_not_imply_zero_views_or_flat_retention():
    def report(params):
        return httpx.Response(200, json={"columnHeaders": [{"name": "day"}, {"name": "views"}]})

    result = channel_report(report=report)
    assert result["status"] == "verified" and result["published_at"] == PUBLISHED
    assert "views" not in result["metrics"] and not result["metrics"].get("retention")


def test_instagram_lifetime_zero_is_distinct_from_missing_data():
    def insights(fields):
        assert "views" in fields
        return httpx.Response(
            200,
            json={
                "data": [
                    {"name": "views", "period": "lifetime", "values": [{"value": 0}]},
                    {"name": "reach", "period": "lifetime", "values": []},
                    {"name": "likes", "period": "day", "values": [{"value": 100}]},
                    {"name": "shares", "period": "lifetime", "values": [{"value": None}]},
                    {"name": "unrequested", "period": "lifetime", "values": [{"value": 100}]},
                ]
            },
        )

    result = reel_report(insights=insights)
    assert result["status"] == "verified" and result["published_at"] == PUBLISHED
    assert result["metrics"] == {"views": 0}


def test_instagram_empty_response_has_no_measurement():
    result = reel_report(insights=lambda fields: httpx.Response(200, json={"data": []}))
    assert result["status"] == "verified" and result["published_at"] == PUBLISHED
    assert not result["metrics"]


def test_instagram_unsupported_optional_metric_does_not_hide_views():
    def insights(fields):
        if "reels_skip_rate" in fields:
            return httpx.Response(400, json={"error": {"code": 100}})
        data = [{"name": "views", "period": "lifetime", "values": [{"value": 12}]}]
        return httpx.Response(200, json={"data": data if "views" in fields else []})

    result = reel_report(insights=insights)
    assert result["metrics"] == {"views": 12}


def test_instagram_revoked_grant_is_not_an_unsupported_metric():
    def insights(fields):
        return httpx.Response(400, json={"error": {"code": 190}})

    with pytest.raises(Access):
        reel_report(insights=insights)


def test_public_counts_are_separate_while_analytics_is_processing():
    response = channel_report(
        statistics={"viewCount": "100", "likeCount": "0"},
        report=lambda params: httpx.Response(200, json={"rows": []}),
    )
    assert response["metrics"] == {"publicViews": 100, "publicLikes": 0}
