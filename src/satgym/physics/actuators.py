"""Turn commands into what the hardware actually does, before Basilisk applies it.

A command row holds coil dipoles (A m^2), then wheel torques (N m), then thruster on-times (s).
"""

from __future__ import annotations

import numpy as np

from satgym.config.schema import Magnetorquers


class TorquerDriver:
    """Coil current limits, drive mode, first-order current rise and the cores' remanence.

    A core remembers how it was last driven, as ``core`` from -1 to 1: a drive the other way, or a
    stronger one the same way, replaces the memory, and anything weaker leaves it. Its dipole,
    ``remanence * max_dipole * core``, fades in as the current goes and out as it comes.
    """

    def __init__(self, cfg: Magnetorquers):
        self.cfg = cfg
        self.axes = cfg.true_axes() * cfg.gains()[:, None]  # rows: dipole per unit command
        self.dipole = np.zeros(cfg.count)  # what the current alone makes
        self.core = np.zeros(cfg.count)
        self.current = np.zeros((1, cfg.count))  # ``dipole`` over the last step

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
        drive = target / self.cfg.max_dipole
        replaces = (drive != 0) & ((drive * self.core <= 0) | (np.abs(drive) > np.abs(self.core)))
        self.core = np.where(replaces, drive, self.core)
        tau = self.cfg.time_constant_s
        if tau == 0:
            history = np.broadcast_to(target, (len(times), len(target))).copy()
            mean = target
        else:
            history = target + (start - target) * np.exp(-times[:, None] / tau)
            dt = times[-1]
            mean = target + (start - target) * (tau / dt) * (1 - np.exp(-dt / tau))
        self.dipole = history[-1].copy()
        self.current = history
        return history + self._left(history), mean + self._left(mean)

    def _left(self, current: np.ndarray) -> np.ndarray:
        """What the cores add to the dipole that the current makes."""
        top = self.cfg.max_dipole
        return self.cfg.remanence * top * self.core * (1 - np.abs(current) / top).clip(0)

    def body_dipole(self, dipole: np.ndarray) -> np.ndarray:
        return dipole @ self.axes

    def power(self, dipole: np.ndarray) -> np.ndarray:
        return self.cfg.power_w * np.square(dipole / self.cfg.max_dipole).sum(-1)


def valve_times(on_time: np.ndarray, min_on_time: float, step: float) -> np.ndarray:
    """A valve cannot open for less than its minimum, so shorter requests do not fire."""
    t = np.clip(on_time, 0.0, step)
    return np.where(t < min_on_time * (1 - 1e-9), 0.0, t)
