import subprocess

import imageio_ffmpeg
import pytest

from app.modules.audio import public as audio
from app.modules.clipping.narrative import play_evidence
from app.modules.clipping.quality import shot_centers
from app.modules.editor.schemas import Edit
from app.modules.media import public as media
from app.modules.media.links import credited_music
from app.modules.media.sound import health, verify_recovery
from app.modules.rendering import public as rendering
from app.modules.transcription.corrections import fix_lines
from app.modules.transcription.roman import romanize


def recording(path, sound=None, scene="testsrc2"):
    inputs = ["-f", "lavfi", "-i", sound, "-c:a", "aac"] if sound else []
    subprocess.run(
        [
            imageio_ffmpeg.get_ffmpeg_exe(),
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            scene + "=size=640x360:rate=24:duration=4",
            *inputs,
            "-t",
            "4",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            path,
        ],
        check=True,
    )
    return path


def test_confirm_same_video_and_audible_track(tmp_path):
    picture = recording(tmp_path / "picture.mp4")
    muted = recording(tmp_path / "muted.mp4", "anullsrc")
    sound = recording(tmp_path / "sound.mp4", "sine=frequency=440")
    assert health(picture, media.probe(picture)) == "missing"
    assert health(muted, media.probe(muted)) == "silent"
    verify_recovery(picture, sound)
    with pytest.raises(ValueError, match="No usable"):
        verify_recovery(picture, muted)
    with pytest.raises(ValueError, match="frames"):
        verify_recovery(recording(tmp_path / "different.mp4", scene="color"), sound)


@pytest.mark.parametrize("sound,layout", [(None, "fill"), ("sine=frequency=440", "slides")])
def test_score_survives_cut_with_or_without_dialogue(tmp_path, monkeypatch, sound, layout):
    monkeypatch.setattr(audio, "ROOT", tmp_path / "library")
    monkeypatch.setattr(media, "DATA", tmp_path)
    monkeypatch.setattr(rendering, "DATA", tmp_path)
    source = recording(tmp_path / "in.mp4", sound)
    edit = Edit(
        start=0,
        end=4,
        layout=layout,
        bed="bach-keys",
        duck=True,
        denoise=True,
        master=True,
        sweep=True,
        cuts=[dict(start=1, end=2, reason="pause")],
    ).model_dump()
    info = media.probe(source)
    result = rendering.render(source, info, edit, tmp_path, preview=True)
    rendering.validate(result, info, edit)
    path = tmp_path / result["video"]
    assert result["duration"] == 3
    assert health(path, media.probe(path)) == "audible"


def test_music_credit_and_event_evidence():
    assert credited_music({"description": "Interview\nMusic by a guest"})
    assert not credited_music({"description": "An interview about music in games."})
    candidate = dict(impact=True, observation="The player walks past red flowers.")
    assert play_evidence(candidate | dict(peakSubject="HOSTILE")) < 0
    assert play_evidence(candidate | dict(peakSubject="MENU")) < 0
    assert (
        play_evidence(dict(impact=True, observation="A monster attacks.", peakSubject="HOSTILE"))
        > 0
    )


def test_stable_subjects_only():
    def frames(xs):
        return [{"faces": x} for x in xs]

    times = [3, 4, 5, 6, 7, 8]
    assert shot_centers(frames([[0.2], [0.2], [0.7], [0.2], [0.8], [0.8]]), times) == (
        20,
        [dict(time=7, x=80)],
    )
    assert shot_centers(frames([[0.2, 0.8]] * 6), times) is None


def test_ambiguous_hint_and_hinglish():
    cue = dict(text="मुंब�", start=1, end=2)
    assert fix_lines([cue], "मुंबई,मुंबा")[0]["text"] == cue["text"]
    assert fix_lines([cue], "मुंबई")[0]["text"] == "मुंबई"
    mixed = dict(text="गेम कहां है", start=1, end=2)
    line = fix_lines([mixed], "")[0]
    assert line["text"] == "गेम कहाँ है?"
    assert romanize([line])[0]["text"].startswith("game ")
    assert mixed["text"] == "गेम कहां है"


def test_hindi_sustained_pause_without_lost_samples():
    import numpy as np

    from app.modules.transcription.hindi import RATE, utterances

    samples = np.ones(15 * RATE, dtype=np.float32)
    samples[3 * RATE : 3 * RATE + 1600] = 0
    samples[7 * RATE : 8 * RATE] = 0
    parts = list(utterances(samples))
    assert len(parts) == 2 and parts[1][0] == 7.5
    np.testing.assert_array_equal(np.concatenate([x for _, x in parts]), samples)
