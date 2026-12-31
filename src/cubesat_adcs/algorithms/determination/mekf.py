"""Multiplicative extended Kalman filter (Lefferts, Markley and Shuster, 1982).

The gyro carries the attitude forward and every other sensor corrects it. The state is a small
rotation from the estimate, the gyro's bias and scale error, and the constant errors of the
other sensors: bias, scale and misalignment. Estimating those too keeps the reported covariance
honest, because averaging many readings does not remove a constant error. The error of the onboard
field model is separate from the magnetometer's bias: it stays fixed in space as the body turns.

The small rotation is kept in inertial axes, not body axes. With a magnetometer alone, turning
about the field changes nothing it can see. In inertial axes that blind direction does not move as
the estimate changes, so the filter never fools itself into believing it has seen it (Barrau and
Bonnabel, 2017). It also stays the same as the body turns, which makes late readings simple.

A damaged sensor can be far noisier than designed. The filter compares each sensor's surprises
with what it expected and raises that sensor's noise to match. If all of them keep pointing the
same way, that is not noise. The gyro is the likely cause, and its bias becomes uncertain again.

Corrections are linear, so a large one lands beside the truth by about half its square. While the
attitude is still uncertain that miss counts as noise of the sensor ("underweighting").
"""

from __future__ import annotations

import math

import torch
from torch import Tensor

from cubesat_adcs import frames as F
from cubesat_adcs.algorithms.base import Estimate, everyone
from cubesat_adcs.algorithms.design import Design, Mission
from cubesat_adcs.algorithms.determination.field_start import FieldStart
from cubesat_adcs.algorithms.determination.single_frame import SingleFrame
from cubesat_adcs.algorithms.determination.star_tracker import CatalogTracker
from cubesat_adcs.algorithms.gyro import GyroGuard
from cubesat_adcs.algorithms.onboard import Navigator

MODEL_ERROR = 1.3e-7  # T, how far the field model is from the real field
MODEL_DRIFT = 1.0e-8  # T per sqrt(s), how fast that changes along an orbit
EARTHSHINE_S = 30.0  # s for which the coarse Sun sensors keep the same error, or longer:
EARTHSHINE_TURN = 1.0  # rad, how far the craft must turn before that error changes
HISTORY_S = 0.7
SUSPECT = 0.4  # share of the surprises of every sensor that keep pointing one way


DIRECT = (
    "magnetometer",
    "coarse_sun_sensors",
    "fine_sun_sensor",
    "horizon_sensor",
    "star_tracker",
)


