"""A learned attitude filter.

The kinematics stay exact: the gyro turns the estimate, and each sensor's disagreement with it is
a small rotation. The network decides how much of each disagreement to believe, how to change the
gyro bias, and how sure it is. It can only weigh evidence, so it cannot invent an attitude, and
it works for any orientation without seeing them all in training.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, fields

import torch
from torch import Tensor, nn

from cubesat_adcs import frames as F
from cubesat_adcs.algorithms.base import Estimate, everyone
from cubesat_adcs.algorithms.design import Design, Mission
from cubesat_adcs.algorithms.determination.single_frame import SingleFrame
from cubesat_adcs.algorithms.gyro import GyroGuard
from cubesat_adcs.algorithms.neural.cells import State, make_cell

HOLD_S = 0.7  # older readings are ignored


@dataclass
class Evidence:
    """What the sensors say at one step, in body axes. Leading dimensions are free."""

    rate: Tensor  # [..., 3], rad/s
    rate_ok: Tensor  # [...]
    body: Tensor  # [..., K, 3], measured directions, moved to now
    inertial: Tensor  # [..., K, 3], where they should be
    fresh: Tensor  # [..., K], a new and valid reading
    q_star: Tensor  # [..., 4], attitude from the star tracker, moved to now
    star_fresh: Tensor  # [...]
    start: Tensor  # [..., 4], attitude from this step alone
    start_ok: Tensor  # [...]
    repeats: Tensor  # [..., K + 2], a new reading exactly equal to the one before

    def map(self, f) -> Evidence:
        return Evidence(**{k.name: f(getattr(self, k.name)) for k in fields(self)})


class FrontEnd:
    """Turn observations into :class:`Evidence` with nominal mountings and onboard models."""

    def __init__(self, design: Design, mission: Mission, device="cpu"):
        self.single = SingleFrame(design, mission, "davenport", device)
        look = self.single.look
        self.design, self.device = design, device
        self.names = [n for n in (look.fss, look.css, look.horizon, look.mag) if n]
        self.gyro, self.star = design.named("gyroscope"), design.named("star_tracker")
        if self.gyro is None:
            raise ValueError("the learned filter needs a gyroscope")
        self.C_BG = look._tensor(design.sensors[self.gyro].C_SB.T)
        if self.star:
            self.q_BS = F.conj(F.from_dcm(look._tensor(design.sensors[self.star].C_SB)))
        self.every = [*self.names, self.gyro, self.star]
        self.guard = GyroGuard(
            len(mission.epochs), float(design.sensors[self.gyro].noise[0]), device
        )
        self.before: dict[str, tuple[Tensor, Tensor]] = {}
        self.reset(everyone(len(mission.epochs), device), mission, first=True)

    def reset(self, index: Tensor, mission: Mission, first: bool = False) -> None:
        if not first:
            self.single.reset(index, mission)
        self.guard.reset(index)
        for stamp, _ in self.before.values():
            stamp[index] = -torch.inf

    def _new(self, name: str, reading) -> tuple[Tensor, Tensor]:
        """Whether a usable reading is new, and whether it repeats the last one exactly."""
        good = reading.valid & (reading.age < HOLD_S)
        if name in self.before:
            stamp, value = self.before[name]
            later = reading.timestamp > stamp + 1e-9
            same = later & (reading.value == value).flatten(1).all(-1) & torch.isfinite(stamp)
        else:
            later, same = torch.isfinite(reading.timestamp), torch.zeros_like(good)
        self.before[name] = reading.timestamp.clone(), reading.value.clone()
        return good & later, same

    def __call__(self, obs, command: Tensor | None = None) -> Evidence:
        ref = self.single.navigate(obs)
        b, r, w = self.single.look(obs, ref, command)
        start, start_ok = self.single.solve(b, r, w)
        gyro = obs[self.gyro]
        rate = F.matvec(self.C_BG, gyro.value)
        rate_ok, _ = self.guard(gyro.value, gyro.valid & (gyro.age < 0.1))
        rate = torch.where(rate_ok[:, None], rate, 0.0)
        news = {n: self._new(n, obs[n]) for n in self.every if n}
        if self.names:
            fresh = torch.stack([news[n][0] for n in self.names], -1) & (w > 0)
            age = torch.stack([obs[n].age.clamp(0, HOLD_S) for n in self.names], -1)
            b = F.rotate(F.from_rotvec(rate[:, None] * age[..., None]), b)
        else:
            fresh = w > 0
        no = torch.zeros_like(rate_ok)
        q_star, star_fresh = start, no
        if self.star:
            reading = obs[self.star]
            star_fresh = news[self.star][0]
            turn = F.from_rotvec(rate * reading.age.clamp(0, HOLD_S)[:, None])
            q_star = F.mul(F.mul(reading.value, self.q_BS.expand_as(reading.value)), turn)
            q_star = torch.where(star_fresh[:, None], q_star, start)
            start = torch.where(star_fresh[:, None], q_star, start)
            start_ok = start_ok | star_fresh
        same = [news[n][1] if n else no for n in self.every]
        return Evidence(
            rate, rate_ok, b, r, fresh, q_star, star_fresh, start, start_ok, torch.stack(same, -1)
        )


class FusionNet(nn.Module):
    """One step of the learned filter. ``directions`` is the number of direction sensors."""

    def __init__(self, directions: int, dt: float, cell: str = "gru", width: int = 96):
        super().__init__()
        self.settings = {"directions": directions, "dt": dt, "cell": cell, "width": width}
        self.k, self.dt = directions, dt
        inputs = directions * 8 + 7 + directions + 2 + 8
        self.cell = make_cell(cell, inputs, width)
        self.head = nn.Linear(self.cell.width, 2 * (directions + 1) + 3)
        nn.init.zeros_(self.head.weight)
        with torch.no_grad():  # start as a gentle complementary filter
            sources = directions + 1
            self.head.bias[:sources] = -2.0
            self.head.bias[sources : 2 * sources] = -3.0
            self.head.bias[2 * sources :] = -4.0

    @property
    def spikes(self) -> tuple[Tensor, ...] | None:
        """The last spikes of a spiking filter, one [N, width] for each layer."""
        return getattr(self.cell, "spikes", None)

    def start(self, n: int, device=None, dtype=torch.float32) -> State:
        """Attitude, gyro bias, steps since the start (zero: not started), and the cell's state."""
        q = torch.zeros(n, 4, device=device, dtype=dtype)
        q[:, 0] = 1
        zero = q[:, 1:].clone()
        return (q, zero, zero[:, 0].clone(), zero.clone(), *self.cell.start(n, device, dtype))

    def forward(self, e: Evidence, state: State) -> tuple[Tensor, Tensor, Tensor, Tensor, State]:
        """Attitude, rate, log of sigma [N, 3], started [N], and the next state."""
        q, bias, count, rate, *memory = state
        kind = q.dtype
        rate_ok = e.rate_ok.to(kind)[:, None]
        rate = torch.where(e.rate_ok[:, None], e.rate - bias, rate)
        q = F.normalize(F.mul(q, F.from_rotvec(rate * self.dt)))
        begins = (count == 0) & e.start_ok
        q = torch.where(begins[:, None], e.start, q)
        started = (count > 0) | e.start_ok
        on = started.to(kind)

        # The turn that each sensor asks for, in body axes.
        expected = F.rotate(q[:, None], e.inertial)
        fresh = e.fresh.to(kind)[..., None]
        turn = F.cross(e.body, expected) * fresh
        wrong_way = (1 - F.dot(e.body, expected)).clamp_min(0)[..., None] * fresh
        star_on = e.star_fresh.to(kind)[:, None]
        star = F.to_rotvec(F.mul(F.conj(q), e.q_star)) * star_on
        wide = torch.asinh(turn * 1e3) / 3
        x = torch.cat(
            [
                wide.flatten(1),
                (e.body * fresh).flatten(1),
                torch.log1p(wrong_way * 1e4).flatten(1) / 3,
                fresh.flatten(1),
                torch.asinh(star * 1e4) / 3,
                star.norm(dim=-1, keepdim=True).mul(1e4).log1p() / 3,
                torch.asinh(rate * 20),
                star_on,
                rate_ok,
                e.repeats.to(kind),
                torch.asinh(bias * 1e3),
                torch.log1p(count * self.dt)[:, None],
                begins.to(kind)[:, None],
                on[:, None],
            ],
            -1,
        )
        y, memory = self.cell(x, tuple(memory))
        gain, shift, spread = self.head(y).split([self.k + 1, self.k + 1, 3], -1)
        errors = torch.cat([turn, star[:, None]], 1)
        there = torch.cat([fresh, star_on[:, None]], 1)
        size = errors.norm(dim=-1, keepdim=True)
        # Bound the bias change so that one bad reading cannot ruin it.
        bounded = errors * (0.02 / size.clamp_min(0.02))
        fix = (gain.sigmoid()[..., None] * errors * there).sum(1) * on[:, None]
        q = F.normalize(F.mul(q, F.from_rotvec(fix)))
        drift = (0.2 * shift.sigmoid()[..., None] * bounded * there).sum(1) * on[:, None]
        # A sensor that keeps asking for more turn means that the gyro reads low.
        bias = (bias - drift).clamp(-0.1, 0.1)
        log_sigma = spread.clamp(-12, 1)
        count = torch.where(started, count + 1, count)
        return q, rate, log_sigma, started, (q, bias, count, rate, *memory)


