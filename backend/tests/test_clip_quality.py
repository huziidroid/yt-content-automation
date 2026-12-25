import json

import numpy as np
import pytest

from app.modules.captions.public import overlays, usable_cues
from app.modules.clipping import editorial
from app.modules.clipping.services import rank
from app.modules.editor.schemas import Edit
from app.modules.projects.api.v1.router import ClipOptions
from app.modules.reframing.speakers import decisions, switches
from app.modules.transcription.hindi import chunks, timed_lines


def test_hidden_settings_and_subtitles():
    opts = ClipOptions(language="off", prompt="dogs", speaker=True, framing="fit", editorial=True)
    assert opts.prompt == "dogs"
    assert not any([opts.speaker, opts.editorial, opts.captions])
    assert not ClipOptions(genre="Sport", editorial=True).editorial
    with pytest.raises(ValueError):
        ClipOptions(
            corrected=[dict(start=0, end=5, text="Hi"), dict(start=3, end=7, text="Part 2")]
        )
    cues = [
        dict(start=i * 4, end=(i + 1) * 4, text=t)
        for i, t in enumerate(
            [
                "Why did the bridge break?",
                "The river washed out its footings.",
                "It was never designed for floods.",
                "How do you fix it?",
            ]
        )
    ]
    frames = [dict(level=0.2, faces=[], motion=5, cut=False)] * 16
    top = rank(frames, cues, 16, ClipOptions(length=10).model_dump())[0]
    assert top["start"] == 0 and 8 <= top["end"] <= 12


def test_hindi_boundaries():
    samples = np.ones(35 * 16000, dtype=np.float32)
    samples[14 * 16000 : 15 * 16000] = 0
    parts = list(chunks(samples))
    assert 14 < parts[1][0] < 15
    assert sum(len(x) for _, x in parts) == len(samples)
    assert timed_lines(samples[14 * 16000 : 15 * 16000], "अरे", 0) == []
    rows = timed_lines(samples[: 16000 * 5], "कल वो घर गया। क्या आपने उसे देखा?", 12)
    assert len(rows) == 2 and usable_cues(rows) == rows
    assert rows[0]["end"] == rows[1]["start"]
    assert rows[0]["start"] == 12 and rows[-1]["end"] == 17
    assert all(len(c["words"]) == len(c["text"].split()) for c in rows)


def test_switch_requires_sustained_motion():
    assert decisions([(1, 0.5, [5, 5], [20, 80])] * 8) == []
    assert switches([(0, 20), (1, 80), (1.5, 20), (2, 80), (2.5, 81)], 0) == (
        20,
        [dict(time=2, x=80)],
    )


def test_safe_animated_captions():
    edit = Edit(
        captions="word",
        motion="pop",
        headline="A\nDialogue: {\\pos(2,3)}",
        start=4,
        end=8,
        cues=[dict(start=4, end=7, text="one two three", words=[4, 4.45, 6.2])],
    )
    ass = overlays(edit.model_dump(), 1080, 1920)
    assert ass.count("\nDialogue:") == 4 and "\\pos" not in ass
    assert "0:00:00.45,0:00:02.20" in ass and "\\fscx115" in ass
    assert "0:00:03.00,Title" in ass


def test_local_review_stays_within_source(monkeypatch, tmp_path):
    from types import SimpleNamespace

    monkeypatch.setattr(editorial, "DATA", tmp_path)
    monkeypatch.setattr(editorial, "EDITOR", SimpleNamespace(ready=lambda: True, revision="test"))
    calls = []

    def generate(data):
        calls.append(json.loads(data))
        return '{"best":[2],"weak":[1]}'

    monkeypatch.setattr(editorial, "generate", generate)
    rows = [dict(start=t, end=t + 1, passage=str(t), score=75, reason="") for t in (1, 3)]
    cues = [dict(start=t, end=t + 1, text=str(t)) for t in range(6)]
    for _ in range(2):
        picks = [r.copy() for r in rows]
        editorial.review(picks, cues, "Topic")
        assert picks[1]["score"] > picks[0]["score"]
        assert [p["start"] for p in picks] == [1, 3]
    assert len(calls) == 1 and calls[0]["excerpts"][0]["before"] == "0"
    assert calls[0]["excerpts"][1]["after"] == "4"
    for bad in ["invalid", '{"best":[2,2],"weak":[]}', '{"best":[4],"weak":[1]}']:
        with pytest.raises(ValueError):
            editorial.parse(bad, 2)


def test_hindi_without_punctuation_and_repeated_excerpts():
    from app.modules.clipping.services import repeated_story, sentence_end

    assert sentence_end("फिल्म की शूटिंग हो रही है")
    assert not sentence_end("शूटिंग के बाद")
    seen = []
    text = "The audience wants a story with an ending and a point."
    assert not repeated_story(text, seen)
    assert repeated_story(text.upper(), seen)
