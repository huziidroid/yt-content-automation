from types import SimpleNamespace

import pytest

from app.modules.clipping import program, quality
from app.modules.clipping.preferences import preferences
from app.modules.clipping.services import rank, shortlist
from app.modules.clipping.vision import frames_at
from app.modules.editor.schemas import Edit
from app.modules.media import services
from app.modules.projects.api.v1.router import ClipOptions
from app.modules.transcription.roman import romanize


def frames(n):
    return [dict(motion=5, level=0.001, cut=False, faces=[]) for _ in range(n)]


def cue(a, b, text):
    return dict(start=a, end=b, text=text)


def test_chapter_map_and_genre():
    cues = [
        cue(0, 5, "A bridge failed."),
        cue(5, 9, "This bridge needed repairs."),
        cue(46, 50, "What happens next?"),
    ]
    chapters, ids = program.topics(cues)
    assert ids == [0, 0, 1]
    assert chapters[0]["terms"][0] == "bridge"
    assert chapters[1]["question"] == "What happens next?"
    assert program.classify("Winning at Fortnite", cues, []) == "Gaming"
    assert program.classify("MrBeast's next challenge", [], []) == "Challenge"


def test_story_join_keeps_order_and_respects_duration_and_action():
    cues = [
        cue(0, 5, "Why did the bridge break?"),
        cue(12, 18, "The flood washed away the foundations."),
    ]
    opts = ClipOptions(length=12, storyMode=True).model_dump()
    best = rank(frames(18), cues, 18, opts)[0]
    assert best["story"]["kind"] == "Question & answer"
    assert best["cuts"] == [dict(start=5.25, end=11.75, reason="story")]
    assert not rank(frames(14), [cue(0, 2, "Why?"), cue(12, 14, "A flood.")], 14, opts)
    action = frames(18)
    action[9]["motion"] = 45
    assert not any(c["cuts"] for c in rank(action, cues, 18, opts))
    assert not ClipOptions(language="hi", storyMode=True, captionLanguage="en").storyMode


def test_aside_removes_only_complete_unrelated_sentence():
    group = [
        cue(0, 6, "We took the wrong train."),
        cue(6, 8, "Like and subscribe!"),
        cue(8, 15, "We finally got home at midnight."),
    ]
    c = rank(frames(15), group, 15, dict(length=15, genre="Podcast", storyMode=True))[0]
    assert c["cuts"] == [dict(start=6, end=8, reason="story")]
    assert "subscribe" not in c["title"]
    group[1]["text"] = "We didn't take the train."
    assert not program.story_cut(group)


def test_same_payoff_and_older_keeps():
    ending = "One quick decision changed how we approached the rescue on that snowy night."
    a = dict(start=0, end=15, score=85, passage="A first scene.", payoff=quality.payoff(ending))
    b = dict(a, start=50, end=65, passage="A second scene.")
    assert shortlist([a, b], 2) == [a]
    with pytest.raises(ValueError, match="No new moments"):
        rank(frames(18), [], 18, dict(genre="Gaming", length=10, avoid=[(0, 18)], fresh=True))


def test_opt_in_preferences_count_independent_sources():
    rows = [(asset, "keep", 0, 20, "Question", "p", "Gaming") for asset in "aabc"]
    from app.core.db import workspace

    brief = {"learnFrom": "2026-01-01T00:00:00+00:00"}
    db = SimpleNamespace(
        execute=lambda stmt: iter(rows), get=lambda *args: SimpleNamespace(profile=brief)
    )
    with workspace("a" * 32):
        assert preferences(db, "x", {}) == {}
        opts = {"personalize": True, "brief": brief}
        assert preferences(db, "x", opts)["preferences"] == {("Gaming", "Question"): 5}
        rows.pop()
        assert preferences(db, "x", opts)["preferences"] == {}


def test_motion_peak_beats_continuous_camera_movement():
    constant = [dict(motion=80, level=0)] * 30
    event = frames(30)
    event[12:15] = constant[:3]
    assert program.action_strength(event) > program.action_strength(constant)
    assert program.action_strength([dict(motion=0, level=0)]) == 0


def test_reaction_camera_and_user_override():
    game = [dict(faces=[0.1, 0.3], bands=[[0.68, 0.87], [0.62, 0.88]])] * 25
    opts = dict(wide=True, ratio="9:16", genre="Challenge", framing="auto")
    clip = dict(start=0, end=25, layout="fit", genre="Challenge")
    quality.finish(clip, game, {"audio": False}, opts)
    assert clip["layout"] == "reaction" and clip["x"] == 0
    clip["layout"] = "fit"
    quality.finish(clip, game, {"audio": False}, opts | {"framing": "fit"})
    assert clip["layout"] == "fit"
    assert quality.facecam(game[:4] + frames(20)) is None


def test_studio_gaming_preserves_hud_under_closeup():
    clip = dict(start=0, end=20, layout="fit", genre="Gaming")
    opts = dict(wide=True, ratio="9:16", quality="studio")
    quality.finish(clip, frames(20), {"audio": False}, opts)
    assert clip["layout"] == "stage" and clip["x"] == 50


def test_show_whole_sentence_when_asr_splits_the_ending():
    from app.modules.clipping.story import arc

    group = [cue(0, 3, "One chance."), cue(3, 7, "I finally"), cue(7, 8, "won.")]
    assert arc(group, True)[1]["ending"] == "I finally won."


def test_visual_shortlist_prefers_a_scene_without_promo_cards():
    from app.modules.clipping.vision import PROMO

    assert PROMO.search("Sponsored by our partners")
    assert not PROMO.search("Use a pickaxe")

    def describe(rows):
        assert len(rows) > 1
        rows[0]["promo"] = True

    rows = rank(
        frames(60), [], 60, dict(length=12, genre="Challenge", quality="studio", limit=1), describe
    )
    assert len(rows) == 1 and not rows[0].get("promo")


