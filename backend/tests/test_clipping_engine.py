import subprocess

import numpy as np
import pytest

from app.modules.captions.public import subtitles
from app.modules.clipping.feedback import adjustments
from app.modules.clipping.pacing import suggest
from app.modules.clipping.services import rank
from app.modules.clipping.story import arc
from app.modules.editor.schemas import Edit
from app.modules.media import links
from app.modules.media import public as media
from app.modules.projects.api.v1.router import ClipOptions
from app.modules.reframing.speakers import decisions, switches
from app.modules.rendering import public as rendering
from app.modules.transcription.corrections import fix_lines


def test_early_hook_and_resolution():
    first = dict(start=0, end=6, text="A normal day until why?", words=[0, 1, 2, 3, 5])
    assert arc([first], True)[1]["hook"] == "Direct start"
    q = dict(start=0, end=2, text="How did the team survive?")
    a = dict(start=2, end=7, text="But the whole team found a second way out through the forest.")
    resolved, story = arc([q, a], True)
    assert resolved > arc([q], True)[0]
    assert story["hook"] == "Question" and story["kind"] == "Question & answer"
    assert story["turn"] == story["ending"] == a["text"]


def test_search_visual_only(monkeypatch):
    from app.modules.clipping import context

    frames = [dict(level=0, faces=[], motion=20, cut=False) for _ in range(30)]
    frames[20]["labels"] = ["sailing", "boat"]
    frames[20]["motion"] = 55

    def check(rows, prompt):
        assert (
            prompt == "boat"
            and rows
            and all("boat" in r["visual_terms"] and not r["passage"] for r in rows)
        )

    monkeypatch.setattr(context, "rerank", check)
    opts = ClipOptions(language="off", prompt="boat", length=10, genre="Music").model_dump()
    result = rank(frames, [], 30, opts | {"semantic": True})
    assert result and all(c["peak"] == 20 for c in result)
    assert all("sailing" in c["subjects"] for c in result)


def test_hinglish_correct_without_changing_raw_words():
    c = dict(start=0, end=2, text="मैने रीया को बताया है", words=[0, 0.3, 0.5, 0.9, 1])
    r = fix_lines([c], "रीया=Riya Singh, री=wrong")[0]
    assert r["text"] == "मैंने Riya Singh को बताया है।"
    assert not r["words"] and r["original"] == c["text"]
    assert fix_lines([c | dict(text="ये क्या है")], "")[0]["text"] == "ये क्या है?"


def test_panel_switch():
    seats = [15, 50, 85]
    assert decisions([(1, 0.5, [4, 4, 2], seats)] * 8) == []
    stream = [(i / 8, 0.5, [1, 6, 1] if i < 20 else [1, 1, 6], seats) for i in range(48)]
    x, points = switches(decisions(stream), 0)
    assert x == 50 and [p["x"] for p in points] == [85]


def test_feedback_is_small_and_requires_multiple_recordings():
    rows = [("Question", 130, "a")] * 20 + [("Statement", 33, i) for i in range(3)]
    assert not adjustments(rows)
    assert adjustments(rows + [("Question", 90, "b"), ("Question", 86, "c")]) == {
        "Question": 4,
        "Statement": -4,
    }


def test_one_recording_with_many_openings_is_not_a_comparison_group():
    rows = [("Question", 95, asset) for asset in "abc"]
    rows.extend((kind, 30, "d") for kind in ("List", "Statement", "Surprise"))
    assert not adjustments(rows)


def test_cuts_and_srt():
    audio = np.full(8 * 16000, 0.3, dtype=np.float32)
    audio[16000:32000] = 0
    cues = [dict(start=3, end=3.4, text="Um,"), dict(start=5, end=5.5, text="uh oh")]
    cuts = suggest(audio, 0, 8, cues)
    assert [c["reason"] for c in cuts] == ["pause", "filler"]
    edit = Edit(start=0, end=8, cues=cues, cuts=cuts).model_dump()
    srt = subtitles(edit)
    assert "Um" not in srt and "00:00:03,920" in srt and "uh oh" in srt
    with pytest.raises(ValueError):
        Edit(start=0, end=8, cuts=cuts[::-1])
    assert not suggest(audio * 0, 0, 8, cues)


@pytest.mark.parametrize(
    "theme,caption", [("boxed", "word"), ("editorial", "burn"), ("impact", "srt")]
)
def test_render_cut_with_audio(tmp_path, monkeypatch, theme, caption):
    monkeypatch.setattr(media, "DATA", tmp_path)
    monkeypatch.setattr(rendering, "DATA", tmp_path)
    src = tmp_path / "original.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=s=320x180:r=25:d=4",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=48000:cl=mono:d=4",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            src,
        ],
        check=True,
    )
    info = media.probe(src)
    edit = Edit(
        start=0.5,
        end=3.5,
        theme=theme,
        captions=caption,
        motion="pop",
        cues=[dict(start=2.5, end=3.5, text="After cut")],
        cuts=[dict(start=1, end=1.6, reason="pause"), dict(start=2, end=2.4, reason="filler")],
    ).model_dump()
    result = rendering.render(src, info, edit, tmp_path, True)
    assert rendering.validate(result, info, edit)["duration"] == pytest.approx(2)
    if caption == "srt":
        assert "00:00:01,000" in (tmp_path / result["subtitles"]).read_text()


