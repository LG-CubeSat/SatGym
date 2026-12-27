"""All sensors of a batch of spacecraft, and the observations software gets from them."""

from __future__ import annotations

import zlib
from collections.abc import Iterator, Mapping, Sequence
from typing import NamedTuple

import torch
from torch import Tensor

from cubesat_adcs.config.schema import Scenario
from cubesat_adcs.sensors.base import DTYPE, SensorModel
from cubesat_adcs.sensors.models import MODELS
from cubesat_adcs.truth import Truth


class Reading(NamedTuple):
    """The newest sample that has reached the computer, for each of N spacecraft.

    Before the first sample arrives, ``age`` is infinite and ``valid`` is False.
    """

    value: Tensor  # [N, dim]
    timestamp: Tensor  # [N], s, when the sample was taken
    age: Tensor  # [N], s
    valid: Tensor  # [N], the device's own flag


class Observation(Mapping[str, Reading]):
    """Everything onboard software may see: a clock and one reading per sensor.

    Holds no ground truth and no reference to any. Known faults, true states and the
    configured errors are only available from the simulation itself.
    """

    __slots__ = ("_readings", "time")

    def __init__(self, time: float, readings: dict[str, Reading]):
        self.time, self._readings = time, readings

    def __getitem__(self, name: str) -> Reading:
        return self._readings[name]

    def __iter__(self) -> Iterator[str]:
        return iter(self._readings)

    def __len__(self) -> int:
        return len(self._readings)


class Stream(NamedTuple):
    """Every sample of one sensor over a recording."""

    time: Tensor  # [K], s, when each sample was taken
    available: Tensor  # [K], s, when it can first be used
    value: Tensor  # [K, N, dim]
    valid: Tensor  # [K, N]
    arrived: Tensor  # [K, N], False where the sample was lost


class SensorBank:
    """Runs every sensor of a batch, live with :meth:`step` or on recordings with :meth:`run`.

    Noise repeats exactly for the same scenarios, device and call pattern.
    """

    def __init__(self, scenarios: Sequence[Scenario], device="cpu"):
        names = [list(s.spacecraft.sensors) for s in scenarios]
        if any(set(n) != set(names[0]) for n in names):
            raise ValueError("all spacecraft in a batch must carry the same sensors")
        self.scenarios, self.device = list(scenarios), torch.device(device)
        self.n, self.dt = len(scenarios), 1 / scenarios[0].timing.dynamics_hz
        seeds = [s.seed for s in scenarios]
        self.sensors: dict[str, SensorModel] = {}
        for name in names[0]:
            kind = scenarios[0].spacecraft.sensors[name].type
            seed = [zlib.crc32(name.encode()), *seeds]
            self.sensors[name] = MODELS[kind](name, scenarios, self.device, seed)
        self.tick = -1
        self._pending: dict[str, list] = {name: [] for name in self.sensors}
        self._held = {name: self._empty(s.dim) for name, s in self.sensors.items()}

    def _empty(self, dim: int) -> tuple[Tensor, Tensor, Tensor]:
        value = torch.zeros(self.n, dim, dtype=DTYPE, device=self.device)
        stamp = torch.full((self.n,), -torch.inf, dtype=DTYPE, device=self.device)
        return value, stamp, torch.zeros(self.n, dtype=torch.bool, device=self.device)

    def _sample(self, sensor: SensorModel, truth: Truth, first: int):
        ticks = sensor.due(first, len(truth.data))
        if not ticks:
            return ticks, None
        rows = truth if len(ticks) == len(truth.data) else truth[[t - first for t in ticks]]
        return ticks, sensor.sample(rows)

    def step(self, truth: Truth) -> Observation:
        """Consume the next truth rows [K, N] and return what is known after the last one."""
        first = self.tick + 1
        self.tick += len(truth.data)
        readings = {}
        now = self.tick * self.dt
        for name, sensor in self.sensors.items():
            ticks, samples = self._sample(sensor, truth, first)
            queue = self._pending[name]
            for i, tick in enumerate(ticks):
                queue.append((sensor.available(tick), tick, *(x[i] for x in samples)))
            ready = sum(entry[0] <= self.tick for entry in queue)
            # Without losses the newest sample replaces everything before it.
            fresh = queue[:ready] if sensor.lossy else queue[max(ready - 1, 0) : ready]
            del queue[:ready]
            for _, tick, value, valid, arrived in fresh:
                old_value, old_stamp, old_valid = self._held[name]
                self._held[name] = (
                    torch.where(arrived[:, None], value, old_value),
                    torch.where(arrived, tick * self.dt, old_stamp),
                    torch.where(arrived, valid, old_valid),
                )
            value, stamp, valid = self._held[name]
            readings[name] = Reading(value, stamp, now - stamp, valid)
        return Observation(now, readings)

    def run(self, truth: Truth, chunk: int | None = None) -> dict[str, Stream]:
        """Sample a whole recording [K, N] that starts at tick 0."""
        if self.tick != -1:
            raise RuntimeError("run() needs a new SensorBank")
        chunk = chunk or max(1, 20_000 // self.n)  # bounds the memory albedo needs
        parts: dict[str, list] = {name: [] for name in self.sensors}
        for first in range(0, len(truth.data), chunk):
            block = truth[first : first + chunk]
            for name, sensor in self.sensors.items():
                ticks, samples = self._sample(sensor, block, first)
                if ticks:
                    parts[name].append((ticks, *samples))
        self.tick = len(truth.data) - 1
        out = {}
        for name, blocks in parts.items():
            ticks = [t for b in blocks for t in b[0]]
            taken = torch.tensor(ticks, dtype=DTYPE, device=self.device) * self.dt
            usable = [self.sensors[name].available(t) * self.dt for t in ticks]
            usable = torch.tensor(usable, dtype=DTYPE, device=self.device)
            out[name] = Stream(taken, usable, *(torch.cat(x) for x in list(zip(*blocks))[1:]))
        return out
