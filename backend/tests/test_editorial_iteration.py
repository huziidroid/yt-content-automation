from datetime import date

import httpx
import numpy as np
import pytest

from app.modules.captions.public import overlays
from app.modules.clipping import analytics, context
from app.modules.clipping.hooks import compare
from app.modules.clipping.services import rank
from app.modules.editor.schemas import Edit
from app.modules.reframing.active import identify
from app.modules.transcription.corrections import fix_lines


def test_compare_only_first_three_seconds():
    late = dict(
        start=3, end=9, text="A calm start with a late question?", words=[3, 3.5, 4, 4.5, 5, 6, 7]
    )
    first = dict(start=0, end=3, text="How did we survive?")
    moment = dict(
        start=0,
        story=dict(
            opening=first["text"],
            kind="Question & answer",
            alternatives=[dict(start=3, text=late["text"])],
        ),
    )
    compare(moment, [dict(motion=10, level=0.05)] * 10, [first, late])
    assert moment["story"]["recommendedStart"] == 0
    assert "?" not in moment["story"]["comparison"][1]["text"]
    assert moment["story"]["alternatives"] == [dict(start=3, text=late["text"])]


def test_search_unlabeled_frames_before_final_selection(monkeypatch):
    frames = [dict(motion=22, cut=False, level=0, faces=[]) for _ in range(60)]

    def describe(rows):
        assert len(rows) > 1
        for i, row in enumerate(rows):
            row["observation"] = "skating" if i == 1 else "dancing"

    monkeypatch.setattr(
        context,
        "vectors",
        lambda texts: np.array([[1.0, 0.0] if t == "skating" else [0.0, 1.0] for t in texts]),
    )
    rows = rank(
        frames,
        [],
        60,
        dict(genre="Demonstration", length=10, limit=1, prompt="skating", semantic=True),
        describe,
    )
    assert len(rows) == 1 and rows[0]["observation"] == "skating"


def test_speaker_abstains_on_crosstalk():
    assert not list(identify(np.ones((2, 50)), [30, 70], 0))
    assert not list(identify(np.zeros((2, 50)), [30, 70], 0))
    logits = np.array([[-1] * 25 + [1] * 25, [1] * 25 + [-1] * 25])
    assert [x for _, x in identify(logits, [30, 70], 0)] == [70, 70, 30, 30]


def test_bilingual_alias_at_line_break():
    cues = [
        dict(start=0, end=1, text="मेरा नाम रेमो", words=[0, 0.2, 0.5]),
        dict(start=1, end=2, text="डिसूजा है", words=[1, 1.5]),
    ]
    corrected = fix_lines(cues, "रेमो डिसूजा=Remo D'Souza")
    assert corrected[0]["text"] == "मेरा नाम Remo D'Souza है।"
    assert corrected[0]["words"] == [0, 0.2, 0.5, 1, 1.5]
    assert cues[0]["text"].endswith("रेमो")
    cues[1]["start"] = 1.5
    assert len(fix_lines(cues, "रेमो डिसूजा=Remo")) == 2


@pytest.mark.parametrize("motion,token", [("reveal", r"\alpha"), ("pulse", r"\fscx92")])
def test_caption_animation(motion, token):
    edit = Edit(
        start=0,
        end=3,
        captions="word",
        theme="spotlight",
        motion=motion,
        cues=[dict(start=0, end=3, text="Start then finish")],
    )
    result = overlays(edit.model_dump(), 1080, 1920)
    lines = [line for line in result.splitlines() if line.startswith("Dialogue")]
    assert len(lines) == 3 and token in lines[0] and "then" not in lines[0]


def test_channel_report_is_read_only_and_matches_video():
    def reply(req):
        assert req.method == "GET" and req.url.params["ids"] == "channel==MINE"
        assert req.url.params["startDate"] == "2026-12-01"
        assert req.url.params["endDate"] == "2026-12-28"
        return httpx.Response(
            200,
            json={
                "columnHeaders": [{"name": v} for v in ["video", "averageViewPercentage", "views"]],
                "rows": [["matching", 118.7, 590], ["other", 98, 50], ["none", 0, 0]],
            },
        )

    with httpx.Client(transport=httpx.MockTransport(reply)) as api:
        assert analytics.report(api, ["matching", "none"], date(2026, 12, 29)) == {
            "matching": (590, 118.7)
        }
