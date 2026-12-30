"""An estimator for a BrainChip AKD1500: a Kalman filter whose trust in each sensor comes from a
spiking network.

The filter is ordinary physics, the same as in
:class:`~cubesat_adcs.algorithms.determination.free_body.FreeBodyMEKF`: it knows how a rigid body
turns, how exact each sensor should be, and that sensors have constant errors. Ten times a second the
network looks at how well the sensors agree with the filter and with each other. It answers with how
much noisier than designed each one is right now. A sensor that lies gets so much noise that it
no longer counts.

The network follows the limits of the chip. One chip has room for one large dense layer and
a small one behind it. Inputs, weights and spikes have 4 bits. Every neuron adds up its inputs, fires
up to 15 times without a leak, and starts from zero at the next decision. What has to be remembered,
which is running means of the inputs and a few sums of the outputs, stays in the flight computer.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import torch
from torch import Tensor, nn

from cubesat_adcs import frames as F
from cubesat_adcs.algorithms.neural.estimator import FIELD, LONG_AGO, SUN, Readings, first_guess
from cubesat_adcs.algorithms.neural.spiking_tracker import _Fire, _Whole, _whole

MOST = 15  # spikes of a neuron for one decision, and the largest input
SECOND = 55_000  # weights that fit in the smaller dense core

# How far off each kind of sensor is on one craft, always the same way, and from reading to reading.
# The same sizes as in the parts that ``preset:train_robust`` draws, as directions in rad. For a
# magnetometer they are shares of the field.
COARSE, FINE = "coarse", "fine"
SIZES = {FINE: (1.7e-3, 1.8e-3), COARSE: (0.14, 0.03), FIELD: (0.015, 4e-3)}
MAP = 4e-3  # error of the map of the magnetic field, the same for all magnetometers
STAR = (3.6e-4, 1.0e-4)
GYRO = (1.0e-3, 4.0e-4)  # rad/s


def halve(S: Tensor, B: Tensor) -> Tensor:
    """``L^-1 B`` with ``S = L L^T``, column by column. Unlike the library's, it can be recorded as
    one program for the graphics card, see :class:`~.robust_training.Window`."""
    columns, rows = [], []
    for j in range(S.shape[-1]):
        c, b = S[..., j:, j], B[..., j, :]
        if columns:
            L = torch.stack(columns, -1)
            own = L[..., j, :, None]
            c = c - (L[..., j:, :] @ own)[..., 0]
            b = b - (own.mT @ torch.stack(rows, -2))[..., 0, :]
        top = c[..., :1].clamp_min(1e-30).sqrt()
        columns.append(nn.functional.pad(c / top, (j, 0)))
        rows.append(b / top)
    return torch.stack(rows, -2)


class SpikingDense(nn.Module):
    """Two dense layers in the whole numbers of the chip: neurons that fire, then sums that do not."""

    def __init__(self, inputs: int, hidden: int, outputs: int):
        super().__init__()
        if hidden * outputs > SECOND:
            raise ValueError(f"the second layer has more than {SECOND:,} weights")
        self.weight = nn.Parameter(torch.randn(hidden, inputs) / math.sqrt(inputs))
        self.readout = nn.Parameter(0.1 * torch.randn(outputs, hidden) / math.sqrt(hidden))
        # In units of the whole weights: about a fifth of the neurons fire at first.
        usual = 2.6 * 3.0 * math.sqrt(0.4 * inputs)
        self.first = nn.Parameter(torch.full((hidden,), 0.8))  # thresholds, in units of ``usual``
        self.step = nn.Parameter(torch.full((hidden,), math.log(0.25)))
        self.offset = nn.Parameter(torch.zeros(outputs))
        self.usual, self.fired, self.pushed = usual, [], []
        self.activity = torch.zeros(())

    def thresholds(self) -> tuple[Tensor, Tensor]:
        """The first threshold, and what every spike takes off."""
        step = _Whole.apply(8 * self.usual * self.step.exp()).clamp_min(8) / 8
        return _Whole.apply(self.usual * self.first), step

    def scale(self) -> Tensor:
        return _whole(self.readout, 7)[1] / 4

    def forward(self, x: Tensor) -> Tensor:
        """``x`` holds whole numbers from 0 to 15."""
        first, step = self.thresholds()
        v = nn.functional.linear(x, _whole(self.weight, 7)[0])
        drive = (v - first) / step
        s = _Fire.apply(drive, MOST)
        self.spikes, self.activity = s.detach(), s.detach().mean()
        if self.training and torch.is_grad_enabled():
            self.fired.append(s.mean(0))
            self.pushed.append((drive - 4).relu().mean())
        potential = nn.functional.linear(s, _whole(self.readout, 7)[0])
        self.potential = potential.detach()
        return potential * self.scale() + self.offset

    def habit(self) -> Tensor:
        """The training cost of neurons that never fire, a small one for every spike, and one for
        potentials far above the threshold. A neuron at its limit of spikes learns nothing from the
        spikes themselves, and without the last cost half of them got stuck there."""
        rate, pushed = torch.stack(self.fired).mean(0), torch.stack(self.pushed).mean()
        self.fired, self.pushed = [], []
        silent = (0.02 - rate).relu().mean() / 0.02
        return 0.05 * silent + 0.02 * rate.mean() + 0.02 * pushed

    @torch.no_grad()
    def go_on_from(self, old: SpikingDense, inputs: Tensor, outputs: Tensor) -> None:
        """Begin as a smaller network, whose inputs and outputs are at these places in this one."""
        n, faint = len(old.weight), 0.03
        size = old.weight.square().mean(1, keepdim=True).sqrt()
        self.weight[:n] = faint * size * torch.randn_like(self.weight[:n])
        self.weight[:n, inputs] = old.weight
        # The whole weights are in units of their mean size, which the new inputs make smaller.
        finer = size[:, 0] / self.weight[:n].square().mean(1).sqrt()
        self.first[:n] = old.first * old.usual * finer / self.usual
        self.step[:n] = old.step + torch.log(old.usual * finer / self.usual)
        self.readout[:, n:] *= 0.05
        self.readout[outputs[:, None], torch.arange(n)] = old.readout
        self.offset[outputs] = old.offset


class _Pass(torch.autograd.Function):
    """Keep within limits, but let slopes through."""

    @staticmethod
    def forward(ctx, x, low, high):
        return x.clamp(low, high)

    @staticmethod
    def backward(ctx, slope):
        return slope, None, None


class _Calm(torch.autograd.Function):
    """Take small numbers for zero and bring the others closer to it, but let slopes through."""

    @staticmethod
    def forward(ctx, x, least):
        return x.sign() * (x.abs() - least).clamp_min(0)

    @staticmethod
    def backward(ctx, slope):
        return slope, None


class TrustNet(nn.Module):
    """One decision, with the same inputs and outputs as
    :class:`~cubesat_adcs.algorithms.neural.estimator.EstimatorNet`.

    ``means`` are the times in seconds over which the flight computer averages the inputs, zero for
    the inputs themselves. With ``hidden=0`` there is no network, and the filter trusts every sensor
    as designed. ``gate`` is the largest squared surprise, in sigmas, for the three numbers of a
    sensor. Beyond it a reading soon counts for nothing, as in the ordinary Kalman filter.
    ``calm`` is how much doubt in a sensor is taken for none, so that the network leaves the filter
    alone while all is well, and ``slow`` lowers how fast the filter forgets when nothing is said.
    ``grains`` are the steps of the inputs in one unit. With a coarse and a fine one, 4 bits can show
    both large and small numbers.
    """

    SUMS_MOST = 8.0
    QUIET = -1.0, 9.0  # logarithm of how much noisier than designed a sensor can be

    def __init__(self, kinds, dt: float, inertia, hidden: int = 1400, sums: int = 24,
                 means=(0.0, 0.3, 1.0, 3.0, 10.0, 30.0), gate: float = 0.0, grains=(5.0,),
                 calm: float = 0.0, slow: float = 0.0):  # fmt: skip
        super().__init__()
        self.settings = {"kinds": list(kinds), "dt": dt, "inertia": [list(r) for r in inertia]}
        self.settings |= {"hidden": hidden, "sums": sums, "means": list(means), "net": "trust"}
        self.settings |= {"gate": gate, "grains": list(grains)}
        self.settings |= {"calm": calm, "slow": slow}
        self.calm, self.slow = calm, slow
        self.gate, self.grains = gate, tuple(grains)
        self.k, self.dt, self.sums, self.means = len(kinds), dt, sums, tuple(means)
        k, self.n_sensors = self.k, self.k + 2  # directions, gyro, star tracker
        self.size = 9 + 3 * k + 6  # attitude, bias, rate, errors of the sensors and of the map
        J = torch.tensor(inertia, dtype=torch.float64)
        J = J / J.trace()
        constant = lambda name, x: self.register_buffer(name, x, persistent=False)
        constant("kinds", torch.tensor(kinds))
        constant("mags", torch.tensor([i for i, s in enumerate(kinds) if s == FIELD]))
        constant("J", J)
        constant("J_inv", torch.linalg.inv(J))
        # Of the Sun sensors the last one is coarse, see ``sensor_kinds``.
        suns = [i for i, s in enumerate(kinds) if s == SUN]
        sizes = [
            SIZES[FIELD if s == FIELD else COARSE if i == suns[-1] else FINE]
            for i, s in enumerate(kinds)
        ]
        always = [0.0, GYRO[0], 0.15] + [s[0] for s in sizes] + [STAR[0], MAP]
        constant("prior", torch.tensor(always, dtype=torch.float64).repeat_interleave(3) ** 2)
        noise = torch.tensor([s[1] for s in sizes], dtype=torch.float64)
        constant("noise", noise)
        # A coarse Sun sensor sees the bright Earth, which changes as the craft turns.
        drift = (
            [1e-7, 1e-6, 0.0] + [s[0] / (8 if s[0] > 0.03 else 60) for s in sizes] + [2e-6, 2e-4]
        )
        constant("drift", torch.tensor(drift, dtype=torch.float64).repeat_interleave(3) ** 2 * dt)
        i, j = torch.triu_indices(k, k, 1)
        same = torch.tensor(kinds)[i] == torch.tensor(kinds)[j]
        constant("pair", torch.stack([i[same], j[same]]))
        eye = torch.eye(3, dtype=torch.float64)
        constant("eye", eye)
        constant("each", torch.eye(self.size, dtype=torch.float64))
        self.features = self._count()
        self.cell = None
        if hidden:
            wide = self.features * len(means) + sums
            self.gain = nn.Parameter(torch.tensor(grains).repeat_interleave(wide))
            self.cell = SpikingDense(2 * len(self.gain), hidden, self.n_sensors + 6 + sums)
            with torch.no_grad():  # begin as the plain filter
                self.cell.readout[: self.n_sensors + 6] *= 0.05
        blend = [1.0 if m == 0 else 1 - math.exp(-dt / m) for m in means]
        constant("blend", torch.tensor(blend)[:, None])

    @torch.no_grad()
    def go_on_from(self, old: TrustNet) -> None:
        """Begin as a smaller network with the same means and sums, and only the first grain."""
        assert (self.means, self.sums, self.grains[0]) == (old.means, old.sums, old.grains[0])
        n = len(old.gain)
        self.gain[:n] = old.gain
        plus, minus = torch.arange(n), torch.arange(n) + len(self.gain)
        self.cell.go_on_from(old.cell, torch.cat([plus, minus]), torch.arange(len(old.cell.offset)))

    def _count(self) -> int:
        mags = int((self.kinds == FIELD).sum())
        return 6 * self.n_sensors + 2 * self.k + len(self.pair[0]) + mags + 13

    @property
    def spikes(self):
        """Of the last decision, for every layer that fires, like the other spiking networks."""
        return None if self.cell is None else (self.cell.spikes,)

    @property
    def weights(self) -> int:
        """How many weights the chip has to hold."""
        return 0 if self.cell is None else self.cell.weight.numel() + self.cell.readout.numel()

    def start(self, n: int, device=None, dtype=torch.float32):
        """Attitude, gyro bias, rate, decisions since the start, covariance, constant errors, seconds
        each sensor has been silent, the star tracker's attitude carried on, the running means and
        the sums of the outputs."""
        zero = torch.zeros(n, 3, dtype=torch.float64, device=device)
        q = torch.cat([torch.ones_like(zero[:, :1]), zero], -1)
        P = torch.diag_embed(self.prior.to(zero).expand(n, -1))
        silent = torch.full((n, self.n_sensors), LONG_AGO, device=device)
        return (
            q, zero, zero.clone(), torch.zeros(n, device=device), P,
            torch.zeros(n, self.size - 9, dtype=torch.float64, device=device), silent, q.clone(),
            torch.zeros(n, len(self.means), self.features, device=device),
            torch.zeros(n, self.sums, device=device),
        )  # fmt: skip

    def _push(self, rate: Tensor) -> Tensor:
        return -F.cross(rate, rate @ self.J) @ self.J_inv

    def _blocks(self, rows: list[list[Tensor | None]], n: int) -> Tensor:
        zero = self.eye.new_zeros(n, 3, 3)
        fill = lambda x: zero if x is None else x.expand(n, 3, 3)
        return torch.cat([torch.cat([fill(x) for x in row], -1) for row in rows], -2)

    def predict(self, q, rate, P):
        n, dt = len(q), self.dt
        middle = rate + self._push(rate) * dt / 2
        after = rate + self._push(middle) * dt
        q = F.normalize(F.mul(q, F.from_rotvec(middle * dt)))
        slope = self.J_inv @ (F.skew(middle @ self.J) - F.skew(middle) @ self.J)
        A = self._blocks(
            [
                [self.eye, None, dt * F.to_dcm(q).mT],
                [None, self.eye, None],
                [None, None, self.eye + dt * slope],
            ],
            n,
        )
        top = torch.cat([A @ P[:, :9, :9], A @ P[:, :9, 9:]], -1)
        P = torch.cat(
            [
                torch.cat([top[:, :, :9] @ A.mT, top[:, :, 9:]], -1),
                torch.cat([top[:, :, 9:].mT, P[:, 9:, 9:]], -1),
            ],
            -2,
        )
        push = ((2e-5) ** 2 + (0.05 * middle.square().sum(-1)) ** 2) * dt
        extra = self.drift.expand(n, -1) + push[:, None] * self._where("rate")
        return q, after.clamp(-3, 3), P + torch.diag_embed(extra)

    def _map(self, H: Tensor, C: Tensor, mag: Tensor) -> Tensor:
        """The error of the map stays the same in space, so each magnetometer sees it turned."""
        last = (C[:, None] * mag[..., None]).flatten(1, 2)
        last = torch.cat([last, last.new_zeros(len(H), 6, 3)], 1)
        return torch.cat([H[..., :-3], last], -1)

    def _where(self, part: str) -> Tensor:
        at = {"attitude": 0, "bias": 3, "rate": 6}[part]
        return self.each[at : at + 3].sum(0)

    def forward(self, e: Readings, state):
        q, bias, rate, count, P, fixed, silent, carried, means, sums = state
        n, k, kind = len(q), self.k, means.dtype
        e = e.map(lambda t: t.double() if t.is_floating_point() else t)
        waiting = count == 0
        rate = torch.where((waiting & e.rate_ok)[:, None], e.rate - bias, rate)
        q, rate, P = self.predict(q, rate, P)

        body = F.rotate(F.from_rotvec(rate[:, None] * e.age[..., None]), e.body)
        q_star = F.normalize(F.mul(e.star, F.from_rotvec(rate * e.star_age[:, None])))
        guess, ok = first_guess(body, e.inertial, e.fresh, self.kinds)
        guess = torch.where(e.star_ok[:, None], q_star, guess)
        ok = ok | e.star_ok
        begins = waiting & ok
        # Only a place to begin. The same readings count right after this with their own errors.
        loose = torch.where(e.star_ok, 0.02, 0.4).double().square()
        fresh_P = torch.diag_embed(self.prior + loose[:, None] * self._where("attitude"))
        q = torch.where(begins[:, None], guess, q)
        P = torch.where(begins[:, None, None], fresh_P, P)
        started = ~waiting | ok

        # What every sensor says against what the filter expects.
        C = F.to_dcm(q)
        shifts, mag = fixed.unflatten(-1, (k + 2, 3)), (self.kinds == FIELD)[:, None]
        real = e.inertial + shifts[:, k + 1 :] * mag
        expected = F.rotate(q[:, None], real) + shifts[:, :k]
        # A magnetometer also measures how strong the field is, which shows its constant error.
        strong = body * torch.where(mag, e.ratio.clamp(-1, 1).exp()[..., None], 1.0)
        off = strong - torch.where(mag, expected, F.normalize(expected))
        early = self._push(rate) * (0.45 * self.dt)  # the gyro's mean is from a moment ago
        surprise = e.rate + early - rate - bias
        star = F.to_rotvec(F.mul(F.conj(F.mul(q, F.from_rotvec(shifts[:, k]))), q_star))
        there = torch.cat([e.fresh, e.rate_ok[:, None], e.star_ok[:, None]], -1)
        there = there & started[:, None]
        y = torch.cat([off, surprise[:, None], star[:, None]], 1) * there[..., None]

        turned = C[:, None] @ F.skew(e.inertial)
        late = -e.age[..., None, None] * turned @ C[:, None].mT
        none = torch.zeros_like(turned)
        one = self.eye.expand(n, 3, 3)
        zero = torch.zeros_like(one)
        H = torch.cat(
            [
                torch.cat([turned, none, late], -1).flatten(1, 2),
                torch.cat([zero, one, one], -1),
                torch.cat([C, zero, -e.star_age[:, None, None] * one], -1),
            ],
            1,
        )
        own = self.each[9:, 9:].expand(n, -1, -1)
        blank = own.new_zeros(n, 3, own.shape[-1])
        H = torch.cat([H, torch.cat([own[:, : 3 * k], blank, own[:, 3 * k : 3 * k + 3]], 1)], -1)
        H = self._map(H, C, mag)
        PH = P @ H.mT
        S = H @ PH
        noise = torch.cat(
            [
                self.noise.expand(n, k),
                ((0.3 * e.jitter).square() + GYRO[1] ** 2).sqrt()[:, None],
                ((1.5 * e.star_sigma).square() + STAR[1] ** 2).sqrt()[:, None],
            ],
            -1,
        )
        # A correction is a straight line, so a large one lands beside the truth.
        unsure = P[:, :3, :3].diagonal(dim1=-2, dim2=-1).sum(-1)
        bend = torch.cat(
            [unsure[:, None].expand(n, k), 0 * unsure[:, None], 0 * unsure[:, None]], -1
        )
        variance = noise.square() + bend.square() / 2

        louder = y.new_zeros(n, self.n_sensors + 6)
        if self.cell is not None:
            with torch.no_grad():
                expect = S.diagonal(dim1=-2, dim2=-1).unflatten(-1, (-1, 3)) + variance[..., None]
                x = self.look(e, y, expect, there, body, silent, carried, q_star, P, rate, count, C)
                means = torch.lerp(means, x[:, None], self.blend)
            seen = torch.cat([means.flatten(1), sums], -1)
            out = self.cell(self.encode(seen))
            louder, change = out.double().split([self.n_sensors + 6, self.sums], -1)
            limit = self.SUMS_MOST
            sums = _Pass.apply(sums + 0.2 * change.to(kind), -limit, limit)
        doubt = _Pass.apply(_Calm.apply(2 * louder[:, : self.n_sensors], self.calm), *self.QUIET)
        jump, spread = louder[:, self.n_sensors :].split([3, 3], -1)

        R = variance * torch.exp(2 * doubt)
        if self.gate:
            with torch.no_grad():
                at = torch.arange(self.n_sensors, device=q.device)
                each = S.unflatten(-1, (-1, 3)).unflatten(-3, (-1, 3))[:, at, :, at].transpose(0, 1)
                each = each + R[..., None, None] * self.eye
                far = halve(each, y[..., None])[..., 0].square().sum(-1)  # in sigmas, squared
                refuse = 1 + (far / self.gate).clamp(max=1e3) ** 4
            R = R * refuse
        R = torch.where(there, R, 1e6)
        both = torch.cat([PH.mT, y.flatten(1)[..., None]], -1)
        both = halve(S + torch.diag_embed(R.repeat_interleave(3, -1)), both)
        half, rest = both.split([self.size, 1], -1)
        dx = (half.mT @ rest)[..., 0]
        P = P - half.mT @ half
        q = F.normalize(F.mul(F.from_rotvec(dx[:, :3]), q))
        bias, rate = (bias + dx[:, 3:6]).clamp(-0.3, 0.3), (rate + dx[:, 6:9]).clamp(-3, 3)
        fixed = fixed + dx[:, 9:]
        # The network can also say that the filter itself has gone wrong.
        wrong = _Pass.apply(4 * jump - 8 - self.slow, -12 - self.slow, 1)
        size = torch.exp(2 * wrong) * self.dt * (jump != 0)
        extra = torch.cat([size[:, :1].expand(n, 3), 0.01 * size[:, 1:2].expand(n, 3),
                           0.1 * size[:, 2:].expand(n, 3), torch.zeros_like(fixed)], -1)  # fmt: skip
        P = (P + P.mT) / 2 + torch.diag_embed(extra)

        silent = torch.where(there, 0.0, silent + self.dt).clamp(max=LONG_AGO)
        carried = F.normalize(F.mul(carried, F.from_rotvec(rate * self.dt)))
        carried = torch.where(e.star_ok[:, None], q_star, carried)
        C = F.to_dcm(q)
        wide = (C @ P[:, :3, :3] @ C.mT).diagonal(dim1=-2, dim2=-1).clamp_min(1e-12)
        log_sigma = (0.5 * torch.log(wide) + spread).clamp(-12, 1)
        count = torch.where(started, count + 1, count)
        after = (q, bias, rate, count, P, fixed, silent, carried, means, sums)
        return q.to(kind), rate.to(kind), log_sigma.to(kind), started, after

    def look(self, e, y, expect, there, body, silent, carried, q_star, P, rate, count, C) -> Tensor:
        """What the network gets to see, each number roughly between -3 and 3."""
        on = there.double()
        z = y / expect.sqrt()
        k = self.k
        i, j = self.pair
        both = (e.fresh[:, i] & e.fresh[:, j]).double()
        apart = (body[:, i] - body[:, j]).norm(dim=-1) * both
        now = torch.where(e.star_ok[:, None], q_star, carried)
        known = (silent[:, -1] < LONG_AGO)[:, None] | e.star_ok[:, None]
        far = (body - F.rotate(now[:, None], e.inertial)).norm(dim=-1) * e.fresh * known
        # The angle between Sun and field does not depend on the attitude.
        sun = (e.fresh & (self.kinds == SUN)).int().argmax(-1)
        at = torch.arange(len(y), device=y.device)
        lit = (e.fresh & (self.kinds == SUN)).any(-1)[:, None]
        gap = F.dot(body[at, sun][:, None], body) - F.dot(e.inertial[at, sun][:, None], e.inertial)
        gap = (gap * e.fresh * lit)[:, self.mags]
        sizes = P.diagonal(dim1=-2, dim2=-1)[:, :9].clamp_min(1e-14).log() / 2
        small = lambda x: torch.log1p(x * 1e3) / 2
        parts = [
            torch.asinh(z).flatten(1),
            torch.log1p(z.norm(dim=-1)),
            small(y.norm(dim=-1)),
            on * 2,
            small(apart),
            small(far),
            e.ratio.clamp(-0.5, 0.5) * 6 * e.fresh,
            torch.asinh(gap * 100),
            (sizes + 6) / 2,
            torch.log(e.jitter.clamp(1e-5, 10))[:, None] / 3 * e.rate_ok[:, None],
            torch.log1p(count.double() * self.dt)[:, None] / 2,
            lit.double() * 2,
            torch.log1p(rate.norm(dim=-1, keepdim=True) * 100) / 2,
        ]
        assert k == e.fresh.shape[-1]
        return torch.cat(parts, -1).float()

    def encode(self, seen: Tensor) -> Tensor:
        """Whole numbers from 0 to 15, with a synapse for each sign and each of the ``grains``."""
        code = _Whole.apply(seen.repeat(1, len(self.grains)) * self.gain)
        return torch.cat([_clip(code), _clip(-code)], -1)

    @torch.no_grad()
    def save_for_chip(self, path: str | Path, seen: Tensor) -> None:
        """Whole numbers for ``deploy/akd1500.py``, with the spikes for ``seen`` [B, inputs]."""
        x = self.encode(seen)
        self.eval().cell(x)
        first, step = self.cell.thresholds()
        out = {
            "dense": True, "layers": 2, "most": MOST, "inputs": x.to(torch.uint8),
            "weights_0": _whole(self.cell.weight, 7)[0], "threshold_0": first, "act_step_0": step,
            "weights_1": _whole(self.cell.readout, 7)[0], "spikes_0": self.cell.spikes,
            "spikes_1": self.cell.potential, "scale": self.cell.scale(),
            "offset": self.cell.offset, "gain": self.gain,
        }  # fmt: skip
        whole = ("weights_0", "threshold_0", "weights_1", "spikes_0", "spikes_1")
        out |= {name: out[name].round().to(torch.int32) for name in whole}
        arrays = {k: v.cpu().numpy() if isinstance(v, Tensor) else v for k, v in out.items()}
        np.savez_compressed(path, **arrays)


def _clip(code: Tensor) -> Tensor:
    return code.clamp(0, MOST)
