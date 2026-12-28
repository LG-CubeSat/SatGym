"""A first attitude from the magnetometer and gyro alone, for craft that cannot see the Sun.

One field reading leaves the turn about the field unknown. The field changes direction along the
orbit, so readings over some minutes settle it, but the gyro bias must be found on the way. Small
Kalman filters start from eight turns about the field, and the readings show which was right.
"""

from __future__ import annotations

import math

import torch
from torch import Tensor

from cubesat_adcs import frames as F

GUESSES = 8
ERROR = 0.05  # rad, of one field direction. Mostly constant errors, so far above the noise.
LIMIT = 0.12  # rad, the largest one sigma that is good enough to hand over


class FieldStart:
    def __init__(self, n: int, C_BG: Tensor, bias: float, noise: float, device="cpu"):
        self.C_BG, self.bias, self.noise, self.device = C_BG, bias, noise, device
        double = {"dtype": torch.float64, "device": device}
        self.q = torch.zeros(n, GUESSES, 4, **double)
        self.b = torch.zeros(n, GUESSES, 3, **double)
        self.P = torch.zeros(n, GUESSES, 6, 6, **double)
        self.misfit = torch.zeros(n, GUESSES, **double)
        self.begun = torch.zeros(n, dtype=torch.bool, device=device)
        self.last = torch.zeros(n, **double)

    def reset(self, index: Tensor) -> None:
        self.begun[index] = False

    def _begin(self, new: Tensor, body: Tensor, ref: Tensor, now: Tensor) -> None:
        body, ref = body[new], ref[new]
        spare = F.normalize(F.cross(ref, ref.roll(1, -1) + 0.1))
        axis = F.cross(body, ref)
        size = axis.norm(dim=-1, keepdim=True)
        axis = torch.where(size > 1e-9, axis / size.clamp_min(1e-12), spare)
        angle = torch.atan2(size, F.dot(body, ref)[:, None])
        q = F.from_rotvec(axis * angle)
        q = torch.where((F.rotate(q, ref) - body).norm(dim=-1, keepdim=True) < 1e-6, q, F.conj(q))
        k = torch.arange(GUESSES, dtype=torch.float64, device=self.device) * 2 * math.pi / GUESSES
        about = F.from_rotvec(ref[:, None] * k[:, None])
        self.q[new] = F.mul(about, q[:, None].expand(-1, GUESSES, 4))
        self.b[new], self.misfit[new] = 0.0, 0.0
        eye = torch.eye(3, dtype=torch.float64, device=self.device)
        along = ref[:, :, None] * ref[:, None]
        P = torch.zeros(len(ref), 6, 6, dtype=torch.float64, device=self.device)
        P[:, :3, :3] = 0.5**2 * along + (2 * ERROR) ** 2 * (eye - along)
        P[:, 3:, 3:] = (1.5 * self.bias) ** 2 * eye
        self.P[new] = P[:, None]
        self.last[new] = now[new]
        self.begun[new] = True

    def __call__(
        self, active: Tensor, gyro: Tensor, dt: Tensor, body: Tensor, ref: Tensor, seen: Tensor, now
    ) -> tuple[Tensor, Tensor, Tensor, Tensor]:
        """One step for spacecraft ``active``. ``gyro`` is in gyro axes; directions are unit.

        Returns attitude, gyro bias, one sigma (rad), and whether they are ready to be used.
        """
        go = active & self.begun
        if go.any():
            rate = gyro[go, None] - self.b[go]
            q = F.mul(self.q[go], F.from_rotvec(F.matvec(self.C_BG, rate) * dt[go, None, None]))
            self.q[go] = F.normalize(q)
            A = torch.eye(6, dtype=torch.float64, device=self.device).repeat(len(q), GUESSES, 1, 1)
            A[..., :3, 3:] = -dt[go, None, None, None] * F.to_dcm(q).mT @ self.C_BG
            P = A @ self.P[go] @ A.mT
            P[..., :3, :3] += ((self.noise * dt[go]) ** 2 + 1e-8 * dt[go])[
                :, None, None, None
            ] * torch.eye(3, dtype=torch.float64, device=self.device)
            self.P[go] = P
        self._begin(active & seen & ~self.begun, body, ref, now)
        due = active & self.begun & seen & (now - self.last >= 1.0 - 1e-6)
        if due.any():
            q, P = self.q[due], self.P[due]
            r = ref[due, None].expand(-1, GUESSES, 3)
            residual = body[due, None] - F.rotate(q, r)
            H = torch.zeros(*q.shape[:2], 3, 6, dtype=torch.float64, device=self.device)
            H[..., :3] = F.to_dcm(q) @ F.skew(r)
            PH = P @ H.mT
            S = H @ PH + ERROR**2 * torch.eye(3, dtype=torch.float64, device=self.device)
            inverse = torch.linalg.inv(S)
            gain = PH @ inverse
            change = F.matvec(gain, residual)
            self.q[due] = F.normalize(F.mul(F.from_rotvec(change[..., :3]), q))
            self.b[due] += change[..., 3:]
            P = P - gain @ PH.mT
            self.P[due] = (P + P.mT) / 2
            self.misfit[due] += F.dot(residual, F.matvec(inverse, residual)) + torch.logdet(S)
            self.last = torch.where(due, now, self.last)

        best = self.misfit.argmin(-1)
        who = torch.arange(len(best), device=self.device)
        q, P = self.q[who, best], self.P[who, best]
        sigma = P[:, :3, :3].diagonal(dim1=-2, dim2=-1).sum(-1).sqrt()
        # Every guess that ended somewhere else must fit clearly worse.
        apart = F.error_angle(self.q, q[:, None].expand_as(self.q)) > 0.6
        behind = self.misfit - self.misfit[who, best][:, None]
        alone = (~apart | (behind > 12)).all(-1)
        ready = active & self.begun & alone & (sigma < LIMIT)
        return q, self.b[who, best], sigma, ready
