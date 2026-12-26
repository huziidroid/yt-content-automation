import json
import subprocess
from types import SimpleNamespace

import cv2
import pytest

from app.modules.captions.public import source_time
from app.modules.clipping import headlines, publishing, vision
from app.modules.media import public as media
from app.modules.rendering import thumbnail

HEADLINE = {"title": "How did the crew save the boat?", "cover": "Crew saves boat"}
CAPTION = "The crew used a spare sail to patch the boat."


def test_whole_story_uses_only_retained_speech(monkeypatch):
    draft = dict(start=2, end=13, cuts=[dict(start=5, end=9)])
    cues = [
        dict(start=0, end=2, text="Before."),
        dict(start=2, end=5, text="The boat was sinking."),
        dict(start=5, end=9, text="Removed sponsor."),
        dict(start=9, end=13, text="The crew used a spare sail."),
        dict(start=13, end=14, text="After."),
    ]
    words = publishing.retained(draft, cues)
    assert source_time(3, draft) == 9
    assert vision.frames_at(draft | {"wholeClip": True}) == pytest.approx((3.05, 9.5, 11.95))
    monkeypatch.setattr(publishing, "EDITOR", SimpleNamespace(ready=lambda: True))
    writer = publishing.Writer()
    calls = []

    def generate(prompt):
        calls.append(prompt)
        return CAPTION if len(calls) == 1 else json.dumps(HEADLINE)

    monkeypatch.setattr(writer, "generate", generate)
    assert writer.write(draft, words)["socialCaption"] == CAPTION
    assert len(calls) >= 4
    for prompt in calls:
        assert prompt.endswith("The boat was sinking. The crew used a spare sail.")


@pytest.mark.parametrize(
    "bad",
    [
        "The team saved 500 passengers.",
        "The crew sailed to Paris.",
        "Check https://example.com.",
        "Half a sentence",
    ],
)
def test_unsupported_caption(bad):
    with pytest.raises(ValueError):
        publishing.check_caption(bad, CAPTION)


def test_reject_prefix_and_duplicate():
    pairs = [(HEADLINE["title"], HEADLINE["cover"])]
    assert not headlines.rank(pairs, HEADLINE["title"] + " More words.", set(), {})
    assert not headlines.rank(pairs, CAPTION, {HEADLINE["title"].casefold()}, {})


def test_preview_cover_and_retry(tmp_path, monkeypatch):
    for module in (publishing, media, thumbnail):
        monkeypatch.setattr(module, "DATA", tmp_path)
    src = tmp_path / "source.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=s=320x180:r=25:d=4",
            "-c:v",
            "libx264",
            src,
        ],
        check=True,
    )
    draft = dict(
        title="Test",
        preview="source.mp4",
        ratio="9:16",
        layout="fill",
        x=50,
        start=0,
        end=4,
        peak=1,
        cuts=[dict(start=1, end=2)],
    )
    calls = []

    def write(self, draft, words):
        calls.append(words)
        return dict(title=HEADLINE["title"], socialCaption=CAPTION, coverText=HEADLINE["cover"])

    monkeypatch.setattr(publishing.Writer, "write", write)

    def run(**options):
        item = draft.copy()
        publishing.enrich(
            src, [item], [dict(start=0, end=4, text=CAPTION)], lambda n: None, options
        )
        return item

    first = run()
    assert not 1 <= first["thumbnailAt"] < 2
    assert cv2.imread(str(tmp_path / first["thumbnail"])).shape[:2] == (1920, 1080)
    assert cv2.imread(str(tmp_path / first["poster"])).shape[:2] == (640, 360)
    assert run() == first and len(calls) == 1
    (tmp_path / first["poster"]).unlink()
    assert run() == first and len(calls) == 2
    assert run(quality="fast")["socialCaption"] and len(calls) == 2


def test_sparse_speech_and_optional_model_failure(monkeypatch, tmp_path):
    monkeypatch.setattr(publishing, "DATA", tmp_path)
    monkeypatch.setattr(publishing, "VISION", SimpleNamespace(ready=lambda: True))
    (tmp_path / "test.mp4").touch()
    draft = dict(title="Game", start=0, end=30, peak=4, preview="test.mp4")
    times = []

    def describe(src, scenes, progress, bundle):
        times.extend(vision.frames_at(scenes[0]))
        raise TypeError("Unavailable model")

    def fail(*args):
        raise RuntimeError("Offline")

    monkeypatch.setattr(vision, "describe", describe)
    monkeypatch.setattr(publishing.Writer, "write", fail)
    monkeypatch.setattr(thumbnail, "thumbnail", fail)
    publishing.enrich(None, [draft], [], lambda n: None, {"vision": True})
    assert times == [4.5, 15, 25.5]
    assert draft["postNotice"] and draft["preview"] == "test.mp4"


