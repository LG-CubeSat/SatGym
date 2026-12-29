"""Shared sensor machinery: batching, sampling times, noise, the vector error model and faults."""

from __future__ import annotations

import math
import zlib
from collections.abc import Sequence
from operator import attrgetter
from typing import NamedTuple

import numpy as np
import torch
from torch import Tensor

from cubesat_adcs import frames as F
from cubesat_adcs.batching import put, splice, take
from cubesat_adcs.config.schema import Scenario
from cubesat_adcs.faults.engine import Effects
from cubesat_adcs.truth import Truth

DTYPE = torch.float64


class NoiseTape:
    """Random numbers that depend only on a spacecraft's seed, the stream and the sample number.

    Results are therefore the same alone or in any batch, live or replayed, on CPU or GPU, and
    after other spacecraft restart. Each sample gets ``normals`` normal and ``uniforms`` uniform
    values.
    """

    LENGTH = 256  # samples generated at a time

    def __init__(self, stream: str, seeds: Sequence[int], normals: int, uniforms: int, device):
        self.stream, self.device = zlib.crc32(stream.encode()), torch.device(device)
        self.normals, self.uniforms = normals, uniforms
        self.seeds = [int(s) % 2**64 for s in seeds]
        self.block = np.full(len(seeds), -1)
        size = (len(seeds), self.LENGTH, normals + uniforms)
        self.tape = torch.zeros(size, dtype=DTYPE, device=self.device)

    def _fill(self, which: np.ndarray, blocks: np.ndarray) -> None:
        new = np.empty((len(which), *self.tape.shape[1:]))
        for out, i, block in zip(new, which, blocks, strict=True):
            key = [self.seeds[i], self.stream]
            rng = np.random.Generator(np.random.Philox(key=key, counter=[0, 0, int(block), 0]))
            out[:, : self.normals] = rng.standard_normal((self.LENGTH, self.normals))
            out[:, self.normals :] = rng.random((self.LENGTH, self.uniforms))
        self.tape[torch.from_numpy(which).to(self.device)] = torch.from_numpy(new).to(self.device)
        self.block[which] = blocks

    def draw(self, number: np.ndarray) -> tuple[Tensor, Tensor]:
        """Values for sample numbers [K, N], each column increasing."""
        blocks, at = np.divmod(np.maximum(number, 0), self.LENGTH)
        craft = torch.arange(len(self.seeds), device=self.device)
        change = np.flatnonzero((blocks[1:] != blocks[:-1]).any(1)) + 1
        parts = []
        for first, last in zip([0, *change], [*change, len(blocks)], strict=True):
            stale = np.flatnonzero(self.block != blocks[first])
            if len(stale):
                self._fill(stale, blocks[first, stale])
            parts.append(self.tape[craft, torch.from_numpy(at[first:last]).to(self.device)])
        out = parts[0] if len(parts) == 1 else torch.cat(parts)
        return out[..., : self.normals], out[..., self.normals :]

    def restart(self, index: np.ndarray, seeds: Sequence[int]) -> None:
        for i in index:
            self.seeds[i] = int(seeds[i]) % 2**64
        self.block[index] = -1


class Moment(NamedTuple):
    """Which samples to take. K rows of truth, N spacecraft."""

    number: np.ndarray  # [K, N], counts samples since each episode began
    time: Tensor  # [K, N], s since each episode began
    due: Tensor | None  # [K, N], False where a spacecraft has no sample at this row; None: all do
    effects: Effects | None = None


class Sample(NamedTuple):
    value: Tensor  # [K, N, *shape]
    valid: Tensor  # [K, N], the device's own flag
    arrived: Tensor  # [K, N], False where there is no sample or it was lost
    bias: Tensor | None  # [K, N, D], true offset of this sample; ground truth
    severity: Tensor | None  # [K, N, fault types]; ground truth


