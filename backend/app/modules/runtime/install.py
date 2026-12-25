"""Install only on an explicit setup command. The worker never fetches a model."""

import hashlib
import os
import subprocess
from pathlib import Path

MODEL = (
    Path(
        os.environ.get("STUDIO_MODELS", "~/Library/Application Support/ReelStudio/models")
    ).expanduser()
    / "ggml-small-q5_1.bin"
)
SHA = "ae85e4a935d7a567bd102fe55afc16bb595bdb618e11b2fc7591bc08120411bb"


TURBO = MODEL.parent / "ggml-large-v3-turbo-q5_0.bin"
TURBO_SHA = "394221709cd5ad1f40c46e6031ca61bce88931e6e088c188294c6d5a55ffa7e2"
EMBED = MODEL.parent / "model_quantized.onnx"
TOKENIZER = MODEL.parent / "tokenizer.json"
FACE = MODEL.parent / "yunet.onnx"
MESH = MODEL.parent / "face_mesh.onnx"
MESH_SHA = "3ca77cf59c18e4da0eccb46695bf604683fa564253e3385892981a5c274fb10f"


def ready():
    return MODEL.is_file() and MODEL.stat().st_size == 190085487


def verified(path, digest=SHA):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest() == digest


if __name__ == "__main__":
    if not ready() or not verified(MODEL):
        MODEL.parent.mkdir(parents=True, exist_ok=True)
        temp = MODEL.with_suffix(".download")
        subprocess.run(
            [
                "curl",
                "-fL",
                "--retry",
                "3",
                "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/" + MODEL.name,
                "-o",
                temp,
            ],
            check=True,
        )
        if not verified(temp):
            raise ValueError("Incomplete Whisper model")
        temp.replace(MODEL)
    print(MODEL)

    if not FACE.exists():
        subprocess.run(
            [
                "curl",
                "-fL",
                "--retry",
                "3",
                "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
                "-o",
                FACE.with_suffix(".download"),
            ],
            check=True,
        )
        if (
            hashlib.sha256(FACE.with_suffix(".download").read_bytes()).hexdigest()
            != "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"
        ):
            raise ValueError("Incomplete face model")
        FACE.with_suffix(".download").replace(FACE)

    if not MESH.exists() or not verified(MESH, MESH_SHA):
        temp = MESH.with_suffix(".download")
        subprocess.run(
            [
                "curl",
                "-fL",
                "--retry",
                "3",
                "https://github.com/yakhyo/mediapipe-face-mesh-onnx/releases/download/weights/face_mesh_Nx3x192x192.onnx",
                "-o",
                temp,
            ],
            check=True,
        )
        if not verified(temp, MESH_SHA):
            raise ValueError("Incomplete face mesh")
        temp.replace(MESH)

    for path, repo, digest in [
        (TURBO, "ggerganov/whisper.cpp/resolve/main/", TURBO_SHA),
        (
            EMBED,
            "Xenova/paraphrase-multilingual-MiniLM-L12-v2/resolve/main/onnx/",
            "66fc00f5f29afcaff34092e1bdd20008ca3918265a82fb9695a551e510cc4ebc",
        ),
        (
            TOKENIZER,
            "Xenova/paraphrase-multilingual-MiniLM-L12-v2/resolve/main/",
            "b60b6b43406a48bf3638526314f3d232d97058bc93472ff2de930d43686fa441",
        ),
    ]:
        if path.exists() and verified(path, digest):
            continue
        temp = path.with_suffix(".download")
        subprocess.run(
            [
                "curl",
                "-fL",
                "--retry",
                "3",
                "https://huggingface.co/" + repo + path.name,
                "-o",
                temp,
            ],
            check=True,
        )
        if not verified(temp, digest):
            raise ValueError("Incomplete model: " + path.name)
        temp.replace(path)