def test_one_spoken_clip_still_has_alternatives_for_promo_check():
    cues = [cue(i, i + 10, f"Team {i} raced to the finish.") for i in range(0, 40, 10)]

    def describe(rows):
        assert len(rows) >= 2
        rows[0]["promo"] = True

    params = dict(length=10, genre="Podcast", quality="studio", limit=1)
    rows = rank(frames(40), cues, 40, params, describe)
    assert len(rows) == 1 and not rows[0].get("promo")


def test_visual_samples_skip_omitted_cards():
    clip = dict(start=10, end=25, peak=17, cuts=[dict(start=13, end=19)])
    assert frames_at(clip) == pytest.approx((11.35, 20.5, 23.65))


def test_adaptive_visual_sampling():
    first, middle, last = frames_at(dict(start=0, end=30, peak=16), frames(30))
    assert 0 <= first < 8 and middle == 16 and 22 < last < 30


def test_roman_hindi_keeps_source_and_english():
    pytest.importorskip("Foundation")
    original = cue(0, 5, "मैंने actually अपना business 2018 में शुरू किया था।")
    row = romanize([original])[0]
    assert row["text"] == "maine actually apna business 2018 mein shuru kiya tha."
    saved = Edit(start=0, end=5, cues=[row]).model_dump()
    assert saved["cues"][0]["original"] == original["text"]
    raw = cue(0, 4, "मैंने डांस से पहले गेमिंग वीडियो देखा।") | {"original": "original ASR"}
    converted = romanize([raw])[0]
    assert converted["text"].startswith("maine dance se pehle gaming video")
    assert converted["original"] == "original ASR"


def test_hidden_master_and_deep_models():
    assert not ClipOptions(genre="Music", master=True).master
    assert not ClipOptions(language="off", master=True).master
    opt = ClipOptions(quality="fast", vision=True, editorial=True, speaker=True)
    assert not any((opt.vision, opt.editorial, opt.speaker))


def test_failed_preview_does_not_hide_good_clips(monkeypatch, tmp_path):
    monkeypatch.setattr(services, "source", lambda a: tmp_path)

    def preview(src, info, edit, target, path):
        if edit["start"] == 0:
            raise ValueError("Bad timing")

    monkeypatch.setattr(services, "preview_clip", preview)
    monkeypatch.setattr(services, "relative", str)
    prior = dict(
        transcript=dict(cues=[], speech=[]),
        rank=dict(moments=[dict(start=i, end=i + 2) for i in (0, 2)]),
    )
    folder = tmp_path / "attempt"
    folder.mkdir()
    result = services.process(
        "previews",
        SimpleNamespace(info={}),
        dict(ratio="9:16", captionLanguage="roman"),
        prior,
        folder,
        lambda _: None,
    )
    assert result["skipped"] == 1 and result["drafts"][0]["start"] == 2


def test_tailing_off_is_not_a_payoff():
    from app.modules.clipping.story import sentence_end

    assert not sentence_end("Is there even a like a...")
    cues = [cue(0, 9, "How do you stop? Is there even a like a...")]
    row = rank(frames(9), cues, 9, dict(genre="Interview", length=10, quality="studio"))[0]
    assert row["story"] and row["score"] < 60 and row["checks"]


def test_action_windows_respect_spoken_edges():
    images = frames(50)
    images[19]["motion"] = 95
    cues = [cue(0, 7, "Can I win?"), cue(7, 17, "I survived with half a heart.")]
    rows = rank(images, cues, 50, dict(genre="Gaming", length=10, quality="studio", limit=10))
    assert any(not row["story"] and row["start"] >= 17 for row in rows)
    assert all(row["story"] or row["start"] >= 17 for row in rows)


def test_presenter_with_a_static_poster():
    frames = [
        dict(faces=[0.4 + i / 200, 0.75], bands=[[0.2, 0.6], [0.12, 0.27]]) for i in range(20)
    ]
    assert quality.presenter(frames) == 45
    assert quality.presenter(frames[:1] * 20) is None
    assert quality.facecam(frames) is None


def test_render_join_keeps_audio_and_remaps_subtitles(monkeypatch, tmp_path):
    import shutil
    import subprocess

    from app.modules.media import public as media
    from app.modules.rendering import public as rendering

    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("Requires FFmpeg and ffprobe")
    monkeypatch.setattr(media, "DATA", tmp_path)
    monkeypatch.setattr(rendering, "DATA", tmp_path)
    src = tmp_path / "recording.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=320x180:rate=20",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=48000:cl=mono",
            "-t",
            "15",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            str(src),
        ],
        check=True,
    )
    cues = [
        cue(0, 6, "We took the wrong train."),
        cue(6, 8, "Like and subscribe!"),
        cue(8, 15, "We finally got home at midnight."),
    ]
    row = rank(frames(15), cues, 15, dict(length=15, genre="Podcast", storyMode=True))[0]
    edit = Edit(
        start=0, end=15, captions="srt", cues=cues, cuts=row["cuts"], master=True
    ).model_dump()
    meta = media.probe(src)
    result = rendering.render(src, meta, edit, tmp_path, preview=True)
    assert result["duration"] == 13
    services.check_preview(tmp_path / result["video"], 13, meta)
    captions = (tmp_path / result["subtitles"]).read_text()
    assert "subscribe" not in captions
    assert "00:00:06,000 --> 00:00:13,000" in captions and "midnight" in captions
