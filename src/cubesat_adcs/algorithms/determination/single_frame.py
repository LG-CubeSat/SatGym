"""Attitude from the newest readings alone, with no memory of earlier ones."""

from __future__ import annotations

import math

import torch
from torch import Tensor

from cubesat_adcs import frames as F
from cubesat_adcs.algorithms.base import Estimate, everyone
from cubesat_adcs.algorithms.design import Design, Mission
from cubesat_adcs.algorithms.determination.wahba import davenport, quest, triad
from cubesat_adcs.algorithms.onboard import Navigator, References


class Directions:
    """Body directions from magnetometer, Sun and horizon sensors, with their usual errors.

    The best sensor comes first. Coarse Sun sensors stand in when there is no fine Sun sensor or
    it does not see the Sun. The field of the coils is taken off the magnetometer, but a coil can be
    several percent stronger than designed. Readings under a strong coil field are therefore not
    used, so a controller should rest its coils now and then.
    """

    LOUD = 2e-6  # T, the coil field above which the magnetometer is ignored

    COARSE = math.radians(8.0)  # albedo and gain errors of coarse Sun sensors, roughly

    def __init__(self, design: Design, device="cpu", stale_s: float = 0.6):
        self.stale, self.device = stale_s, device
        self.fss, self.css = design.named("fine_sun_sensor"), design.named("coarse_sun_sensors")
        self.mag, self.horizon = design.named("magnetometer"), design.named("horizon_sensor")
        self.C_BS, self.sigma = {}, {}
        for name in (self.fss, self.horizon, self.mag):
            if name is None:
                continue
            s = design.sensors[name]
            self.C_BS[name] = self._tensor(s.C_SB.T)
            offset = s.bias if s.type != "magnetometer" else s.bias / 3.5e-5
            noise = s.noise[0] if s.type != "magnetometer" else s.noise[0] / 3.5e-5
            self.sigma[name] = max(
                math.sqrt(noise**2 + offset**2 + s.tilt**2 + s.scale**2 + s.shear**2), 1e-3
            )
        if self.mag:
            self.coil = self._tensor(design.coil_field(self.mag))
        if self.css:
            config = design.sensors[self.css].config
            C_SB = self._tensor(design.sensors[self.css].C_SB)
            heads = F.normalize(self._tensor(config.normals)) @ C_SB
            self.heads = heads

    def _tensor(self, x) -> Tensor:
        return torch.as_tensor(x, dtype=torch.float64, device=self.device)

    def __call__(self, obs, ref: References, command: Tensor | None):
        """Body and inertial unit vectors [N, K, 3], and weights [N, K], zero where missing."""
        body, inertial, weight = [], [], []

        def add(b: Tensor, r: Tensor, sigma: float | Tensor, ok: Tensor) -> None:
            body.append(torch.where(ok[:, None], F.normalize(b), r))
            inertial.append(r)
            weight.append(torch.where(ok, torch.as_tensor(sigma, device=r.device) ** -2.0, 0.0))

        def usable(reading) -> Tensor:
            return reading.valid & (reading.age < self.stale)

        n, seen = len(ref.sun), torch.zeros(len(ref.sun), dtype=torch.bool, device=self.device)
        if self.fss:
            r = obs[self.fss]
            seen = usable(r)
            add(F.matvec(self.C_BS[self.fss], r.value), ref.sun, self.sigma[self.fss], seen)
        if self.css:
            r = obs[self.css]
            b = self.coarse(r.value)
            ok = usable(r) & ~seen & ref.lit & (r.value.amax(-1) > 0.4)
            add(b, ref.sun, self.COARSE, ok)
        if self.horizon:
            r = obs[self.horizon]
            add(
                F.matvec(self.C_BS[self.horizon], r.value),
                ref.nadir,
                self.sigma[self.horizon],
                usable(r),
            )
        if self.mag:
            r = obs[self.mag]
            b = F.matvec(self.C_BS[self.mag], r.value)
            ok = usable(r)
            if command is not None and self.coil.shape[1]:
                added = command[:, : self.coil.shape[1]] @ self.coil.mT
                b, ok = b - added, ok & (added.norm(dim=-1) < self.LOUD)
            size, expected = b.norm(dim=-1), ref.field.norm(dim=-1)
            ok = ok & ((size / expected - 1).abs() < 0.3)
            add(b, F.normalize(ref.field), self.sigma[self.mag], ok)
        while len(body) < 2:  # an attitude takes two, so add directions that nobody trusts
            nothing = torch.zeros(n, 3, dtype=torch.float64, device=self.device)
            body.insert(0, nothing)
            inertial.insert(0, nothing)
            weight.insert(0, nothing[:, 0])
        return torch.stack(body, 1), torch.stack(inertial, 1), torch.stack(weight, 1)

    def coarse(self, light: Tensor) -> Tensor:
        """Body direction of the Sun, not normalized. Opposite heads see the Sun as a difference, which also cancels some Earthshine."""
        return light @ self.heads


class SingleFrame:
    """TRIAD, QUEST or Davenport's q-method on the newest reading of each direction sensor.

    The rate comes straight from the gyro. Not valid with fewer than two directions, or when they
    are within ten degrees of one line.
    """

    def __init__(self, design: Design, mission: Mission, method: str = "davenport", device="cpu"):
        if method not in ("triad", "quest", "davenport"):
            raise ValueError("method must be triad, quest or davenport")
        self.method, self.device = method, device
        self.navigate = Navigator(design, mission, device)
        self.look = Directions(design, device)
        self.gyro = design.named("gyroscope")
        if self.gyro:
            self.C_BG = self.look._tensor(design.sensors[self.gyro].C_SB.T)
        self.last = torch.zeros(len(mission.epochs), 4, dtype=torch.float64, device=device)
        self.last[:, 0] = 1
        self.reset(everyone(len(mission.epochs), device), mission, first=True)

    def reset(self, index: Tensor, mission: Mission, first: bool = False) -> None:
        if not first:
            self.navigate.reset(index, mission)
        self.last[index] = self.last.new_tensor([1.0, 0, 0, 0])

    def solve(self, b: Tensor, r: Tensor, w: Tensor) -> tuple[Tensor, Tensor]:
        order = w.argsort(dim=-1, descending=True, stable=True)[:, :2]
        pick = order[..., None].expand(-1, -1, 3)
        b2, r2 = b.gather(1, pick), r.gather(1, pick)
        spread = F.cross(r2[:, 0], r2[:, 1]).norm(dim=-1)
        ok = ((w > 0).sum(-1) >= 2) & (spread > math.sin(math.radians(10)))
        if self.method == "triad":
            q = triad(b2[:, 0], b2[:, 1], r2[:, 0], r2[:, 1])
        else:
            solver = quest if self.method == "quest" else davenport
            q = solver(b, r, w / w.sum(-1, keepdim=True).clamp_min(1e-30))
        return q, ok & q.isfinite().all(-1)

    def __call__(self, obs, command: Tensor | None = None) -> Estimate:
        q, ok = self.solve(*self.look(obs, self.navigate(obs), command))
        self.last = torch.where(ok[:, None], q, self.last)
        rate = torch.zeros_like(self.last[:, 1:])
        if self.gyro:
            rate = F.matvec(self.C_BG, obs[self.gyro].value)
        return Estimate(self.last, rate, ok)
