"""Shared sensor machinery: batching parameters, sampling times, and the vector error model."""

from __future__ import annotations

import math
from collections.abc import Sequence
from operator import attrgetter

import numpy as np
import torch
from torch import Tensor

from cubesat_adcs import frames as F
from cubesat_adcs.config.schema import Scenario
from cubesat_adcs.truth import Truth

DTYPE = torch.float64


class SensorModel:
    """One sensor on each of N spacecraft.

    Subclasses set ``dim`` and implement :meth:`measure`, which maps truth at the K sample
    times, shape [K, N], to values [K, N, *shape] and the device's own validity flag [K, N].
    With ``history`` H it gets [K, H + 1, N] instead, ending at the sample times.
    """

    dim: int
    dtype = DTYPE
    history = 0  # earlier truth rows each sample needs, for example to cover an exposure
    lag: Tensor | float = 0.0  # s from the moment a reading describes to its sample time

    def __init__(self, name: str, scenarios: Sequence[Scenario], device, seed: Sequence[int]):
        self.name, self.device = name, torch.device(device)
        self.configs = [s.spacecraft.sensors[name] for s in scenarios]
        self.n = len(scenarios)
        first = self.configs[0]
        for field in ("type", "rate_hz", "latency_s"):
            if len({getattr(c, field) for c in self.configs}) > 1:
                raise ValueError(f"sensor '{name}' must have the same {field} across a batch")
        self.rate, self.latency = first.rate_hz, first.latency_s
        self.dynamics_hz = scenarios[0].timing.dynamics_hz
        self.generator = torch.Generator(self.device).manual_seed(
            int(np.random.SeedSequence(list(seed)).generate_state(1, np.uint64)[0] >> 1)
        )
        self.dropout = self.param("dropout_probability")
        self.lossy = bool((self.dropout > 0).any())
        self.C_SB = self.tensor(np.stack([c.mounting.true_dcm() for c in self.configs]))
        self.position = self.tensor([c.mounting.position_m for c in self.configs])

    @property
    def shape(self) -> tuple[int, ...]:
        """Shape of one reading."""
        return (self.dim,)

    def tensor(self, x) -> Tensor:
        return torch.as_tensor(np.asarray(x), dtype=DTYPE, device=self.device)

    def param(self, path: str, default: float | None = None) -> Tensor:
        """Stack one configuration value over the batch. ``default`` replaces None."""
        values = [attrgetter(path)(c) for c in self.configs]
        return self.tensor([default if v is None else v for v in values])

    def randn(self, *shape: int) -> Tensor:
        return torch.randn(shape, generator=self.generator, dtype=DTYPE, device=self.device)

    def due(self, first_tick: int, count: int) -> list[int]:
        """Which of the ticks first..first+count-1 are sample times. Tick 0 always is,
        unless the sensor needs history."""
        ratio = self.rate / self.dynamics_hz
        start = self.history  # a sample that began before the simulation did cannot be taken

        def samples_by(tick: int) -> int:
            return math.floor(tick * ratio + 1e-9)

        ticks = range(first_tick, first_tick + count)
        return [t for t in ticks if t >= start and (t == 0 or samples_by(t) > samples_by(t - 1))]

    def available(self, tick: int) -> int:
        """The first tick at which a sample taken at ``tick`` can be used."""
        return tick + math.ceil(self.latency * self.dynamics_hz - 1e-9)

    def to_sensor(self, v_B: Tensor) -> Tensor:
        return F.matvec(self.C_SB, v_B)

    def directions(self, truth: Truth, *offsets_N: Tensor) -> list[Tensor]:
        """Unit vectors in the sensor frame for inertial offsets."""
        return [self.to_sensor(F.rotate(truth.q_BN, F.normalize(v))) for v in offsets_N]

    def measure(self, truth: Truth) -> tuple[Tensor, Tensor]:
        raise NotImplementedError

    def sample(self, truth: Truth) -> tuple[Tensor, Tensor, Tensor]:
        """Values, device validity, and whether each sample arrives at all."""
        value, valid = self.measure(truth)
        lost = torch.rand(valid.shape, generator=self.generator, device=self.device) < self.dropout
        return value, valid, ~lost


def quantize(x: Tensor, step: Tensor) -> Tensor:
    return torch.where(step > 0, torch.round(x / step.clamp_min(1e-300)) * step, x)


class VectorErrorModel:
    """Scale, non-orthogonality, bias, bias random walk, noise, resolution and range."""

    def __init__(self, sensor: SensorModel):
        p, self.sensor = sensor.param, sensor
        sx, sy, sz = p("errors.scale_error").unbind(-1)
        xy, xz, yz = p("errors.cross_axis").unbind(-1)
        o = torch.zeros_like(sx)
        rows = [1 + sx, xy, xz, o, 1 + sy, yz, o, o, 1 + sz]
        self.matrix = torch.stack(rows, -1).unflatten(-1, (3, 3))
        warm = (p("temperature_c") - 20.0)[:, None]
        self.bias = p("errors.bias") + warm * p("errors.bias_tempco")
        self.walk_step = (p("errors.bias_walk") / math.sqrt(sensor.rate))[:, None]
        density = p("errors.noise_density") * math.sqrt(sensor.rate)
        self.sigma = torch.hypot(density, p("errors.noise_std"))[:, None]
        self.range = p("errors.range", math.inf)[:, None]
        self.resolution = p("errors.resolution")[:, None]
        self.walk = torch.zeros(sensor.n, 3, dtype=DTYPE, device=sensor.device)

    def __call__(self, x: Tensor) -> Tensor:
        drift = self.walk + (self.walk_step * self.sensor.randn(*x.shape)).cumsum(0)
        if len(drift):
            self.walk = drift[-1]
        y = F.matvec(self.matrix, x) + self.bias + drift + self.sigma * self.sensor.randn(*x.shape)
        return quantize(y, self.resolution).clamp(-self.range, self.range)
