"""Defects of lenses and detectors that real star cameras show, beyond noise and bad pixels.

Every one is off by default. Sizes are given in the camera's settings, and what is random about a
defect comes from the camera's seed and the time of the frame, so images repeat exactly.

- Lens: comet-shaped stars in the corners, a halo from haze or a dirty lens, dust, sunlight streaks.
- Detector: rolling shutter, blooming, smear, charge trails, afterimages, bad columns, amplifier
  glow and electrical bands. ``renderer.py`` applies the rolling shutter, because it moves stars.
- Scene: satellites that cross the image, and sunlit flakes close to the lens.
"""

from __future__ import annotations

import math

import torch
from torch import Tensor
from torch.nn import functional as nnf

COMET = (0.4, 0.3, 0.2, 0.1)  # light of the images that make up a comet-shaped star
SPECKS = 12  # the most specks of dust on one lens
TRAIL = 8  # pixels
STREAK = (15.0, 700.0)  # px, the length of a satellite's trail
STREAK_MAGNITUDE = (-1.0, 5.0)
FLAKE_E = (30.0, 1500.0)  # e- per pixel


def comet(pixel: Tensor, light: Tensor, center: Tensor, blur: Tensor, reach: float):
    """Split every star image into four that stretch away from the middle of the picture, more so
    towards the corners. Their centre of light stays where it was."""
    out = (pixel - center) / reach
    along = out * out.norm(dim=-1, keepdim=True) * blur[:, None]  # grows with the square
    share = pixel.new_tensor(COMET)
    step = torch.arange(len(COMET), dtype=pixel.dtype, device=pixel.device) / (len(COMET) - 1)
    step = step - (step * share).sum()
    pixel = (pixel[:, None] + along[:, None] * step[None, :, None]).flatten(0, 1)
    return pixel, (light[:, None] * share).flatten()


def halo(image: Tensor, share: Tensor, size: Tensor) -> Tensor:
    """Move a share of all light into a wide Gaussian halo of ``size`` pixels."""
    cell, (n, h, w) = 8, image.shape
    small = nnf.avg_pool2d(image[None], cell, ceil_mode=True, count_include_pad=False)
    at = torch.arange(-10, 11, dtype=torch.float32, device=image.device)
    kernel = torch.exp(-0.5 * (at * cell / size.float()[:, None].clamp_min(1)) ** 2)
    kernel = kernel / kernel.sum(1, keepdim=True)
    small = nnf.conv2d(small, kernel[:, None, :, None], padding=(10, 0), groups=n)
    small = nnf.conv2d(small, kernel[:, None, None, :], padding=(0, 10), groups=n)
    wide = nnf.interpolate(small, scale_factor=cell, mode="bilinear", align_corners=False)
    share = share.float()[:, None, None]
    return image * (1 - share) + wide[0, :, :h, :w] * share


def dust(u: Tensor, mean: Tensor, height: int, width: int) -> Tensor:
    """How much of the light specks on the lens take from each pixel [C, H, W]. They are far out of
    focus. ``u`` holds random numbers [C, 1 + 4 * SPECKS]."""
    c, d = len(u), u.device
    row = torch.arange(height, device=d)[:, None]
    column = torch.arange(width, device=d)
    count = (2 * mean * u[:, 0]).round()
    shade = torch.zeros(c, height, width, device=d)
    for k in range(min(SPECKS, int(count.max()) if c else 0)):
        x, y, size, dark = (u[:, 1 + 4 * k + i, None, None].float() for i in range(4))
        radius = 6 + 26 * size**2
        edge = torch.hypot(column - x * width, row - y * height) / radius
        speck = (0.2 + 0.6 * dark) * ((1.15 - edge) / 0.3).clamp(0, 1)
        shade = torch.maximum(shade, speck * (k < count)[:, None, None])
    return shade


def streaks_of_light(spot: Tensor, u: Tensor, height: int, width: int) -> Tensor:
    """Bright lines through the Sun's place at ``spot`` [B, 2], which may lie outside the image,
    as a multiple of the even glare. ``u`` [B, 6] sets their directions and widths."""
    middle = spot.new_tensor([width / 2, height / 2])
    toward = middle - spot
    main = torch.atan2(toward[:, 1], toward[:, 0])
    row = torch.arange(height, device=spot.device)[:, None]
    column = torch.arange(width, device=spot.device)
    total = torch.zeros(len(spot), height, width, device=spot.device)
    for k in range(3):
        angle = main + (0.5 * (u[:, k] - 0.5) if k else 0.06 * (u[:, 0] - 0.5))
        thick = (3 + 25 * u[:, 3 + k]).float()[:, None, None]
        nx, ny = -torch.sin(angle), torch.cos(angle)
        off = (nx * spot[:, 0] + ny * spot[:, 1]).float()[:, None, None]
        away = nx.float()[:, None, None] * column + ny.float()[:, None, None] * row - off
        total += torch.exp(-0.5 * (away / thick) ** 2)
    return total


