"""A Kalman filter that knows how a rigid body turns, so that it can do without a gyro.

:class:`MEKF` takes the gyro's word for how the spacecraft turns. If the gyro is gone it keeps the
last rate, and if the gyro lies it follows. This one also estimates the rate. Between readings the
spacecraft turns as a free body would, and the gyro is one more sensor, which can be refused like
any other. Two star attitudes in a row then give the rate by themselves.

It has the same physics as :class:`~cubesat_adcs.algorithms.neural.estimator.EstimatorNet` and
:class:`~cubesat_adcs.algorithms.neural.trust.TrustNet`, which makes it their fair opponent.
"""

from __future__ import annotations

import torch
from torch import Tensor

from cubesat_adcs import frames as F
from cubesat_adcs.algorithms.determination.mekf import HISTORY_S, MEKF


class FreeBodyMEKF(MEKF):
    """See the module's description. The rate error is a part of the state, in body axes.

    ``star_floor`` is an error in rad that every attitude from a star tracker has at least, whatever
    the star tracker says. The star catalogue needs it, see ``CATALOG_FLOOR``.
    """

    RATE_SIGMA = 0.15  # rad/s on each axis, before anything is known
    # Tuned on 640 development flights with missing and failing sensors. Noise that adapts, which
    # helps :class:`MEKF`, did harm here: the filter came to doubt good sensors after a lying one.
    PUSH = 2e-4  # rad/s per sqrt(s), from torques that nobody models
    GATE = 16.0
    LEARN = 0.0
    MISFIT = 0.05  # how far the inertia is off, as a share: it matters more in a fast tumble
    # The star catalogue counts only photon noise, and states 1 arcsec where it is off by 20. Tuned on
    # the same flights, from 0 to 4e-3.
    CATALOG_FLOOR = 1e-3
    DOUBT_S = 1.0  # after refusing the gyro for this long, its bias becomes uncertain again

    def __init__(self, design, mission, device="cpu", trackers=None, star_floor=0.0):
        super().__init__(design, mission, device, trackers)
        self.star_floor = star_floor
        J = self._tensor(design.inertia)
        self.J, self.J_inv = J, torch.linalg.inv(J)
        double = {"dtype": torch.float64, "device": device}
        n, name = self.n, self.gyro
        self.louder[name], self.shake[name] = torch.ones(n, **double), torch.ones(n, **double)
        self.lean[name] = torch.zeros(n, 3, **double)
        self.helped[name] = torch.full((n,), -1e9, **double)
        self.used[name] = torch.full((n,), -1.0, **double)
        self.believed = torch.zeros(n, **double)  # when the gyro last fitted
        self.heard = torch.zeros(n, dtype=torch.bool, device=device)
        self.fixes: dict[str, Tensor] = {}

    def _push(self, rate: Tensor) -> Tensor:
        """Acceleration of a free body, in body axes."""
        return -F.cross(rate, rate @ self.J) @ self.J_inv

    def _predict(self, obs, now: Tensor) -> None:
        reading = obs[self.gyro]
        fresh = reading.timestamp > self.used[self.gyro] + 1e-9
        alive = self._alive(self.gyro, reading, now, 0.1)
        alive, noise = self.guard(reading.value, alive)
        self.used[self.gyro] = torch.where(fresh, reading.timestamp, self.used[self.gyro])
        dt = self.step = torch.where(self.time < 0, 0.0, now - self.time)
        self.time, self.heard = now.clone(), alive
        self.raw = torch.where(alive[:, None], reading.value, self.raw)

        # Until there is an attitude, the gyro is all there is.
        measured = F.matvec(self.C_BG, self.raw)
        self.rate = torch.where((alive & ~self.ready)[:, None], measured, self.rate)
        middle = self.rate + self._push(self.rate) * dt[:, None] / 2
        after = self.rate + self._push(middle) * dt[:, None]
        self.q = F.normalize(F.mul(self.q, F.from_rotvec(middle * dt[:, None])))
        self.rate = after.clamp(-3, 3)

        eye = torch.eye(3, dtype=torch.float64, device=self.device)
        spin = self.columns["rate"]
        A = torch.zeros(self.n, 6, self.width, dtype=torch.float64, device=self.device)
        A[:, :3, :3] = eye
        A[:, :3, spin] = dt[:, None, None] * F.to_dcm(self.q).mT
        slope = self.J_inv @ (F.skew(middle @ self.J) - F.skew(middle) @ self.J)
        A[:, 3:, spin] = eye + dt[:, None, None] * slope
        rows = torch.cat([torch.arange(3), torch.arange(spin.start, spin.stop)]).to(self.device)
        top = A @ self.P
        corner = top @ A.mT
        push = self.PUSH**2 + (self.MISFIT * middle.square().sum(-1)) ** 2
        corner[:, 3:, 3:] += (push * dt)[:, None, None] * eye
        self.P[:, rows], self.P[:, :, rows] = top, top.mT
        self.P[:, rows[:, None], rows] = corner
        for name, walk in self.walks.items():
            c = self.columns[name]
            self.P[:, c, c] += (walk**2 * dt)[:, None, None] * eye

        use = alive & fresh & self.ready
        if use.any():
            C_GB = self.C_BG.mT
            turning = F.matvec(C_GB, self.rate)
            scale = 1 + self._part("scale")
            H = {
                "rate": scale[..., None] * C_GB,
                "bias": eye,
                "scale": torch.diag_embed(turning),
            }
            residual = reading.value - turning * scale - self._part("bias")
            passed = self._update(self.gyro, residual, H, noise[:, None, None] ** 2 * eye, use)
            self.believed = torch.where(passed | ~self.ready, now, self.believed)
        self.believed = torch.where(alive & self.ready, self.believed, now)

    def _since(self, stamp: Tensor) -> Tensor:
        # From the rate as it is known now, which can be far better than what it was then.
        age = (self.time - stamp).clamp(0, HISTORY_S)[:, None]
        return F.from_rotvec((self.rate - self._push(self.rate) * age / 2) * age)

    def _update(self, name, residual, H, R, use, size=1.0) -> Tensor:
        if "attitude" in H:
            # The reading is about a moment ago, and a wrong rate puts that moment elsewhere.
            age = (self.time - self.used[name]).clamp(0, HISTORY_S)[:, None, None]
            H = H | {"rate": -age * H["attitude"] @ F.to_dcm(self.q).mT}
        ok = super()._update(name, residual, H, R, use, size)
        spin = self.columns["rate"]
        self.rate = (self.rate + self.x[:, spin]).clamp(-3, 3)
        self.x[:, spin] = 0.0
        return ok

    def _start(self, obs, command) -> None:
        waiting = ~self.ready
        super()._start(obs, command)
        blind = waiting & self.ready & ~self.heard
        if blind.any():
            # The first attitude is a moment old, and nobody knows how far it has turned since.
            extra = (self.RATE_SIGMA * HISTORY_S / 2) ** 2 * blind[:, None, None]
            self.P[:, :3, :3] += extra * torch.eye(3, dtype=torch.float64, device=self.device)

    def _track(self, name, reading, fresh, now):
        q, ok, sigma = super()._track(name, reading, fresh, now)
        sigma = torch.hypot(sigma, torch.full_like(sigma, self.star_floor))
        self.fixes[name] = q
        return q, ok, sigma

    def _doubt_gyro(self, now: Tensor) -> None:
        refused = self.ready & (now - self.believed > self.DOUBT_S)
        c = self.columns["bias"]
        eye = torch.eye(3, dtype=torch.float64, device=self.device)
        self.P[:, c, c] += (1e-4 * self.step * refused)[:, None, None] * eye

    def _outvoted(self, name, obs, now, command, used, passed) -> Tensor:
        if name not in self.trackers:
            return super()._outvoted(name, obs, now, command, used, passed)
        refused = used & ~passed
        since = torch.minimum(self.defied[name], torch.where(refused, now, torch.inf))
        self.defied[name] = torch.where(passed, torch.inf, since)
        due = refused & (now - self.defied[name] > 2.0)
        if not due.any():
            return due
        turn = self._since(obs[name].timestamp.nan_to_num(neginf=0.0))
        q_BS = F.conj(F.from_dcm(self.C_SB[name])).expand(self.n, 4)
        star = F.mul(F.mul(self.fixes[name], q_BS), turn)
        b, r, w = self.coarse.look(obs, self.ref, command)

        def misfit(q: Tensor) -> Tensor:
            off = b - F.rotate(q[:, None].expand(*r.shape[:2], 4), r)
            return (w * off.square().sum(-1)).sum(-1)

        # With nothing else to ask, a star tracker that keeps saying the same is right.
        due = due & (misfit(star) <= misfit(self.q))
        self.defied[name] = torch.where(due, torch.inf, self.defied[name])
        return due
