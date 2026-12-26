import shutil
import subprocess
from types import SimpleNamespace

import numpy as np
import pytest

from app.modules.captions.public import word_events
from app.modules.clipping import narrative, quality
from app.modules.clipping.services import rank
from app.modules.editor.schemas import Edit, Style
from app.modules.media import inspection, services
from app.modules.media import public as media
from app.modules.rendering import public as rendering
from app.modules.transcription.alignment import align


def cue(a, b, text):
    return dict(start=a, end=b, text=text)


def frames(n):
    return [dict(level=0.001, motion=5, faces=[], cut=False) for _ in range(n)]


def test_challenge_avoids_fixed_center_crop_on_a_crowd():
    for faces, expected in [([], "stage"), ([0.14, 0.82], "blur")]:
        scene = [dict(faces=faces, bands=[])] * 20
        moment = dict(start=0, end=20, genre="Challenge", layout="fit")
        quality.finish(
            moment, scene, dict(audio=False), dict(wide=True, ratio="9:16", quality="studio")
        )
        assert moment["layout"] == expected


def test_guest_column_keeps_both_faces_without_horizontal_switches():
    images = [dict(faces=[0.09, 0.13])] * 24
    assert quality.guest_column(images) == 11
    assert quality.guest_column([dict(faces=[0.2, 0.8])] * 24) is None


def test_impacts_need_contrast_with_nearby_play():
    from app.modules.analysis.public import picture_detail

    image = np.zeros((90, 160, 3), np.uint8)
    image[:, :80, 2] = 255
    red, _ = picture_detail(image)
    assert red == pytest.approx(0.5)
    game = [dict(red=red, motion=40) for _ in range(5)]
    assert not narrative.flash(game, 2)
    game[0]["red"] = game[4]["red"] = 0
    assert narrative.flash(game, 2)
    assert narrative.gameplay("Standing in a menu.") < narrative.gameplay("Fighting a monster.")
    match = frames(90)
    for i in (78, 81):
        match[i].update(red=red, motion=40)
    rows = rank(match, [], 90, dict(genre="Gaming", quality="studio", length=30))
    assert rows[0]["peak"] in (78, 81) and rows[0]["end"] == 90


def test_last_visible_caption_drives_review():
    edit = dict(start=0, end=6, cues=[cue(0, 3, "We won."), cue(3, 6, "But when")])
    assert inspection.unfinished(edit)
    edit["cuts"] = [dict(start=3, end=6)]
    assert not inspection.unfinished(edit)
    assert not inspection.unfinished(edit | dict(cues=[]))
    assert not inspection.unfinished(edit | dict(cues=[cue(0, 2, "जीत गए।")]))


def test_outcome_must_follow_the_setup():
    lines = [cue(0, 4, "How did you survive?"), cue(4, 10, "I finally solved the problem.")]
    assert narrative.evidence(lines, frames(10))[0] > narrative.evidence(lines[::-1], frames(10))[0]


def test_three_part_story_keeps_original_order():
    lines = [
        cue(0, 4, "How did you win the race?"),
        cue(4, 7, "This is sponsored by our sponsor."),
        cue(7, 26, "Try the new shoes."),
        cue(26, 28, "Welcome back."),
        cue(28, 32, "I was afraid of losing."),
        cue(32, 34, "Like and subscribe!"),
        cue(34, 40, "I finally reached the finish line."),
    ]
    group, cuts, stop = narrative.assemble(lines, 0, lines[:2], frames(40), 18)
    assert stop == 7 and [c["start"] for c in group] == [0, 28, 34]
    assert cuts == [dict(start=4, end=28, reason="story"), dict(start=32, end=34, reason="story")]
    images = frames(40)
    for f in images[4:28]:
        f.update(motion=55, faces=[0.2, 0.8], labels=["sponsor"])
    rows = rank(
        images, lines, 40, dict(length=18, quality="studio", genre="Podcast", storyMode=True)
    )
    assert "sponsor" not in rows[0]["subjects"] and not 4 <= rows[0]["peak"] < 28
    assert rows[0]["cuts"] == cuts and "sponsor" not in rows[0]["title"]
    lines[4] = cue(300, 304, "I finally won.")
    assert not narrative.assemble(lines, 0, lines[:2], frames(40), 18)[1]
    lines[4] = cue(28, 32, "I won.")
    lines[2]["text"] = "What about the second attempt?"
    assert not narrative.assemble(lines, 0, lines[:2], frames(40), 18)[1]


@pytest.mark.parametrize("faces", [[0.23, 0.7], []])
def test_preserve_tracking_on_sparse_or_multiple_detections(faces):
    images = [dict(faces=faces, cut=False)] * 15
    clip = dict(
        layout="fill",
        genre="Podcast",
        start=0,
        end=15,
        trackedSpeaker=True,
        focus=[dict(time=8, x=70)],
    )
    quality.finish(clip, images, dict(audio=True), dict(quality="studio", ratio="9:16", wide=True))
    assert clip["layout"] == "fill" and clip["focus"][0]["time"] == 8


