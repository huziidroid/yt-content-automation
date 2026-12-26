import pytest

from app.modules.audio import public as audio
from app.modules.clipping.hooks import compare
from app.modules.clipping.narrative import play_evidence
from app.modules.clipping.vision import aftermath
from app.modules.editor.schemas import Edit
from app.modules.media.services import opening_span
from app.modules.reframing.public import crop_center, framing
from app.modules.transcription.corrections import fix_lines


def test_followup_is_distinct_or_abstains():
    assert aftermath(10, 12) == ()
    assert aftermath(10, 21) == (15, 17, 19)
    short = aftermath(10, 14)
    assert 10.5 < short[0] < short[1] < short[2] < 14
    candidate = dict(impact=True, observation="The creature hits the shield", peakSubject="HOSTILE")
    assert play_evidence(candidate | dict(outcome="IMPACT")) > 0
    for label in ("ROUTINE", "MENU"):
        assert play_evidence(candidate | dict(outcome=label)) < 0


def test_openings_keep_reaction_and_cuts():
    candidate = dict(start=4, end=20, peak=8, genre="Gaming", outcome="IMPACT")
    compare(candidate, [dict(motion=17, level=0)] * 20, [])
    story = candidate["story"]
    assert [o["start"] for o in story["comparison"]] == [4, 6, 7.4]
    assert story["recommendedStart"] == 6
    edit = dict(start=3, end=18, cuts=[dict(start=4, end=6), dict(start=8, end=10)])
    end, cuts = opening_span(edit, 3.5)
    assert end == 10.5 and cuts == edit["cuts"]
    assert opening_span(edit, 4.2) is None
    assert opening_span(edit, 10) == (13, [])


def test_pan_only_for_continuous_motion():
    frames = [dict(faces=[x], cut=i == 3) for i, x in enumerate([0.32, 0.45, 0.46, 0.69])]
    layout, x, _, focus = framing(frames, "Interview")
    assert layout == "fill" and focus[0]["glide"] and not focus[1].get("glide")
    expr = crop_center(Edit(start=0, end=4, x=x, focus=focus).model_dump())
    assert "clip(" in expr and "gte(" in expr


@pytest.mark.parametrize("key", ["grieg", "beethoven"])
def test_public_scores_have_provenance(key, tmp_path, monkeypatch):
    monkeypatch.setattr(audio, "ROOT", tmp_path)
    assert audio.track(Edit(start=0, end=4, bed=key).bed).stat().st_size > 44000
    source, year = audio.SOURCES[key]
    assert source.startswith("https://imslp.org/") and year < 1900


def test_hindi_mixed_numbers_remain_intact():
    text = "मैं यहां 2.5 घंटे रुकूँगा."
    cue = fix_lines([dict(start=0, end=4, text=text)], "")[0]
    assert cue["text"] == "मैं यहाँ 2.5 घंटे रुकूँगा।"
    assert cue["original"] == text


def test_export_review_does_not_count_removed_words(monkeypatch):
    from app.modules.rendering import review

    monkeypatch.setattr(review, "ffmpeg", lambda *args, **kwargs: bytes(90 * 160 * 10))
    monkeypatch.setattr(review, "health", lambda *_: "silent")
    edit = dict(
        start=0,
        end=10,
        cuts=[dict(start=3, end=5)],
        captions="word",
        cues=[
            dict(start=3, end=3.2, text="This is cut"),
            dict(start=6, end=6.3, text="This is fast"),
        ],
    )
    report = review.inspect_export("ignored", dict(duration=8, audio="aac"), edit)
    assert report["fastCaptions"] == 1
    assert any("silent" in msg for msg in report["notes"])
    assert any("dark" in msg for msg in report["notes"])