def test_visual_story_does_not_invent_a_win(monkeypatch):
    monkeypatch.setattr(publishing, "EDITOR", SimpleNamespace(ready=lambda: True))
    scene = "A cyclist recovers after a skid and approaches the line."
    writer = publishing.Writer()
    monkeypatch.setattr(
        writer,
        "generate",
        lambda prompt: json.dumps(
            {"title": "Cyclist recovers after a skid", "cover": "Skid to win"}
        ),
    )
    result = writer.write({"observation": scene}, [])
    assert result["socialCaption"] == scene
    assert "win" not in result.get("coverText", "")


def test_hindi_rejects_unrequested_english(monkeypatch):
    monkeypatch.setattr(publishing, "EDITOR", SimpleNamespace(ready=lambda: True))
    writer = publishing.Writer()

    def hindi(prompt):
        if "three" in prompt:
            return "बस में लाइब्रेरी शुरू हुई\nकिराये से बस तक का सफर"
        if "Summarize" in prompt:
            return "एक पुरानी बस में अब लाइब्रेरी चलती है।"
        if "Instagram" in prompt:
            return json.dumps(
                {"instagram": "बस में अब लाइब्रेरी चलती है।", "tiktok": "बस में लाइब्रेरी कैसे बनी?"}
            )
        return json.dumps(HEADLINE) if "question" in prompt else CAPTION

    monkeypatch.setattr(writer, "generate", hindi)
    words = list(enumerate("पहले हर महीने किराया देते थे। अब उसी बस में हमारी लाइब्रेरी चलती है।".split()))
    result = writer.write({}, words)
    assert "लाइब्रेरी" in result["title"]
    assert "लाइब्रेरी" in result["socialCaption"]


def test_creator_style_changes_ranking_and_cover():
    from app.modules.clipping.voices import Example, observe, profile
    from app.modules.rendering.thumbnail import template

    facts = "During the ice storm the pilot steered the boat around the rocks."
    pairs = [
        ("How did the pilot steer the boat?", "Pilot and boat"),
        ("Pilot steered the boat around the rocks", "The rocks"),
    ]
    sample = Example(
        name="Test",
        title="How did the pilot steer the boat?",
        caption="Which route would you take?\nKeep watching!",
        cover="arcade",
    )
    style = profile({"samples": [observe(sample)], "name": sample.name})
    assert style["direct"] and style["breaks"] and style["exclaim"]
    assert headlines.rank(pairs, facts, set(), style)[0]["title"].endswith("?")
    assert not headlines.rank(pairs, facts, set(), style | {"question": False})[0][
        "title"
    ].endswith("?")
    assert template({"genre": "Podcast", "creatorStyle": style}) == "arcade"
    assert [template({"genre": g}) for g in ("Podcast", "Gaming", "Challenge")] == [
        "studio",
        "arcade",
        "impact",
    ]
    assert "pilot" not in json.dumps(style)


def test_platform_fallback_preserves_validated_title(monkeypatch):
    writer = publishing.Writer()

    def failed(*args):
        raise RuntimeError("offline")

    monkeypatch.setattr(writer, "generate", failed)
    output = writer.platforms(
        dict(title=HEADLINE["title"], headlines=[HEADLINE], socialCaption=CAPTION),
        CAPTION,
        "",
        False,
        False,
    )
    assert len(set(output.values())) == 3
    assert output["youtube"] == CAPTION and output["tiktok"] == HEADLINE["title"]


def test_missing_or_unrelated_topics_do_not_rank():
    assert not headlines.rank(
        [("AI in labs vs oil rigs today", "Oil rigs")],
        "Will AI pay for the chips and data centers?",
        set(),
        {},
    )
    assert not headlines.rank(
        [("Why did the pilot win the race?", "Win")],
        "A pilot lines up to start the race.",
        set(),
        {},
    )
    assert "win" not in headlines.cover_phrase(
        "A cyclist recovers after a skid", "Skid to win", "A cyclist recovers after a skid"
    )


def test_silent_question_cannot_invent_interaction():
    evidence = "A player smiles while a knight crosses a bridge."
    ranked = headlines.rank(
        [
            ("Does a player unlock the bridge?", ""),
            ("A knight crosses a bridge", ""),
        ],
        evidence,
        set(),
        {},
        visual=True,
    )
    assert [r["title"] for r in ranked] == ["A knight crosses a bridge"]


def test_one_sentence_is_not_duplicated_in_reels():
    assert publishing.story_caption("A car on water", "A car on water.") == "A car on water."


def test_visual_copy_cannot_confirm_speech(monkeypatch):
    monkeypatch.setattr(publishing, "EDITOR", SimpleNamespace(ready=lambda: True))
    writer = publishing.Writer()
    title = "A cyclist crosses the bridge"
    monkeypatch.setattr(
        writer,
        "generate",
        lambda prompt: json.dumps({"title": title, "cover": "Cyclist crosses bridge"}),
    )
    result = writer.write(
        {
            "observation": "A man smiles and speaks into a microphone while a cyclist crosses the bridge."
        },
        [],
    )
    assert result["socialCaption"] == "A man smiles while a cyclist crosses the bridge."