class SensorModel:
    """One sensor on each of N spacecraft.

    Subclasses set ``dim`` and ``normals`` (random numbers per sample) and implement
    :meth:`measure`, which maps truth at the K sample times, shape [K, N], to values
    [K, N, *shape] and the device's own validity flag [K, N]. While it runs, ``self.now`` is the
    :class:`Moment`, ``self.z`` the random numbers and ``self.faults`` the active effects.
    With ``history`` H it gets [K, H + 1, N] truth instead, ending at the sample times.
    """

    dim: int
    normals = 0
    garbage = 1.0  # size of corrupted values
    dtype = DTYPE
    history = 0  # earlier truth rows each sample needs, for example to cover an exposure
    lag: Tensor | float = 0.0  # s from the moment a reading describes to its sample time
    fast_noise = False  # make random numbers on the GPU, which gives other numbers

    def __init__(self, name: str, scenarios: Sequence[Scenario], device):
        self.name, self.device = name, torch.device(device)
        self.configs = [s.spacecraft.sensors[name] for s in scenarios]
        self.n = len(scenarios)
        if len({c.type for c in self.configs}) > 1:
            raise ValueError(f"sensor '{name}' must have the same type across a batch")
        self.dynamics_hz = scenarios[0].timing.dynamics_hz
        self.rate_hz = np.array([c.rate_hz for c in self.configs])
        self.rate = self.tensor(self.rate_hz)
        # Dynamics steps from taking a sample to being able to use it.
        latency = np.array([c.latency_s for c in self.configs])
        self.delay = np.ceil(latency * self.dynamics_hz - 1e-9).astype(np.int64)
        self.first = np.zeros(self.n, np.int64)  # earliest tick a sample can be complete
        self.dropout = self.param("dropout_probability")
        self.lossy = bool((self.dropout > 0).any())
        self._C_SB = self.tensor(np.stack([c.mounting.true_dcm() for c in self.configs]))
        self.position = self.tensor([c.mounting.position_m for c in self.configs])
        self._schedule_temperature(scenarios)
        self.now: Moment | None = None
        self.faults: Effects | None = None
        self.bias_now: Tensor | None = None
        self.seeds = [s.seed for s in scenarios]
        self._tapes: dict[str, NoiseTape] = {}
        self._stuck: tuple[Tensor, Tensor, Tensor] | None = None  # on, value, valid

    # ------------------------------------------------------------ parameters

    @property
    def shape(self) -> tuple[int, ...]:
        """Shape of one reading."""
        return (self.dim,)

    @property
    def C_SB(self) -> Tensor:
        """True mounting [N, 3, 3], or [K, N, 3, 3] while a fault tilts it."""
        if self.faults is None or self.faults.tilt is None:
            return self._C_SB
        return F.to_dcm(F.from_rotvec(self.faults.tilt)) @ self._C_SB

    def tensor(self, x) -> Tensor:
        return torch.as_tensor(np.asarray(x), dtype=DTYPE, device=self.device)

    def param(self, path: str, default: float | None = None) -> Tensor:
        """Stack one configuration value over the batch. ``default`` replaces None."""
        values = [attrgetter(path)(c) for c in self.configs]
        return self.tensor([default if v is None else v for v in values])

    def _schedule_temperature(self, scenarios: Sequence[Scenario]) -> None:
        path = f"spacecraft.sensors.{self.name}.temperature_c"
        plans = [
            sorted((c.time_s, c.value) for c in s.changes if c.path == path) for s in scenarios
        ]
        self.warm_at = np.full((self.n, max(map(len, plans))), np.inf)
        self.warm = np.array([c.temperature_c for c in self.configs])[:, None]
        self.warm = np.repeat(self.warm, self.warm_at.shape[1] + 1, 1)
        for i, plan in enumerate(plans):
            for j, (time, value) in enumerate(plan):
                self.warm_at[i, j], self.warm[i, j + 1 :] = time, value

    def temperature(self) -> Tensor:
        """degC for each sample, [K, N] or [1, N] if it never changes."""
        if not self.warm_at.shape[1]:
            return self.tensor(self.warm.T)
        return self.temperature_at(self.now.time, np.arange(self.n))

    def temperature_at(self, time: Tensor, craft: np.ndarray) -> Tensor:
        """degC of the given spacecraft at times [..., len(craft)]."""
        now = time.cpu().numpy()[..., None]
        index = (now >= self.warm_at[craft] - 1e-9).sum(-1)
        return self.tensor(self.warm[craft, index])

    def random(self, stream: str, normals: int, uniforms: int = 0) -> tuple[Tensor, Tensor]:
        """Random numbers for the current samples. Each stream is independent of the others."""
        if stream not in self._tapes:
            name = f"{self.name}.{stream}"
            kind = NoiseTape
            if self.fast_noise:
                from cubesat_adcs.sensors.noise import FastTape as kind
            self._tapes[stream] = kind(name, self.seeds, normals, uniforms, self.device)
        return self._tapes[stream].draw(self.now.number)

    # ------------------------------------------------------------ sampling times

    def due(self, ticks: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """For ticks [K, N] of each spacecraft's own clock: is one a sample time, and which
        sample is it. Tick 0 always is, unless a sample takes time to complete."""
        ratio = self.rate_hz / self.dynamics_hz
        number = np.floor(ticks * ratio + 1e-9)
        new = (ticks == 0) | (number > np.floor((ticks - 1) * ratio + 1e-9))
        return new & (ticks >= self.first), number.astype(np.int64)

    # ------------------------------------------------------------ measuring

    def directions(self, truth: Truth, *offsets_N: Tensor) -> list[Tensor]:
        """Unit vectors in the sensor frame for inertial offsets."""
        return [self.to_sensor(F.rotate(truth.q_BN, F.normalize(v))) for v in offsets_N]

    def to_sensor(self, v_B: Tensor) -> Tensor:
        return F.matvec(self.C_SB, v_B)

    def measure(self, truth: Truth) -> tuple[Tensor, Tensor]:
        raise NotImplementedError

    def sample(self, truth: Truth, now: Moment) -> Sample:
        self.now, self.faults, self.bias_now = now, now.effects, None
        self.z, chance = self.random("own", self.normals, 1)
        value, valid = self.measure(truth)
        arrived = chance[..., 0] >= self.dropout
        if now.due is not None:
            arrived &= now.due
        e, self.faults = self.faults, None
        if e is None:
            return Sample(value, valid, arrived, self.bias_now, None)
        if e.frozen is not None:
            value, valid = self._freeze(e.frozen, value, valid)
        if e.corrupt is not None:
            hit = self.random("corrupt", 0, 1)[1][..., 0] < e.corrupt
            if hit.any():
                value = self.corrupted(value, hit)
        if e.dead is not None:
            value = put(value.clone(), e.dead, 0)
            valid = valid & ~e.dead
        if e.drop is not None:
            arrived &= self.random("drop", 0, 1)[1][..., 0] >= e.drop
        return Sample(value, valid, arrived, self.bias_now, e.severity)

    def _freeze(self, frozen: Tensor, value: Tensor, valid: Tensor) -> tuple[Tensor, Tensor]:
        """Repeat the first sample of each frozen spell."""
        k = len(value)
        if self.now.due is not None:
            # Rows without a sample carry the state of the row before.
            rows = torch.arange(k, device=self.device)[:, None]
            last = torch.where(self.now.due, rows, -1).cummax(0).values
            was = self._stuck[0] if self._stuck else torch.zeros_like(frozen[0])
            frozen = torch.where(last < 0, was, frozen.gather(0, last.clamp_min(0)))
        if self._stuck is None:
            off = torch.zeros_like(frozen[0])
            self._stuck = off, torch.zeros_like(value[0]), off.clone()
        on, held, held_valid = self._stuck
        starts = frozen & ~torch.cat([on[None], frozen[:-1]])
        if self.now.due is not None:
            starts &= self.now.due
        rows = torch.arange(k, device=self.device)[:, None]
        # Row to copy from: 0 is the value held from before, r + 1 is row r of this block.
        source = torch.where(starts, rows + 1, 0).cummax(0).values
        craft = torch.arange(self.n, device=self.device)
        values = torch.cat([held[None], value])
        valids = torch.cat([held_valid[None], valid])
        last = source[-1]
        self._stuck = frozen[-1].clone(), take(values, (last, craft)), valids[last, craft]
        source = torch.where(frozen, source, rows + 1)
        return take(values, (source, craft)), valids[source, craft]

    def corrupted(self, value: Tensor, hit: Tensor) -> Tensor:
        """Replace one channel, chosen at random, with a random number."""
        u = self.random("junk", 0, 2)[1]
        channel = (u[..., 0] * self.dim).long().clamp(max=self.dim - 1)
        junk = (2 * u[..., 1] - 1) * self.garbage
        out = value.clone()
        at = hit.nonzero(as_tuple=True)
        out[(*at, channel[at])] = junk[at]
        return out

    # ------------------------------------------------------------ restarting some spacecraft

    def absorb(self, index: np.ndarray, other: SensorModel) -> None:
        """Take over the parameters and fresh state of ``other`` for spacecraft ``index``."""
        for name in ("warm_at", "warm"):
            mine, new = getattr(self, name), getattr(other, name)
            width = max(mine.shape[1], new.shape[1])
            mine, new = (self._widen(x, width, name) for x in (mine, new))
            mine[index] = new
            setattr(self, name, mine)
        for i, c in zip(index, other.configs, strict=True):
            self.configs[i] = c
        for name in ("rate_hz", "delay", "first"):
            getattr(self, name)[index] = getattr(other, name)
        for i, seed in zip(index, other.seeds, strict=True):
            self.seeds[i] = seed
        for tape in self._tapes.values():
            tape.restart(index, self.seeds)
        if self._stuck is not None:
            self._stuck[0][index] = False
        splice(self, index, other)
        for name, part in vars(self).items():
            if hasattr(part, "absorb"):
                part.absorb(index, getattr(other, name))
        self.lossy = bool((self.dropout > 0).any())

    @staticmethod
    def _widen(x: np.ndarray, width: int, name: str) -> np.ndarray:
        fill = "edge" if name == "warm" else "constant"
        extra = {} if name == "warm" else {"constant_values": np.inf}
        return np.pad(x, ((0, 0), (0, width - x.shape[1])), fill, **extra)


def quantize(x: Tensor, step: Tensor) -> Tensor:
    return torch.where(step > 0, torch.round(x / step.clamp_min(1e-300)) * step, x)


class VectorErrorModel:
    """Scale, non-orthogonality, bias, bias random walk, noise, resolution and range."""

    normals = 6

    def __init__(self, sensor: SensorModel):
        p, self.n = sensor.param, sensor.n
        sx, sy, sz = p("errors.scale_error").unbind(-1)
        xy, xz, yz = p("errors.cross_axis").unbind(-1)
        o = torch.zeros_like(sx)
        rows = [1 + sx, xy, xz, o, 1 + sy, yz, o, o, 1 + sz]
        self.matrix = torch.stack(rows, -1).unflatten(-1, (3, 3))
        self.bias, self.tempco = p("errors.bias"), p("errors.bias_tempco")
        root = sensor.rate.sqrt()
        self.walk_step = (p("errors.bias_walk") / root)[:, None]
        self.sigma = torch.hypot(p("errors.noise_density") * root, p("errors.noise_std"))[:, None]
        self.range = p("errors.range", math.inf)[:, None]
        self.resolution = p("errors.resolution")[:, None]
        self.walk = torch.zeros(sensor.n, 3, dtype=DTYPE, device=sensor.device)

    def __call__(self, sensor: SensorModel, x: Tensor) -> Tensor:
        steps = self.walk_step * sensor.z[..., 3:6]
        if sensor.now.due is not None:
            steps = steps * sensor.now.due[..., None]
        drift = torch.cat([self.walk[None], steps]).cumsum(0)[1:]
        self.walk = drift[-1].clone()
        warm = (sensor.temperature() - 20.0)[..., None]
        bias = self.bias + warm * self.tempco + drift
        noise, resolution, e = self.sigma * sensor.z[..., :3], self.resolution, sensor.faults
        if e is not None:
            if e.scale is not None:
                x = x * (1 + e.scale)
            if e.bias is not None:
                bias = bias + e.bias
            if e.noise is not None:
                noise = noise + e.noise[..., None] * sensor.random("noise", 3)[0]
            if e.step is not None:
                resolution = torch.maximum(resolution, e.step[..., None])
        sensor.bias_now = bias
        y = F.matvec(self.matrix, x) + bias + noise
        return quantize(y, resolution).clamp(-self.range, self.range)

    def absorb(self, index: np.ndarray, other: VectorErrorModel) -> None:
        splice(self, index, other)
