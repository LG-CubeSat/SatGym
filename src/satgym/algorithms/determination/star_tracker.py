"""Classical star tracker: find stars in an image, recognise them, and solve for attitude.

Needs no starting guess. Every pair of bright stars in the image is compared with catalogue pairs
the same angle apart. Each match suggests an attitude, and the right one puts many other image
stars onto catalogue stars. A sky map answers "which star is here?" in one memory access, so
thousands of suggestions can be tested per image.
"""

from __future__ import annotations

import math
import zlib
from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
import torch
from torch import Tensor
from torch.nn import functional as nn

from satgym import frames as F
from satgym.algorithms.determination.wahba import davenport
from satgym.config.schema import StarCamera
from satgym.optics.catalog import StarCatalog
from satgym.optics.geometry import Lens
from satgym.optics.renderer import photon_flux

LIGHT_SPEED = 299792458.0


@dataclass(frozen=True)
class StarFix:
    q_SN: Tensor  # [B, 4]
    sigma: Tensor  # [B, 3], rad, one sigma about each sensor axis
    valid: Tensor  # [B]
    matched: Tensor  # [B], number of stars recognised


@dataclass(frozen=True)
class Spots:
    """Star images, brightest first."""

    pixel: Tensor  # [B, K, 2], column and row
    snr: Tensor  # [B, K]
    found: Tensor  # [B, K]


