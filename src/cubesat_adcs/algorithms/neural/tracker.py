"""A learned star tracker: one image in, one attitude out, with no catalogue on board."""

from __future__ import annotations

import math

import torch
from torch import Tensor, nn

from cubesat_adcs import frames as F
from cubesat_adcs.algorithms.determination.star_tracker import StarFix
from cubesat_adcs.optics.catalog import StarCatalog
from cubesat_adcs.optics.geometry import Lens
from cubesat_adcs.optics.photometry import photon_flux


class _Block(nn.Module):
    def __init__(self, width: int):
        super().__init__()
        self.near = nn.Conv2d(width, width, 7, padding=3, groups=width)
        self.norm = nn.GroupNorm(1, width)
        self.wide, self.back = nn.Conv2d(width, 4 * width, 1), nn.Conv2d(4 * width, width, 1)
        self.size = nn.Parameter(torch.full((1, width, 1, 1), 0.1))

    def forward(self, x: Tensor) -> Tensor:
        y = self.back(nn.functional.gelu(self.wide(self.norm(self.near(x)))))
        return x + self.size * y


def nearest_rotation(m: Tensor) -> Tensor:
    """The rotation closest to a 3 x 3 matrix. Smooth, unlike quaternions or Euler angles."""
    u, _, vt = torch.linalg.svd(m.float())
    flip = torch.det(u @ vt)
    d = torch.stack([torch.ones_like(flip), torch.ones_like(flip), flip], -1)
    return (u * d[..., None, :]) @ vt


