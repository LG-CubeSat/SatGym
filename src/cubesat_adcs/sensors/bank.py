"""All sensors of a batch of spacecraft, and the observations software gets from them."""

from __future__ import annotations

from collections import deque
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import fields
from typing import NamedTuple

import numpy as np
import torch
from torch import Tensor

from cubesat_adcs.batching import put, take
from cubesat_adcs.config.schema import Scenario
from cubesat_adcs.faults.engine import Effects, FaultEngine
from cubesat_adcs.physics.spacecraft_sim import layout_for
from cubesat_adcs.sensors.base import DTYPE, Moment, Sample, SensorModel
from cubesat_adcs.sensors.models import MODELS
from cubesat_adcs.truth import Truth


def choose(keep: Tensor, new: Tensor, old: Tensor) -> Tensor:
    """``new`` for the spacecraft where ``keep`` is set."""
    if keep.all():
        return new.clone()  # not a view of a block that may hold later samples
    return put(old.clone(), keep, take(new, keep))


class Reading(NamedTuple):
    """The newest sample that has reached the computer, for each of N spacecraft.

    Before the first sample arrives, ``age`` is infinite and ``valid`` is False.
    """

    value: Tensor  # [N, dim], or [N, height, width] for a camera
    timestamp: Tensor  # [N], s since the episode began, the moment the sample describes
    age: Tensor  # [N], s
    valid: Tensor  # [N], the device's own flag


class Observation(Mapping[str, Reading]):
    """Everything onboard software may see: a clock and one reading per sensor.

    Holds no ground truth and no reference to any. Known faults, true states and the
    configured errors are only available from the simulation itself.
    """

    __slots__ = ("_readings", "time")

    def __init__(self, time: Tensor, readings: dict[str, Reading]):
        self.time, self._readings = time, readings  # time is [N], s since each episode began

    def __getitem__(self, name: str) -> Reading:
        return self._readings[name]

    def __iter__(self) -> Iterator[str]:
        return iter(self._readings)

    def __len__(self) -> int:
        return len(self._readings)


class Stream(NamedTuple):
    """Every sample of one sensor over a recording. K covers the spacecraft with the most."""

    time: Tensor  # [K, N], s, the moment each sample describes
    available: Tensor  # [K, N], s, when it can first be used
    value: Tensor  # [K, N, dim], or [K, N, height, width] for a camera
    valid: Tensor  # [K, N]
    arrived: Tensor  # [K, N], False where the sample was lost or never taken
    bias: Tensor | None  # [K, N, dim], true offset; ground truth
    severity: Tensor | None  # [K, N, fault types], None without faults; ground truth
    number: Tensor  # [K, N], counts samples since the start
    effects: Effects | None  # what faults did to each sample; ground truth


def join_effects(parts: list[Effects | None]) -> Effects | None:
    if parts[0] is None:
        return None
    columns = {f.name: [getattr(e, f.name) for e in parts] for f in fields(Effects)}
    return Effects(**{k: None if v[0] is None else torch.cat(v) for k, v in columns.items()})


class Waiting(NamedTuple):
    ready: np.ndarray  # [N], ticks of the shared clock at which each copy can be used
    stamp: Tensor  # [N], s
    value: Tensor
    valid: Tensor
    arrived: Tensor
    complete: bool  # every spacecraft has this sample
    truth: tuple[Tensor | None, Tensor | None]  # its bias and fault severity