def test_caption_waits_for_voice_and_keeps_measured_words():
    energy = np.r_[np.zeros(50), np.ones(50), np.zeros(32), np.ones(68)]
    line = align(cue(0, 2, "हेलो world"), energy, 0)
    assert line["words"][0] == 0.5
    event = next(word_events(dict(start=0, end=2, cues=[line])))
    assert event[0] == 0.5
    pause = np.r_[np.ones(25), np.zeros(350), np.ones(25)]
    assert align(cue(0, 4, "hello world"), pause, 0)["words"] == [0, 3.75]
    line = align(cue(0, 2, "hello world") | dict(words=[0.45, 1.25]), energy, 0)
    assert line["words"] == pytest.approx([0.5, 1.32])
    other = align(cue(0, 2, "hello world") | dict(words=[0.1, 1.9]), energy, 0)
    assert other["words"] == [0.1, 1.9]


def test_word_cache_follows_the_corrected_text(tmp_path, monkeypatch):
    from app.modules.transcription import alignment

    calls = []

    def audio(src, start, duration):
        calls.append(start)
        return np.ones(16000)

    monkeypatch.setattr(alignment, "DATA", tmp_path)
    monkeypatch.setattr(alignment, "read_audio", audio)
    for text in ["नमस्ते", "नमस्ते", "नमस्ते world"]:
        line = alignment.refine(tmp_path / "recording", [cue(0, 1, text)], 1)[0]
        assert line["text"] == text
    assert calls == [0, 0]


def test_receipt_restores_repaired_layout_and_invalidates_on_change(monkeypatch, tmp_path):
    calls = []

    def render(src, info, edit, target, preview):
        calls.append(edit["layout"])
        preview.write_text(edit["layout"])

    def inspect(path, edit, audio, vision):
        return {}, [], edit["layout"] == "fill"

    monkeypatch.setattr(services, "preview_clip", render)
    monkeypatch.setattr(services, "check_preview", lambda *args: None)
    preview = tmp_path / "preview-0.mp4"

    def attempt(x):
        moment = dict(layout="fill", outputSeconds=10, score=70)
        services.reviewed_preview(
            SimpleNamespace(inspect=inspect),
            None,
            {},
            dict(layout="fill", x=x),
            tmp_path,
            preview,
            moment,
            {},
        )
        assert preview.read_text() == moment["layout"] == "blur"
        assert moment["inspection"]["repair"]

    attempt(10)
    attempt(10)
    assert calls == ["fill", "blur"]
    attempt(20)
    assert len(calls) == 4


def test_reserve_only_fills_failed_slots(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(services, "source", lambda _: tmp_path)
    monkeypatch.setattr(services, "relative", str)

    def render(reviewer, src, info, edit, *args):
        calls.append(edit["start"])
        if edit["start"] == 0:
            raise ValueError("Blank preview")

    monkeypatch.setattr(services, "reviewed_preview", render)
    prior = {
        "rank": {"moments": [dict(start=i, end=i + 5) for i in (0, 6, 12)]},
        "transcript": {"cues": []},
    }
    result = services.process(
        "previews",
        SimpleNamespace(info={}),
        dict(limit=1, quality="studio", ratio="9:16"),
        prior,
        tmp_path,
        lambda _: None,
    )
    assert "Replaced" in result["drafts"][0]["inspection"]["repair"]
    assert calls == [0, 6] and result["skipped"] == 0 and len(result["drafts"]) == 1


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="FFmpeg required")
def test_zoom_with_early_cut_and_real_output_review(tmp_path, monkeypatch):
    monkeypatch.setattr(media, "DATA", tmp_path)
    monkeypatch.setattr(rendering, "DATA", tmp_path)
    src = tmp_path / "src.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=640x360:rate=24",
            "-t",
            "5",
            "-c:v",
            "libx264",
            str(src),
        ],
        check=True,
    )
    edit = Edit(
        start=0, end=5, layout="fill", pushIn=True, cuts=[dict(start=1, end=2, reason="story")]
    ).model_dump()
    assert Style.model_validate(edit).pushIn
    meta = media.probe(src)
    output = rendering.render(src, meta, edit, tmp_path, preview=True)
    preview = tmp_path / output["video"]
    services.check_preview(preview, 4, meta)
    report, notes, _ = inspection.Reviewer().inspect(preview, edit, False, False)
    assert report["frames"] == 8 and not notes
    monkeypatch.setattr(inspection, "ffmpeg", lambda *args, **kwargs: bytes(180 * 320 * 3))
    with pytest.raises(ValueError, match="no visible picture"):
        inspection.sample(preview, edit, False)
