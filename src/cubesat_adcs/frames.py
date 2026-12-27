"""Attitude and frame conversions, batched in PyTorch.

Conventions, used everywhere in the package:

* ``q_BN`` is a unit quaternion, scalar first, and is *passive*: ``to_dcm(q_BN)`` maps
  components from the inertial frame N to the body frame B. This matches Basilisk's Euler
  parameters and MRPs. LG flight software stores the same rotation scalar last.
* Frames: N inertial (J2000), P Earth-fixed, O orbital (z nadir, y opposite the orbit
  normal), B body (origin at the geometric centre), S sensor.
* Composition reads left to right: ``q_SN = mul(q_BN, q_SB)``.
* Quaternions q and -q are the same attitude. Functions here return the one with q0 >= 0
  unless noted.
"""

from __future__ import annotations

import torch
from torch import Tensor

WGS84_A = 6378137.0
WGS84_F = 1 / 298.257223563


def normalize(v: Tensor) -> Tensor:
    return v / v.norm(dim=-1, keepdim=True).clamp_min(1e-300 if v.dtype == torch.float64 else 1e-30)


def dot(a: Tensor, b: Tensor) -> Tensor:
    return (a * b).sum(-1)


def cross(a: Tensor, b: Tensor) -> Tensor:
    """Cross product that broadcasts like other operators, unlike ``torch.linalg.cross``."""
    return torch.linalg.cross(*torch.broadcast_tensors(a, b), dim=-1)


def matvec(m: Tensor, v: Tensor) -> Tensor:
    return (m @ v.unsqueeze(-1)).squeeze(-1)


def skew(v: Tensor) -> Tensor:
    x, y, z = v.unbind(-1)
    o = torch.zeros_like(x)
    return torch.stack([o, -z, y, z, o, -x, -y, x, o], -1).reshape(*v.shape[:-1], 3, 3)


def canonical(q: Tensor) -> Tensor:
    return torch.where(q[..., :1] < 0, -q, q)


def conj(q: Tensor) -> Tensor:
    return torch.cat([q[..., :1], -q[..., 1:]], -1)


def mul(a: Tensor, b: Tensor) -> Tensor:
    """Hamilton product. With passive quaternions, ``mul(q_BN, q_SB)`` is ``q_SN``."""
    a0, av, b0, bv = a[..., :1], a[..., 1:], b[..., :1], b[..., 1:]
    return torch.cat(
        [
            a0 * b0 - (av * bv).sum(-1, keepdim=True),
            a0 * bv + b0 * av + cross(av, bv),
        ],
        -1,
    )


def to_dcm(q: Tensor) -> Tensor:
    q0, qv = q[..., :1, None], q[..., 1:]
    eye = torch.eye(3, dtype=q.dtype, device=q.device)
    outer = qv.unsqueeze(-1) * qv.unsqueeze(-2)
    return (q0**2 - dot(qv, qv)[..., None, None]) * eye + 2 * outer - 2 * q0 * skew(qv)


def from_dcm(c: Tensor) -> Tensor:
    """Sheppard's method: solve from whichever component is largest."""
    t = c.diagonal(dim1=-2, dim2=-1).sum(-1)
    d = c.diagonal(dim1=-2, dim2=-1)
    sq = torch.cat([(1 + t)[..., None], 1 + 2 * d - t[..., None]], -1) / 4
    a = c[..., 1, 2] - c[..., 2, 1]
    b = c[..., 2, 0] - c[..., 0, 2]
    e = c[..., 0, 1] - c[..., 1, 0]
    f = c[..., 0, 1] + c[..., 1, 0]
    g = c[..., 2, 0] + c[..., 0, 2]
    h = c[..., 1, 2] + c[..., 2, 1]
    s0, s1, s2, s3 = (4 * sq).unbind(-1)
    rows = torch.stack(
        [
            torch.stack([s0, a, b, e], -1),
            torch.stack([a, s1, f, g], -1),
            torch.stack([b, f, s2, h], -1),
            torch.stack([e, g, h, s3], -1),
        ],
        -2,
    )
    k = sq.argmax(-1)[..., None, None].expand(*sq.shape[:-1], 1, 4)
    return canonical(normalize(rows.gather(-2, k).squeeze(-2)))


def from_mrp(s: Tensor) -> Tensor:
    n = dot(s, s)[..., None]
    return canonical(torch.cat([1 - n, 2 * s], -1) / (1 + n))


def to_mrp(q: Tensor) -> Tensor:
    q = canonical(q)
    return q[..., 1:] / (1 + q[..., :1])


def rotate(q_BN: Tensor, v_N: Tensor) -> Tensor:
    """Components of a vector in B, given its components in N."""
    q0, qv = q_BN[..., :1], q_BN[..., 1:]
    t = 2 * cross(v_N, qv)
    return v_N + q0 * t + cross(t, qv)


def from_rotvec(phi: Tensor) -> Tensor:
    """Quaternion ``q_SB`` when frame S is B turned by the rotation vector ``phi``."""
    angle = phi.norm(dim=-1, keepdim=True)
    return torch.cat([torch.cos(angle / 2), phi * torch.sinc(angle / (2 * torch.pi)) / 2], -1)


def to_rotvec(q: Tensor) -> Tensor:
    q = canonical(q)
    n = q[..., 1:].norm(dim=-1, keepdim=True)
    angle = 2 * torch.atan2(n, q[..., :1])
    return torch.where(n > 1e-12, angle / n.clamp_min(1e-300), torch.full_like(n, 2)) * q[..., 1:]


def error_angle(a: Tensor, b: Tensor) -> Tensor:
    """Angle in radians between two attitudes. Accurate for very small angles."""
    return to_rotvec(mul(conj(a), b)).norm(dim=-1)


def slerp(a: Tensor, b: Tensor, s: Tensor) -> Tensor:
    return normalize(mul(a, from_rotvec(s[..., None] * to_rotvec(mul(conj(a), b)))))


def integrate(q_BN: Tensor, omega_B: Tensor, dt: float) -> Tensor:
    """Advance the attitude with a body rate held constant for ``dt`` seconds."""
    return normalize(mul(q_BN, from_rotvec(omega_B * dt)))


def to_scalar_last(q: Tensor) -> Tensor:
    return torch.cat([q[..., 1:], q[..., :1]], -1)


def from_scalar_last(q: Tensor) -> Tensor:
    return torch.cat([q[..., 3:], q[..., :3]], -1)


def orbital_dcm(r_N: Tensor, v_N: Tensor) -> Tensor:
    """[ON]: z to nadir, y opposite the orbit normal, x completing (along velocity if circular)."""
    z = -normalize(r_N)
    y = -normalize(cross(r_N, v_N))
    return torch.stack([cross(y, z), y, z], -2)


def ecef_to_geodetic(r_P: Tensor) -> tuple[Tensor, Tensor, Tensor]:
    """WGS84 latitude (rad), longitude (rad) and height (m), by fixed-point iteration."""
    x, y, z = r_P.unbind(-1)
    e2 = WGS84_F * (2 - WGS84_F)
    p = torch.hypot(x, y)
    lat = torch.atan2(z, p * (1 - e2))
    for _ in range(6):
        n = WGS84_A / torch.sqrt(1 - e2 * torch.sin(lat) ** 2)
        lat = torch.atan2(z + e2 * n * torch.sin(lat), p)
    n = WGS84_A / torch.sqrt(1 - e2 * torch.sin(lat) ** 2)
    height = p * torch.cos(lat) + z * torch.sin(lat) - WGS84_A**2 / n
    return lat, torch.atan2(y, x), height
