"""Orbit, Sun, Earth rotation and magnetic field as flight software would compute them.

These are short standard formulas, independent of the simulator's own ephemerides. They are good
to about 0.01 degrees, well below the errors of the sensors they are compared with.
"""

from __future__ import annotations

import math
from datetime import UTC, datetime
from functools import lru_cache

import numpy as np
import torch
from torch import Tensor

from cubesat_adcs import frames as F
from cubesat_adcs.algorithms.design import Design, Mission

MU = 3.986004415e14
RE = 6378136.6
J2 = 1.0826e-3
SPIN = 7.292115e-5
AU = 1.495978707e11
J2000 = datetime(2000, 1, 1, 12, tzinfo=UTC)
RAD = math.pi / 180


def sun_position(days: Tensor) -> Tensor:
    """Sun from the Earth (m, J2000 axes), ``days`` after J2000. Astronomical Almanac formula."""
    mean = (280.460 + 0.9856474 * days) * RAD
    g = (357.528 + 0.9856003 * days) * RAD
    # The formula uses the equinox of date. Take off the precession since 2000.
    long = mean + (1.915 * torch.sin(g) + 0.020 * torch.sin(2 * g) - 3.8246e-5 * days) * RAD
    tilt = 23.4393 * RAD
    r = AU * (1.00014 - 0.01671 * torch.cos(g) - 0.00014 * torch.cos(2 * g))
    y = torch.sin(long)
    return r[..., None] * torch.stack([torch.cos(long), math.cos(tilt) * y, math.sin(tilt) * y], -1)


def earth_velocity(days: Tensor) -> Tensor:
    """Velocity of the Earth relative to the Sun (m/s), for stellar aberration."""
    h = 0.05
    return -(sun_position(days + h) - sun_position(days - h)) / (2 * h * 86400)


def earth_dcm(days: Tensor) -> Tensor:
    """[PN]: J2000 to Earth-fixed, from sidereal time and precession."""
    t = days / 36525
    turn = (280.46061837 + 360.98564736629 * days + 3.87933e-4 * t * t) * RAD
    arcsec = RAD / 3600
    zeta = (2306.2181 * t + 0.30188 * t * t) * arcsec
    z = (2306.2181 * t + 1.09468 * t * t) * arcsec
    theta = (2004.3109 * t - 0.42665 * t * t) * arcsec

    def spin(a: Tensor) -> Tensor:  # frame rotation about z
        c, s, o = torch.cos(a), torch.sin(a), torch.zeros_like(a)
        return torch.stack([c, s, o, -s, c, o, o, o, o + 1], -1).unflatten(-1, (3, 3))

    c, s, o = torch.cos(theta), torch.sin(theta), torch.zeros_like(theta)
    about_y = torch.stack([c, o, -s, o, o + 1, o, s, o, c], -1).unflatten(-1, (3, 3))
    return spin(turn - z) @ about_y @ spin(-zeta)


def advance_orbit(r: Tensor, v: Tensor, dt: Tensor) -> tuple[Tensor, Tensor]:
    """One Runge-Kutta step under gravity with J2. Good to a metre for steps up to 10 s."""

    def pull(r: Tensor) -> Tensor:
        d2 = F.dot(r, r)[..., None]
        z2 = 5 * r[..., 2:] ** 2 / d2
        k = 1.5 * J2 * RE**2 / d2
        factor = torch.cat([1 + k * (1 - z2), 1 + k * (1 - z2), 1 + k * (3 - z2)], -1)
        return -MU * r / d2**1.5 * factor

    h = dt[..., None]
    k1, l1 = v, pull(r)
    k2, l2 = v + h / 2 * l1, pull(r + h / 2 * k1)
    k3, l3 = v + h / 2 * l2, pull(r + h / 2 * k2)
    k4, l4 = v + h * l3, pull(r + h * k3)
    return r + h / 6 * (k1 + 2 * k2 + 2 * k3 + k4), v + h / 6 * (l1 + 2 * l2 + 2 * l3 + l4)