class SensorBank:
    """Runs every sensor of a batch, live with :meth:`step` or on recordings with :meth:`run`.

    Each spacecraft has its own clock, which :meth:`reset` sets back to zero. Everything except
    pixel noise in camera images depends only on the spacecraft's own scenario, not on the rest
    of the batch or on how time is divided into calls.
    """

    def __init__(
        self,
        scenarios: Sequence[Scenario],
        device="cpu",
        draw: bool = True,
        track: bool = False,
        fast_noise: bool = False,
    ):
        self.fast_noise = fast_noise
        self.scenarios, self.device, self.draw = list(scenarios), torch.device(device), draw
        self.n, self.hz = len(scenarios), scenarios[0].timing.dynamics_hz
        self.dt = 1 / self.hz
        self.sensors = self._build(self.scenarios)
        self.faults = FaultEngine(self.scenarios, layout_for(scenarios[0]))
        self.tick = -1
        self._start = np.zeros(self.n, np.int64)  # shared tick at which each episode began
        self._pending: dict[str, deque[Waiting]] = {name: deque() for name in self.sensors}
        self._held = {name: self._empty(s) for name, s in self.sensors.items()}
        self._tail: Tensor | None = None  # the last few truth rows, for sensors with history
        self._last: Tensor | None = None  # the newest truth row
        # Ground truth about the readings software holds now: bias and fault severity by sensor.
        # Only kept up to date when ``track`` is set, because it costs time.
        self.track = track
        self.held_truth: dict[str, tuple[Tensor | None, Tensor | None]] = {}
        self.latest: dict[str, Sample] = {}  # the last block of samples, with their truth

    def _build(self, scenarios: Sequence[Scenario]) -> dict[str, SensorModel]:
        names = [list(s.spacecraft.sensors) for s in scenarios]
        wanted = names[0] if not hasattr(self, "sensors") else list(self.sensors)
        if any(set(n) != set(wanted) for n in names):
            raise ValueError("all spacecraft in a batch must carry the same sensors")
        out = {}
        for name in wanted:
            kind = scenarios[0].spacecraft.sensors[name].type
            out[name] = MODELS[kind](name, scenarios, self.device)
            out[name].fast_noise = self.fast_noise
            if not self.draw and hasattr(out[name], "draw"):
                out[name].draw = False
        return out

    @property
    def _history(self) -> int:
        return max((s.history for s in self.sensors.values()), default=0)

    @property
    def time(self) -> np.ndarray:
        """Seconds since each spacecraft's episode began."""
        return (self.tick - self._start) * self.dt

    def _empty(self, sensor: SensorModel) -> tuple[Tensor, Tensor, Tensor]:
        value = torch.zeros(self.n, *sensor.shape, dtype=sensor.dtype, device=self.device)
        stamp = torch.full((self.n,), -torch.inf, dtype=DTYPE, device=self.device)
        return value, stamp, torch.zeros(self.n, dtype=torch.bool, device=self.device)

    # ------------------------------------------------------------ sampling

    def _sample(
        self, name: str, truth: Truth, ticks: np.ndarray, lead: int, levels, only: np.ndarray | None
    ) -> tuple[np.ndarray, Moment, Sample] | None:
        """Take the samples due at ``ticks`` [K, N] of the spacecraft's clocks.

        ``truth`` starts ``lead`` rows earlier. Returns the rows sampled and the samples.
        """
        sensor = self.sensors[name]
        due, number = sensor.due(ticks)
        if only is not None:
            due = due & only
        at = np.flatnonzero(due.any(1))
        if not len(at):
            return None
        due, number = due[at], number[at]
        effects = self.faults.effects(name, levels[at], self.device) if levels.shape[1] else None
        time = torch.from_numpy(ticks[at] * self.dt).to(self.device)
        mask = None if due.all() else torch.from_numpy(due).to(self.device)
        rows = at + lead
        if sensor.history:
            index = rows[:, None] + np.arange(-sensor.history, 1)
            truth = truth[torch.from_numpy(index).clamp(min=0)]
        elif len(rows) != len(truth.data):
            truth = truth[torch.from_numpy(rows)]
        now = Moment(number, time, mask, effects)
        return at, now, sensor.sample(truth, now)

    def step(self, truth: Truth, rows: np.ndarray | None = None) -> Observation:
        """Consume the next truth rows [K, N] and return what is known after the last one.

        ``rows`` may give the same numbers as a NumPy array, to save copying them from a GPU.
        """
        first = self.tick + 1
        self.tick += len(truth.data)
        self._consume(truth, rows, np.arange(first, self.tick + 1), None)
        return self._observe()

    def _consume(self, truth: Truth, rows, shared: np.ndarray, only: np.ndarray | None) -> None:
        ticks = shared[:, None] - self._start
        rows = truth.data.cpu().numpy() if rows is None and self.faults.count else rows
        levels = (
            self.faults.advance(rows, ticks * self.dt)
            if self.faults.count
            else (np.zeros((len(ticks), 0)))
        )
        block, lead, history = truth, 0, self._history
        if history:
            if self._tail is not None:
                block = Truth(torch.cat([self._tail, truth.data]), truth.layout)
                lead = len(self._tail)
            self._tail = block.data[-history:].clone()
        self._last = truth.data[-1:]
        self.latest = {}
        for name, sensor in self.sensors.items():
            taken = self._sample(name, block, ticks, lead, levels, only)
            if taken is None:
                continue
            at, now, sample = taken
            self.latest[name] = sample
            whole = now.due is None and now.effects is None and not sensor.lossy
            for i, k in enumerate(at):
                self._pending[name].append(
                    Waiting(
                        shared[k] + sensor.delay,
                        now.time[i] - sensor.lag,
                        sample.value[i],
                        sample.valid[i],
                        sample.arrived[i],
                        whole,
                        tuple(None if x is None else x[i] for x in (sample.bias, sample.severity)),
                    )
                )

    def _observe(self) -> Observation:
        now = torch.from_numpy(self.time).to(self.device)
        readings = {}
        for name, queue in self._pending.items():
            ready = [bool((w.ready <= self.tick).all()) for w in queue]
            # A sample that everybody has replaces all earlier ones.
            newest = [i for i, w in enumerate(queue) if ready[i] and w.complete]
            for _ in range(newest[-1] if newest else 0):
                queue.popleft()
                ready.pop(0)
            for w, done in zip(list(queue), ready, strict=True):
                keep = w.arrived
                if not done:
                    here = w.ready <= self.tick
                    if not here.any():
                        continue
                    keep = keep & torch.from_numpy(here).to(self.device)
                if self.track:
                    self._follow(name, keep, w.truth)
                if w.complete and done:
                    self._held[name] = w.value.clone(), w.stamp.clone(), w.valid.clone()
                    continue
                value, stamp, valid = self._held[name]
                self._held[name] = (
                    choose(keep, w.value, value),
                    torch.where(keep, w.stamp, stamp),
                    torch.where(keep, w.valid, valid),
                )
            while queue and ready[0]:
                queue.popleft()
                ready.pop(0)
            value, stamp, valid = self._held[name]
            readings[name] = Reading(value, stamp, now - stamp, valid)
        return Observation(now, readings)

    def _follow(self, name: str, keep: Tensor, new: tuple) -> None:
        old = self.held_truth.get(name, (None, None))
        self.held_truth[name] = tuple(
            b
            if a is None
            else torch.where(keep[:, None], a, torch.zeros_like(a) if b is None else b)
            for a, b in zip(new, old, strict=True)
        )

    # ------------------------------------------------------------ restarting

    def reset(self, scenarios: Mapping[int, Scenario], truth: Truth) -> Observation:
        """Begin new episodes for some spacecraft, whose first truth rows are ``truth`` [m]."""
        order = sorted(scenarios)
        new = [scenarios[i] for i in order]
        index = np.array(order)
        fresh = self._build(new)
        if len(order) == self.n:
            self.sensors = fresh
            self._pending = {name: deque() for name in self.sensors}
            self._held = {name: self._empty(s) for name, s in self.sensors.items()}
        else:
            for name, sensor in self.sensors.items():
                sensor.absorb(index, fresh[name])
        at = torch.from_numpy(index).to(self.device)
        for name in self.sensors:
            value, stamp, valid = (x.clone() for x in self._held[name])
            put(value, at, 0)
            stamp[at], valid[at] = -torch.inf, False
            if name in self.held_truth:
                blank = [None if x is None else x.clone() for x in self.held_truth[name]]
                for x in blank:
                    if x is not None:
                        x[at] = 0
                self.held_truth[name] = tuple(blank)
            self._held[name] = value, stamp, valid
            for i, w in enumerate(self._pending[name]):
                arrived = w.arrived.clone()
                arrived[at] = False
                self._pending[name][i] = w._replace(arrived=arrived, complete=False)
        for i, s in zip(order, new, strict=True):
            self.scenarios[i] = s
        self.faults.reset(dict(zip(order, new, strict=True)))
        self._start[index] = self.tick

        place = [list(scenarios).index(i) for i in order]
        row = self._last.clone()
        row[0, at] = truth.data[place]
        if self._history:
            self._tail = row if self._tail is None else torch.cat([self._tail[:-1], row])
        only = np.zeros(self.n, bool)
        only[index] = True
        self._first(Truth(row, truth.layout), only)
        return self._observe()

    def _first(self, truth: Truth, only: np.ndarray) -> None:
        """Take the samples due at the very start of an episode."""
        tail = self._tail
        ticks = np.array([self.tick])
        self._consume(truth, None, ticks, only)
        self._tail = tail

    # ------------------------------------------------------------ recordings

    def run(self, truth: Truth, chunk: int | None = None) -> dict[str, Stream]:
        """Sample a whole recording [K, N] that starts at tick 0."""
        if self.tick != -1:
            raise RuntimeError("run() needs a new SensorBank")
        chunk = chunk or max(1, 20_000 // self.n)  # bounds the memory albedo needs
        history = self._history
        parts: dict[str, list] = {name: [] for name in self.sensors}
        for first in range(0, len(truth.data), chunk):
            lead = min(first, history)
            block = truth[first - lead : first + chunk]
            ticks = np.arange(first, first - lead + len(block.data))[:, None] - self._start
            levels = np.zeros((len(ticks), 0))
            if self.faults.count:
                rows = block.data[lead:].cpu().numpy()
                levels = self.faults.advance(rows, ticks * self.dt)
            for name in self.sensors:
                taken = self._sample(name, block, ticks, lead, levels, None)
                if taken is not None:
                    parts[name].append(taken)
        self.tick = len(truth.data) - 1
        out = {}
        for name, blocks in parts.items():
            if not blocks:
                continue  # the recording is shorter than one exposure
            sensor = self.sensors[name]
            time = torch.cat([b[1].time for b in blocks])
            samples = [b[2] for b in blocks]

            def join(field: str, samples=samples) -> Tensor | None:
                x = [getattr(s, field) for s in samples]
                return None if x[0] is None else torch.cat(x)

            wait = torch.from_numpy(sensor.delay * self.dt).to(self.device)
            out[name] = Stream(
                time - sensor.lag,
                time + wait,
                *(join(f) for f in ("value", "valid", "arrived", "bias", "severity")),
                torch.from_numpy(np.concatenate([b[1].number for b in blocks])),
                join_effects([b[1].effects for b in blocks]),
            )
        return out