def satellites(chance: Tensor, u: Tensor, sigma: Tensor, height: int, width: int):
    """Trails of satellites that cross the image within one exposure, as rows of star images: frame,
    pixel and share of the light. ``u`` [B, K, 7] are random; each trail exists with ``chance`` [B].
    Also the magnitude of each one. Tumbling ones flash along the way."""
    frame, k = (u[..., 0] < chance[:, None]).nonzero(as_tuple=True)
    r = u[frame, k]
    low, high = (math.log(x) for x in STREAK)
    length = torch.exp(low + (high - low) * r[:, 3])
    count = (length / sigma[frame].clamp_min(0.5)).ceil().long()
    which = torch.arange(len(frame), device=u.device).repeat_interleave(count)
    order = torch.arange(len(which), device=u.device) - (count.cumsum(0) - count)[which]
    s = (order + 0.5) / count[which] - 0.5
    angle = 2 * math.pi * r[:, 4]
    along = torch.stack([torch.cos(angle), torch.sin(angle)], -1)
    middle = r[:, 1:3] * r.new_tensor([width, height])
    pixel = middle[which] + (s * length[which])[:, None] * along[which]
    flash = 1 + 0.9 * torch.cos(2 * math.pi * 6 * r[which, 5] * s) * (r[which, 5] > 0.5)
    low, high = STREAK_MAGNITUDE
    magnitude = low + (high - low) * r[:, 6]
    return frame[which], pixel, flash / count[which], magnitude[which]


def flakes(image: Tensor, chance: Tensor, u: Tensor) -> None:
    """Add sunlit flakes of ice or paint close to the lens: blurred discs, darker in the middle as
    in a telescope or evenly bright. ``u`` [B, K, 6] are random, each exists with ``chance`` [B]."""
    height, width = image.shape[1:]
    row = torch.arange(height, device=image.device)[:, None]
    column = torch.arange(width, device=image.device)
    low, high = (math.log(x) for x in FLAKE_E)
    for k in range(u.shape[1]):
        here = (u[:, k, 0] < chance).nonzero()[:, 0]
        if not len(here):
            continue
        x, y, size, bright, ring = (u[here, k, i, None, None].float() for i in range(1, 6))
        radius = 2.5 + 14 * size**2
        away = torch.hypot(column - x * width, row - y * height)
        disc = (0.5 + radius - away).clamp(0, 1)
        hole = (0.5 + 0.4 * radius - away).clamp(0, 1) * (ring > 0.5)
        image.index_add_(0, here, (disc - 0.8 * hole) * torch.exp(low + (high - low) * bright))


def bloom(charge: Tensor, full: Tensor, share: Tensor) -> Tensor:
    """Spill ``share`` of the charge above the full well along the column, half up and half down,
    until pixels with room have taken it."""
    room = (full - charge).clamp_min(0)
    extra = (charge - full).clamp_min(0) * share * 0.5
    if not extra.any():
        return charge
    out = torch.minimum(charge, full)
    for flip in (False, True):
        a, b = (extra.flip(1), room.flip(1)) if flip else (extra, room)
        # What is carried past each pixel is a queue: it never drops below zero.
        s = (a - b / 2).double().cumsum(1)
        carried = s - s.cummin(1).values.clamp(max=0)
        before = nnf.pad(carried, (0, 0, 1, 0))[:, :-1]
        taken = (before + a - carried).clamp_min(0).float()
        out = out + (taken.flip(1) if flip else taken)
    return torch.minimum(out, full)


def trail(charge: Tensor, loss: Tensor) -> Tensor:
    """Charge left behind while a damaged detector shifts the image to its edge, row by row. The
    further a row has to go, the more it loses to the pixels that follow."""
    h = charge.shape[1]
    lost = charge * loss * (torch.arange(1, h + 1, device=charge.device) / h)[None, :, None]
    kernel = torch.exp(-torch.arange(TRAIL, dtype=charge.dtype, device=charge.device) / 3)
    kernel = (kernel / kernel.sum()).flip(0).view(1, 1, TRAIL, 1)
    late = nnf.conv2d(nnf.pad(lost[:, None], (0, 0, TRAIL, 0)), kernel)[:, 0, :h]
    return charge - lost + late


def corner_glow(height: int, width: int, corner: Tensor) -> Tensor:
    """Light of the readout electronics in one corner [C, H, W], 1 at the corner itself."""
    y = torch.linspace(0, 1, height, device=corner.device)[:, None]
    x = torch.linspace(0, 1, width, device=corner.device)
    bottom, right = (corner // 2)[:, None, None], (corner % 2)[:, None, None]
    return torch.exp(-torch.hypot(x - right, y - bottom) / 0.15).float()


def bands(height: int, u: Tensor) -> Tensor:
    """Electrical interference: waves across the rows [B, H, 1] with a new phase in every frame."""
    row = torch.arange(height, device=u.device)
    period = 12 + 90 * u[:, :1]
    return torch.sin(2 * math.pi * (row / period + u[:, 1:2])).float()[..., None]
