"""Pinned Apple Silicon models. Install explicitly, load only from local storage."""

import platform
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .install import MODEL, verified


@dataclass(frozen=True)
class Bundle:
    folder: Path
    name: str
    revision: str
    size: int
    digest: str
    files: tuple[str, ...]

    @property
    def weights(self):
        return self.folder / "model.safetensors"

    def ready(self):
        return (
            self.weights.is_file()
            and self.weights.stat().st_size == self.size
            and all((self.folder / f).is_file() for f in self.files)
        )

    def install(self):
        self.folder.mkdir(parents=True, exist_ok=True)
        for file in (*self.files, "model.safetensors"):
            target = self.folder / file
            if target.is_file() and (target != self.weights or verified(target, self.digest)):
                continue
            temp = target.with_suffix(target.suffix + ".download")
            url = f"https://huggingface.co/mlx-community/{self.name}/resolve/{self.revision}/{file}"
            subprocess.run(
                [
                    "curl",
                    "-fL",
                    "--continue-at",
                    "-",
                    "--retry-all-errors",
                    "--retry",
                    "3",
                    url,
                    "-o",
                    temp,
                ],
                check=True,
            )
            if target == self.weights and not verified(temp, self.digest):
                temp.unlink()
                raise ValueError(f"Invalid model weights for {self.name}. Retry setup.")
            temp.replace(target)


COMMON = (
    "config.json",
    "generation_config.json",
    "model.safetensors.index.json",
    "merges.txt",
    "tokenizer_config.json",
    "vocab.json",
)
EDITOR = Bundle(
    MODEL.parent / "qwen3-4b",
    "Qwen3-4B-Instruct-2507-4bit",
    "50d427756c6b1b2fe0c0a10f67fbda1fc8e82c1b",
    2263022417,
    "2a73c6c248601ab904e035548abd8e6abb65ea27dcb5f342fb0a8910eb44173f",
    COMMON
    + ("added_tokens.json", "chat_template.jinja", "special_tokens_map.json", "tokenizer.json"),
)
HINDI = Bundle(
    MODEL.parent / "qwen3-asr",
    "Qwen3-ASR-1.7B-4bit",
    "78a389c776a5483b2d0d4ea5494e11012e0d6159",
    1603081617,
    "9848eaf7a5c1589c671b35035ac27b72e248dd0c604eacae547e7e403d29db45",
    COMMON + ("chat_template.json", "preprocessor_config.json"),
)

VISION = Bundle(
    MODEL.parent / "smolvlm-500m",
    "SmolVLM-500M-Instruct-4bit",
    "462811eef5e83cee4df69ef545b31cd6adf0cc50",
    286702361,
    "dea08aa75517a86d4dbb3b3b4e25126b191bebb8dc265ebfd6d21a4927616f5e",
    tuple(f for f in COMMON if f != "generation_config.json")
    + (
        "added_tokens.json",
        "chat_template.json",
        "preprocessor_config.json",
        "processor_config.json",
        "special_tokens_map.json",
        "tokenizer.json",
    ),
)

STUDIO_VISION = Bundle(
    MODEL.parent / "qwen3-vl-2b",
    "Qwen3-VL-2B-Instruct-4bit",
    "9c4f5209e57b31f4b9dfba735de3fb983739c9cc",
    1782040921,
    "4750d95a2162829e127a94e83ac350d498d02070aab216c4687da48804a06ffb",
    COMMON
    + (
        "added_tokens.json",
        "chat_template.jinja",
        "chat_template.json",
        "preprocessor_config.json",
        "special_tokens_map.json",
        "tokenizer.json",
        "video_preprocessor_config.json",
    ),
)

if __name__ == "__main__" and platform.system() == "Darwin" and platform.machine() == "arm64":
    for bundle in (EDITOR, HINDI, VISION):
        print("Checking", bundle.name, flush=True)
        bundle.install()
