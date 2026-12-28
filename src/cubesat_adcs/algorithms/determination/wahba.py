"""Attitude from two or more directions seen at one moment."""

from __future__ import annotations

import torch
from torch import Tensor

from cubesat_adcs import frames as F


def triad(b1: Tensor, b2: Tensor, r1: Tensor, r2: Tensor) -> Tensor:
    """``q_BN`` from two unit vectors in body (b) and inertial (r) axes. Trusts the first more."""

    def axes(a: Tensor, b: Tensor) -> Tensor:
        n = F.normalize(F.cross(a, b))
        return torch.stack([a, n, F.cross(a, n)], -1)

    return F.from_dcm(axes(b1, b2) @ axes(r1, r2).mT)


def _profile(b: Tensor, r: Tensor, w: Tensor) -> tuple[Tensor, Tensor, Tensor]:
    m = (w[..., None, None] * b[..., None] * r[..., None, :]).sum(-3)
    z = torch.stack(
        [
            m[..., 1, 2] - m[..., 2, 1],
            m[..., 2, 0] - m[..., 0, 2],
            m[..., 0, 1] - m[..., 1, 0],
        ],
        -1,
    )
    return m + m.mT, z, m.diagonal(dim1=-2, dim2=-1).sum(-1)


def davenport(b: Tensor, r: Tensor, w: Tensor) -> Tensor:
    """Least-squares ``q_BN`` for directions [..., K, 3] with weights [..., K], by eigenvectors."""
    s, z, trace = _profile(b, r, w)
    k = torch.empty(*trace.shape, 4, 4, dtype=b.dtype, device=b.device)
    k[..., 0, 0] = trace
    k[..., 0, 1:] = k[..., 1:, 0] = z
    k[..., 1:, 1:] = s - trace[..., None, None] * torch.eye(3, dtype=b.dtype, device=b.device)
    return F.canonical(torch.linalg.eigh(k).eigenvectors[..., -1])


def quest(b: Tensor, r: Tensor, w: Tensor, steps: int = 6) -> Tensor:
    """The same answer as :func:`davenport` without an eigenvalue solver (Shuster, 1981).

    A half turn makes the usual formula divide by zero, so the problem is solved from four
    starting frames and the best conditioned one is kept.
    """
    flips = b.new_tensor([[1, 1, 1], [1, -1, -1], [-1, 1, -1], [-1, -1, 1]])
    eye = torch.eye(3, dtype=b.dtype, device=b.device)
    s, z, trace = _profile(b[..., None, :, :], r[..., None, :, :] * flips[:, None], w[..., None, :])
    kappa = _adjugate_trace(s)
    delta = torch.linalg.det(s)
    a = trace**2 - kappa
    bb = trace**2 + F.dot(z, z)
    sz = F.matvec(s, z)
    c = delta + F.dot(z, sz)
    d = F.dot(sz, sz)
    x = w.sum(-1)[..., None].expand_as(trace)
    for _ in range(steps):  # Newton, from just above the largest root
        value = (x * x - a) * (x * x - bb) - c * x + c * trace - d
        slope = 2 * x * (2 * x * x - a - bb) - c
        x = x - value / torch.where(slope.abs() < 1e-12, torch.ones_like(slope), slope)
    alpha = x * x - trace**2 + kappa
    beta = x - trace
    gamma = (x + trace) * alpha - delta
    m = alpha[..., None, None] * eye + beta[..., None, None] * s + s @ s
    q = torch.cat([gamma[..., None], F.matvec(m, z)], -1)
    size = q.norm(dim=-1)
    best = size.argmax(-1)[..., None, None].expand(*size.shape[:-1], 1, 4)
    q = F.normalize(q.gather(-2, best)[..., 0, :])
    turns = b.new_tensor([[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]])
    return F.canonical(F.mul(turns[size.argmax(-1)], q))


def _adjugate_trace(s: Tensor) -> Tensor:
    t = s.diagonal(dim1=-2, dim2=-1).sum(-1)
    return (t**2 - (s @ s).diagonal(dim1=-2, dim2=-1).sum(-1)) / 2
