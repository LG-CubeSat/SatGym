"""Earth, Moon and Sun as seen by the camera.

A layer is any callable ``layer(view) -> Tensor | None`` returning radiance as a fraction of
a white surface facing the Sun at 1 AU, [B, H, W]. Pass other layers to the renderer to replace
these, for example with a textured Earth.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import torch
from torch import Tensor

from cubesat_adcs import frames as F

EARTH_A, EARTH_B = 6378137.0, 6356752.3
MOON_RADIUS = 1737400.0
MOON_ALBEDO = 0.12  # geometric; gives V = -12.7 at full Moon
SUN_RADIUS = 6.957e8
AU = 1.495978707e11


@dataclass(frozen=True)
class View:
    """B frames at one instant, in sensor axes, float32."""

    rays: Tensor  # [B, H, W, 3], or [1, H, W, 3] if all frames share a lens
    focal: Tensor  # [B], pixels per radian at the centre
    to_earth: Tensor  # [B, 3], m
    to_sun: Tensor
    to_moon: Tensor
    pole: Tensor
    sun_at_earth: Tensor  # [B, 3], unit
    illumination: Tensor
    albedo: Tensor
    glow: Tensor


def _dot(rays: Tensor, v: Tensor) -> Tensor:
    if len(rays) == 1:  # one matrix product instead of one per frame
        return (v @ rays[0].flatten(0, 1).T).unflatten(1, rays.shape[1:3])
    return torch.einsum("bhwi,bi->bhw", rays, v)


def _b(x: Tensor) -> Tensor:
    return x[:, None, None]


def earthshine(
    position: Tensor, sun: Tensor, albedo: Tensor, points: int = 200
) -> tuple[Tensor, Tensor]:
    """The sunlit ground a spacecraft can see, as patches of a uniform Lambertian sphere.

    From positions relative to the Earth's centre [..., 3], returns unit vectors to each patch
    [..., points, 3] and the light it sends onto a surface facing it [..., points], as a
    fraction of sunlight at 1 AU.
    """
    r = position.norm(dim=-1, keepdim=True)
    up, cos_cap = position / r, EARTH_A / r
    k = torch.arange(points, device=position.device, dtype=position.dtype)
    z = 1 - (1 - cos_cap) * (k + 0.5) / points
    phi = k * math.pi * (3 - math.sqrt(5))
    rho = torch.sqrt((1 - z**2).clamp_min(0))
    e1 = F.normalize(F.cross(up, up.roll(1, -1) + 0.5))
    e2 = F.cross(up, e1)
    ground = (
        z[..., None] * up[..., None, :]
        + (rho * torch.cos(phi))[..., None] * e1[..., None, :]
        + (rho * torch.sin(phi))[..., None] * e2[..., None, :]
    )
    to_ground = EARTH_A * ground - position[..., None, :]
    distance = to_ground.norm(dim=-1)
    look = to_ground / distance[..., None]
    sun_distance = sun.norm(dim=-1, keepdim=True)
    lit = (ground @ (sun / sun_distance)[..., None])[..., 0].clamp_min(0)
    leaving = -F.dot(ground, look).clamp_max(0)
    area = 2 * math.pi * EARTH_A**2 * (1 - cos_cap) / points
    strength = (albedo[..., None] / math.pi) * lit * leaving * area / distance**2
    return look, strength * (AU / sun_distance) ** 2


def earth(v: View) -> Tensor:
    """A Lambertian ellipsoid with a day side, a night side and a glowing limb.

    Stretching space by EARTH_A / EARTH_B along the pole turns the ellipsoid into a sphere. The
    products below are written out in terms of the unstretched vectors, because three numbers
    per pixel are much cheaper than several vectors.
    """
    stretch = (EARTH_A / EARTH_B) ** 2 - 1
    eye = -v.to_earth / EARTH_A

    def product(a: Tensor, b: Tensor) -> Tensor:
        """Dot product [B, 1, 1] of two vectors after stretching both."""
        flat = (a * b).sum(-1) + stretch * (a * v.pole).sum(-1) * (b * v.pole).sum(-1)
        return _b(flat)

    ray_pole = _dot(v.rays, v.pole)
    length = (1 + stretch * ray_pole.square()).sqrt()  # of the stretched ray
    eye_pole, sun_pole = _b((eye * v.pole).sum(-1)), _b((v.sun_at_earth * v.pole).sum(-1))
    eye2 = product(eye, eye)
    along = -(_dot(v.rays, eye) + stretch * eye_pole * ray_pole) / length
    rho2 = eye2 - along.square()  # closest approach to the centre, in Earth radii
    rho = rho2.clamp_min(0).sqrt()
    ahead = along > 0
    horizon = (eye2 - 1).clamp_min(1e-6).sqrt()  # distance to the limb
    disc = (0.5 - (rho - 1) * _b(v.focal) / horizon).clamp(0, 1) * ahead

    # The surface normal at eye + t * ray is that point, stretched twice along the pole.
    t = (along - (1 - rho2).clamp_min(0).sqrt()) / length
    sun_eye = product(eye, v.sun_at_earth)
    sun_ray = _dot(v.rays, v.sun_at_earth) + stretch * sun_pole * ray_pole
    pole_hit = (1 + stretch) * (eye_pole + t * ray_pole).square()  # stretched, squared
    lit = (sun_eye + t * sun_ray) / (1 + stretch * pole_hit).sqrt()
    ground = _b(v.albedo) * lit.clamp_min(0)

    nearest = (sun_eye + along / length * sun_ray) / rho.clamp_min(1e-6)
    twilight = ((nearest + 0.1) / 0.4).clamp(0, 1)
    air = _b(v.glow) * 0.15 * twilight * torch.exp(-(rho - 1).clamp_min(0) * EARTH_A / 8000.0)
    return torch.lerp(air * ahead, ground, disc)


def _disc(v: View, to_body: Tensor, radius: float) -> tuple[Tensor, Tensor, Tensor]:
    """Coverage of a distant sphere, and the ray's offset from its centre in radii."""
    distance = to_body.norm(dim=-1, keepdim=True)
    towards = to_body / distance
    c = _dot(v.rays, towards)
    offset = (v.rays - c[..., None] * towards[:, None, None]) * _b(distance[:, 0] / radius)[
        ..., None
    ]
    rho = offset.norm(dim=-1)
    pixels = (rho - 1) * _b(v.focal * radius / distance[:, 0])
    return (0.5 - pixels).clamp(0, 1) * (c > 0), offset, towards


def moon(v: View) -> Tensor:
    """A Lommel-Seeliger sphere, evenly bright when full, with the right phase."""
    disc, offset, towards = _disc(v, v.to_moon, MOON_RADIUS)
    facing = (1 - offset.square().sum(-1)).clamp_min(0).sqrt()
    normal = offset - facing[..., None] * towards[:, None, None]
    sun = v.to_sun - v.to_moon
    lit = _dot(normal, sun / sun.norm(dim=-1, keepdim=True)).clamp_min(0)
    return disc * MOON_ALBEDO * 2 * lit / (lit + facing + 1e-6)


def sun(v: View) -> Tensor:
    disc, _, _ = _disc(v, v.to_sun, SUN_RADIUS)
    # A white surface facing the Sun has radiance E / pi; the Sun's own is E / (pi sin^2 a).
    brightness = (v.to_sun.norm(dim=-1) / SUN_RADIUS) ** 2
    return disc * _b(brightness * v.illumination)
