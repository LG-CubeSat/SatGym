"""A full attitude estimator that keeps going while sensors fail, lie, come back, or never existed.

Any number of magnetometers and Sun sensors, a star tracker and a gyro go in. The motion of a rigid
body is exact and not learned. The network, by default of integrate-and-fire neurons only, decides
ten times a second how far to believe each sensor, the gyro included. It can only weigh evidence, so
it cannot invent an attitude.

- With the gyro, the estimate turns as it says, and the other sensors correct drift.
- Without it, the estimate turns as a free body would, and the other sensors correct the rate too.
- A sensor that is not on board is the same to the network as one that stays silent.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, fields

import torch
from torch import Tensor, nn

from cubesat_adcs import frames as F
from cubesat_adcs.algorithms.base import Estimate, everyone
from cubesat_adcs.algorithms.design import Design, Mission
from cubesat_adcs.algorithms.determination.single_frame import Directions
from cubesat_adcs.algorithms.determination.star_tracker import CatalogTracker
from cubesat_adcs.algorithms.determination.wahba import triad
from cubesat_adcs.algorithms.gyro import GyroGuard
from cubesat_adcs.algorithms.neural.cells import State, make_cell
from cubesat_adcs.algorithms.onboard import Navigator

DECISIONS_HZ = 10.0
SUN, FIELD = 0, 1  # what a direction sensor points at
LONG_AGO = 60.0  # s


@dataclass
class Readings:
    """What the sensors said since the last decision, in body axes. Leading dimensions are free."""

    rate: Tensor  # [..., 3], rad/s, mean of the usable gyro samples
    rate_ok: Tensor  # [...]
    jitter: Tensor  # [...], rad/s, how noisy the gyro looks
    body: Tensor  # [..., K, 3], measured directions
    inertial: Tensor  # [..., K, 3], where they should be
    fresh: Tensor  # [..., K], a new and valid reading
    age: Tensor  # [..., K], s
    ratio: Tensor  # [..., K], log of measured over expected strength, for magnetometers
    star: Tensor  # [..., 4], attitude from the star tracker
    star_ok: Tensor  # [...], a new one
    star_age: Tensor  # [...], s
    star_sigma: Tensor  # [...], rad, what the star tracker says about itself
    repeats: Tensor  # [..., K + 2], a new reading exactly equal to the one before

    def map(self, f) -> Readings:
        return Readings(**{k.name: f(getattr(self, k.name)) for k in fields(self)})


def sensor_kinds(design: Design) -> dict[str, int]:
    """What each direction sensor on board points at, by name, the best Sun sensors first."""
    kinds = {"fine_sun_sensor": SUN, "coarse_sun_sensors": SUN, "magnetometer": FIELD}
    return {n: k for t, k in kinds.items() for n, s in design.sensors.items() if s.type == t}


class Hub:
    """Collect observations and hand over :class:`Readings` at every decision.

    ``trackers`` maps the name of a star camera to something that turns images into attitudes.
    """

    def __init__(self, design: Design, mission: Mission, device="cpu", trackers=None):
        self.design, self.device, self.n = design, device, len(mission.epochs)
        if trackers is None:
            trackers = {k: CatalogTracker(c, device) for k, c in mission.cameras.items()}
        self.trackers = dict(trackers)
        self.navigate, self.look = Navigator(design, mission, device), Directions(design, device)
        self.names, self.kinds = map(list, zip(*sensor_kinds(design).items(), strict=True))
        self.types = {n: design.sensors[n].type for n in self.names}
        self.gyro, self.star = design.named("gyroscope"), design.named("star_tracker")
        self.camera = next(iter(self.trackers), None)
        tensor = self.look._tensor
        self.C_BS = {n: tensor(design.sensors[n].C_SB.T) for n in self.names}
        self.coil = {
            n: tensor(design.coil_field(n)) for n in self.names if self.types[n] == "magnetometer"
        }
        if self.gyro:
            g = design.sensors[self.gyro]
            self.C_BG = tensor(g.C_SB.T)
            self.guard = GyroGuard(self.n, float(g.noise[0]), device)
        source = self.star or self.camera
        if source:
            self.q_BS = F.conj(F.from_dcm(tensor(design.sensors[source].C_SB)))
        self.every = max(1, round(design.control_hz / DECISIONS_HZ))
        self.dt = self.every / design.control_hz
        double = {"dtype": torch.float64, "device": device}
        self.sum, self.count = torch.zeros(self.n, 3, **double), torch.zeros(self.n, **double)
        self.fix = torch.zeros(self.n, 4, **double)
        self.fix[:, 0] = 1
        self.taken = torch.full((self.n,), -torch.inf, **double)  # when the image was
        self.used, self.seen = self.taken.clone(), self.taken.clone()
        self.sigma = torch.ones(self.n, **double)
        self.same_star = torch.zeros(self.n, dtype=torch.bool, device=device)
        self.before: dict[str, tuple[Tensor, Tensor]] = {}
        self.tick = 0

    def reset(self, index: Tensor, mission: Mission) -> None:
        self.navigate.reset(index, mission)
        if self.gyro:
            self.guard.reset(index)
        self.sum[index], self.count[index] = 0.0, 0.0
        for x in (self.taken, self.used, self.seen):
            x[index] = -torch.inf
        for stamp, _ in self.before.values():
            stamp[index] = -torch.inf
        for name, tracker in self.trackers.items():
            if hasattr(tracker, "reset"):
                tracker.reset(index, mission.cameras[name])

    def _take_star(self, obs, ref) -> None:
        if self.star:
            r = obs[self.star]
            new = r.valid & (r.timestamp > self.taken + 1e-9)
            value, sigma = r.value, torch.full_like(self.sigma, 1e-4)
        elif self.camera:
            r = obs[self.camera]
            new = r.valid & (r.timestamp > self.seen + 1e-9)
            index = new.nonzero()[:, 0]
            if not len(index):
                return
            self.seen = torch.where(new, r.timestamp, self.seen)
            years = (self.navigate.days + 0.5) / 365.25 + 8.7502  # since J1991.25
            image = r.value[index] if r.value.device.type == "cpu" else r.value.int()[index]
            fix = self.trackers[self.camera](image, years[index], ref.motion[index], index)
            value, sigma = self.fix.clone(), self.sigma.clone()
            value[index], sigma[index] = fix.q_SN, fix.sigma.amax(-1)
            new = new.clone()
            new[index] = fix.valid
        else:
            return
        self.same_star = torch.where(new, (value == self.fix).all(-1), self.same_star)
        self.fix = torch.where(new[:, None], value, self.fix)
        self.sigma = torch.where(new, sigma, self.sigma)
        self.taken = torch.where(new, r.timestamp, self.taken)

    def _new(self, name: str, r) -> tuple[Tensor, Tensor]:
        """Whether a usable reading is new, and whether it repeats the last one exactly."""
        good = r.valid & (r.age < 0.25)
        if name in self.before:
            stamp, value = self.before[name]
            later = r.timestamp > stamp + 1e-9
            same = later & (r.value == value).flatten(1).all(-1) & torch.isfinite(stamp)
        else:
            later, same = torch.isfinite(r.timestamp), torch.zeros_like(good)
        self.before[name] = r.timestamp.clone(), r.value.clone()
        return good & later, same

    def __call__(self, obs, command: Tensor | None = None) -> Readings | None:
        """The readings if it is time for a decision, else None. Call it at every control step."""
        ref = self.navigate(obs)
        self._take_star(obs, ref)
        if self.gyro:
            r = obs[self.gyro]
            ok, self.jitter = self.guard(r.value, r.valid & (r.age < 0.1))
            self.now = ok, F.matvec(self.C_BG, r.value)
            self.sum += torch.where(ok[:, None], self.now[1], 0.0)
            self.count += ok
        self.tick += 1
        if (self.tick - 1) % self.every:
            return None
        body, inertial, fresh, age, ratio, same = [], [], [], [], [], []
        for name, kind in zip(self.names, self.kinds, strict=True):
            r = obs[name]
            new, again = self._new(name, r)
            strength = torch.zeros_like(r.age)
            if kind == FIELD:
                b = F.matvec(self.C_BS[name], r.value)
                if command is not None:
                    u = torch.as_tensor(command, dtype=torch.float64, device=self.device)
                    b = b - u[:, : self.coil[name].shape[1]] @ self.coil[name].T
                size = b.norm(dim=-1).clamp_min(1e-9)
                strength = torch.log(size / ref.field.norm(dim=-1))
                b, target = b / size[:, None], F.normalize(ref.field)
            elif self.types[name] == "coarse_sun_sensors":
                b, target = F.normalize(self.look.coarse(r.value)), ref.sun
                new = new & ref.lit & (r.value.amax(-1) > 0.4)
            else:
                b, target = F.normalize(F.matvec(self.C_BS[name], r.value)), ref.sun
            new = new & b.isfinite().all(-1)
            body.append(torch.where(new[:, None], b, target))
            for x, y in ((inertial, target), (fresh, new), (ratio, strength), (same, again)):
                x.append(y)
            age.append(r.age.clamp(0, 1))
        no = torch.zeros(self.n, dtype=torch.bool, device=self.device)
        rate_ok, jitter, rate = no, torch.zeros_like(self.count), torch.zeros_like(self.sum)
        same_rate = no
        if self.gyro:
            rate_ok, jitter = self.count > 0, self.jitter
            rate = self.sum / self.count.clamp_min(1)[:, None]
            same_rate = self._new(self.gyro, obs[self.gyro])[1]
            self.sum, self.count = torch.zeros_like(self.sum), torch.zeros_like(self.count)
        star_ok = (self.taken > self.used) & (obs.time - self.taken < 1.0)
        star, star_age = self.fix, (obs.time - self.taken).clamp(0, 1)
        if self.star or self.camera:
            star = F.mul(self.fix, self.q_BS.expand_as(self.fix))
        self.used = torch.where(star_ok, self.taken, self.used)
        same += [same_rate, self.same_star & star_ok]
        return Readings(
            rate, rate_ok, jitter, *(torch.stack(x, 1) for x in (body, inertial, fresh, age, ratio)),
            star, star_ok, star_age, self.sigma.clone(), torch.stack(same, -1),
        )  # fmt: skip


def first_guess(body: Tensor, inertial: Tensor, fresh: Tensor, kinds: Tensor):
    """Attitude [N, 4] from one Sun sensor and the magnetometers alone, and whether there is one.

    Of several magnetometers it takes the one that agrees best with the others."""
    sun, field = fresh & (kinds == SUN), fresh & (kinds == FIELD)
    first = sun.int().argmax(-1)
    gap = (body[:, :, None] - body[:, None]).norm(dim=-1).clamp(max=0.5)
    both = field[:, :, None] & field[:, None]
    cost = torch.where(both, gap, 0.0).sum(-1) + 100.0 * ~field
    best = cost.argmin(-1)
    at = torch.arange(len(body), device=body.device)
    r1, r2 = inertial[at, first], inertial[at, best]
    apart = F.cross(r1, r2).norm(dim=-1) > math.sin(math.radians(10))
    ok = sun.any(-1) & field.any(-1) & apart
    ok = ok & (F.cross(body[at, first], body[at, best]).norm(dim=-1) > 0.05)
    safe = torch.eye(3, dtype=body.dtype, device=body.device)[:2]
    b1, b2, r1, r2 = (
        torch.where(ok[:, None], x, safe[k])
        for x, k in ((body[at, first], 0), (body[at, best], 1), (r1, 0), (r2, 1))
    )
    return triad(b1, b2, r1, r2).to(body.dtype), ok


def shut(gain: Tensor) -> Tensor:
    """Stretch a gain between 0 and 1 so that it reaches both ends. Backwards it never flattens,
    so what is shut can open again."""
    wide = 1.25 * gain - 0.125
    return wide + (wide.clamp(0, 1) - wide).detach()


class EstimatorNet(nn.Module):
    """One decision. ``kinds`` says what each direction sensor points at, and ``inertia`` is the
    designed one [3, 3], for turning without a gyro.

    With ``compare`` the network also sees how far each direction sensor is from where the star
    tracker's own attitude, carried on since its last image, says it should point. Otherwise it can
    judge the star tracker only through an estimate that has already followed it. It can then also
    shut the star tracker out: even a tenth of the trust, once a second, soon drags the estimate
    along."""

    def __init__(
        self, kinds, dt: float, inertia, cell: str = "if", width: int = 256, compare: bool = False
    ):
        super().__init__()
        self.settings = {"kinds": list(kinds), "dt": dt, "inertia": [list(r) for r in inertia]}
        self.settings |= {"cell": cell, "width": width, "compare": compare}
        self.compare = compare
        self.k, self.dt = len(kinds), dt
        J = torch.tensor(inertia, dtype=torch.float32)
        self.register_buffer("kinds", torch.tensor(kinds), persistent=False)
        self.register_buffer("J", J / J.trace(), persistent=False)
        self.register_buffer("J_inv", torch.linalg.inv(J / J.trace()), persistent=False)
        self.cell = make_cell(cell, (15 if compare else 11) * self.k + 31, width)
        self.head = nn.Linear(self.cell.width, 3 * (self.k + 1) + 5)
        nn.init.zeros_(self.head.weight)
        with torch.no_grad():  # start as a gentle complementary filter that believes the gyro
            s = self.k + 1
            for part, value in (
                (slice(0, s), -2.0), (slice(s, 2 * s), -4.0), (slice(2 * s, 3 * s), -3.0),
                (slice(3 * s, 3 * s + 1), 4.0), (slice(3 * s + 1, 3 * s + 2), -1.0),
                (slice(3 * s + 2, None), -4.0),
            ):  # fmt: skip
                self.head.bias[part] = value
            self.head.bias[self.k] = 0.0  # the star tracker

    @property
    def spikes(self):
        return getattr(self.cell, "spikes", None)

    def start(self, n: int, device=None, dtype=torch.float32) -> State:
        """Attitude, gyro bias, rate, decisions since the start (zero: not started), seconds each
        sensor has been silent, the last star attitude and its age, the same attitude carried on to now if the
        network compares, and the cell's state."""
        q = torch.zeros(n, 4, device=device, dtype=dtype)
        q[:, 0] = 1
        zero = q[:, 1:].clone()
        silent = torch.full((n, self.k + 2), LONG_AGO, device=device, dtype=dtype)
        since = torch.full((n,), LONG_AGO, device=device, dtype=dtype)
        cell = self.cell.start(n, device, dtype)
        cell = (q.clone(), *cell) if self.compare else cell
        return (q, zero, zero.clone(), zero[:, 0].clone(), silent, q.clone(), since, *cell)

    def go_on_from(self, other: EstimatorNet) -> None:
        """Take over the weights of a trained network. What only this one sees counts for nothing
        at first, so both give the same answers."""
        weights, own = other.state_dict(), self.state_dict()
        for name, old in weights.items():
            if old.shape != own[name].shape:  # the first layer, with the new inputs at the end
                weights[name] = torch.zeros_like(own[name])
                weights[name][:, : old.shape[1]] = old
        self.load_state_dict(weights)

    def coast(self, rate: Tensor) -> Tensor:
        """The rate one decision later if nothing pushes."""
        push = -F.cross(rate, rate @ self.J)
        return rate + self.dt * push @ self.J_inv

    def forward(self, e: Readings, state: State):
        """Attitude, rate, log of sigma [N, 3], started [N], and the next state."""
        q, bias, rate, count, silent, star_last, since, *memory = state
        kind = q.dtype
        rate_on = e.rate_ok.to(kind)[:, None]
        free = self.coast(rate)
        surprise = (e.rate - bias - free) * rate_on  # of the gyro
        surprise = torch.where((count > 0)[:, None], surprise, 0.0)
        turning = torch.where(e.rate_ok[:, None], e.rate - bias, free)
        q = F.normalize(F.mul(q, F.from_rotvec(turning * self.dt)))
        since = since + self.dt

        fresh = e.fresh.to(kind)[..., None]
        body = F.rotate(F.from_rotvec(turning[:, None] * e.age[..., None]), e.body)
        q_star = F.mul(e.star, F.from_rotvec(turning * e.star_age[:, None]))
        guess, ok = first_guess(body, e.inertial, e.fresh, self.kinds)
        guess = torch.where(e.star_ok[:, None], q_star, guess)
        ok = ok | e.star_ok
        begins = (count == 0) & ok
        q = torch.where(begins[:, None], guess, q)
        started = (count > 0) | ok
        on = started.to(kind)[:, None]

        # The turn that each sensor asks for, in body axes.
        expected = F.rotate(q[:, None], e.inertial)
        turn = F.cross(body, expected) * fresh
        wrong_way = (1 - F.dot(body, expected)).clamp_min(0)[..., None] * fresh
        star_on = e.star_ok.to(kind)[:, None]
        star = F.to_rotvec(F.mul(F.conj(q), q_star)) * star_on
        # Two star attitudes in a row also give the rate.
        paired = star_on * (since < 1.7).to(kind)[:, None]
        moved = F.to_rotvec(F.mul(F.conj(star_last), q_star))
        faster = (moved / since[:, None] - turning) * paired
        star_last = torch.where(e.star_ok[:, None], q_star, star_last)
        since = torch.where(e.star_ok, torch.zeros_like(since), since)
        heard = torch.cat([fresh[..., 0], rate_on, star_on], -1)
        silent = torch.where(heard > 0, torch.zeros_like(silent), silent + self.dt)
        silent = silent.clamp(max=LONG_AGO)

        x = torch.cat(
            [
                (torch.asinh(turn * 1e3) / 3).flatten(1),
                (body * fresh).flatten(1),
                torch.log1p(wrong_way * 1e4).flatten(1) / 3,
                fresh.flatten(1),
                (e.ratio.clamp(-1, 1) * 5 * fresh[..., 0]),
                torch.log1p(silent * 5) / 3,
                e.repeats.to(kind),
                torch.asinh(star * 1e4) / 3,
                star.norm(dim=-1, keepdim=True).mul(1e4).log1p() / 3,
                star_on,
                star_on * torch.log(e.star_sigma.clamp(1e-6, 1))[:, None] / 5,
                torch.asinh(faster * 1e3) / 3,
                paired,
                torch.asinh(surprise * 1e3) / 3,
                rate_on,
                torch.log(e.jitter.clamp(1e-5, 10))[:, None] / 5 * rate_on,
                torch.asinh(turning * 20),
                torch.asinh(bias * 1e3),
                torch.log1p(count * self.dt)[:, None] / 2,
                begins.to(kind)[:, None],
                on,
                torch.asinh(rate * 20),
            ],
            -1,
        )
        extra = ()
        if self.compare:
            carried, *memory = memory
            carried = F.normalize(F.mul(carried, F.from_rotvec(turning * self.dt)))
            carried = torch.where(e.star_ok[:, None], q_star, carried)
            known = fresh * (silent[:, -1] < LONG_AGO).to(kind)[:, None, None]
            apart = F.cross(body, F.rotate(carried[:, None], e.inertial)) * known
            far = apart.norm(dim=-1).mul(1e3).log1p() / 3
            x = torch.cat([x, (torch.asinh(apart * 1e3) / 3).flatten(1), far], -1)
            extra = (carried,)
        y, memory = self.cell(x, tuple(memory))
        s = self.k + 1
        gain, drift, push, trust, adopt, spread = self.head(y).split([s, s, s, 1, 1, 3], -1)
        gain, drift, push = gain.sigmoid(), drift.sigmoid(), push.sigmoid()
        if self.compare:  # a star tracker that is shut out changes neither the rate nor the bias
            trusted = shut(gain[:, -1:])
            gain = torch.cat([gain[:, :-1], trusted], -1)
            drift, push = (torch.cat([y[:, :-1], y[:, -1:] * trusted], -1) for y in (drift, push))
        errors = torch.cat([turn, star[:, None]], 1)
        there = torch.cat([fresh, star_on[:, None]], 1)
        size = errors.norm(dim=-1, keepdim=True)
        bounded = errors * (0.05 / size.clamp_min(0.05))  # one bad reading cannot ruin it

        doubt = 1 - trust.sigmoid()  # of the gyro
        unled = 1 - rate_on * (1 - doubt)  # how much the rate has to come from other sensors
        undo = doubt * surprise
        rate = turning - undo + unled * adopt.sigmoid() * faster
        rate = rate + unled * 4 * (push[..., None] * bounded * there).sum(1) * on
        fix = (gain[..., None] * errors * there).sum(1) * on
        q = F.normalize(F.mul(q, F.from_rotvec(fix - undo * self.dt)))
        # A sensor that keeps asking for more turn means that the gyro reads low.
        low = (0.3 * drift[..., None] * bounded * there).sum(1) * on * rate_on
        bias, rate = (bias - low).clamp(-0.2, 0.2), rate.clamp(-3, 3)
        count = torch.where(started, count + 1, count)
        after = (q, bias, rate, count, silent, star_last, since, *extra, *memory)
        return q, rate, spread.clamp(-12, 1), started, after


