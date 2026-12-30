"""Names stars like :class:`StarNamer`, but small enough for a BrainChip AKD1500.

The large network lets the spots of an image talk to each other, and has an output for each of 8,192
stars. A chip has room for one large dense layer and a small one, so this one sees each spot once,
by its distances to all the others. It answers with a short code, and every star has its own code,
drawn at random once and for all. The flight computer looks up which star's code fits best. One spot
is often named wrongly, but a few right names that agree are enough for the attitude.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import torch
from torch import Tensor, nn
from torch.nn import functional as nnf

from cubesat_adcs.algorithms.neural.spiking_tracker import IFLayer, _whole
from cubesat_adcs.algorithms.neural.star_namer import BINS, Pairs, StarNamer
from cubesat_adcs.algorithms.neural.trust import SECOND

EVENTS = 4  # spikes that arrive for every other spot, shared between the two nearest synapses


class StarCoder(nn.Module):
    """Spots [B, K] to scores [spots, names + 1] for all spots found, like :class:`StarNamer`.

    ``width`` neurons that fire, and ``code`` outputs that do not. All weights have 4 bits.
    """

    around = StarNamer.around

    def __init__(self, names: int = 8192, width: int = 550, code: int = 96):
        super().__init__()
        if width * code > SECOND:
            raise ValueError(f"the second layer has more than {SECOND:,} weights")
        self.settings = {"names": names, "width": width, "code": code, "net": "coder"}
        self.names = names
        self.first = IFLayer(3 * BINS, width, 0)
        self.readout = nn.Parameter(torch.randn(code, width) / math.sqrt(width))
        self.offset = nn.Parameter(torch.zeros(code))
        self.sharp = nn.Parameter(torch.tensor(1.0))
        self.nothing = nn.Parameter(torch.tensor(0.0))  # the score of "no star"
        g = torch.Generator().manual_seed(8192)
        codes = torch.randint(0, 2, (names, code), generator=g).float() * 2 - 1
        self.register_buffer("codes", codes, persistent=False)

    @property
    def weights(self) -> int:
        return self.first.weight.numel() + self.readout.numel()

    def events(self, seen: Tensor, light: Tensor, found: Tensor) -> Tensor:
        """The input of the chip for every spot, whole numbers from 0 to 15."""
        return (EVENTS * self.around(light, Pairs(seen, found))).round().clamp(0, 15)

    def forward(self, seen: Tensor, light: Tensor, found: Tensor) -> Tensor:
        return self.solve(self.events(seen, light, found))

    def solve(self, x: Tensor) -> Tensor:
        s = self.first(x)[..., 0, 0]
        self.fired = [s.detach()]
        whole, unit = _whole(self.readout, 7)
        self.potential = nnf.linear(s, whole.to(s.dtype))
        y = self.potential.float() * unit * 0.18 + self.offset
        fit = y @ self.codes.mT * (self.sharp.exp() / math.sqrt(self.codes.shape[1]))
        return torch.cat([fit, self.nothing.expand(len(y), 1) * 10], -1)

    def fix_thresholds(self) -> None:
        self.first.fixed = True

    @torch.no_grad()
    def save_for_chip(self, path: str | Path, x: Tensor) -> None:
        """Whole numbers for ``deploy/akd1500.py``, with the spikes for the events ``x``."""
        self.eval().solve(x)
        chip = {f"{k}_0": v for k, v in self.first.chip().items()}
        whole, unit = _whole(self.readout, 7)
        out = chip | {
            "dense": True, "layers": 2, "most": 15, "inputs": x.to(torch.uint8),
            "weights_1": whole.to(torch.int32), "spikes_0": self.fired[0].to(torch.int32),
            "spikes_1": self.potential.to(torch.int32), "scale": unit * 0.18, "offset": self.offset,
        }  # fmt: skip
        arrays = {k: v.cpu().numpy() if isinstance(v, Tensor) else v for k, v in out.items()}
        np.savez_compressed(path, **arrays)
