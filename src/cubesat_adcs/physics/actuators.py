"""Turn commands into what the hardware actually does, before Basilisk applies it.

A command row holds coil dipoles (A m^2), then wheel torques (N m), then thruster on-times (s).
"""

from __future__ import annotations

import numpy as np

from cubesat_adcs.config.schema import Magnetorquers


class TorquerDriver:
    """Coil current limits, drive mode and first-order current rise."""

    def __init__(self, cfg: Magnetorquers):
        self.cfg = cfg
        self.axes = cfg.true_axes() * cfg.gains()[:, None]  # rows: dipole per unit command
        self.dipole = np.zeros(cfg.count)

    def target(self, command: np.ndarray) -> np.ndarray:
        c = self.cfg
        u = np.where(np.abs(command) <= c.deadband, 0.0, command)
        if c.drive == "on_off":
            return np.sign(u) * c.max_dipole
        return np.clip(u, -c.max_dipole, c.max_dipole)

    def step(
        self, command: np.ndarray, times: np.ndarray, health: np.ndarray | float = 1.0
    ) -> tuple[np.ndarray, np.ndarray]:
        """Dipoles at ``times`` (s after the command), and their mean over the whole step."""
        target, start = self.target(command) * health, self.dipole
        tau = self.cfg.time_constant_s
        if tau == 0:
            history = np.broadcast_to(target, (len(times), len(target))).copy()
            mean = target
        else:
            history = target + (start - target) * np.exp(-times[:, None] / tau)
            dt = times[-1]
            mean = target + (start - target) * (tau / dt) * (1 - np.exp(-dt / tau))
        self.dipole = history[-1].copy()
        return history, mean

    def body_dipole(self, dipole: np.ndarray) -> np.ndarray:
        return dipole @ self.axes

    def power(self, dipole: np.ndarray) -> np.ndarray:
        return self.cfg.power_w * np.square(dipole / self.cfg.max_dipole).sum(-1)


def valve_times(on_time: np.ndarray, min_on_time: float, step: float) -> np.ndarray:
    """A valve cannot open for less than its minimum, so shorter requests do not fire."""
    t = np.clip(on_time, 0.0, step)
    return np.where(t < min_on_time * (1 - 1e-9), 0.0, t)