def test_public_recording_adapters(tmp_path, monkeypatch):
    import yt_dlp

    assert (
        links.site("https://kick.com/user/videos/ea03cb8d-dead-4321-8abc-123456789abc")
        == "kick.com"
    )
    assert links.site("https://clips.twitch.tv/example") == "twitch.tv"
    assert links.site("https://www.dailymotion.com/video/x1234") == "dailymotion.com"
    assert (
        links.recording_link("https://kick.com/name?clip=clip_12")
        == "https://kick.com/name/clips/clip_12"
    )
    for url in [
        "https://kick.com/name",
        "https://www.twitch.tv/channel",
        "https://kick.com/name/videos",
    ]:
        with pytest.raises(ValueError):
            links.host(url)

    def extract(self, url, download):
        assert self.params["match_filter"]({"is_live": False}) is None
        assert self.params["skip_unavailable_fragments"] is False
        fmt = dict(
            vcodec="avc1",
            acodec="mp4a",
            height=720,
            protocol="m3u8_native",
            ext="mp4",
            format_id="720",
            url="https://example.org/a.m3u8",
        )
        selected = list(
            self.params["format"](
                {"formats": [fmt], "has_merged_format": True, "incomplete_formats": False}
            )
        )
        assert selected and selected[0]["format_id"] == "720"
        silent = fmt | dict(format_id="silent", protocol="https", acodec="none")
        options = {"formats": [silent, fmt], "has_merged_format": True, "incomplete_formats": False}
        assert next(iter(self.params["format"](options)))["format_id"] == "720"
        fmt.pop("height")  # Kick clip manifests sometimes omit resolution.
        assert list(
            self.params["format"](
                {"formats": [fmt], "has_merged_format": True, "incomplete_formats": False}
            )
        )
        (tmp_path / "source.mp4").touch()
        return {"title": "Sample"}

    monkeypatch.setattr(yt_dlp.YoutubeDL, "extract_info", extract)
    links.platform("https://twitch.tv/videos/123", tmp_path, lambda _: None)
    with pytest.raises(ValueError):
        links.Silent().warning("extraction will be delegated to ffmpeg")


def test_repeated_footage_requires_evidence_across_source():
    from app.modules.analysis.repeats import loop_length

    rng = np.random.default_rng(9)
    first = rng.integers(0, 255, (10, 96))
    other = rng.integers(0, 255, (10, 96))
    sequence = np.vstack((first, first, other))
    assert loop_length(np.tile(sequence, (4, 1)), []) == 30
    assert loop_length(np.vstack((sequence, other, other)), []) is None
    sound = rng.standard_normal(600)
    assert loop_length(np.tile(sequence, (4, 1)), [np.tile(sound, 4)]) == 30
    assert loop_length(np.tile(sequence, (4, 1)), [rng.standard_normal(2400)]) is None
    assert loop_length(np.tile(first[0], (90, 1)), [np.tile(sound, 3)]) is None


def test_caption_choice_is_independent_of_spoken_language():
    assert ClipOptions(language="hi", captionLanguage="en").captionLanguage == "en"
    assert ClipOptions(language="off", captionLanguage="en").captionLanguage == "source"
    with pytest.raises(ValueError, match="corrected SRT"):
        ClipOptions(captionLanguage="en", corrected=[dict(start=1, end=2, text="One")])


def test_youtube_counts_are_raw_and_bounded(monkeypatch):
    from datetime import timedelta

    from app.core.db import now
    from app.modules.explore import performance

    monkeypatch.setattr(
        performance,
        "fetch",
        lambda *args, **params: [
            {"id": "sample", "statistics": {"viewCount": "250", "likeCount": "0"}}
        ],
    )
    stats = performance.collect(["sample"])["sample"]
    assert stats == dict(views=250, likes=0, comments=None)
    stamp = now().replace(minute=10)
    samples = performance.append_sample([], stats, stamp - timedelta(days=8))
    samples = performance.append_sample(samples, stats, stamp - timedelta(hours=1))
    samples = performance.append_sample(samples, stats, stamp)
    samples = performance.append_sample(
        samples, stats | {"views": 270}, stamp + timedelta(minutes=10)
    )
    assert [s["views"] for s in samples] == [250, 270]


def test_alternate_openings_preserve_answer_and_payoff():
    from app.modules.clipping.story import openings

    cues = [
        dict(start=0, end=2, text="Where did you go?"),
        dict(start=2, end=4, text="We took the train."),
        dict(start=4, end=6, text="But we got lost."),
        dict(start=6, end=9, text="How did the trip end?"),
        dict(start=9, end=16, text="We made it home."),
    ]
    assert openings(cues) == [{"start": 6, "text": cues[3]["text"]}]
    assert arc(cues[:2], True)[1]["kind"] == "Question & answer"
    assert arc(cues[:4], True)[1]["kind"] == "Open question"
    assert openings(cues[2:4]) == []


def test_editor_prefers_distinct_stories_at_different_times():
    from app.modules.clipping.services import shortlist

    def candidate(start, words, score, vector):
        return dict(
            start=start, end=start + 10, passage=words, score=score, _vector=np.array(vector)
        )

    a = candidate(0, "Introduction", 95, [1, 0])
    repeat = candidate(15, "Same idea paraphrased", 94, [0.99, 0.14])
    related = candidate(30, "Related idea", 91, [0.92, 0.39])
    fresh = candidate(45, "A new story", 87, [0, 1])
    assert [x["start"] for x in shortlist([a, repeat, related, fresh], 4)] == [0, 45, 30]
