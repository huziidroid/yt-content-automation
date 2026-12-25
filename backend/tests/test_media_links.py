import pytest

from app.modules.captions.public import highlight, usable_cues
from app.modules.media.links import host, public_ip, site


def test_public_sources():
    assert site("https://www.youtube.com/watch?v=1EQ7PzTgEMY") == "youtube.com"
    assert site("https://archive.org/download/example/a.mp4") is None
    assert site("https://notyoutube.com") is None
    for url in [
        "file:///private/x",
        "http://localhost",
        "https://user:pass@video.example",
        "https://example.com:88",
    ]:
        with pytest.raises(ValueError):
            host(url)
    for ip in ["127.0.0.1", "169.254.169.254", "::1", "::ffff:192.168.1.1", "224.0.0.1"]:
        assert not public_ip(ip)


def test_speaker_markers_low_confidence_and_repeated_word_starts():
    cue = dict(text=">> A & B", confidence=0.39, start=0, end=3, words=[0, 0, 0.5, 0.5])
    assert usable_cues([cue]) == []
    cues = usable_cues([cue | {"confidence": 0.94}])
    text = highlight(dict(start=0, end=3, color="white", cues=cues))
    assert text.count("<font") == 3 and "&amp;" not in text and "&gt;" not in text


@pytest.mark.parametrize(
    ("metadata", "reason"),
    [
        ({"is_live": True}, "finished recording"),
        ({"has_drm": True}, "Protected media"),
    ],
)
def test_source_errors_remain_specific(tmp_path, monkeypatch, metadata, reason):
    import yt_dlp

    from app.modules.media.links import platform

    def extract(self, url, download):
        assert self.params["match_filter"](metadata)
        return None

    monkeypatch.setattr(yt_dlp.YoutubeDL, "extract_info", extract)
    with pytest.raises(ValueError, match=reason):
        platform("https://youtu.be/abcdefghijk", tmp_path, lambda _: None)


def test_music_mode():
    from app.modules.clipping.services import rank
    from app.modules.explore.services import video_cards
    from app.modules.projects.api.v1.router import ClipOptions

    item = dict(
        id="abcdefghijk",
        snippet=dict(
            title="Recording",
            channelId="studio",
            channelTitle="Studio",
            categoryId="10",
            publishedAt="2026-01-01",
        ),
        contentDetails={"duration": "PT45S"},
    )
    assert video_cards([item])[0]["music"]
    settings = ClipOptions(
        genre="Music", speaker=True, editorial=True, words=True, length=15, limit=1
    )
    assert (
        settings.language == "off"
        and not settings.captions
        and not settings.editorial
        and not settings.speaker
    )
    frames = [
        dict(cut=i == 15, faces=[], level=0.14 if 15 <= i < 30 else 0.025, motion=6)
        for i in range(45)
    ]
    rows = rank(frames, [], 45, settings.model_dump())
    assert rows[0]["start"] == 15 and rows[0]["title"] == "Music highlight"


@pytest.mark.parametrize("tag", [{"track": "Song"}, {"categories": ["Music"]}, {}])
def test_restricted_stream_selection_is_video_only(tmp_path, monkeypatch, tag):
    import yt_dlp

    from app.modules.media import links

    silent = dict(height=720, protocol="https", acodec="none", vcodec="avc1", format_id="picture")
    # Combined streams, unknown audio codecs and protected tracks must never be selected.
    bad = [
        silent | dict(height=1080, acodec="aac"),
        silent | dict(has_drm=True),
        silent | dict(acodec=None),
    ]

    def extract(self, url, download):
        assert self.params["match_filter"](tag) is None
        selected = list(self.params["format"]({"formats": [silent, *bad]}))
        assert selected == [silent]
        with pytest.raises(ValueError, match="no separate video-only"):
            list(self.params["format"]({"formats": bad}))
        (tmp_path / "source.mp4").touch()
        return {"title": "test", **tag}

    monkeypatch.setattr(yt_dlp.YoutubeDL, "extract_info", extract)
    monkeypatch.setattr(links, "probe", lambda _: dict(audio=None))
    links.platform("https://youtu.be/abcdefghijk", tmp_path, lambda _: None, video_only=not tag)


def test_regional_picks_deduplicate_and_keep_other_lengths():
    from app.modules.explore.services import regional_picks

    rows = [dict(url=str(i), duration=n) for i, n in enumerate([90, 0, 1800, 570, 720, 600, 604])]
    result = regional_picks(rows + [rows[4]])
    assert len(result) == 6
    assert {v["duration"] for v in result[:4]} == {570, 720, 600, 604}
    assert [v["duration"] for v in result[-2:]] == [90, 1800]


def test_no_direct_transfer_for_restricted_audio(monkeypatch, tmp_path):
    from app.modules.media import links

    def unexpected(*a):
        pytest.fail("unexpected media request")

    monkeypatch.setattr(links, "direct", unexpected)
    with pytest.raises(ValueError, match="no separate video-only"):
        links.fetch("https://example.com/combined.mp4", tmp_path, unexpected, video_only=True)


def test_ten_minute_sources_appear_even_when_shorter_entries_are_closer():
    from app.modules.explore.services import regional_picks

    cards = [
        {"url": str(i), "duration": duration}
        for i, duration in enumerate([599, 590, 585, 580, 578, 577, 696])
    ]
    ranked = regional_picks(cards)
    assert len(ranked) == len(cards) and max(v["duration"] for v in ranked[:3]) >= 600
