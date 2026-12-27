"""Many spacecraft in parallel worker processes, stepped together."""

from __future__ import annotations

import multiprocessing as mp
import os
import signal
import traceback
from collections.abc import Mapping, Sequence
from multiprocessing import shared_memory
from typing import Self

import numpy as np

from cubesat_adcs.config.schema import Scenario
from cubesat_adcs.physics.layout import TruthLayout
from cubesat_adcs.physics.spacecraft_sim import SpacecraftSim, layout_for
from cubesat_adcs.physics.support_data import prefetch


class WorkerError(RuntimeError):
    """A worker failed. The message holds its traceback."""


def _worker(conn, shm_name: str, n: int, max_ticks: int, layout: TruthLayout) -> None:
    os.environ["OMP_NUM_THREADS"] = "1"
    shm = shared_memory.SharedMemory(shm_name)
    rows, commands = _views(shm, n, max_ticks, layout)
    sims: dict[int, SpacecraftSim] = {}
    try:
        while True:
            op, arg = conn.recv()
            if op == "stop":
                return
            try:
                if op == "reset":
                    for i, scenario in arg.items():
                        sims[i] = SpacecraftSim(Scenario.model_validate_json(scenario))
                        rows[i, 0] = sims[i].initial[0]
                else:
                    for i, sim in sims.items():
                        rows[i, :arg] = sim.step(commands[i], arg)
                conn.send(None)
            except (BrokenPipeError, ConnectionResetError):
                return
            except Exception:  # noqa: BLE001  report any failure to the parent
                conn.send(traceback.format_exc())
    except (OSError, EOFError, KeyboardInterrupt):
        pass  # the parent is gone
    finally:
        del rows, commands
        shm.close()
        # A normal exit can hang in Windows library cleanup and leave the process behind.
        os.kill(os.getpid(), signal.SIGTERM)


def _views(shm, n: int, max_ticks: int, layout: TruthLayout) -> tuple[np.ndarray, np.ndarray]:
    rows = np.ndarray((n, max_ticks, layout.width), np.float64, shm.buf)
    commands = np.ndarray((n, layout.command_width), np.float64, shm.buf, rows.nbytes)
    return rows, commands


class SimPool:
    """Step ``len(scenarios)`` spacecraft in lockstep.

    ``workers=0`` runs everything in this process, which is simplest for debugging and
    quickest for one or two spacecraft. All scenarios must share dynamics and control rates
    and have the same number of each actuator. ``viz_file`` saves a Vizard recording of a
    single spacecraft.
    """

    def __init__(
        self,
        scenarios: Sequence[Scenario],
        workers: int | None = None,
        viz_file: str | None = None,
    ):
        if not scenarios:
            raise ValueError("no scenarios")
        layouts = {layout_for(s) for s in scenarios}
        timings = {(s.timing.dynamics_hz, s.timing.control_hz) for s in scenarios}
        if len(layouts) > 1 or len(timings) > 1:
            raise ValueError("a batch must share actuator counts, dynamics rate and control rate")
        self.layout, self.n = layouts.pop(), len(scenarios)
        dynamics_hz, control_hz = timings.pop()
        self.dt, self.max_ticks = 1 / dynamics_hz, max(round(dynamics_hz / control_hz), 100)
        self._timing = (dynamics_hz, control_hz)
        prefetch()

        if workers is None:
            # Leave a core for this process, or every step waits for the worker sharing it.
            workers = 0 if self.n <= 2 else max(1, (os.cpu_count() or 2) - 1)
        if viz_file and self.n > 1:
            raise ValueError("a Vizard recording holds one spacecraft")
        self.workers, self._viz_file = 0 if viz_file else min(workers, self.n), viz_file
        self._sims: list[SpacecraftSim] = []
        self._procs, self._conns, self._shm = [], [], None
        if self.workers:
            size = 8 * self.n * (self.max_ticks * self.layout.width + self.layout.command_width)
            self._shm = shared_memory.SharedMemory(create=True, size=size)
            self._rows, self._commands = _views(self._shm, self.n, self.max_ticks, self.layout)
            ctx = mp.get_context("spawn")
            for _ in range(self.workers):
                ours, theirs = ctx.Pipe()
                args = (theirs, self._shm.name, self.n, self.max_ticks, self.layout)
                p = ctx.Process(target=_worker, args=args, daemon=True)
                p.start()
                theirs.close()
                self._procs.append(p)
                self._conns.append(ours)
        else:
            self._sims = [None] * self.n
        self.initial = self.reset(dict(enumerate(scenarios)))[None]

    def reset(self, scenarios: Mapping[int, Scenario]) -> np.ndarray:
        """Restart the given spacecraft. Returns their first truth rows, in the order given."""
        for i, s in scenarios.items():
            if layout_for(s) != self.layout or self._timing != (
                s.timing.dynamics_hz,
                s.timing.control_hz,
            ):
                raise ValueError(f"scenario for spacecraft {i} does not fit this batch")
        if not self.workers:
            for i, s in scenarios.items():
                self._sims[i] = SpacecraftSim(s, self._viz_file)
            return np.stack([self._sims[i].initial[0] for i in scenarios])
        self._ask(
            "reset",
            [
                {i: s.model_dump_json() for i, s in scenarios.items() if i % self.workers == w}
                for w in range(self.workers)
            ],
        )
        return self._rows[list(scenarios), 0].copy()

    def step(self, commands: np.ndarray | None = None, ticks: int = 1) -> np.ndarray:
        """Hold ``commands`` [n, command_width] for ``ticks``. Returns rows [ticks, n, width]."""
        if commands is None:
            commands = np.zeros((self.n, self.layout.command_width))
        commands = np.asarray(commands, float)
        if commands.shape != (self.n, self.layout.command_width):
            raise ValueError(f"expected commands of shape {(self.n, self.layout.command_width)}")
        if not self.workers:
            return np.stack(
                [s.step(c, ticks) for s, c in zip(self._sims, commands, strict=True)], 1
            )
        if ticks > self.max_ticks:
            raise ValueError(f"at most {self.max_ticks} ticks per step")
        self._commands[:] = commands
        self._ask("step", [ticks] * self.workers)
        return self._rows[:, :ticks].swapaxes(0, 1).copy()

    def _ask(self, op: str, args: list) -> None:
        if self._shm is None:
            raise RuntimeError("this pool is closed")
        for conn, arg in zip(self._conns, args, strict=True):
            conn.send((op, arg))
        errors = []
        for conn, proc in zip(self._conns, self._procs, strict=True):
            try:
                errors.append(conn.recv())
            except EOFError:
                errors.append(f"worker process {proc.pid} died (exit code {proc.exitcode})")
        failed = [e for e in errors if e]
        if failed:
            raise WorkerError(failed[0])

    def close(self) -> None:
        if self._shm is None:
            return
        for conn in self._conns:
            try:
                conn.send(("stop", None))
            except OSError:
                pass
        for p in self._procs:
            p.join(5)
            if p.is_alive():
                p.terminate()
        del self._rows, self._commands
        self._shm.close()
        self._shm.unlink()
        self._shm = None

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def __del__(self) -> None:
        if getattr(self, "_shm", None) is not None:
            self.close()
