"""Physics, sensors and a controller, stepped together."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Self

import numpy as np
import torch
from PIL import Image
from torch import Tensor

from cubesat_adcs.config.schema import Scenario
from cubesat_adcs.physics.pool import SimPool
from cubesat_adcs.sensors.bank import Observation, Reading, SensorBank
from cubesat_adcs.truth import Truth

Controller = Callable[[Observation], Tensor]


class ObservationLog:
    """Record every observation on its way to a controller, which may be None.

    Images are too large to keep in memory. Give a folder for ``frames`` to save each new one
    as a 16-bit PNG named ``sensor/spacecraft/time in ms``.
    """

    def __init__(self, controller: Controller | None = None, frames: str | Path | None = None):
        self.controller, self.times = controller, []
        self.frames = None if frames is None else Path(frames)
        self.readings: dict[str, list] = {}

    def __call__(self, obs: Observation) -> Tensor | None:
        self.times.append(obs.time)
        for name, r in obs.items():
            image, kept = r.value.ndim > 2, self.readings.setdefault(name, [])
            if image and self.frames:
                self._save_new(name, r, kept[-1][1] if kept else None)
            value = r.value.new_empty(len(r.value), 0) if image else r.value
            kept.append((value, r.timestamp, r.valid))
        return None if self.controller is None else self.controller(obs)

    def _save_new(self, name: str, r: Reading, before: Tensor | None) -> None:
        new = torch.isfinite(r.timestamp)
        if before is not None:
            new &= r.timestamp != before
        for i in new.nonzero()[:, 0].tolist():
            folder = self.frames / name / f"{i:03d}"
            folder.mkdir(parents=True, exist_ok=True)
            image = Image.fromarray(r.value[i].cpu().numpy())
            image.save(folder / f"{round(float(r.timestamp[i]) * 1e3):09d}.png")

    def save(self, path: str | Path) -> None:
        """Arrays ``time`` [steps] and, per sensor, ``name.value`` [steps, spacecraft, dim],
        ``name.timestamp`` and ``name.valid`` [steps, spacecraft]. Cameras have no values."""
        arrays = {"time": np.array(self.times)}
        for name, rows in self.readings.items():
            for field, x in zip(("value", "timestamp", "valid"), zip(*rows), strict=True):
                if field != "value" or x[0].shape[-1]:
                    arrays[f"{name}.{field}"] = torch.stack(x).cpu().numpy()
        np.savez_compressed(path, **arrays)


class Simulation:
    """A batch of spacecraft with their sensors.

    :meth:`step` holds a command for one control period and returns the next observation.
    ``truth`` holds the truth rows of that period, for supervision and evaluation only.
    """

    def __init__(
        self,
        scenarios: Sequence[Scenario],
        workers: int | None = None,
        device="cpu",
        viz_file: str | None = None,
    ):
        self.scenarios, self.device = list(scenarios), device
        self.pool = SimPool(self.scenarios, workers, viz_file)
        timing = self.scenarios[0].timing
        self.ticks = round(timing.dynamics_hz / timing.control_hz)
        self.dt = 1 / timing.control_hz
        self.sensors = SensorBank(self.scenarios, device)
        self.truth = Truth.from_numpy(self.pool.initial, self.pool.layout, device)
        self.observation = self.sensors.step(self.truth)

    @property
    def command_width(self) -> int:
        return self.pool.layout.command_width

    def step(self, command: Tensor | np.ndarray | None = None) -> Observation:
        if isinstance(command, Tensor):
            command = command.detach().cpu().numpy()
        rows = self.pool.step(command, self.ticks)
        self.truth = Truth.from_numpy(rows, self.pool.layout, self.device)
        self.observation = self.sensors.step(self.truth)
        return self.observation

    def run(
        self,
        controller: Controller | None = None,
        seconds: float | None = None,
        log_hz: float = 10.0,
    ) -> Truth:
        """Run to the end and return truth [time, spacecraft], thinned to about ``log_hz``.

        A rate at or above the dynamics rate keeps every row.
        """
        seconds = self.scenarios[0].duration_s if seconds is None else seconds
        every = max(1, round(self.scenarios[0].timing.dynamics_hz / log_hz))
        log = [self.truth.data[-1:]]
        for _ in range(round(seconds / self.dt)):
            self.step(None if controller is None else controller(self.observation))
            first = self.sensors.tick - self.ticks + 1
            log.append(self.truth.data[-first % every :: every].clone())
        return Truth(torch.cat(log), self.pool.layout)

    def close(self) -> None:
        self.pool.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc) -> None:
        self.close()
