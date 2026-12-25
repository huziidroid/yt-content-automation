"""One-time conversion. The studio only needs ONNX Runtime at inference time."""

import hashlib
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import torch

REVISION = "ed38c232de5efe0261dbd68627c0ade7cdfe14eb"
BASE = f"https://raw.githubusercontent.com/Junhua-Liao/Light-ASD/{REVISION}"
FILES = {
    "model/Classifier.py": "21fdebc3c08ee3a386111719035f06461b29548b9b900eff3e17e4083f4377f8",
    "model/Encoder.py": "c4a85b8aa5eaab428f79836c5d9511a01ac45bfeb6dccc75e06c1e9eff25520c",
    "model/Model.py": "6094bfaab7d5a701e1580ee6ec89c7cfea2baacf62b3ceafff5558f31dd3fc8d",
    "weight/finetuning_TalkSet.model": "efc375833887eefa9d209dc92810e18519b04c3c73ea35a549f2a7f40b7d94d5",
}


def convert(folder, output):
    for name, digest in FILES.items():
        path = folder / name
        path.parent.mkdir(exist_ok=True)
        subprocess.run(["curl", "-fsSL", "--retry", "3", f"{BASE}/{name}", "-o", path], check=True)
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f"Invalid Light-ASD download {name}")
    sys.path.insert(0, str(folder))
    from model.Model import ASD_Model

    class Network(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.model = ASD_Model()
            self.lossAV = torch.nn.Module()
            self.lossAV.FC = torch.nn.Linear(128, 2)

        def forward(self, audio, video):
            av, _ = self.model(audio, video)
            return self.lossAV.FC(av)[:, 1]

    model = Network().eval()
    weights = torch.load(
        folder / "weight/finetuning_TalkSet.model", map_location="cpu", weights_only=True
    )
    model.load_state_dict({k: weights[k] for k in model.state_dict()})
    # PyTorch accepts unbatched 3-D pooling on the 4-D audio tensor.
    # Express its two spatial axes explicitly for portable ONNX inference.
    inputs = (torch.randn(1, 200, 13), torch.rand(1, 50, 112, 112) * 255)
    with torch.no_grad():
        expected = model(*inputs)
        for name in ("pool1", "pool2"):
            setattr(model.model.audioEncoder, name, torch.nn.MaxPool2d((1, 3), (1, 2), (0, 1)))
        torch.testing.assert_close(model(*inputs), expected)

    target = folder / "speaker.onnx"
    torch.onnx.export(
        model,
        inputs,
        target,
        input_names=["audio", "video"],
        output_names=["logits"],
        opset_version=17,
        dynamo=False,
    )
    import numpy as np
    import onnxruntime as ort

    session = ort.InferenceSession(str(target), providers=["CPUExecutionProvider"])
    result = session.run(None, {"audio": inputs[0].numpy(), "video": inputs[1].numpy()})[0]
    np.testing.assert_allclose(result, expected.numpy(), atol=1e-4, rtol=1e-4)
    os.replace(target, output)


if __name__ == "__main__":
    root = Path(
        os.getenv("STUDIO_MODELS", "~/Library/Application Support/ReelStudio/models")
    ).expanduser()
    root.mkdir(parents=True, exist_ok=True)
    output = root / "light-asd-v1.onnx"
    if not output.exists() or "--force" in sys.argv:
        with TemporaryDirectory(dir=root) as tmp:
            convert(Path(tmp), output)
