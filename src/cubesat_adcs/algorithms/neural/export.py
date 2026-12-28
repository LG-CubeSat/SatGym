"""Save trained networks as ONNX, to run without Python or PyTorch."""

from __future__ import annotations

from dataclasses import fields
from pathlib import Path

import torch
from torch import Tensor, nn

from cubesat_adcs.algorithms.neural.fusion import Evidence, FusionNet
from cubesat_adcs.algorithms.neural.tracker import StarNet
from cubesat_adcs.algorithms.neural.training import blank_evidence, load_fusion, load_tracker

PARTS = tuple(f.name for f in fields(Evidence))


class _Step(nn.Module):
    """One step of the filter with plain tensors for the evidence and the state."""

    def __init__(self, net: FusionNet):
        super().__init__()
        self.net = net

    def forward(self, *tensors: Tensor):
        evidence = Evidence(*tensors[: len(PARTS)])
        q, rate, log_sigma, started, state = self.net(evidence, tensors[len(PARTS) :])
        return (q, rate, log_sigma, started, *state)


def export_fusion(net: FusionNet, path: str | Path) -> Path:
    """One filter step for one spacecraft. Feed ``state_out_k`` back in as ``state_k``."""
    net = net.cpu().eval()
    e, state = blank_evidence(1, net.k), net.start(1)
    inputs = (*(getattr(e, k) for k in PARTS), *state)
    kept = [f"state_{i}" for i in range(len(state))]
    after = [f"state_out_{i}" for i in range(len(state))]
    names = ["q_BN", "omega_B", "log_sigma", "started"]
    return _export(_Step(net), inputs, path, [*PARTS, *kept], [*names, *after])


def export_tracker(net: StarNet, path: str | Path) -> Path:
    """Raw image [1, H, W] as float32 counts, to a 3 x 3 matrix and log of sigma."""
    s = net.settings
    image = torch.full((1, s["height"], s["width"]), s["black"], dtype=torch.float32)
    image[0, 100, 100:103] = 900.0
    return _export(net.cpu().eval(), (image,), path, ["image"], ["matrix", "log_sigma"])


def export(weights: str | Path, path: str | Path) -> Path:
    """Convert saved weights of either kind."""
    settings = torch.load(weights, map_location="cpu", weights_only=True)["settings"]
    if "cell" in settings:
        return export_fusion(load_fusion(weights), path)
    return export_tracker(load_tracker(weights), path)


def _export(net: nn.Module, inputs: tuple, path, names: list[str], results: list[str]) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    torch.onnx.export(
        net,
        inputs,
        str(path),
        input_names=names,
        output_names=results,
        dynamo=True,
        external_data=False,
        verbose=False,
    )
    return path