class StarNet(nn.Module):
    """Raw image [B, H, W] to a matrix [B, 3, 3] near the attitude, and log of sigma [B, 3].

    :meth:`cells` first shrinks the image to a coarse grid that keeps, for every cell, how much
    starlight it holds and exactly where. Convolutions then recognise the pattern. The last
    layers see every place separately, because where a star is matters most.
    """

    CELL = 8  # pixels

    def __init__(
        self, black: float, noise: float, height: int = 512, width: int = 512, size: int = 96
    ):
        super().__init__()
        self.settings = {
            "black": black,
            "noise": noise,
            "height": height,
            "width": width,
            "size": size,
        }
        self.black, self.noise = black, noise
        self.register_buffer("ramp", torch.arange(self.CELL) - (self.CELL - 1) / 2, False)
        stages, layers = (size, 2 * size, 4 * size), []
        for k, channels in enumerate(stages):
            before = 5 if k == 0 else stages[k - 1]
            layers.append(nn.Conv2d(before, channels, 2, 2))
            layers += [_Block(channels) for _ in range(2)]
        self.body = nn.Sequential(*layers)
        self.squeeze = nn.Conv2d(stages[-1], 64, 1)
        places = (height // self.CELL // 8) * (width // self.CELL // 8)
        self.enter = nn.Sequential(nn.Flatten(), nn.Linear(64 * places, 1024))
        self.think = nn.ModuleList(
            nn.Sequential(
                nn.LayerNorm(1024), nn.Linear(1024, 1024), nn.GELU(), nn.Linear(1024, 1024)
            )
            for _ in range(3)
        )
        self.leave = nn.Sequential(nn.LayerNorm(1024), nn.Linear(1024, 12))

    def prepare(self, image: Tensor) -> Tensor:
        """What :meth:`solve` takes. Every star tracker network has this pair."""
        return self.cells(image)

    def cells(self, image: Tensor) -> Tensor:
        """Starlight in counts, and its mean column and row, per cell [B, 3, H / 8, W / 8]."""
        x = (image.float() - self.black)[:, None]
        sky = nn.functional.avg_pool2d(x.clamp(max=60), 32)
        sky = nn.functional.interpolate(sky, size=x.shape[-2:], mode="nearest")
        x = x - sky
        # Averaging nine pixels first leaves single noisy ones below the threshold.
        lit = nn.functional.avg_pool2d(x, 3, 1, 1) > 2 * self.noise
        x = nn.functional.max_pool2d(lit.float(), 3, 1, 1) * x.clamp(min=0)
        n = self.CELL
        rows, columns = x.shape[2] // n, x.shape[3] // n
        x = x.reshape(-1, rows, n, columns, n).transpose(2, 3)  # [B, rows, columns, n, n]
        total = x.sum((-1, -2))
        across, down = (x.sum(-2) * self.ramp).sum(-1), (x.sum(-1) * self.ramp).sum(-1)
        return torch.stack([total, across / (total + 1), down / (total + 1)], 1)

    @staticmethod
    def features(cells: Tensor) -> Tensor:
        light, place = cells[:, :1], cells[:, 1:] / 4
        there = (light > 0).to(light.dtype)
        return torch.cat([torch.asinh(light / 50) / 3, there, place * there, light / 3e3], 1)

    def solve(self, cells: Tensor) -> tuple[Tensor, Tensor]:
        y = self.enter(self.squeeze(self.body(self.features(cells))))
        for layer in self.think:
            y = y + layer(y)
        y = self.leave(y)
        return y[:, :9].unflatten(1, (3, 3)), y[:, 9:].clamp(-9.0, 1.5)

    def forward(self, image: Tensor) -> tuple[Tensor, Tensor]:
        return self.solve(self.cells(image))


class StarPatterns:
    """Endless made-up skies in the form of :meth:`StarNet.cells`, a hundred times faster than
    rendering images. Good for learning the sky; rendered images then teach the camera's flaws.
    """

    def __init__(self, cameras, device="cuda", years: float = 35.6):
        c = cameras[0]
        self.lens, self.device, self.n = Lens(cameras, device), device, len(cameras)
        catalog = StarCatalog.load(8.0)
        flux = photon_flux(catalog.magnitude, catalog.color, tuple(c.band_nm))
        area = math.pi / 4 * (c.aperture_mm * 1e-3) ** 2
        light = flux * area * c.exposure_s * c.quantum_efficiency / c.gain
        keep = (light > 25).nonzero()[:, 0]
        self.star = catalog.at(torch.full((len(keep),), years).double(), keep).float().to(device)
        self.light, self.top = light[keep].float().to(device), 2**c.bit_depth - 1
        self.reach = math.cos(math.radians(c.half_diagonal_deg))
        self.blur, self.gain = math.hypot(c.blur_px, 0.29), c.gain
        self.noise = math.hypot(c.read_noise_e / c.gain, 0.29)

    def stars(self, n: int, extra: float | Tensor, within: float) -> tuple[Tensor, ...]:
        """Image number, pixel, counts, and whether it is real, for every star of ``n`` images,
        then the ``n`` true attitudes. ``extra`` false stars or hot pixels on average, one number or [n].

        Attitudes are at most ``within`` radians from the identity, evenly spread.
        """
        device = self.device
        angle = torch.linspace(0, within, 4096, device=device)
        share = angle - torch.sin(angle)
        pick = torch.searchsorted(share / share[-1], torch.rand(n, device=device)).clamp(max=4095)
        axis = F.normalize(torch.randn(n, 3, device=device))
        q = F.canonical(F.from_rotvec(axis * angle[pick][:, None]))
        axis = F.to_dcm(q)[:, 2]
        frame, star = (axis @ self.star.mT > self.reach).nonzero(as_tuple=True)
        beta = 1e-4 * F.normalize(torch.randn(n, 3, device=device))
        u = F.rotate(q[frame], self.star[star] + beta[frame])
        camera = torch.randint(0, self.n, (n,), device=device)[frame]
        place = self.lens.project(u, camera).float()
        light = self.light[star] * torch.exp(0.05 * torch.randn(len(star), device=device))
        false = torch.poisson(torch.ones(n, device=device) * extra).long()
        who = torch.arange(n, device=device).repeat_interleave(false)
        size = place.new_tensor([self.lens.width, self.lens.height])
        frame, place = (
            torch.cat([frame, who]),
            torch.cat([place, torch.rand(len(who), 2, device=device) * size]),
        )
        light = torch.cat([light, 40 / torch.rand(len(who), device=device).clamp_min(0.02)])
        real = torch.arange(len(light), device=device) < len(star)
        return frame, place, light, real, q

    def batch(self, n: int, extra: float = 3.0, within: float = math.pi) -> tuple[Tensor, Tensor]:
        """Cells [n, 3, rows, columns] and true attitudes, see :meth:`stars`."""
        device, cell = self.device, StarNet.CELL
        frame, place, light, _, q = self.stars(n, extra, within)
        size = place.new_tensor([self.lens.width, self.lens.height])
        noise = 6 * torch.randn(len(light), device=device)
        # Some light falls outside the lit pixels, and faint stars may stay below the noise.
        light = 0.9 * light + noise
        inside = ((place > 0) & (place < size - 1)).all(-1) & (light > 38)
        inside &= torch.rand(len(light), device=device) > 0.02
        frame, place, light = frame[inside], place[inside], light[inside]
        place = place + (4 / light.clamp_min(10))[:, None] * torch.randn_like(place)
        columns, rows = self.lens.width // cell, self.lens.height // cell
        out = torch.zeros(n * rows * columns, 3, device=device)
        # Share each star among the cells that its image touches.
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                step = place.new_tensor([dx, dy])
                at = ((place + 0.5) / cell).floor() + step
                low, high = at * cell - 0.5, (at + 1) * cell - 0.5
                part, mean = self._slice(place, low, high)
                seen = light * part.prod(-1)
                ok = (seen > 12) & (at >= 0).all(-1) & (at < at.new_tensor([columns, rows])).all(-1)
                index = ((frame * rows + at[:, 1].long()) * columns + at[:, 0].long())[ok]
                offset = mean - (low + high) / 2
                value = torch.stack([seen, seen * offset[:, 0], seen * offset[:, 1]], -1)
                out.index_add_(0, index, value[ok])
        out[:, 1:] /= out[:, :1] + 1
        return out.view(n, rows, columns, 3).permute(0, 3, 1, 2), q

    def _slice(self, x: Tensor, low: Tensor, high: Tensor) -> tuple[Tensor, Tensor]:
        """Share of a Gaussian between two limits, and its mean position there."""
        a, b = (low - x) / self.blur, (high - x) / self.blur
        part = (torch.special.ndtr(b) - torch.special.ndtr(a)).clamp_min(1e-6)
        slope = (torch.exp(-a * a / 2) - torch.exp(-b * b / 2)) / math.sqrt(2 * math.pi)
        return part, (x + self.blur * slope / part).clamp(low, high)


class NeuralTracker:
    """:class:`StarNet` behind the same interface as the catalogue star tracker."""

    def __init__(self, net: StarNet, device="cpu", trust_rad: float = 0.1):
        self.net, self.device, self.trust = net.to(device).eval(), device, trust_rad

    @torch.no_grad()
    def __call__(self, images: Tensor, years=None, motion=None, camera=None) -> StarFix:
        parts = [self.net(x.to(self.device)) for x in images.split(256)]
        m, log_sigma = (torch.cat(x) for x in zip(*parts, strict=True))
        q = F.canonical(F.from_dcm(nearest_rotation(m).double()))
        sigma = log_sigma.double().exp()
        ok = sigma.amax(-1) < self.trust
        return StarFix(q, sigma, ok, torch.zeros_like(ok, dtype=torch.long))