class SpotFinder:
    """Locate stars to a small fraction of a pixel."""

    def __init__(self, camera: StarCamera, keep: int = 32, threshold: float = 6.0, device="cpu"):
        self.keep, self.threshold = keep, threshold
        self.black, self.gain, self.read = camera.black_level_dn, camera.gain, camera.read_noise_e
        self.top = 2**camera.bit_depth - 1
        self.blur = math.hypot(camera.blur_px, 0.29)  # a pixel is itself a little blur
        x = torch.arange(-2, 3, device=device, dtype=torch.float32)
        k = torch.exp(-(x**2) / (2 * self.blur**2))
        self.kernel = (k / k.sum())[None, None]
        self.gather_noise = float((self.kernel**2).sum())  # of a 5 x 5 weighted mean

    def _background(self, x: Tensor, block: int = 16) -> tuple[Tensor, Tensor]:
        """Local median and noise. Stars cover too few pixels to move either."""
        _, h, w = x.shape
        pad = nn.pad(x[:, None], (0, -w % block, 0, -h % block), mode="replicate")[:, 0]
        tiles = pad.unfold(1, block, block).unfold(2, block, block).flatten(3)
        ordered = tiles.sort(-1).values
        middle, low = ordered[..., tiles.shape[-1] // 2], ordered[..., tiles.shape[-1] * 16 // 100]
        size = pad.shape[1:]

        def smooth(m: Tensor) -> Tensor:
            return nn.interpolate(m[:, None], size=size, mode="bilinear")[:, 0, :h, :w]

        return smooth(middle), smooth(middle - low)

    def __call__(self, image: Tensor) -> Spots:
        x = image.float() - self.black
        _, h, w = x.shape
        base, spread = self._background(x)
        expected = (base.clamp_min(0) / self.gain + (self.read / self.gain) ** 2 + 0.1).sqrt()
        noise = torch.maximum(spread, expected)
        d = x - base
        soft = nn.conv2d(d[:, None], self.kernel[..., None], padding=(2, 0))
        soft = nn.conv2d(soft, self.kernel[:, :, None], padding=(0, 2))[:, 0]
        snr = soft / (noise * self.gather_noise)
        peak = (nn.max_pool2d(soft[:, None], 5, 1, 2)[:, 0] == soft) & (snr > self.threshold)
        # A hot pixel or a cosmic ray is sharper than the lens can draw.
        around = 9 * nn.avg_pool2d(d[:, None], 3, 1, 1, count_include_pad=False)[:, 0] - d
        peak &= around > 1.2 * d
        # The edge of the Earth and washed-out areas are not stars.
        peak &= base < 0.6 * (self.top - self.black)
        margin = torch.zeros_like(peak)
        margin[:, 4 : h - 4, 4 : w - 4] = True
        score = torch.where(peak & margin, soft, -torch.inf).flatten(1)
        best = score.topk(min(self.keep, score.shape[1]), dim=-1)
        found = best.values.isfinite()
        row, column = best.indices // w, best.indices % w
        pixel = self._center(d, row, column, found)
        return Spots(pixel, snr.flatten(1).gather(1, best.indices) * found, found)

    def _center(self, d: Tensor, row: Tensor, column: Tensor, found: Tensor) -> Tensor:
        """Centroid under a Gaussian window that follows the star."""
        w = d.shape[-1]
        o = torch.arange(-4, 5, device=d.device)
        dy, dx = (g.flatten() for g in torch.meshgrid(o, o, indexing="ij"))
        # Keep the window inside the image. Stars near the edge were left out already.
        at = (row[..., None] + dy) * w + column[..., None] + dx
        at = at.clamp(0, d[0].numel() - 1)
        patch = d.flatten(1).gather(1, at.flatten(1)).unflatten(1, (-1, len(dx)))
        shift = torch.zeros(*row.shape, 2, device=d.device)
        width = 2 * (1.15 * self.blur) ** 2
        for _ in range(5):
            x, y = dx - shift[..., :1], dy - shift[..., 1:]
            weight = patch * torch.exp(-(x * x + y * y) / width)
            total = weight.sum(-1).clamp_min(1e-6)
            move = torch.stack([(weight * x).sum(-1) / total, (weight * y).sum(-1) / total], -1)
            shift = (shift + 1.76 * move).clamp(-2.5, 2.5)
        pixel = torch.stack([column, row], -1).double() + shift.double()
        return torch.where(found[..., None], pixel, 0.0)


class SkyIndex:
    """Catalogue stars, their pairs sorted by angle, and a map from direction to nearest star."""

    CELLS = 1024  # per cube face side: 0.09 degrees
    REACH = 1.5e-3  # rad, how far from a star the map still points to it

    def __init__(self, band_nm, faintest: float, widest_rad: float, years: float, device):
        everything = StarCatalog.load(9.0)
        flux = photon_flux(everything.magnitude, everything.color, tuple(band_nm))
        # Rank by what the camera sees. Red stars look brighter to silicon than to the eye.
        zero = photon_flux(torch.zeros(1).double(), torch.zeros(1).double(), tuple(band_nm))
        magnitude = -2.5 * torch.log10(flux / zero)
        order = magnitude.argsort()
        order = order[magnitude[order] < faintest]
        self.star = everything.at(torch.full((len(order),), years).double(), order).to(device)
        self.magnitude = magnitude[order].to(device)
        self.device = device
        self._map()
        self._pairs(widest_rad)

    def _pairs(self, widest: float) -> None:
        """Pairs among the nine brightest stars of every neighbourhood, so none is left bare."""
        near = math.cos(math.radians(8))
        chosen: list[Tensor] = []
        for part in torch.arange(len(self.star), device=self.device).split(1024):
            close = self.star[part] @ self.star.mT > near
            brighter = close & (torch.arange(len(self.star), device=self.device) < part[:, None])
            chosen.append(part[brighter.sum(-1) < 9])
        pick = torch.cat(chosen)
        u = self.star[pick]
        i, j = torch.triu_indices(len(u), len(u), 1, device=self.device)
        angle = 2 * torch.asin(((u[i] - u[j]).norm(dim=-1) / 2).clamp(max=1))
        good = (angle < widest) & (angle > math.radians(1.5))
        angle, order = angle[good].sort()
        self.angle = angle.contiguous()
        self.first, self.second = pick[i[good][order]], pick[j[good][order]]

    def _cell(self, u: Tensor) -> Tensor:
        """Cell of the cube map that unit vectors [..., 3] fall in."""
        axis = u.abs().argmax(-1, keepdim=True)
        major = u.gather(-1, axis)[..., 0]
        a = u.gather(-1, (axis + 1) % 3)[..., 0] / major.abs()
        b = u.gather(-1, (axis + 2) % 3)[..., 0] / major.abs()
        face = 2 * axis[..., 0] + (major < 0)
        n = self.CELLS
        ia = ((a + 1) * (n / 2)).long().clamp(0, n - 1)
        ib = ((b + 1) * (n / 2)).long().clamp(0, n - 1)
        return (face * n + ia) * n + ib

    def _map(self) -> None:
        z = self.star
        x = F.normalize(F.cross(z, z.roll(1, -1)))
        y = F.cross(z, x)
        s = torch.linspace(-self.REACH, self.REACH, 13, dtype=torch.float64, device=self.device)
        a, b = (g.flatten() for g in torch.meshgrid(s, s, indexing="ij"))
        points = F.normalize(z[:, None] + a[:, None] * x[:, None] + b[:, None] * y[:, None])
        cell = self._cell(points).flatten()
        owner = torch.arange(len(z), device=self.device).repeat_interleave(len(a))
        far = (a * a + b * b).repeat(len(z)).argsort(descending=True)
        table = torch.full((6 * self.CELLS**2,), len(z), dtype=torch.int32)
        # Written from far to near on the CPU, where the last write is the one that stays.
        table[cell[far].cpu()] = owner[far].int().cpu()
        self.table = table.to(self.device)
        # One more entry stands for "no star", in an impossible place.
        self.lookup = torch.cat([z, z.new_full((1, 3), 9.0)])
        self.lookup32 = self.lookup.float()

    def nearest(self, u: Tensor) -> tuple[Tensor, Tensor]:
        """Star nearest to each direction, and its squared distance (rad^2)."""
        star = self.table[self._cell(u)].long()
        table = self.lookup if u.dtype == torch.float64 else self.lookup32
        return star, (table[star] - u).square().sum(-1)


@lru_cache(maxsize=4)
def sky_index(band, faintest: float, widest: float, year: int, device: str) -> SkyIndex:
    return SkyIndex(band, faintest, widest, float(year), device)


def calibration(camera: StarCamera, g: np.ndarray | None = None) -> StarCamera:
    """What a tracker believes about the lens. ``calibration_error_px`` is how far that puts a
    star from its real place, on average over the image, from each of three causes: the lens
    moved sideways, its focal length changed with temperature, or its distortion was measured badly.

    How it is wrong follows from the lens itself, or from four normal numbers ``g``.
    """
    e = camera.calibration_error_px
    if not e:
        return camera
    if g is None:
        g = np.random.default_rng(zlib.crc32(repr(camera.lens_key).encode())).normal(size=4)
    radius = 0.4 * min(camera.resolution)  # typical distance of a star from the middle, px
    slope = radius / camera.focal_px
    x, y = camera.principal_offset_px
    k1, *others = camera.distortion
    return camera.model_copy(
        update={
            "principal_offset_px": [x + e * g[0], y + e * g[1]],
            "focal_length_mm": camera.focal_length_mm * (1 + e * g[2] / radius),
            "distortion": [k1 + e * g[3] / radius / slope**2, *others],
        }
    )


class CatalogTracker:
    """Turn images into attitudes. ``cameras`` holds each camera's lens, see :func:`calibration`.

    Call it with images [B, H, W], years since J1991.25 [B], the velocity relative to the solar
    system [B, 3] in m/s for aberration, and which camera took each image.

    ``tolerance`` loosens all limits on where stars may be, up to 3 times. That helps when the lens
    has moved since its calibration, and makes wrong answers possible in very noisy images.
    """

    PAIRS_FROM = 8  # brightest stars that form pairs
    CHECK = 14  # brightest stars that a suggestion is tested on
    PAIR_ERROR = 2.2e-4  # rad, how far a measured angle may be off
    STAR_ERROR = 5.0e-4  # rad, how far a star may be from its place while testing

    def __init__(
        self,
        cameras: Sequence[StarCamera],
        device="cpu",
        faintest: float = 6.5,
        tolerance: float = 1.0,
    ):
        self.tolerance = tolerance
        self.device, self.cameras = device, [calibration(c) for c in cameras]
        self.finder = SpotFinder(cameras[0], device=device)
        self.lens = Lens(self.cameras, device)
        self.faintest = faintest
        i, j = torch.triu_indices(self.PAIRS_FROM, self.PAIRS_FROM, 1, device=device)
        order = (i + j).argsort(stable=True)
        self.i, self.j = i[order], j[order]

    def reset(self, index: Tensor, cameras: Sequence[StarCamera] | None = None) -> None:
        if cameras is not None:
            for i, c in zip(index.tolist(), cameras, strict=True):
                self.cameras[i] = calibration(c)
            self.lens = Lens(self.cameras, self.device)

    def __call__(
        self,
        images: Tensor,
        years: Tensor,
        motion: Tensor | None = None,
        camera: Tensor | None = None,
        chunk: int = 32,
    ) -> StarFix:
        b = len(images)
        if camera is None:
            camera = torch.arange(b, device=self.device) % len(self.cameras)
        motion = torch.zeros(b, 3).double() if motion is None else motion
        motion, camera = motion.to(self.device), camera.to(self.device)
        c = self.cameras[0]
        sky = sky_index(
            tuple(c.band_nm),
            self.faintest,
            math.radians(2 * c.half_diagonal_deg),
            round(float(years.double().mean())),
            str(torch.device(self.device)),
        )
        parts = []
        for k in range(0, b, chunk):
            s = slice(k, k + chunk)
            spots = self.finder(images[s].to(self.device))
            parts.append(self.solve(sky, spots, motion[s], camera[s]))
        return StarFix(
            *(torch.cat([getattr(p, f) for p in parts]) for f in StarFix.__annotations__)
        )

    def solve(self, sky: SkyIndex, spots: Spots, motion: Tensor, camera: Tensor) -> StarFix:
        n, k = spots.found.shape
        seen = self.lens.unproject(spots.pixel, camera[:, None].expand(n, k))
        q, support = self._recognise(sky, seen, spots.found)
        focal = self.lens.focal[camera]
        # Photon noise of the centroid, and a floor for what the blur model gets wrong.
        error = (1.3 * self.finder.blur / spots.snr.clamp_min(1)).square() + 0.03**2
        sigma2 = error / focal[:, None] ** 2
        beta = motion / LIGHT_SPEED
        ok, match = support >= 4, None
        for reach in (self.tolerance * r for r in (6e-4, 3e-4, 2.5e-4)):
            # Undo aberration before looking a direction up, and apply it to the stars found.
            u = F.normalize(F.rotate(F.conj(q)[:, None], seen) - beta[:, None])
            star, gap = sky.nearest(u)
            match = spots.found & (gap < reach**2 + 9 * sigma2)
            r = F.normalize(sky.lookup[star] + beta[:, None])
            weight = torch.where(match, 1 / sigma2, 0.0)
            enough = match.sum(-1) >= 3
            solved = davenport(seen, r, weight / weight.sum(-1, keepdim=True).clamp_min(1e-30))
            q = torch.where((ok & enough)[:, None], solved, q)
            ok = ok & enough
        count = match.sum(-1)
        brightest = spots.found[:, :10].sum(-1).clamp_min(1)
        # Five recognised stars are never chance. Four are enough if nearly all are recognised.
        share = match[:, :10].sum(-1) / brightest
        ok = ok & ((count >= 5) & (share >= 0.3) | (count == 4) & (share >= 0.8))
        eye = torch.eye(3, dtype=torch.float64, device=self.device)
        info = (weight[..., None, None] * (eye - seen[..., None] * seen[..., None, :])).sum(1)
        info = torch.where(ok[:, None, None], info, eye)
        spread = torch.linalg.inv(info).diagonal(dim1=-2, dim2=-1).clamp_min(0).sqrt()
        return StarFix(F.canonical(q), spread, ok, torch.where(ok, count, 0))

    def _recognise(self, sky: SkyIndex, seen: Tensor, found: Tensor) -> tuple[Tensor, Tensor]:
        """The attitude that explains most stars, and how many it explains."""
        n = len(seen)
        i, j = self.i, self.j
        a, b = seen[:, i], seen[:, j]  # [B, P, 3]
        angle = 2 * torch.asin(((a - b).norm(dim=-1) / 2).clamp(max=1))
        use = found[:, i] & found[:, j] & (angle > math.radians(2))
        slack = self.tolerance * self.PAIR_ERROR
        low = torch.searchsorted(sky.angle, angle - slack)
        high = torch.searchsorted(sky.angle, angle + slack)
        size = torch.where(use, high - low, 0).flatten()
        total = int(size.sum())
        best_q = torch.zeros(n, 4, dtype=torch.float64, device=self.device)
        best_q[:, 0] = 1
        if not total:
            return best_q, torch.zeros(n, dtype=torch.long, device=self.device)
        pair = torch.arange(len(size), device=self.device).repeat_interleave(size)
        start = size.cumsum(0) - size
        row = low.flatten()[pair] + torch.arange(total, device=self.device) - start[pair]

        # Other stars, as coordinates in axes made from the pair.
        def axes(u: Tensor, v: Tensor) -> Tensor:
            mid, across = F.normalize(u + v), F.normalize(v - u)
            return torch.stack([mid, across, F.cross(mid, across)], -1)

        body = axes(a, b)  # [B, P, 3, 3]
        check = seen[:, : self.CHECK]
        local = (check[:, None] @ body).flatten(0, 1).float()  # [B * P, C, 3]
        there = found[:, : self.CHECK]
        c1, c2 = sky.star[sky.first[row]], sky.star[sky.second[row]]
        sky_axes = axes(c1, c2)  # [H, 3, 3]
        frame = pair // len(i)
        votes = torch.zeros(2, total, dtype=torch.int32, device=self.device)
        flip = torch.tensor([1.0, -1.0, -1.0], device=self.device)
        for turn in (0, 1):  # which end of the pair is which
            A = sky_axes.float() * (flip if turn else 1.0)
            for part in torch.arange(total, device=self.device).split(200_000):
                u = local[pair[part]] @ A[part].mT
                _, gap = sky.nearest(u)
                hit = (gap < (self.tolerance * self.STAR_ERROR) ** 2) & there[frame[part]]
                votes[turn, part] = hit.sum(-1).int()
        score, turn = votes.max(0)
        top = torch.zeros(n, dtype=torch.int32, device=self.device)
        top = top.scatter_reduce(0, frame, score, "amax")
        winner = torch.full((n,), total, device=self.device)
        candidate = torch.where(score == top[frame], torch.arange(total, device=self.device), total)
        winner = winner.scatter_reduce(0, frame, candidate, "amin")
        has = winner < total
        w = winner[has]
        A = sky_axes[w] * torch.where(turn[w][:, None, None] == 1, flip.double(), 1.0)
        # Columns of A are the pair's axes in N and columns of ``body`` the same axes in S.
        C_SN = body.flatten(0, 1)[pair[w]] @ A.mT
        best_q[has] = F.from_dcm(C_SN)
        return best_q, top.long()


class Fallback:
    """Two star trackers with one lens calibration: the second looks at the images where the first
    finds no answer."""

    def __init__(self, first, second):
        self.first, self.second = first, second

    def reset(self, index: Tensor, cameras: Sequence[StarCamera] | None = None) -> None:
        self.first.reset(index, cameras)
        self.second.reset(index, cameras)

    def __call__(self, images, years, motion=None, camera=None, **how) -> StarFix:
        if camera is None:
            camera = torch.arange(len(images), device=self.first.device) % self.first.lens.n
        fix = self.first(images, years, motion, camera, **how)
        miss = (~fix.valid).nonzero()[:, 0]
        if not len(miss):
            return fix
        part = lambda x: None if x is None else x[miss.to(x.device)]
        other = self.second(*map(part, (images, years, motion, camera)), **how)
        out = {f: getattr(fix, f).clone() for f in StarFix.__annotations__}
        for name, value in out.items():
            value[miss[other.valid]] = getattr(other, name)[other.valid]
        return StarFix(**out)
