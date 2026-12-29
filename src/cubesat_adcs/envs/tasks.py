"""What an agent is asked to do. Rewards use the true state; the agent never sees it."""

from __future__ import annotations

import math
import zlib
from collections.abc import Sequence
from typing import NamedTuple

import numpy as np
import torch
from torch import Tensor

from cubesat_adcs import frames as F
from cubesat_adcs.config.schema import Scenario
from cubesat_adcs.truth import Truth


class Outcome(NamedTuple):
    reward: Tensor  # [N], already multiplied by the time step
    terminated: Tensor  # [N], bool
    metrics: dict[str, Tensor]  # [N] each, for evaluation only


class Task:
    """Base class. ``goal_size`` numbers per spacecraft are shown to the agent as its goal."""

    goal_size = 0

    def start(self, n: int, device) -> None:
        """Called once, before any episode."""
        self.n, self.device = n, device

    def reset(self, index: Tensor, scenarios: Sequence[Scenario]) -> None:
        """New episodes begin for spacecraft ``index``."""

    def goal(self) -> Tensor:
        return torch.zeros(self.n, self.goal_size, dtype=torch.float64, device=self.device)

    def judge(self, truth: Truth, action: Tensor, dt: float) -> Outcome:
        """Score the truth rows [K, N] of one control step."""
        raise NotImplementedError


class Detumble(Task):
    """Slow the body rate below ``target_deg_s`` and keep it there for ``hold_s``."""

    def __init__(self, target_deg_s=0.5, hold_s=10.0, bonus=10.0, effort=0.05):
        self.target, self.hold = math.radians(target_deg_s), hold_s
        self.bonus, self.effort = bonus, effort

    def start(self, n, device):
        super().start(n, device)
        self.calm = torch.zeros(n, dtype=torch.float64, device=device)

    def reset(self, index, scenarios):
        self.calm[index] = 0

    def judge(self, truth, action, dt):
        rate = truth.omega_B[-1].norm(dim=-1)
        self.calm = torch.where(rate < self.target, self.calm + dt, 0.0)
        done = self.calm >= self.hold - 1e-9
        # 0.1 rad/s is a typical tumble after release.
        reward = -(rate / 0.1) - self.effort * action.square().mean(-1)
        return Outcome(reward * dt + self.bonus * done, done, {"rate_deg_s": torch.rad2deg(rate)})


class Pointing(Task):
    """Turn a body axis to the Sun or nadir, or the whole body to a random attitude.

    For ``inertial`` the goal is the wanted ``q_BN``. The other two need none: the agent has to
    work out the direction from its sensors.
    """

    def __init__(
        self,
        target="sun",
        axis=(0.0, 0.0, 1.0),
        tolerance_deg=5.0,
        effort=0.05,
        rate_weight=0.2,
        limit_deg_s=30.0,
    ):
        if target not in ("sun", "nadir", "inertial"):
            raise ValueError("target must be sun, nadir or inertial")
        self.target, self.axis = target, axis
        self.goal_size = 4 if target == "inertial" else 0
        self.tolerance, self.limit = math.radians(tolerance_deg), math.radians(limit_deg_s)
        self.effort, self.rate_weight = effort, rate_weight

    def start(self, n, device):
        super().start(n, device)
        self.wanted = torch.zeros(n, 4, dtype=torch.float64, device=device)
        self.wanted[:, 0] = 1
        self.axis_B = F.normalize(torch.tensor(self.axis, dtype=torch.float64, device=device))

    def reset(self, index, scenarios):
        if self.goal_size:
            key = zlib.crc32(b"goal")
            q = np.stack([np.random.default_rng([s.seed, key]).normal(size=4) for s in scenarios])
            q = F.canonical(F.normalize(torch.from_numpy(q)))
            self.wanted[index] = q.to(self.device)

    def goal(self):
        return self.wanted if self.goal_size else super().goal()

    def error(self, t: Truth) -> Tensor:
        """Angle from the target (rad)."""
        if self.target == "inertial":
            return F.error_angle(self.wanted, t.q_BN)
        towards = t.sun_offset_N if self.target == "sun" else -t.position_N
        cosine = F.dot(F.normalize(F.rotate(t.q_BN, towards)), self.axis_B)
        return torch.acos(cosine.clamp(-1, 1))

    def judge(self, truth, action, dt):
        now = truth[-1]
        error, rate = self.error(now), now.omega_B.norm(dim=-1)
        reward = -error / math.pi - self.rate_weight * rate / 0.1
        reward = reward - self.effort * action.square().mean(-1)
        lost = rate > self.limit
        metrics = {
            "error_deg": torch.rad2deg(error),
            "rate_deg_s": torch.rad2deg(rate),
            "on_target": error < self.tolerance,
        }
        return Outcome((reward + (error < self.tolerance)) * dt - 10.0 * lost, lost, metrics)


TASKS = {
    "detumble": Detumble,
    "sun": lambda: Pointing("sun"),
    "nadir": lambda: Pointing("nadir"),
    "inertial": lambda: Pointing("inertial"),
}
