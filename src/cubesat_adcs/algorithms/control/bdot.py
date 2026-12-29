"""B-dot detumbling with magnetorquers and a magnetometer."""

from __future__ import annotations

import math
from collections.abc import Sequence

import numpy as np
import torch
from torch import Tensor

from cubesat_adcs import frames as F
from cubesat_adcs.config.schema import Scenario
from cubesat_adcs.sensors.bank import Observation


def quiet_steps(control_hz: float, sensor_hz: float) -> int:
    """Control steps the coils must rest for a sensor to take at least one sample."""
    return max(1, math.ceil(control_hz / sensor_hz - 1e-6))


def best_gain(inertia_kg_m2: float) -> float:
    """The gain (A m^2 s / T) that slows a tumble fastest in low Earth orbit.

    A weaker one wastes torque. A stronger one leaves only the spin along the field, which no coil can
    slow, and that spin then follows the field around the orbit. After Avanzini and Giulietti,
    "Magnetic detumbling of a rigid spacecraft" (2012), for 52 degrees and a field of 35 uT.
    """
    orbit_rad_s, tilt, field_t = 1.11e-3, math.radians(51.6), 3.5e-5
    return 2 * orbit_rad_s * (1 + math.sin(tilt)) * inertia_kg_m2 / field_t**2


class BDot:
    """Command a dipole opposing the measured rate of change of the field: m = -k dB/dt.

    A running coil can swamp the magnetometer. The coils therefore rest for one of every
    ``cycle`` parts, each long enough for one sample, and only samples from a rest are used.

    With ``gyro``, the rate of change comes from the measured body rate instead, dB/dt = -w x B.
    """

    def __init__(
        self,
        scenarios: Sequence[Scenario],
        gain: float | None = None,  # A m^2 s / T
        magnetometer: str = "mag",
        cycle: int = 5,
        device="cpu",
        gyro: str | None = None,
    ):
        if cycle < 2:
            raise ValueError("a cycle needs at least one active and one quiet part")
        craft = [s.spacecraft for s in scenarios]
        if any(c.actuators.magnetorquers is None for c in craft):
            raise ValueError("B-dot needs magnetorquers")
        rates = {s.timing.control_hz for s in scenarios}
        sensors = {c.sensors[magnetometer].rate_hz for c in craft}
        self.dt = 1 / min(rates)
        self.quiet = quiet_steps(max(rates), min(sensors))
        self.name, self.cycle = magnetometer, cycle * self.quiet
        self.width = sum(craft[0].actuators.counts())

        # Flight software knows the nominal mounting, not the true one.
        def stack(rows) -> Tensor:
            return torch.as_tensor(np.stack(rows), dtype=torch.float64, device=device)

        self.C_BS = stack([c.sensors[magnetometer].mounting.nominal_dcm().T for c in craft])
        self.gyro = gyro
        if gyro:
            self.C_BG = stack([c.sensors[gyro].mounting.nominal_dcm().T for c in craft])
        axes = [c.actuators.magnetorquers.nominal_axes() for c in craft]
        self.allocate = stack([np.linalg.pinv(a.T) for a in axes])  # body dipole to coils
        coils = [c.actuators.magnetorquers for c in craft]
        self.limit = stack([c.max_dipole for c in coils])[:, None]
        # Coils that are only on or off need just the sign, and LG's flight software uses 3e4.
        usual = [
            3e4 if m.drive == "on_off" else best_gain(np.linalg.eigvalsh(c.inertia())[-1])
            for c, m in zip(craft, coils, strict=True)
        ]
        self.gain = stack(usual if gain is None else [gain] * len(craft))[:, None]
        self.reset()

    def reset(self) -> None:
        self.count = 0
        self.last: tuple[Tensor, Tensor] | None = None
        self.held: Tensor | None = None

    def __call__(self, obs: Observation) -> Tensor:
        mag = obs[self.name]
        coils = self.allocate.shape[1]
        command = mag.value.new_zeros(len(mag.value), self.width)
        phase = self.count % self.cycle
        self.count += 1
        if phase == 0:
            field = F.matvec(self.C_BS, mag.value)
            self.held = None
            if self.last is not None:
                before, stamp = self.last
                dt = mag.timestamp - stamp
                rate = (field - before) / dt.clamp_min(1e-6)[:, None]
                if self.gyro:
                    rate = F.cross(field, F.matvec(self.C_BG, obs[self.gyro].value))
                rested = obs.time - mag.timestamp < self.quiet * self.dt - 1e-6
                usable = (mag.valid & rested & (dt > 0) & dt.isfinite())[:, None]
                if self.gyro:
                    usable = usable & obs[self.gyro].valid[:, None]
                dipole = F.matvec(self.allocate, -self.gain * rate) * usable
                self.held = dipole.nan_to_num().clamp(-self.limit, self.limit)
            self.last = field, mag.timestamp
        if self.held is not None and phase < self.cycle - self.quiet:
            command[:, :coils] = self.held
        return command