class FieldModel:
    """World Magnetic Model 2025, evaluated in Earth-fixed Cartesian axes."""

    RADIUS = 6371200.0

    def __init__(self, device="cpu"):
        g, dg, self.start = _coefficients()
        self.g, self.dg = (torch.from_numpy(x).to(device) for x in (g, dg))  # [2, 13, 13]

    def __call__(self, r_P: Tensor, year: Tensor) -> Tensor:
        """Field (T) at Earth-fixed positions [N, 3] (m), by the recursion of Cunningham."""
        top = self.g.shape[-1] - 1
        d2 = F.dot(r_P, r_P)
        x, y, z = (r_P * (self.RADIUS / d2)[..., None]).unbind(-1)
        rho = self.RADIUS**2 / d2
        # V[n][m] + i W[n][m] are the solid harmonics, unnormalized.
        c = [[torch.complex(self.RADIUS / d2.sqrt(), torch.zeros_like(d2))]]
        xy = torch.complex(x, y)
        for n in range(1, top + 2):
            row = []
            for m in range(n):
                value = (2 * n - 1) / (n - m) * z * c[n - 1][m]
                if m <= n - 2:
                    value = value - (n + m - 1) / (n - m) * rho * c[n - 2][m]
                row.append(value)
            row.append((2 * n - 1) * xy * c[n - 1][n - 1])
            c.append(row)
        s = torch.stack([torch.stack(r + [r[0] * 0] * (top + 2 - len(r)), -1) for r in c], -2)
        gh = self.g + (year - self.start)[..., None, None, None] * self.dg
        k = torch.complex(gh[..., 0, :, :], -gh[..., 1, :, :])  # g - i h
        n = torch.arange(top + 1, device=s.device)
        m = torch.arange(top + 1, device=s.device)
        up = s[..., 1:, :]  # degree n + 1
        rise = (n[:, None] - m + 1).clamp_min(0) * up[..., : top + 1]
        bz = (k * rise).real.sum((-1, -2))
        plus = k * up[..., 1:]
        fall = ((n[:, None] - m + 1) * (n[:, None] - m + 2)).clamp_min(0)
        minus = k[..., 1:] * fall[:, 1:] * up[..., :top]
        zero = (k[..., 0].real[..., None] * up[..., 1:2]).squeeze(-1)
        bx = zero.real.sum(-1) + 0.5 * (plus[..., 1:].real.sum((-1, -2)) - minus.real.sum((-1, -2)))
        by = zero.imag.sum(-1) + 0.5 * (plus[..., 1:].imag.sum((-1, -2)) + minus.imag.sum((-1, -2)))
        return 1e-9 * torch.stack([bx, by, bz], -1)


@lru_cache(maxsize=1)
def _coefficients() -> tuple[np.ndarray, np.ndarray, float]:
    """Unnormalized g and h (nT) and their yearly change, from the published file."""
    from Basilisk.utilities.supportDataTools.dataFetcher import DataFile, get_path

    lines = get_path(DataFile.MagneticFieldData.WMM).read_text().splitlines()
    g, dg = np.zeros((2, 13, 13)), np.zeros((2, 13, 13))
    for line in lines[1:]:
        p = line.split()
        if len(p) != 6:
            continue
        n, m = int(p[0]), int(p[1])
        k = math.sqrt((1 if m == 0 else 2) * math.factorial(n - m) / math.factorial(n + m))
        g[:, n, m] = k * float(p[2]), k * float(p[3])
        dg[:, n, m] = k * float(p[4]), k * float(p[5])
    return g, dg, float(lines[0].split()[0])


