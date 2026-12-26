import numpy as np
import pytest
from pydantic import ValidationError

from app.modules.assets.public import Asset
from app.modules.clipping.hooks import opening_quote
from app.modules.clipping.narrative import opening_score, play_evidence
from app.modules.clipping.services import rank
from app.modules.editor.schemas import Edit
from app.modules.projects.api.v1.router import Change
from app.modules.projects.public import Project
from app.modules.transcription import public as speech


def test_quote_is_verbatim_and_never_crosses_cuts():
    lines = [
        dict(start=1, end=3, text="How did you"),
        dict(start=3, end=5, text="win the race?"),
        dict(start=6, end=8, text="We entered 23 races."),
    ]
    moment = dict(start=0, end=25)
    assert opening_quote(lines, moment) == "We entered 23 races."
    assert (
        opening_quote(lines, moment | dict(cuts=[dict(start=5, end=7)]))
        == "How did you win the race?"
    )
    assert not opening_quote(lines, moment | dict(end=4))
    for layout in ["slides", "stack", "stage", "reaction"]:
        assert not opening_quote(lines, moment | dict(layout=layout))
    assert not opening_quote([lines[0] | {"confidence": 0.2}, *lines[1:]], moment)
    assert not opening_quote(lines, moment | dict(start=5, end=6))


@pytest.mark.parametrize("kind", ["Gaming", "Challenge"])
def test_visual_candidates_retain_sparse_commentary(kind):
    frames = [dict(motion=18, cut=False, level=0, faces=[]) for _ in range(60)]
    cues = [dict(start=30, end=32, text="Here we go!")]
    rows = rank(frames, cues, 60, dict(quality="studio", genre=kind, length=49, limit=2))
    assert rows and all(r["start"] <= 30 and r["end"] >= 32 for r in rows)


def test_no_credit_for_flash_or_one_word_question():
    result = play_evidence(
        dict(
            observation="Combat near red flowers",
            peakSubject="HOSTILE",
            impact=True,
            outcome="IMPACT",
        )
    )
    assert result < 0
    assert opening_score("Where?", "Where?") < opening_score(
        "How did the escape work?", "How did the escape work? We waited until dark and ran."
    )


@pytest.mark.parametrize("origin", ["link_hash", "source", "library"])
def test_downloaded_source_requires_both_permissions(origin):
    p = Project(rights="Personal review")
    if origin != "library":
        setattr(p, origin, "recording")
    asset = Asset(downloaded=origin == "library", info={"audio": "aac"})
    assert p.export_issue(asset, dict(volume=0))
    p.rights = "Licensed for editing"
    assert p.export_issue(asset, dict(volume=75))
    assert not p.export_issue(asset, dict(volume=0))
    p.audio_cleared = True
    assert not p.export_issue(asset, dict(volume=75))
    p.rights = "unrecognized"
    assert p.export_issue(asset, dict(volume=75))
    with pytest.raises(ValidationError):
        Change(rights="unrecognized")


def test_local_upload_and_silent_licensed_recording():
    asset = Asset(info={"audio": None}, downloaded=False)
    p = Project(rights="Personal review")
    assert not p.export_issue(asset, {})
    p.link_hash = "source"
    p.rights = "Public domain"
    assert not p.export_issue(asset, {})
    assert Edit(start=0, end=1, layout="action").layout == "action"


@pytest.mark.parametrize("first,expected", [(0.59, "hi"), (0.9, "ur")])
def test_language_vote_and_cache(first, expected, tmp_path, monkeypatch):
    replies = iter([("ur", first), ("hi", 0.8), ("hi", 0.8)])

    class Detector:
        def auto_detect_language(self, _):
            lang, prob = next(replies)
            return (lang, prob), {"hi": 1 - prob, "ur": prob}

    monkeypatch.setattr(speech, "read_audio", lambda *_: np.ones(320000))
    monkeypatch.setattr(speech, "whisper_model", lambda _: Detector())
    assert speech.speech_language(None, tmp_path, 400) == expected
    monkeypatch.setattr(speech, "whisper_model", lambda _: pytest.fail("expected cache"))
    assert speech.speech_language(None, tmp_path, 400) == expected
