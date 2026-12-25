import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.entrypoints.api.main import app
from app.modules.captions.public import subtitles
from app.modules.clipping.services import rank
from app.modules.editor.schemas import Edit
from app.modules.explore.services import canonical
from app.modules.media.public import probe
from app.modules.reframing.public import framing
from app.modules.rendering.public import render, validate


def test_trimmed_srt():
    e = Edit(
        start=8,
        end=10,
        cues=[dict(start=7, end=9, text="Start"), dict(start=9, end=14, text="Finish")],
    )
    assert (
        subtitles(e.model_dump())
        == "1\n00:00:00,000 --> 00:00:01,000\nStart\n\n2\n00:00:01,000 --> 00:00:02,000\nFinish\n"
    )


def test_edit_validation():
    with pytest.raises(ValueError):
        Edit(start=10, end=1)
    with pytest.raises(ValueError):
        Edit(start=1, end=10, cues=[dict(start=2, end=5, text="a"), dict(start=4, end=7, text="b")])
    with pytest.raises(ValueError):
        Edit(start=0, end=8, focus=[dict(time=2, x=120)])


def test_ranking():
    frames = [dict(cut=False, faces=[], level=0.04, motion=4)] * 180
    cues = [
        dict(start=i, end=i + 4, text=f"How did event {i} happen?", confidence=0.8)
        for i in range(0, 180, 5)
    ]
    results = rank(frames, cues, 180, dict(genre="Interview", length=20))
    assert len(results) == 3
    replay = [c | {"text": "How did this happen?"} for c in cues]
    assert len(rank(frames, replay, 180, dict(genre="Interview", length=20))) == 1
    results.sort(key=lambda row: row["start"])
    for a, b in zip(results, results[1:]):
        assert a["end"] <= b["start"]
    assert (
        rank(
            [dict(cut=False, faces=[], level=0, motion=0)] * 10,
            [],
            10,
            dict(genre="Sport", length=20),
        )
        == []
    )


def test_framing():
    assert framing([{"faces": [0.2, 0.8]}] * 12, "Podcast")[0] == "fit"
    assert framing([], "Sport")[0] == "fit"
    frames = [{"faces": [x], "cut": False} for x in (0.3, 0.31, 0.7, 0.72)]
    assert framing(frames, "Interview", 4)[3] == [dict(time=6, x=70)]


def test_source_and_local_privacy():
    assert (
        canonical("https://youtu.be/1EQ7PzTgEMY?t=2")
        == "https://www.youtube.com/watch?v=1EQ7PzTgEMY"
    )
    with pytest.raises(ValueError):
        canonical("https://example.org/watch?v=1EQ7PzTgEMY")
    client = TestClient(app)
    assert client.get("/media/..%2F..%2Fetc%2Fpasswd").status_code == 404
    assert (
        client.post("/api/v1/projects", headers={"Origin": "https://example.org"}).status_code
        == 403
    )


def test_bad_media(tmp_path):
    src = tmp_path / "broken.mp4"
    src.write_bytes(b"broken")
    with pytest.raises(ValueError):
        probe(src)


def test_silent_export_and_privacy(tmp_path, monkeypatch):
    import app.modules.media.public as media
    import app.modules.rendering.public as rendering

    monkeypatch.setattr(media, "DATA", tmp_path)
    monkeypatch.setattr(rendering, "DATA", tmp_path)
    src = tmp_path / "fixture.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=duration=2:size=340x180:rate=25",
            "-metadata",
            "comment=private-marker",
            "-metadata",
            "location=+48.1+011.5/",
            "-an",
            "-c:v",
            "libx264",
            src,
        ],
        check=True,
    )
    info = probe(src)
    edit = Edit(start=0.16, end=1.44, layout="fill", focus=[dict(time=0.6, x=25)]).model_dump()
    result = render(src, info, edit, tmp_path)
    assert validate(result, info, edit)["audio"] is None
    meta = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_format", "-show_streams", tmp_path / result["video"]]
    )
    assert b"private-marker" not in meta and b"TAG:location" not in meta
    with pytest.raises(ValueError):
        validate(result | {"duration": 1.8}, info, edit)


def test_stream_duration(monkeypatch):
    import json

    def fake(*args, **kwargs):
        streams = [
            dict(
                codec_type="video",
                disposition={},
                codec_name="h264",
                duration="2",
                width=640,
                height=360,
            ),
            dict(codec_type="audio", duration="10", codec_name="aac"),
        ]
        return subprocess.CompletedProcess(
            [], 0, stdout=json.dumps(dict(streams=streams, format={"duration": "10"}))
        )

    monkeypatch.setattr(subprocess, "run", fake)
    assert probe(Path("sample.mp4"))["duration"] == 2
