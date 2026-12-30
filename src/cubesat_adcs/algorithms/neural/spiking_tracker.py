"""A star tracker of integrate-and-fire neurons, small enough for a BrainChip AKD1500.

One star camera image goes in and one attitude comes out. Every neuron adds up the spikes it
receives for that image. Whenever its potential is above its threshold it fires and the threshold
is subtracted. Nothing leaks away. The chip does the same, and sends the number of spikes of a
neuron (at most 15) as one 4-bit event.

The layers follow the limits of the chip: an 8-bit image of at most 256 x 256 pixels, 4-bit weights, no
shortcuts between layers, and only one large dense layer. :meth:`SpikingStarNet.save_for_chip`
writes the whole numbers that the chip needs, and ``deploy/akd1500.py`` puts them there.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import torch
from torch import Tensor, nn
from torch.nn import functional as nnf

from cubesat_adcs.algorithms.neural.tracker import StarPatterns

TILE = 16  # pixels
FAINT = 2.5  # counts; less noise than this does not reveal fainter stars
BODY = 300  # counts above black in the middle of a tile that the Earth, Moon or Sun fills


def _between(tiles: int, like: Tensor) -> Tensor:
    """Weights [pixels, tiles] that blend the values of tiles linearly between their centres."""
    at = (torch.arange(tiles * TILE, device=like.device) + 0.5) / TILE - 0.5
    away = (at.clamp(0, tiles - 1)[:, None] - torch.arange(tiles, device=like.device)).abs()
    return (1 - away).clamp_min(0).to(like.dtype)


def _median(x: Tensor, dim: int) -> Tensor:
    return x.sort(dim).values.narrow(dim, x.shape[dim] // 2, 1)


def flatten(image: Tensor, black: float) -> tuple[Tensor, Tensor, Tensor]:
    """Raw images [B, H, W] in counts without glow and stripes, and for each tile of 16 x 16 pixels
    its median and one sigma of its noise.

    The median of every tile goes, blended smoothly between tiles, then that of every column and
    row. Stars cover too few pixels to change any of them.
    """
    b, h, w = image.shape
    x = image.float() - black
    tiles = x.reshape(b, h // TILE, TILE, w // TILE, TILE).transpose(2, 3)
    ordered = tiles.flatten(3).sort(-1).values
    middle = ordered[..., TILE**2 // 2]
    x = x - _between(h // TILE, x) @ middle @ _between(w // TILE, x).mT
    x = x - _median(x, 1)
    x = x - _median(x, 2)
    return x, middle, middle - ordered[..., TILE**2 * 16 // 100]


def per_pixel(tiles: Tensor) -> Tensor:
    return tiles.repeat_interleave(TILE, 1).repeat_interleave(TILE, 2)


def bodies(middle: Tensor) -> Tensor:
    """1 where the Earth, Moon or Sun fills a tile or one beside it, which holds its edge."""
    return per_pixel(nnf.max_pool2d((middle > BODY).float()[:, None], 3, 1, 1)[:, 0])


def starlight(image: Tensor, black: float) -> Tensor:
    """Raw images [B, H, W] with only the light of stars left, in counts [B, H, W].

    The flight computer does this before the chip. It is a handful of passes over the image, and
    needs neither a star catalogue nor a list of bad pixels:

    1. Take away the background and the stripes of the electronics, see :func:`flatten`.
    2. Allow a pixel at most twice the light of the fourth brightest of the nine around it. The
       lens spreads a star over at least that many, and hot pixels have dark neighbours.
    3. Keep only places that stand out from the noise of their own tile.
    4. Drop tiles filled by the Earth, Moon or Sun, and those around them, which hold its edge.
    """
    x, middle, noise = flatten(image, black)
    noise = per_pixel(noise.clamp_min(FAINT))
    x = torch.minimum(x, 2 * _fourth(x))
    lit = _mean3(x) > 1.5 * noise  # 4.5 sigma of a mean of nine pixels
    lit = nnf.max_pool2d(lit.float()[:, None], 3, 1, 1)[:, 0]
    return x.clamp_min(0) * lit * (1 - bodies(middle))


def _fourth(x: Tensor) -> Tensor:
    """The fourth largest of the nine numbers around each pixel [B, H, W]."""
    _, h, w = x.shape
    around = nnf.pad(x, (1, 1, 1, 1))
    top = [torch.full_like(x, -torch.inf) for _ in range(4)]
    for i in range(3):
        for j in range(3):
            new = around[:, i : i + h, j : j + w]
            for k in range(4):
                top[k], new = torch.maximum(top[k], new), torch.minimum(top[k], new)
    return top[3]


def _mean3(x: Tensor) -> Tensor:
    return nnf.avg_pool2d(x[:, None], 3, 1, 1)[:, 0]


def to_bytes(image: Tensor, black: float, side: int) -> Tensor:
    """Raw image [B, H, H] to the 8-bit input of the network [B, 1, side, side]."""
    n = image.shape[-1] // side
    return compress(n * n * nnf.avg_pool2d(starlight(image, black)[:, None], n))


def compress(x: Tensor) -> Tensor:
    """Fine steps for faint stars and coarse ones for bright stars. Darkness is zero."""
    return (30 * torch.asinh(x / 12)).round().clamp(0, 255)


class _Fire(torch.autograd.Function):
    """Spikes of integrate-and-fire neurons whose potential is ``u`` thresholds.

    A neuron fires while its potential is above the threshold and subtracts the threshold each
    time, so the count is ``ceil(u)``. Here the first threshold is already subtracted.
    """

    @staticmethod
    def forward(ctx, u: Tensor, most: int) -> Tensor:
        ctx.save_for_backward(u)
        ctx.most = most
        return u.ceil().clamp(0, most)

    @staticmethod
    def backward(ctx, slope: Tensor):
        (u,) = ctx.saved_tensors
        soft = 0.5 if ctx.most == 1 else 0.0
        return slope * ((u > -soft) & (u < ctx.most + soft)), None


class _Whole(torch.autograd.Function):
    """Round, but let slopes through."""

    @staticmethod
    def forward(ctx, x: Tensor) -> Tensor:
        return x.round()

    @staticmethod
    def backward(ctx, slope: Tensor) -> Tensor:
        return slope


class IFLayer(nn.Module):
    """Integrate-and-fire neurons behind a convolution, or behind every input with ``kernel=0``.

    In training, normalisation keeps the potentials in range. On the chip it disappears into the
    first threshold and the later ones of each filter. With ``fixed`` set, training uses the same
    thresholds as the chip instead of new ones for every batch.
    """

    def __init__(self, before, after, kernel, stride=1, pool=False, most=15, bits=4, outside=0):
        super().__init__()
        self.outside = outside  # what the input is beyond the edge of the image
        self.kernel, self.stride, self.pool, self.most = kernel, stride, pool, most
        self.top = 2 ** (bits - 1) - 1
        shape = (after, before, kernel, kernel) if kernel else (after, before)
        self.weight = nn.Parameter(torch.randn(shape) / math.sqrt(math.prod(shape[1:])))
        self.register_buffer("mean", torch.zeros(after))
        self.register_buffer("spread", torch.ones(after))
        self.fixed = False
        self.gain = nn.Parameter(torch.full((after,), max(1.0, most / 4)))
        self.charge = nn.Parameter(torch.zeros(after))

    def whole_weight(self) -> Tensor:
        return _whole(self.weight, self.top)[0]

    def potential(self, spikes: Tensor) -> Tensor:
        w = self.whole_weight()
        if not self.kernel:
            return nnf.linear(spikes.flatten(1), w)[..., None, None]
        # The chip pads like TensorFlow: with an odd total, the extra row is at the end.
        total = max(self.kernel - self.stride, 0)
        a, b = total // 2, total - total // 2
        spikes = nnf.pad(spikes, (a, b, a, b), value=self.outside)
        v = nnf.conv2d(spikes, w, stride=self.stride)
        return nnf.max_pool2d(v, 2) if self.pool else v

    def forward(self, spikes: Tensor) -> Tensor:
        v = self.potential(spikes)
        first, step = self.thresholds(v if self.training and not self.fixed else None)
        first, step = first.view(-1, 1, 1), step.view(-1, 1, 1)
        if self.training:  # half precision and one step, which is much faster
            return _Fire.apply(v * (1 / step).to(v.dtype) - (first / step).to(v.dtype), self.most)
        # Every number here is exact, so the spikes are those of the chip.
        return _Fire.apply((v.float() - first) / step, self.most)

    def thresholds(self, v: Tensor | None = None) -> tuple[Tensor, Tensor]:
        """The first threshold, and what is subtracted at every spike, of each filter."""
        mean, spread = self.mean, self.spread
        if v is not None:
            # A quarter of the image is plenty to measure a mean and a spread.
            some = v[:, :, ::2, ::2] if v.shape[-1] > 8 else v
            var, mean = torch.var_mean(some.float(), (0, 2, 3), correction=0)
            spread = (var + 1e-4).sqrt()
            with torch.no_grad():
                self.mean.lerp_(mean, 0.02)
                self.spread.lerp_(spread, 0.02)
        step = spread / self.gain.abs().clamp_min(1e-3)
        first = _Whole.apply(mean - self.charge * step)
        return first, _Whole.apply(8 * step).clamp_min(1) / 8

    def chip(self) -> dict[str, Tensor]:
        """Whole weights, whole first threshold, and the threshold subtracted at every spike."""
        first, step = self.thresholds()
        weights = self.whole_weight().to(torch.int32)
        return {"weights": weights, "threshold": first.to(torch.int32), "act_step": step}


def _whole(weight: Tensor, top: int) -> tuple[Tensor, Tensor]:
    """Weights as whole numbers from -top to top, and the size of one unit for each neuron."""
    flat = weight.detach().flatten(1)
    # Four bits: cutting off the largest weights leaves finer steps for the others.
    reach = 2.7 * flat.square().mean(1).sqrt() if top < 100 else flat.abs().amax(1)
    unit = reach.clamp_min(1e-8) / top
    whole = (weight / unit.view(-1, *[1] * (weight.dim() - 1))).clamp(-top, top)
    return _Whole.apply(whole), unit


class Readout(nn.Module):
    """Neurons that never fire. The flight computer scales their final potentials."""

    def __init__(self, before: int, after: int, most: int, bits: int = 4):
        super().__init__()
        self.top, self.share = 2 ** (bits - 1) - 1, 3 / (most + 2)
        self.weight = nn.Parameter(0.3 * torch.randn(after, before) / math.sqrt(before))
        self.offset = nn.Parameter(torch.zeros(after))

    def whole_weight(self) -> Tensor:
        return _whole(self.weight, self.top)[0]

    def forward(self, spikes: Tensor) -> Tensor:
        """Potentials, which are whole numbers."""
        return nnf.linear(spikes.flatten(1), self.whole_weight())

    def read(self, potential: Tensor) -> Tensor:
        return potential * self.scale() + self.offset

    def scale(self) -> Tensor:
        return _whole(self.weight, self.top)[1] * self.share


# filters, kernel, stride, pool
SHAPE = (
    (16, 5, 2, False),
    (32, 3, 2, False),
    (64, 3, 2, False),
    (128, 3, 2, False),
    (192, 3, 1, False),
    (192, 3, 1, False),
    (32, 1, 1, False),
)


class SpikingStarNet(nn.Module):
    """8-bit image [B, 1, side, side] to a matrix [B, 3, 3] near the attitude, and log sigma [B, 3].

    ``most`` is the number of times a neuron may fire for one image: 15, 3 or 1. Many patches of
    sky look alike, so the network makes several ``guesses`` with a score, and the best one counts.
    """

    def __init__(
        self,
        black: float,
        side: int = 128,
        shape=SHAPE,
        dense=(512,),
        most: int = 15,
        guesses: int = 8,
    ):
        super().__init__()
        shape = tuple(tuple(s) for s in shape)
        self.settings = {
            "black": black,
            "side": side,
            "shape": shape,
            "dense": tuple(dense),
            "most": most,
            "guesses": guesses,
        }
        self.guesses = guesses
        self.black, self.side = black, side
        layers, before = [], 1
        for k, (filters, kernel, stride, pool) in enumerate(shape):
            bits = 4 if k else 8
            layers.append(IFLayer(before, filters, kernel, stride, pool, most, bits))
            before, side = filters, math.ceil(side / stride) // (2 if pool else 1)
        before *= side**2
        for units in dense:
            layers.append(IFLayer(before, units, 0, most=most))
            before = units
        self.layers, self.readout = nn.ModuleList(layers), Readout(before, 10 * guesses + 3, most)

    def prepare(self, image: Tensor) -> Tensor:
        return to_bytes(image, self.black, self.side)

    def solve(self, x: Tensor) -> tuple[Tensor, Tensor]:
        """``x`` holds whole numbers from 0 to 255."""
        self.fired = []
        for layer in self.layers:
            x = layer(x)
            self.fired.append(x.detach())
        self.potential = self.readout(x)
        self.every, self.score, log_sigma = self.split(self.readout.read(self.potential))
        best = self.score.argmax(-1)
        return self.every[torch.arange(len(best), device=best.device), best], log_sigma

    def split(self, y: Tensor) -> tuple[Tensor, Tensor, Tensor]:
        """Matrices [B, guesses, 3, 3], their scores [B, guesses], and log sigma of the best."""
        k = self.guesses
        return y[:, : 9 * k].unflatten(1, (k, 3, 3)), y[:, 9 * k : -3], y[:, -3:].clamp(-9.0, 1.5)

    def forward(self, image: Tensor) -> tuple[Tensor, Tensor]:
        return self.solve(self.prepare(image))

    def fix_thresholds(self) -> None:
        """Train on with the thresholds that the chip will have."""
        for layer in self.layers:
            layer.fixed = True

    @torch.no_grad()
    def save_for_chip(self, path: str | Path, x: Tensor) -> None:
        """Write the whole numbers that ``deploy/akd1500.py`` needs, with the spikes of every
        layer for the 8-bit images ``x`` [B, 1, side, side], which it checks against the chip."""
        self.eval().solve(x.float())
        parts = [{"kernel": f.kernel, "stride": f.stride, "pool": f.pool} for f in self.layers]
        parts = [p | f.chip() for p, f in zip(parts, self.layers, strict=True)]
        parts.append({"kernel": 0, "weights": self.readout.whole_weight().to(torch.int32)})
        out = {f"{name}_{k}": v for k, part in enumerate(parts) for name, v in part.items()}
        spikes = [f.permute(0, 2, 3, 1) for f in self.fired] + [self.potential[:, None, None]]
        out |= {f"spikes_{k}": v.to(torch.int32) for k, v in enumerate(spikes)}
        out |= {"images": x.permute(0, 2, 3, 1).byte(), "layers": len(parts), "black": self.black}
        out |= {"side": self.side, "most": self.settings["most"], "guesses": self.guesses}
        out |= {"scale": self.readout.scale(), "offset": self.readout.offset}
        arrays = {k: v.cpu().numpy() if isinstance(v, Tensor) else v for k, v in out.items()}
        np.savez_compressed(path, **arrays)


class StarImages(StarPatterns):
    """Endless made-up skies as 8-bit images for :class:`SpikingStarNet`."""

    def __init__(self, cameras, device="cuda", side: int = 128):
        # The least worn mix of these cameras. Every batch adds its own wear.
        best = {
            "quantum_efficiency": max(c.quantum_efficiency for c in cameras),
            "defocus_px": min(c.defocus_px for c in cameras),
        }
        super().__init__([c.model_copy(update=best) for c in cameras], device)
        self.side = side

    def batch(self, n: int, extra: float = 10.0, within: float = math.pi, wear: float = 1.0):
        """8-bit images [n, 1, side, side] and true attitudes.

        Each image comes from a camera with its own wear, from none up to ``wear``: noise that
        hides faint stars, blur, lost light, false and missing stars, and the Earth in the way.
        ``extra`` is the largest mean number of false stars.
        """
        device, side, ratio = self.device, self.side, self.lens.width / self.side

        def vary(low: float, high: float) -> Tensor:
            """A number for every image, evenly spread in its logarithm."""
            return low * (high / low) ** (wear * torch.rand(n, device=device))

        frame, place, light, real, q = self.stars(n, extra * torch.rand(n, device=device), within)
        # Planets, satellites and debris: from barely visible to brighter than nearly every star.
        light = torch.where(real, light, 40 * 50 ** torch.rand_like(light))
        noise, blur, dim = vary(1.2, 8.0), vary(self.blur, 2.5), 1 / vary(1.0, 3.0)
        light = light * dim[frame] + 5 * noise[frame] * torch.randn_like(light)
        # The same limit as in starlight(): the mean of nine pixels against the noise.
        noise = noise.clamp_min(FAINT)
        within_nine = torch.erf(1.5 / (math.sqrt(2) * blur)).square()
        seen = light * within_nine[frame] / 9 > 1.5 * noise[frame]
        seen &= (
            torch.rand(len(light), device=device)
            > 0.15 * wear * torch.rand(n, device=device)[frame]
        )
        # In a quarter of the images, the Earth covers everything beyond a line.
        turn, edge = 2 * math.pi * torch.rand(n, device=device), torch.rand(n, device=device)
        edge = torch.where(torch.rand(n, device=device) < 0.25 * wear, 1.2 * edge - 0.2, 9.0)
        half = self.lens.width / 2
        x, y = (place / half - 1).unbind(-1)
        seen &= x * torch.cos(turn[frame]) + y * torch.sin(turn[frame]) < edge[frame]
        frame, place, light, blur = frame[seen], place[seen], light[seen], blur[frame[seen]]

        blur, place = blur / ratio, (place + 0.5) / ratio  # pixel edges are whole numbers
        near = torch.arange(-2, 3, device=device)
        first = place.floor()
        at = first[..., None] + near  # [star, 2, 5]
        low = (at - place[..., None]) / blur[:, None, None]
        high = (at + 1 - place[..., None]) / blur[:, None, None]
        part = torch.special.ndtr(high) - torch.special.ndtr(low)
        part = 0.96 * torch.where(part > 0.03, part, 0.0)  # faint edges stay below the limit
        patch = light[:, None, None] * part[:, 1, :, None] * part[:, 0, None, :]
        column, row = at[:, 0, None, :].expand_as(patch), at[:, 1, :, None].expand_as(patch)
        ok = (column >= 0) & (column < side) & (row >= 0) & (row < side)
        index = (frame[:, None, None] * side + row.long()) * side + column.long()
        out = torch.zeros(n * side * side, device=device)
        out.index_add_(0, index[ok], patch[ok])
        return compress(out.view(n, 1, side, side)), q
