"""Finds stars in a noisy image with integrate-and-fire neurons, on one BrainChip AKD1500.

The flight computer takes glow and stripes out of the image and cuts it into four tiles of 256 x 256
pixels. The network says for every pixel whether a star is centred there. It learned what hot
pixels, blinking pixels, radiation and noise look like, also next to a star. The flight
computer then measures the place of each star that it picked.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import torch
from torch import Tensor, nn
from torch.nn import functional as nnf

from cubesat_adcs.algorithms.determination.star_tracker import SpotFinder, Spots
from cubesat_adcs.algorithms.neural.spiking_tracker import (
    IFLayer,
    _fourth,
    _whole,
    bodies,
    flatten,
    per_pixel,
)

QUIET = 1.0  # counts; less noise than this is not worth telling apart
ZERO = 64  # what darkness is in the 8-bit image, so that noise can go both ways
# filters, kernel, stride
SHAPE = ((32, 5, 2), (64, 3, 2), (64, 3, 1), (64, 3, 1), (32, 1, 1))


class PixelReadout(nn.Module):
    """Neurons that never fire, one for each pixel of a cell. The flight computer scales their
    potentials, which are whole numbers."""

    def __init__(self, before: int, after: int, most: int):
        super().__init__()
        self.share = 3 / (most + 2)
        self.weight = nn.Parameter(0.3 * torch.randn(after, before, 1, 1) / math.sqrt(before))
        self.offset = nn.Parameter(torch.full((after,), -4.0))

    def forward(self, spikes: Tensor) -> Tensor:
        return nnf.conv2d(spikes, _whole(self.weight, 7)[0])

    def scale(self) -> Tensor:
        return _whole(self.weight, 7)[1] * self.share

    def read(self, potential: Tensor) -> Tensor:
        return potential * self.scale().view(-1, 1, 1) + self.offset.view(-1, 1, 1)


class StarPicker(nn.Module):
    """8-bit tiles [B, 1, side, side] to a score for every pixel [B, side, side]."""

    def __init__(self, black: float, side: int = 256, shape=SHAPE, most: int = 15):
        super().__init__()
        shape = tuple(tuple(s) for s in shape)
        self.settings = {"black": black, "side": side, "shape": shape, "most": most}
        self.black, self.side, layers, before = black, side, [], 1
        for k, (filters, kernel, stride) in enumerate(shape):
            layers.append(
                IFLayer(
                    before,
                    filters,
                    kernel,
                    stride,
                    most=most,
                    bits=4 if k else 8,
                    outside=0 if k else ZERO,
                )
            )
            before = filters
        self.cell = math.prod(s[2] for s in shape)  # pixels
        self.layers = nn.ModuleList(layers)
        self.readout = PixelReadout(before, self.cell**2, most)

    def prepare(self, image: Tensor) -> tuple[Tensor, Tensor, Tensor]:
        """Raw images [B, H, W] to 8-bit tiles, and the flat image and its noise in counts."""
        x, middle, noise = flatten(image, self.black)
        noise = per_pixel(noise.clamp_min(QUIET))
        x = x * (1 - bodies(middle))
        code = (ZERO + 20 * torch.asinh(x / noise)).round().clamp(0, 255)
        n = self.side
        tiles = code.unfold(1, n, n).unfold(2, n, n).flatten(0, 2)[:, None]
        return tiles, x, noise

    def solve(self, tiles: Tensor) -> Tensor:
        self.fired, x, self.activity = [], tiles, 0.0
        for layer in self.layers:
            x = layer(x)
            self.fired.append(x.detach())
            self.activity = self.activity + x.float().mean() / len(self.layers)
        self.potential = self.readout(x)
        return nnf.pixel_shuffle(self.readout.read(self.potential), self.cell)[:, 0]

    def join(self, tiles: Tensor, height: int, width: int, side: int = 0) -> Tensor:
        """Tiles [N, side, side] as whole images again."""
        n = side or self.side
        x = tiles.view(-1, height // n, width // n, n, n).transpose(2, 3)
        return x.reshape(-1, height, width)

    def forward(self, image: Tensor) -> tuple[Tensor, Tensor, Tensor]:
        """Scores of every pixel, the flat image, and its noise [B, H, W]."""
        tiles, x, noise = self.prepare(image)
        return self.join(self.solve(tiles), *image.shape[1:]), x, noise

    def fix_thresholds(self) -> None:
        """Train on with the thresholds that the chip will have."""
        for layer in self.layers:
            layer.fixed = True

    @torch.no_grad()
    def save_for_chip(self, path: str | Path, tiles: Tensor) -> None:
        """Whole numbers for ``deploy/akd1500.py``, with the spikes of every layer for ``tiles``."""
        self.eval().solve(tiles.float())
        parts = [
            {"kernel": f.kernel, "stride": f.stride, "pool": False} | f.chip() for f in self.layers
        ]
        weights = _whole(self.readout.weight, 7)[0].to(torch.int32)
        parts.append({"kernel": 1, "stride": 1, "pool": False, "weights": weights})
        out = {f"{name}_{k}": v for k, part in enumerate(parts) for name, v in part.items()}
        spikes = [*self.fired, self.potential]
        out |= {f"spikes_{k}": v.permute(0, 2, 3, 1).to(torch.int32) for k, v in enumerate(spikes)}
        out |= {"images": tiles.permute(0, 2, 3, 1).byte(), "layers": len(parts)}
        out |= {
            "outside": ZERO,
            "side": self.side,
            "most": self.settings["most"],
            "black": self.black,
        }
        out |= {"scale": self.readout.scale(), "offset": self.readout.offset}
        arrays = {k: v.cpu().numpy() if isinstance(v, Tensor) else v for k, v in out.items()}
        np.savez_compressed(path, **arrays)


class PickedSpots(SpotFinder):
    """A :class:`SpotFinder` that takes the stars from a :class:`StarPicker`."""

    def __init__(self, net: StarPicker, camera, keep: int = 48, least: float = -1.0, device="cpu"):
        super().__init__(camera, keep, device=device)
        self.net, self.least = net.to(device).eval(), least

    @torch.no_grad()
    def __call__(self, image: Tensor) -> Spots:
        score, x, noise = self.net(image)
        _, h, w = x.shape
        x = torch.minimum(x, 2 * _fourth(x))  # a hot pixel beside a star would pull it
        soft = nnf.conv2d(x[:, None], self.kernel[..., None], padding=(2, 0))
        soft = nnf.conv2d(soft, self.kernel[:, :, None], padding=(0, 2))[:, 0]
        snr = soft / (noise * self.gather_noise)
        peak = (nnf.max_pool2d(score[:, None], 5, 1, 2)[:, 0] == score) & (score > self.least)
        margin = torch.zeros_like(peak)
        margin[:, 4 : h - 4, 4 : w - 4] = True
        light = torch.where(peak & margin, snr.clamp_min(0.1), -torch.inf).flatten(1)
        best = light.topk(self.keep, dim=-1)
        found = best.values.isfinite()
        pixel = self._center(x, best.indices // w, best.indices % w, found)
        return Spots(pixel, torch.where(found, best.values, 0.0), found)


def picker_loss(score: Tensor, noise: Tensor, spots, gain: Tensor, blur: Tensor) -> Tensor:
    """``score`` and ``noise`` [B, H, W] against the true ``spots`` of :meth:`Renderer.spots`.

    ``gain`` and ``blur`` [B] of the cameras tell how far each star stands out. Stars that barely
    do are neither right nor wrong.
    """
    frame, pixel, electrons, _ = spots
    b, h, w = score.shape
    at = pixel.round().long()
    index = (frame * h + at[:, 1]) * w + at[:, 0]
    sigma = noise.flatten()[index]
    snr = electrons.float() / gain[frame] / (sigma * math.sqrt(4 * math.pi) * blur[frame])
    want = torch.zeros(b * h * w, device=score.device)
    care = torch.ones(b * h * w, device=score.device)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            column, row = at[:, 0] + dx, at[:, 1] + dy
            ok = (column >= 0) & (column < w) & (row >= 0) & (row < h)
            away = (column - pixel[:, 0]).square() + (row - pixel[:, 1]).square()
            near = torch.exp(-away.float() / (2 * 0.6**2))
            place = ((frame * h + row) * w + column)[ok]
            clear, unsure = (snr > 5)[ok], ((snr > 2.5) & (snr <= 5))[ok]
            want.scatter_reduce_(0, place[clear], near[ok][clear], "amax")
            care[place[unsure]] = 0
    care[want > 0] = 1
    loss = nnf.binary_cross_entropy_with_logits(score.float().flatten(), want, reduction="none")
    return (loss * care).sum() / want.sum().clamp_min(1)