class MEKF:
    """See the module's description.

    ``trackers`` maps a star camera's name to something that turns its images into attitudes. By
    default every camera gets a :class:`CatalogTracker`. Pass ``{}`` to ignore cameras.
    """

    GATE = 30.0  # largest squared innovation, in sigmas, for three degrees of freedom
    LEARN = 0.05  # how fast the noise of each sensor is learned, per reading
    RATE_SIGMA = 0.0  # rad/s. This filter does not estimate the rate, :class:`FreeBodyMEKF` does

    def __init__(self, design: Design, mission: Mission, device="cpu", trackers=None):
        self.design, self.device = design, device
        if trackers is None:
            trackers = {k: CatalogTracker(c, device) for k, c in mission.cameras.items()}
        self.trackers = dict(trackers)
        self.gyro = design.named("gyroscope")
        if self.gyro is None:
            raise ValueError("the filter needs a gyroscope")
        self.n, self.dt = len(mission.epochs), 1 / design.control_hz
        self.navigate = Navigator(design, mission, device)
        self.coarse = SingleFrame(design, mission, "davenport", device)
        self.coarse.navigate = self.navigate  # one orbit is enough

        g = design.sensors[self.gyro]
        self.C_BG = self._tensor(g.C_SB.T)
        self.noise, self.walk = float(g.noise[0]), max(g.walk, 1e-7)
        self.guard = GyroGuard(self.n, self.noise, device)
        self.from_field = FieldStart(
            self.n, self.C_BG, max(g.bias, 1e-6), math.hypot(g.scale, 1e-4), self.noise, device
        )
        self.sources = {
            name: s
            for name, s in design.sensors.items()
            if s.type in DIRECT or name in self.trackers
        }
        # Columns of the state, and how large each part usually is.
        self.columns, sigma = {"bias": slice(3, 6)}, [0.0] * 3 + [max(g.bias, 1e-6)] * 3
        self._constant(sigma, "scale", math.hypot(g.scale, 1e-4))
        self._constant(sigma, "rate", self.RATE_SIGMA)
        for name, s in self.sources.items():
            tilt = math.hypot(s.tilt, s.bias)
            if s.type == "magnetometer":
                self._constant(sigma, f"{name}.bias", s.bias)
                self._constant(sigma, f"{name}.field", MODEL_ERROR)
                self._constant(sigma, f"{name}.scale", s.scale)
                # One cross-axis term is half a shear and half a rotation.
                self._constant(sigma, f"{name}.shear", s.shear / 2)
                tilt = math.hypot(s.tilt, s.shear / 2)
            self._constant(sigma, f"{name}.tilt", tilt)
        self.prior = self._tensor(sigma) ** 2
        fields = [f"{n}.field" for n, s in self.sources.items() if s.type == "magnetometer"]
        self.walks = {"bias": self.walk} | dict.fromkeys(fields, MODEL_DRIFT)
        self.width = len(sigma)
        if self.navigate.gnss is None:
            self.lost_orbit = 3e-4  # rad, about 2 km
        else:
            self.lost_orbit = 0.0
        self.coil = {
            name: self._tensor(design.coil_field(name))
            for name, s in self.sources.items()
            if s.type == "magnetometer"
        }
        self.C_SB = {name: self._tensor(s.C_SB) for name, s in self.sources.items()}
        self.sigma = {name: self._tensor(s.noise) for name, s in self.sources.items()}
        for name in self.coil:
            # Its errors are mostly constant. Counting them as noise too stops thousands of
            # readings from looking like proof.
            self.sigma[name] = torch.hypot(
                self.sigma[name], self._tensor(0.6 * self.sources[name].bias)
            )

        n, double = self.n, {"dtype": torch.float64, "device": device}
        self.q, self.x = torch.zeros(n, 4, **double), torch.zeros(n, self.width, **double)
        self.P = torch.zeros(n, self.width, self.width, **double)
        self.rate, self.raw = torch.zeros(n, 3, **double), torch.zeros(n, 3, **double)
        self.time, self.agreed = torch.zeros(n, **double), torch.zeros(n, **double)
        self.ready = torch.zeros(n, dtype=torch.bool, device=device)
        self.doubted = self.ready.clone()  # the gyro
        self.used = {name: torch.zeros(n, **double) for name in self.sources}
        # When each star tracker was first refused since the last time it was believed.
        self.defied = {
            k: torch.full((n,), torch.inf, **double)
            for k, s in self.sources.items()
            if s.type in ("star_tracker", "star_camera")
        }
        self.helped = {name: torch.full((n,), -1e9, **double) for name in self.sources}
        self.louder = {name: torch.ones(n, **double) for name in self.sources}  # of variance
        self.lean = {name: torch.zeros(n, 3, **double) for name in self.sources}  # mean surprise
        self.shake = {name: torch.ones(n, **double) for name in self.sources}  # mean square
        names = (*self.sources, self.gyro)
        self.value = {k: None for k in names}  # last different reading, to notice a stuck sensor
        self.moved = {k: torch.zeros(n, **double) for k in names}
        # Attitude from the gyro alone. Its changes tell how far the craft turned since a reading.
        slots = max(2, math.ceil(HISTORY_S * design.control_hz))
        self.path = torch.zeros(slots, n, 4, **double)
        self.path_time = torch.zeros(slots, n, **double)
        self.path_rate = torch.zeros(slots, n, 3, **double)
        self.reset(everyone(n, device), mission, first=True)

    def _tensor(self, x) -> Tensor:
        return torch.as_tensor(x, dtype=torch.float64, device=self.device)

    def _constant(self, sigma: list[float], name: str, size: float) -> None:
        if size > 0:
            self.columns[name] = slice(len(sigma), len(sigma) + 3)
            sigma += [size] * 3

    def reset(self, index: Tensor, mission: Mission, first: bool = False) -> None:
        if not first:
            self.navigate.reset(index, mission)
        self.coarse.reset(index, mission, first=True)
        self.q[index] = self.q.new_tensor([1.0, 0, 0, 0])
        self.x[index], self.rate[index], self.raw[index] = 0.0, 0.0, 0.0
        self.P[index] = torch.diag(self.prior)
        self.time[index], self.agreed[index], self.ready[index] = -1.0, 0.0, False
        self.doubted[index] = False
        for name in self.used:
            self.used[name][index] = -1.0
            self.louder[name][index], self.shake[name][index] = 1.0, 1.0
            self.lean[name][index], self.helped[name][index] = 0.0, -1e9
        for name in self.moved:
            self.moved[name][index] = 0.0
        for since in self.defied.values():
            since[index] = torch.inf
        self.from_field.reset(index)
        self.guard.reset(index)
        self.path[:, index] = self.q.new_tensor([1.0, 0, 0, 0])
        self.path_time[:, index], self.path_rate[:, index] = -1e9, 0.0
        for name, tracker in self.trackers.items():
            if not first and hasattr(tracker, "reset"):
                tracker.reset(index, mission.cameras[name])

    # ------------------------------------------------------------ prediction

    def _part(self, name: str) -> Tensor:
        return self.x[:, self.columns[name]]

    def _alive(self, name: str, reading, now: Tensor, limit: float) -> Tensor:
        """Valid, recent, and not repeating exactly the same number for half a second."""
        old = self.value[name]
        if old is None:
            changed = torch.ones(self.n, dtype=torch.bool, device=self.device)
        else:
            changed = (reading.value != old).flatten(1).any(-1)
        self.value[name] = reading.value
        self.moved[name] = torch.where(changed, now, self.moved[name])
        period = 1 / self.design.sensors[name].rate_hz
        stuck = now - self.moved[name] > max(0.5, 4 * period)
        return reading.valid & (reading.age < limit) & ~stuck

    def _predict(self, obs, now: Tensor) -> None:
        reading = obs[self.gyro]
        alive = self._alive(self.gyro, reading, now, 0.1)
        alive, noise = self.guard(reading.value, alive)
        dt = self.step = torch.where(self.time < 0, 0.0, now - self.time)
        self.time = now.clone()

        raw = torch.where(alive[:, None], reading.value, self.raw)
        mean = (raw + self.raw) / 2  # trapezoid between the two newest samples
        first = (dt == 0)[:, None]
        mean = torch.where(first, raw, mean)
        self.raw = raw
        scale = 1 + self._part("scale")
        bias = self._part("bias")
        gyro_mean = (mean - bias) / scale
        # Without a gyro, coast at the last known rate and grow unsure of it.
        rate = torch.where(alive[:, None], F.matvec(self.C_BG, (raw - bias) / scale), self.rate)
        turn = torch.where(alive[:, None], F.matvec(self.C_BG, gyro_mean), self.rate) * dt[:, None]
        step = F.from_rotvec(turn)
        self.q = F.normalize(F.mul(self.q, step))
        self.rate = rate

        # In inertial axes an attitude error stays put, and only errors of the gyro add to it.
        eye = torch.eye(3, dtype=torch.float64, device=self.device)
        A = torch.zeros(self.n, 3, self.width, dtype=torch.float64, device=self.device)
        A[:, :, :3] = eye
        lever = -dt[:, None, None] * F.to_dcm(self.q).mT @ self.C_BG
        A[:, :, self.columns["bias"]] = lever
        A[:, :, self.columns["scale"]] = lever * gyro_mean[:, None, :]
        top = A @ self.P
        corner = top @ A.mT
        self.P[:, :3], self.P[:, :, :3] = top, top.mT
        blind = torch.where(alive, 0.0, 2e-2) * dt  # rad, from an unknown acceleration
        spread = (noise * dt) ** 2 + blind**2
        self.P[:, :3, :3] = corner + spread[:, None, None] * eye
        for name, walk in self.walks.items():
            c = self.columns[name]
            self.P[:, c, c] += (walk**2 * dt)[:, None, None] * eye

        last = F.normalize(F.mul(self.path[-1], F.from_rotvec(turn)))
        self.path = torch.cat([self.path[1:], last[None]])
        self.path_time = torch.cat([self.path_time[1:], now[None]])
        self.path_rate = torch.cat([self.path_rate[1:], rate[None]])

    def _since(self, stamp: Tensor) -> Tensor:
        """How far the body has turned since ``stamp``, as the quaternion from then to now."""
        at = ((self.path_time <= stamp + 1e-9).sum(0) - 1).clamp_min(0)
        who = torch.arange(self.n, device=self.device)
        rest = (stamp - self.path_time[at, who]).clamp(0, self.dt)
        then = F.mul(self.path[at, who], F.from_rotvec(self.path_rate[at, who] * rest[:, None]))
        return F.mul(F.conj(then), self.path[-1])

    # ------------------------------------------------------------ correction

    def _update(self, name: str, residual, H: dict, R, use, size=1.0) -> Tensor:
        """Kalman update for spacecraft ``use``. Returns which passed the gate.

        ``size`` is the length of the vector measured, in the sensor's units.
        """
        wide = torch.zeros(self.n, 3, self.width, dtype=torch.float64, device=self.device)
        for part, block in H.items():
            if part == "attitude":
                wide[:, :, :3] = block
            elif part in self.columns:
                wide[:, :, self.columns[part]] = block
        PH = self.P @ wide.mT
        louder = self.louder[name]
        self.helped[name] = torch.where(use, self.time, self.helped[name])
        turn = wide[:, :, :3] @ self.P[:, :3, :3] @ wide[:, :, :3].mT
        miss = turn.diagonal(dim1=-2, dim2=-1).sum(-1) ** 2 / 2 / size**2
        eye = torch.eye(3, dtype=torch.float64, device=self.device)
        S = wide @ PH + R * louder[:, None, None] + miss[:, None, None] * eye
        solve = torch.linalg.inv(S)
        distance = (residual[:, None] @ solve @ residual[..., None])[:, 0, 0]
        change = (self.LEARN * (distance / 3 - 1).clamp(max=20)).exp()
        z = residual / S.diagonal(dim1=-2, dim2=-1).sqrt()
        z = z * (5 / z.norm(dim=-1, keepdim=True).clamp_min(5))
        lean, shake = self.lean[name], self.shake[name]
        self.lean[name] = torch.where(use[:, None], 0.9 * lean + 0.1 * z, lean)
        self.shake[name] = torch.where(use, 0.9 * shake + 0.1 * z.square().sum(-1), shake)
        # While the gyro is in doubt the sensors are not to blame.
        change = torch.where(self.doubted, change.clamp(max=1) * 0.8, change)
        self.louder[name] = torch.where(use, (louder * change).clamp(1, 1e4), louder)
        ok = use & (distance < self.GATE)
        gain = PH @ solve * ok[:, None, None]
        change = F.matvec(gain, residual)
        P = self.P - gain @ PH.mT
        self.P = (P + P.mT) / 2
        self.q = F.normalize(F.mul(F.from_rotvec(change[:, :3]), self.q))
        self.x[:, 3:] += change[:, 3:]
        return ok

    def _correct(self, name: str, obs, now: Tensor, command: Tensor | None):
        s, reading, C_SB = self.sources[name], obs[name], self.C_SB[name]
        fresh = reading.timestamp > self.used[name] + 1e-9
        if not fresh.any():
            return None
        value, valid, sigma = reading.value, reading.valid, self.sigma[name]
        if name in self.trackers:
            value, valid, sigma = self._track(name, reading, fresh, now)
            alive = valid & (reading.age < HISTORY_S)
        else:
            alive = self._alive(name, reading, now, HISTORY_S)
        stamp = torch.where(fresh, reading.timestamp, now)
        self.used[name] = torch.where(fresh, reading.timestamp, self.used[name])
        use = fresh & alive & self.ready
        if not use.any():
            return use, use
        back = self._since(stamp)
        q_then = F.mul(self.q, F.conj(back))
        C_BN = F.to_dcm(q_then)
        tilt = self._part(f"{name}.tilt") if f"{name}.tilt" in self.columns else None
        C = C_SB.expand(self.n, 3, 3)
        if tilt is not None:
            C = F.to_dcm(F.from_rotvec(tilt)) @ C
        eye = torch.eye(3, dtype=torch.float64, device=self.device)
        R = torch.diag_embed(torch.as_tensor(sigma, device=self.device).expand(self.n, 3) ** 2)

        if s.type in ("star_tracker", "star_camera"):
            predicted = F.mul(q_then, F.from_dcm(C))
            residual = F.to_rotvec(F.mul(F.conj(predicted), value))
            H = {"attitude": C @ C_BN, f"{name}.tilt": eye}
            return use, self._update(name, residual, H, R, use)

        ref, size = self.ref, 1.0
        if s.type == "magnetometer":
            size = ref.field.norm(dim=-1).clamp_min(1e-6)
            field = ref.field + self._part(f"{name}.field")
            field_B = F.rotate(q_then, field)
            coil = torch.zeros_like(field_B)
            if command is not None and self.coil[name].shape[1]:
                coil = command[:, : self.coil[name].shape[1]] @ self.coil[name].mT
                use = use & (coil.norm(dim=-1) < self.coarse.look.LOUD)
            v = F.matvec(C, field_B + coil)
            H = {f"{name}.tilt": F.skew(v), f"{name}.field": C @ C_BN}
            predicted = v
            if f"{name}.scale" in self.columns:
                predicted = v * (1 + self._part(f"{name}.scale"))
                H[f"{name}.scale"] = torch.diag_embed(v)
            if f"{name}.shear" in self.columns:
                x, y, z = v.unbind(-1)
                o = torch.zeros_like(x)
                shear = torch.stack([y, z, o, x, o, z, o, x, y], -1).unflatten(-1, (3, 3))
                predicted = predicted + F.matvec(shear, self._part(f"{name}.shear"))
                H[f"{name}.shear"] = shear
            if f"{name}.bias" in self.columns:
                predicted = predicted + self._part(f"{name}.bias")
                H[f"{name}.bias"] = eye
            H["attitude"] = C @ C_BN @ F.skew(field)
            extra = (0.1 * coil.norm(dim=-1)) ** 2  # coil gain and position, about a tenth
            extra = extra + (self.lost_orbit * 5e-5) ** 2
        elif s.type == "coarse_sun_sensors":
            use = use & ref.lit & (value.amax(-1) > 0.4) & ~self.sees_sun
            value = F.normalize(self.coarse.look.coarse(value))
            predicted = F.rotate(q_then, ref.sun)
            H = {"attitude": C_BN @ F.skew(ref.sun)}
            # Earthshine misleads them the same way until the craft has turned, so many readings are
            # worth one.
            sigma = self.coarse.look.COARSE
            same = EARTHSHINE_TURN / self.rate.norm(dim=-1).clamp_min(1e-3)
            extra = sigma**2 * (same.clamp(EARTHSHINE_S, 600) * s.rate_hz).clamp_min(1.0)
        else:
            seen = ref.sun if s.type == "fine_sun_sensor" else ref.nadir
            body = F.rotate(q_then, seen)
            predicted = F.matvec(C, body)
            H = {f"{name}.tilt": F.skew(predicted), "attitude": C @ C_BN @ F.skew(seen)}
            extra = torch.full_like(now, 2e-4**2 + self.lost_orbit**2)
        R = R + extra[:, None, None] * eye
        return use, self._update(name, value - predicted, H, R, use, size)

    def _track(self, name: str, reading, fresh: Tensor, now: Tensor):
        """Attitudes and their errors from the images that are new."""
        q = torch.zeros(self.n, 4, dtype=torch.float64, device=self.device)
        q[:, 0] = 1
        sigma = torch.ones(self.n, 3, dtype=torch.float64, device=self.device)
        ok = fresh & reading.valid & (reading.age < HISTORY_S)
        if ok.any():
            i = ok.nonzero()[:, 0]
            years = (self.navigate.days[i] + 0.5) / 365.25 + 8.7502  # since J1991.25
            image = reading.value.int()[i]  # a GPU cannot pick from 16-bit numbers
            found = self.trackers[name](image, years, self.ref.motion[i], i)
            q[i], sigma[i] = found.q_SN.to(q), found.sigma.to(sigma)
            ok[i] = found.valid.to(self.device)
        return q, ok, sigma

    def _start(self, obs, command) -> None:
        """Begin, or begin again, from the newest readings alone."""
        waiting = ~self.ready
        if not waiting.any():
            return
        b, r, w = self.coarse.look(obs, self.ref, command)
        q, ok = self.coarse.solve(b, r, w)
        spread = F.cross(r[:, :, None], r[:, None]).norm(dim=-1)
        both = (w[:, :, None] > 0) & (w[:, None] > 0)
        apart = torch.where(both, spread, 0.0).flatten(1).amax(-1).clamp_min(0.17)
        two = w.sort(dim=-1, descending=True).values[:, 1].clamp_min(1.0)
        # Only a starting point. The same readings are used again right after this with their
        # proper errors, so say that hardly anything is known yet.
        sigma = (10 / two.sqrt() / apart).clamp(0.2, 1.0)[:, None].expand(-1, 3).clone()
        for name, s in self.sources.items():
            if s.type == "star_tracker":
                reading = obs[name]
                good = self._alive(name, reading, self.time, HISTORY_S)
                q_SB = F.from_dcm(self.C_SB[name])
                turn = self._since(reading.timestamp.nan_to_num(neginf=0.0))
                direct = F.mul(F.mul(reading.value, F.conj(q_SB).expand(self.n, 4)), turn)
                error = 20 * math.hypot(float(s.noise.max()), s.tilt)
            elif name in self.trackers and bool((obs[name].timestamp > self.used[name]).any()):
                reading = obs[name]
                fresh = waiting & (reading.timestamp > self.used[name])
                value, good, each = self._track(name, reading, fresh, self.time)
                q_SB = F.from_dcm(self.C_SB[name])
                turn = self._since(reading.timestamp.nan_to_num(neginf=0.0))
                direct = F.mul(F.mul(value, F.conj(q_SB).expand(self.n, 4)), turn)
                error = 20 * (each.amax(-1, keepdim=True) + s.tilt)
            else:
                continue
            q = torch.where(good[:, None], direct, q)
            sigma = torch.where(good[:, None], torch.as_tensor(error, device=self.device), sigma)
            ok = ok | good
        bias = torch.zeros(self.n, 3, dtype=torch.float64, device=self.device)
        mag = self.coarse.look.mag
        if mag:  # always the last of the directions
            slow, drift, joint, found = self.from_field(
                waiting, self.raw, self.step, b[:, -1], r[:, -1], w[:, -1] > 0, self.time
            )
            found = found & ~ok
            q = torch.where(found[:, None], slow, q)
            bias = torch.where(found[:, None], drift, bias)
            ok = ok | found
        begin = waiting & ok
        if not begin.any():
            return
        self.q = torch.where(begin[:, None], F.normalize(q), self.q)
        P = torch.diag(self.prior).expand_as(self.P).clone()
        P[:, :3, :3] = torch.diag_embed(sigma**2)
        if mag:
            # Attitude and gyro bias were found together, so their errors are linked. The linear
            # filter that found them is a little too sure of itself: allow twice the variance.
            P[:, :6, :6] = torch.where(found[:, None, None], 2 * joint, P[:, :6, :6])
        self.P = torch.where(begin[:, None, None], P, self.P)
        self.x = torch.where(begin[:, None], 0.0, self.x)
        self.x[:, self.columns["bias"]] += torch.where(begin[:, None], bias, 0.0)
        self.from_field.reset(begin.nonzero()[:, 0])
        self.agreed = torch.where(begin, self.time, self.agreed)
        self.ready = self.ready | begin

    def _doubt_gyro(self, now: Tensor) -> None:
        recent = torch.stack([now - t < 2 * HISTORY_S for t in self.helped.values()])
        steady = torch.stack(
            [
                (self.lean[k].square().sum(-1) > SUSPECT * self.shake[k]) & (self.shake[k] > 4)
                for k in self.sources
            ]
        )
        self.doubted = self.ready & recent.any(0) & (steady | ~recent).all(0)
        c = self.columns["bias"]
        extra = 1e-4 * self.step * self.doubted  # (0.01 rad/s)^2 every second
        self.P[:, c, c] += extra[:, None, None] * torch.eye(
            3, dtype=torch.float64, device=self.device
        )

    def _outvoted(self, name: str, obs, now, command, used, passed) -> Tensor:
        """Whether the filter should give way to a star tracker that it keeps refusing.

        Yes, if after two seconds the other sensors fit the star tracker's attitude as well as
        the filter's. If they fit it worse, the star tracker is the one at fault.
        """
        refused = used & ~passed
        since = torch.minimum(self.defied[name], torch.where(refused, now, torch.inf))
        self.defied[name] = torch.where(passed, torch.inf, since)
        due = refused & (now - self.defied[name] > 2.0)
        if not due.any() or name in self.trackers:
            return due & False  # a camera's fixes are not kept, so nothing to compare
        reading = obs[name]
        turn = self._since(reading.timestamp.nan_to_num(neginf=0.0))
        q_BS = F.conj(F.from_dcm(self.C_SB[name])).expand(self.n, 4)
        star = F.mul(F.mul(reading.value, q_BS), turn)
        b, r, w = self.coarse.look(obs, self.ref, command)

        def misfit(q: Tensor) -> Tensor:
            off = b - F.rotate(q[:, None].expand(*r.shape[:2], 4), r)
            return (w * off.square().sum(-1)).sum(-1)

        due = due & (misfit(star) < misfit(self.q) + 9)
        self.defied[name] = torch.where(due, torch.inf, self.defied[name])
        return due

    # ------------------------------------------------------------ one step

    def __call__(self, obs, command: Tensor | None = None) -> Estimate:
        now = obs.time.to(torch.float64)
        self.ref = self.navigate(obs)
        self._predict(obs, now)
        self._start(obs, command)
        self.sees_sun = torch.zeros(self.n, dtype=torch.bool, device=self.device)
        if fine := self.coarse.look.fss:
            self.sees_sun = obs[fine].valid & (obs[fine].age < HISTORY_S)
        refused = torch.zeros(self.n, dtype=torch.bool, device=self.device)
        mistaken = refused.clone()
        for name in self.sources:
            result = self._correct(name, obs, now, command)
            if result is not None:
                used, passed = result
                refused |= used & ~passed
                self.agreed = torch.where(passed, now, self.agreed)
                if name in self.defied:
                    mistaken |= self._outvoted(name, obs, now, command, used, passed)
        self._doubt_gyro(now)
        # Every sensor has disagreed for two seconds, so the filter is wrong, not the sensors.
        lost = self.ready & (mistaken | (refused & (now - self.agreed > 2.0)))
        self.ready = self.ready & ~lost
        C_BN = F.to_dcm(self.q)
        cov = C_BN @ self.P[:, :3, :3] @ C_BN.mT  # body axes
        unsure = cov.diagonal(dim1=-2, dim2=-1).amax(-1) > math.radians(20) ** 2
        return Estimate(self.q.clone(), self.rate.clone(), self.ready & ~unsure, cov)
