"""A learned star tracker: one image in, one attitude out, with no catalogue on board."""

from __future__ import annotations

import torch
from torch import Tensor, nn

from cubesat_adcs import frames as F
from cubesat_adcs.algorithms.determination.star_tracker import StarFix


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

    The image size must be a multiple of 32. Where in the image a star is matters most, so the
    last layers see every place separately instead of an average.
    """

    def __init__(self, black: float, height: int = 512, width: int = 512, size: int = 48):
        super().__init__()
        self.settings = {"black": black, "height": height, "width": width, "size": size}
        self.black = black
        self.enter = nn.Conv2d(2, size, 7, 4, 3)
        sizes, blocks = (size, 2 * size, 4 * size, 6 * size), (2, 2, 4, 2)
        layers: list[nn.Module] = []
        for k, (channels, count) in enumerate(zip(sizes, blocks, strict=True)):
            if k:
                layers += [
                    nn.GroupNorm(1, sizes[k - 1]),
                    nn.Conv2d(sizes[k - 1], channels, 2, 2),
                ]
            layers += [_Block(channels) for _ in range(count)]
        self.body = nn.Sequential(*layers)
        self.squeeze = nn.Conv2d(sizes[-1], 32, 1)
        self.head = nn.Sequential(
            nn.GroupNorm(1, 32),
            nn.Flatten(),
            nn.Linear(32 * (height // 32) * (width // 32), 1536),
            nn.GELU(),
            nn.Linear(1536, 1536),
            nn.GELU(),
            nn.Linear(1536, 12),
        )

    def look(self, image: Tensor) -> Tensor:
        """Brightness above the local sky, on two scales, so faint and bright stars both show."""
        x = (image.float() - self.black)[:, None]
        sky = nn.functional.avg_pool2d(x.clamp(max=60), 32)
        sky = nn.functional.interpolate(sky, size=x.shape[-2:], mode="nearest")
        x = x - sky
        return torch.cat([torch.asinh(x / 8) / 3, torch.asinh(x / 200)], 1)

    def forward(self, image: Tensor) -> tuple[Tensor, Tensor]:
        y = self.head(self.squeeze(self.body(self.enter(self.look(image)))))
        return y[:, :9].unflatten(1, (3, 3)), y[:, 9:].clamp(-9, 1.5)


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
