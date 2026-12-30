"""Names stars like :class:`StarNamer`, but small enough for a BrainChip AKD1500.

The large network lets the spots of an image talk to each other, and has an output for each of 8,192
stars. A chip has room for one large dense layer, so this one sees each spot once, by its distances
to all the others, and the pattern of its spikes is a code. Every star has its own code, a row of a
Hadamard matrix, which is fixed and never trained. The flight computer needs no table to find the
star whose code fits best: a fast Hadamard transform compares the spikes with all codes at once.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import torch
from torch import Tensor, nn
from torch.nn import functional as nnf

from cubesat_adcs.algorithms.neural.spiking_tracker import IFLayer
from cubesat_adcs.algorithms.neural.star_namer import BINS, Pairs, StarNamer

EVENTS = 4  # spikes that arrive for every other spot, shared between neighbouring synapses
MERGE = 4  # fine bins for distance that share a synapse, together 0.15 degrees
REACH = 600  # fine bins in use, up to 22 degrees


def hadamard(rows: int, columns: int) -> Tensor:
    """The first ``rows`` rows and some columns, mixed, of a Hadamard matrix. Ones and minus ones."""
    size = 2 ** math.ceil(math.log2(max(rows, columns)))
    at = torch.randperm(size, generator=torch.Generator().manual_seed(size))[:columns]
    both, odd = torch.arange(rows)[:, None] & at, torch.zeros(rows, columns, dtype=torch.long)
    while both.any():
        odd, both = odd ^ (both & 1), both >> 1
    return 1.0 - 2.0 * odd


class StarCoder(nn.Module):
    """Spots [B, K] to scores [spots, names + 1] for all spots found, like :class:`StarNamer`.

    ``width`` neurons with 4-bit weights, whose spikes leave the chip.
    """

    GUESSES, TOP = 8, 64  # more names for every spot than the large network needs

    def __init__(self, names: int = 2048, width: int = 3090):
        super().__init__()
        self.settings = {"names": names, "width": width, "net": "coder"}
        self.names = names
        self.first = IFLayer(3 * REACH // MERGE, width, 0)
        # What the flight computer does to the number of spikes of each neuron.
        self.even = nn.BatchNorm1d(width, affine=False)
        self.gain = nn.Parameter(torch.ones(width))
        self.offset = nn.Parameter(torch.zeros(width))
        self.sharp = nn.Parameter(torch.tensor(1.0))
        self.register_buffer("codes", hadamard(names, width), persistent=False)

    @property
    def weights(self) -> int:
        return self.first.weight.numel()

    def events(self, seen: Tensor, light: Tensor, found: Tensor) -> Tensor:
        """The input of the chip for every spot, whole numbers from 0 to 15."""
        fine = StarNamer.around(None, light, Pairs(seen, found)).unflatten(1, (3, BINS))
        x = fine[..., :REACH].unflatten(-1, (-1, MERGE)).sum(-1).flatten(1)
        return (EVENTS * x).round().clamp(0, 15)

    def forward(self, seen: Tensor, light: Tensor, found: Tensor) -> Tensor:
        return self.solve(self.events(seen, light, found))

    def solve(self, x: Tensor) -> Tensor:
        s = self.first(x)[..., 0, 0]
        self.fired = [s.detach()]
        y = self.even(s.float()) * self.gain + self.offset
        fit = y @ self.codes.mT * (self.sharp.exp() / math.sqrt(self.codes.shape[1]))
        # It never says "no star". What is none agrees with no other name.
        return nnf.pad(fit, (0, 1), value=-100.0)

    def fix_thresholds(self) -> None:
        self.first.fixed = True

    @torch.no_grad()
    def save_for_chip(self, path: str | Path, x: Tensor) -> None:
        """Whole numbers for ``deploy/akd1500.py``, with the spikes for the events ``x``."""
        self.eval().solve(x)
        spread = (self.even.running_var + self.even.eps).sqrt()
        out = {f"{k}_0": v for k, v in self.first.chip().items()} | {
            "dense": True, "layers": 1, "most": 15, "fires": True, "inputs": x.to(torch.uint8),
            "spikes_0": self.fired[0].to(torch.int32), "scale": self.gain / spread,
            "offset": self.offset - self.gain * self.even.running_mean / spread,
        }  # fmt: skip
        arrays = {k: v.cpu().numpy() if isinstance(v, Tensor) else v for k, v in out.items()}
        np.savez_compressed(path, **arrays)