class Navigator:
    """Orbit and reference directions over time, for each of N spacecraft.

    Uses GNSS fixes when there are any and otherwise carries the uploaded orbit forward. The slow
    quantities are computed once per ``period`` and interpolated in between.
    """

    def __init__(self, design: Design, mission: Mission, device="cpu", period: float = 1.0):
        self.gnss, self.device, self.period = design.named("gnss"), device, period
        self.model = FieldModel(device)
        n = len(mission.epochs)
        zero = torch.zeros(n, dtype=torch.float64, device=device)
        self.days, self.when, self.fix, self.doubt = (zero.clone() for _ in range(4))
        self.r = torch.zeros(n, 3, dtype=torch.float64, device=device)
        self.v = self.r.clone()
        self.nodes: tuple[Tensor, Tensor] | None = None
        self.reset(torch.arange(n, device=device), mission)

    def reset(self, index: Tensor, mission: Mission) -> None:
        days = [(e - J2000).total_seconds() / 86400 for e in mission.epochs]
        self.days[index] = torch.tensor(days, dtype=torch.float64, device=self.device)
        self.r[index] = mission.position.to(self.device)
        self.v[index] = mission.velocity.to(self.device)
        self.when[index], self.fix[index], self.doubt[index] = 0.0, -1.0, 0.0
        self.start = None  # refresh at the next call

    def _take_fix(self, obs) -> None:
        reading = obs[self.gnss]
        new = reading.valid & (reading.timestamp > self.fix)
        if not new.any():
            return
        stamp = torch.where(new, reading.timestamp, 0.0)
        r_P, v_P = reading.value[:, :3], reading.value[:, 3:6]
        dcm = earth_dcm(self.days + stamp / 86400)
        spin = torch.stack([-r_P[:, 1], r_P[:, 0], torch.zeros_like(r_P[:, 0])], -1)
        r, v = F.matvec(dcm.mT, r_P), F.matvec(dcm.mT, v_P + SPIN * spin)
        expected, _ = advance_orbit(self.r, self.v, stamp - self.when)
        height = r.norm(dim=-1)
        possible = (height > 6.4e6) & (height < 9e6) & (v.norm(dim=-1) - 7500).abs().lt(1200)
        # A fix far from the prediction is ignored, unless fixes keep saying so for a while.
        near = (r - expected).norm(dim=-1) < 2e4
        good = new & possible & (near | (self.doubt >= 10))
        self.doubt = torch.where(new, torch.where(good, 0.0, self.doubt + 1), self.doubt)
        self.r = torch.where(good[:, None], r, self.r)
        self.v = torch.where(good[:, None], v, self.v)
        self.when = torch.where(good, stamp, self.when)
        self.fix = torch.where(new, reading.timestamp, self.fix)

    def _refresh(self, now: Tensor) -> None:
        gap = now - self.when
        for _ in range(max(1, math.ceil(float(gap.max()) / 10))):
            step = (now - self.when).clamp(max=10.0)
            self.r, self.v = advance_orbit(self.r, self.v, step)
            self.when = self.when + step
        ahead = advance_orbit(self.r, self.v, torch.full_like(now, self.period))
        rows = []
        for t, (r, v) in ((now, (self.r, self.v)), (now + self.period, ahead)):
            days = self.days + t / 86400
            dcm = earth_dcm(days)
            field = self.model(F.matvec(dcm, r), 2000 + (days + 0.5) / 365.25)
            rows.append(
                torch.cat(
                    [r, v, sun_position(days) - r, F.matvec(dcm.mT, field), earth_velocity(days)],
                    -1,
                )
            )
        self.nodes, self.start = (rows[0], rows[1] - rows[0]), now.clone()

    def __call__(self, obs) -> References:
        now = obs.time
        if self.gnss:
            self._take_fix(obs)
        if self.start is None or bool((now - self.start >= self.period - 1e-9).any()):
            self._refresh(now)
        self.now = now
        return self.at(now)

    def at(self, time: Tensor) -> References:
        """References at a time close to the last call."""
        s = ((time - self.start) / self.period)[..., None]
        r, v, sun, field, earth = (self.nodes[0] + s * self.nodes[1]).split(3, -1)
        return References(r, v, F.normalize(sun), field, earth + v)


class References:
    """Inertial vectors [N, 3]: orbit (m, m/s), Sun direction, magnetic field (T)."""

    def __init__(self, position, velocity, sun, field, motion):
        self.position, self.velocity, self.sun, self.field = position, velocity, sun, field
        self.motion = motion  # velocity relative to the solar system, for aberration
        self.nadir = -F.normalize(position)

    @property
    def lit(self) -> Tensor:
        """Whether the Sun is clear of the Earth, for a cylindrical shadow."""
        along = F.dot(self.position, self.sun)
        off = (self.position - along[..., None] * self.sun).norm(dim=-1)
        return (along > 0) | (off > RE)
