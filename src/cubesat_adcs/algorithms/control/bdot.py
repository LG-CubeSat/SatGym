"""B-dot detumbling with magnetorquers and a magnetometer."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import torch
from torch import Tensor

from cubesat_adcs import frames as F
from cubesat_adcs.config.schema import Scenario
from cubesat_adcs.sensors.bank import Observation


class BDot:
    """Command a dipole opposing the measured rate of change of the field: m = -k dB/dt.

    A running coil can swamp the magnetometer, so the last step of every cycle is quiet and
    only samples taken at the end of it are used. ``cycle`` counts control steps.
    """

    def __init__(
        self,
        scenarios: Sequence[Scenario],
        gain: float = 3.0e4,  # A m^2 s / T, as in the LG flight software
        magnetometer: str = "mag",
        cycle: int = 5,
        device="cpu",
    ):
        if cycle < 2:
            raise ValueError("a cycle needs at least one active and one quiet step")
        craft = [s.spacecraft for s in scenarios]
        if any(c.actuators.magnetorquers is None for c in craft):
            raise ValueError("B-dot needs magnetorquers")
        self.gain, self.name, self.cycle = gain, magnetometer, cycle
        self.width = sum(craft[0].actuators.counts())

        # Flight software knows the nominal mounting, not the true one.
        def stack(rows) -> Tensor:
            return torch.as_tensor(np.stack(rows), dtype=torch.float64, device=device)

        self.C_BS = stack([c.sensors[magnetometer].mounting.nominal_dcm().T for c in craft])
        axes = [c.actuators.magnetorquers.nominal_axes() for c in craft]
        self.allocate = stack([np.linalg.pinv(a.T) for a in axes])  # body dipole to coils
        self.limit = stack([c.actuators.magnetorquers.max_dipole for c in craft])[:, None]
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
                usable = (mag.valid & (dt > 0) & dt.isfinite())[:, None]
                dipole = F.matvec(self.allocate, -self.gain * rate) * usable
                self.held = dipole.nan_to_num().clamp(-self.limit, self.limit)
            self.last = field, mag.timestamp
        if self.held is not None and phase != self.cycle - 1:
            command[:, :coils] = self.held
        return command