class NeuralFusion:
    """:class:`FusionNet` as an estimator, like the Kalman filter."""

    def __init__(self, design: Design, mission: Mission, net: FusionNet, device="cpu"):
        if abs(net.dt * design.control_hz - 1) > 0.01:
            raise ValueError(
                f"this filter was trained for {1 / net.dt:g} steps a second, "
                f"and the spacecraft runs at {design.control_hz:g}"
            )
        self.front, self.net, self.device = (
            FrontEnd(design, mission, device),
            net.to(device),
            device,
        )
        # What an autopilot needs besides the attitude.
        self.navigate, self.look = self.front.single.navigate, self.front.single.look
        self.net.eval()
        self.state = self.net.start(len(mission.epochs), device)

    def reset(self, index: Tensor, mission: Mission) -> None:
        self.front.reset(index, mission)
        new = self.net.start(len(index), self.device)
        for old, x in zip(self.state, new, strict=True):
            old[index] = x

    @torch.no_grad()
    def __call__(self, obs, command: Tensor | None = None) -> Estimate:
        e = self.front(obs, command).map(lambda t: t.float() if t.is_floating_point() else t)
        q, rate, log_sigma, started, state = self.net(e, self.state)
        self.state = tuple(x.clone() for x in state)
        sigma = log_sigma.exp().double()
        valid = started & (sigma.amax(-1) < math.radians(20))
        return Estimate(
            F.normalize(q.double()), rate.double(), valid, torch.diag_embed(sigma.square())
        )