class RobustEstimator:
    """:class:`EstimatorNet` as an estimator, like the Kalman filter. Between decisions the attitude
    follows the gyro, or the last rate."""

    def __init__(self, design, mission, net: EstimatorNet, device="cpu", trackers=None):
        self.hub, self.device = Hub(design, mission, device, trackers), device
        if self.hub.kinds != net.settings["kinds"]:
            raise ValueError("this estimator was trained for other sensors")
        if abs(net.dt - self.hub.dt) > 1e-6:
            raise ValueError(f"this estimator was trained for a decision every {net.dt:g} s")
        self.net, self.step = net.to(device).eval(), 1 / design.control_hz
        self.navigate, self.look = self.hub.navigate, self.hub.look
        n = len(mission.epochs)
        self.state = net.start(n, device)
        self.sigma = torch.full((n, 3), 3.0, dtype=torch.float64, device=device)
        self.q, self.rate = self.state[0].double(), self.state[2].double()
        self.started = torch.zeros(n, dtype=torch.bool, device=device)
        self.reset(everyone(n, device), mission, first=True)

    def reset(self, index: Tensor, mission: Mission, first: bool = False) -> None:
        if not first:
            self.hub.reset(index, mission)
        for old, x in zip(self.state, self.net.start(len(index), self.device), strict=True):
            old[index] = x
        self.sigma[index], self.started[index] = 3.0, False

    @torch.no_grad()
    def __call__(self, obs, command: Tensor | None = None) -> Estimate:
        e = self.hub(obs, command)
        if e is not None:
            e = e.map(lambda t: t.float() if t.is_floating_point() else t)
            q, rate, log_sigma, self.started, state = self.net(e, self.state)
            self.state = tuple(x.clone() for x in state)
            self.q, self.rate = q.double(), rate.double()
            self.sigma = log_sigma.exp().double()
        else:
            rate = self.rate
            if self.hub.gyro:
                ok, raw = self.hub.now
                rate = torch.where(ok[:, None], raw - self.state[1].double(), rate)
            self.q = F.mul(self.q, F.from_rotvec(rate * self.step))
        valid = self.started & (self.sigma.amax(-1) < math.radians(20))
        spread = torch.diag_embed(self.sigma.square())
        return Estimate(F.normalize(self.q), self.rate, valid, spread)
