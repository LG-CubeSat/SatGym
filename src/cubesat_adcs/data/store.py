"""Recorded trajectories on disk.

A recording holds the true motion at every dynamics step, every sensor sample, and the scenario
of each spacecraft. Camera images are not stored: a million of them would need half a terabyte.
They are rendered from the motion when needed, always the same way.

Layout of a folder, with N trajectories::

    dataset.json                 how it was made, and which trajectory is in which split
    scenarios.jsonl              one resolved scenario per line
    faults.jsonl                 one fault event per line
    truth.npy                    [N, steps, columns], float64, see TruthLayout
    commands.npy                 [N, control steps, actuators], what the controller asked for
    sensors/<name>.<field>.npy   [N, samples, ...]: value, time, ready, valid, arrived, bias,
                                 severity, and for cameras the effect of each fault
"""

from __future__ import annotations

import json
import zlib
from collections.abc import Callable
from dataclasses import fields
from functools import cached_property
from pathlib import Path

import numpy as np
import torch

from cubesat_adcs.config import ScenarioTemplate
from cubesat_adcs.config.faults import FAULT_TYPES
from cubesat_adcs.config.schema import Scenario
from cubesat_adcs.faults.engine import Effects
from cubesat_adcs.physics.layout import TruthLayout
from cubesat_adcs.physics.spacecraft_sim import layout_for
from cubesat_adcs.sensors.bank import SensorBank
from cubesat_adcs.simulation import Simulation
from cubesat_adcs.truth import Truth

VERSION = 1
SPLITS = ("train", "validation", "test")
CAMERA_EFFECTS = tuple(f.name for f in fields(Effects) if f.name not in ("severity", "drop"))


def split_trajectories(seeds: list[int], fractions=(0.8, 0.1, 0.1)) -> dict[str, list[int]]:
    """Assign whole trajectories to splits, in an order set by their seeds alone."""
    if len(fractions) != 3 or min(fractions) < 0 or abs(sum(fractions) - 1) > 1e-9:
        raise ValueError("give three fractions that add up to 1")
    order = sorted(range(len(seeds)), key=lambda i: (zlib.crc32(f"split.{seeds[i]}".encode()), i))
    first = round(fractions[0] * len(seeds))
    second = first + round(fractions[1] * len(seeds))
    parts = order[:first], order[first:second], order[second:]
    return {name: sorted(part) for name, part in zip(SPLITS, parts, strict=True)}


def record(
    template: ScenarioTemplate,
    out: str | Path,
    count: int,
    seed: int = 0,
    seconds: float | None = None,
    controller: Callable | None = None,  # makes a controller from a list of scenarios
    fractions=(0.8, 0.1, 0.1),
    workers: int | None = None,
    batch: int = 128,
    progress: Callable[[int], None] = lambda done: None,
) -> TrajectoryStore:
    """Fly ``count`` spacecraft with seeds ``seed`` onwards and save everything but images."""
    out = Path(out)
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(f"{out} is not empty")
    if seconds is not None:
        template = template.override({"duration_s": seconds})
    seeds = list(range(seed, seed + count))
    scenarios = [template.sample(s) for s in seeds]
    _refuse_copies(scenarios)
    if len({s.duration_s for s in scenarios}) > 1:
        raise ValueError("give a duration: these scenarios have different ones")
    (out / "sensors").mkdir(parents=True, exist_ok=True)

    layout, timing = layout_for(scenarios[0]), scenarios[0].timing
    ticks = round(timing.dynamics_hz / timing.control_hz)
    steps = round(scenarios[0].duration_s * timing.control_hz)
    shape = (count, steps * ticks + 1, layout.width)
    truth = np.lib.format.open_memmap(out / "truth.npy", "w+", np.float64, shape)
    shape_u = (count, steps, layout.command_width)
    orders = np.lib.format.open_memmap(out / "commands.npy", "w+", np.float32, shape_u)
    writer, flown, events = _SensorWriter(out / "sensors", count), [], []
    sim = None
    try:
        for first in range(0, count, batch):
            part = scenarios[first : first + batch]
            if sim is not None and sim.pool.n == len(part):
                sim.reset(dict(enumerate(part)))  # starting worker processes takes seconds
            else:
                if sim is not None:
                    sim.close()
                sim = Simulation(part, workers, draw=False)
            here = slice(first, first + len(part))
            block = _fly(sim, controller, steps, orders[here])
            truth[here] = block.swapaxes(0, 1)
            bank = SensorBank(part, draw=False)
            writer.write(first, bank, bank.run(Truth(torch.from_numpy(block), layout)))
            events += [e | {"trajectory": e.pop("spacecraft") + first} for e in bank.faults.events]
            flown += part
            progress(here.stop)
    finally:
        if sim is not None:
            sim.close()
    events.sort(key=lambda e: (e["trajectory"], e["start_s"], e["target"], e["type"]))
    truth.flush()
    orders.flush()
    writer.close()
    write = {"encoding": "utf-8", "newline": "\n"}
    text = "".join(s.model_dump_json() + "\n" for s in flown)
    (out / "scenarios.jsonl").write_text(text, **write)
    (out / "faults.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events), **write)
    about = {
        "version": VERSION,
        "name": scenarios[0].name,
        "count": count,
        "seeds": seeds,
        "seconds": scenarios[0].duration_s,
        "dynamics_hz": timing.dynamics_hz,
        "control_hz": timing.control_hz,
        "actuators": [layout.n_torquers, layout.n_wheels, layout.n_thrusters],
        "sensors": {n: s.type for n, s in scenarios[0].spacecraft.sensors.items()},
        "fault_types": list(FAULT_TYPES),
        "truth_columns": {k: [s.start, s.stop] for k, s in layout.slices.items()},
        "splits": split_trajectories(seeds, fractions),
        "template": template.tree,
    }
    (out / "dataset.json").write_text(json.dumps(about, indent=1, default=str) + "\n", **write)
    return TrajectoryStore(out)


def _fly(sim: Simulation, controller, steps: int, orders: np.ndarray) -> np.ndarray:
    """Truth [rows, spacecraft, columns] of whole episodes. Fills ``orders`` with the commands."""
    first = sim.truth.data[-1:].numpy()
    block = np.empty((steps * sim.ticks + 1, *first.shape[1:]))
    block[0] = first[0]
    law = None if controller is None else controller(sim.scenarios)
    for k in range(steps):
        rows = slice(k * sim.ticks + 1, (k + 1) * sim.ticks + 1)
        if law is None:  # nobody looks at the sensors, and actuator faults act on commands only
            block[rows] = sim.pool.step(None, sim.ticks)
        else:
            command = np.asarray(law(sim.observation))
            orders[:, k] = command
            sim.step(command)
            block[rows] = sim.truth.data.numpy()
    return block


def _refuse_copies(scenarios: list[Scenario]) -> None:
    """Seeds that lead to the same flight would put copies of it in different splits."""
    seen: dict[str, int] = {}
    for s in scenarios:
        start = s.model_copy(update={"seed": 0}).model_dump_json(
            include={"epoch", "orbit", "attitude"}
        )
        if start in seen:
            raise ValueError(
                f"seeds {seen[start]} and {s.seed} start from the same orbit and attitude, so "
                "training and test data would overlap. Randomize them in the scenario."
            )
        seen[start] = s.seed


class _SensorWriter:
    """Fills one file per sensor field, sized from the first block."""

    def __init__(self, folder: Path, count: int):
        self.folder, self.count = folder, count
        self.files: dict[str, np.ndarray] = {}

    def write(self, first: int, bank: SensorBank, streams) -> None:
        for name, s in streams.items():
            camera = bank.sensors[name].configs[0].type == "star_camera"
            columns = {
                "time": s.time,
                "ready": s.available,
                "number": s.number,
                "valid": s.valid,
                "arrived": s.arrived,
            }
            if not camera:
                columns["value"] = s.value.float()
            if s.bias is not None:
                columns["bias"] = s.bias.float()
            if s.severity is not None:
                columns["severity"] = s.severity
            if camera and s.effects is not None:
                for key in CAMERA_EFFECTS:
                    if (x := getattr(s.effects, key)) is not None:
                        columns[f"effect_{key}"] = x
            for key, x in columns.items():
                self._put(f"{name}.{key}", first, x.cpu().numpy().swapaxes(0, 1))

    def _put(self, key: str, first: int, x: np.ndarray) -> None:
        """Later blocks may hold more samples, or fields that the first ones lacked."""
        path = self.folder / f"{key}.npy"
        old = self.files.get(key)
        if old is None or old.shape[1] < x.shape[1]:
            shape = (self.count, *x.shape[1:])
            new = np.lib.format.open_memmap(path.with_suffix(".new"), "w+", x.dtype, shape)
            if "passed" in key:
                new[:] = 1  # no loss of light
            if old is not None:
                new[:, : old.shape[1]] = old
                old._mmap.close()
            new.flush()
            new._mmap.close()
            path.with_suffix(".new").replace(path)
            self.files[key] = np.lib.format.open_memmap(path, "r+")
        self.files[key][first : first + len(x), : x.shape[1]] = x

    def close(self) -> None:
        for f in self.files.values():
            f.flush()


class TrajectoryStore:
    """A recording made by :func:`record`. Arrays stay on disk and are read as needed."""

    def __init__(self, folder: str | Path):
        self.folder = Path(folder)
        self.about = json.loads((self.folder / "dataset.json").read_text("utf-8"))
        if self.about["version"] != VERSION:
            raise ValueError(f"{folder} was written by another version of this package")
        self.layout = TruthLayout(*self.about["actuators"])
        self.truth = np.load(self.folder / "truth.npy", mmap_mode="r")
        self.commands = np.load(self.folder / "commands.npy", mmap_mode="r")
        if self.truth.shape[-1] != self.layout.width:
            raise ValueError(f"{folder} has truth columns this version does not know")
        self.dynamics_hz, self.control_hz = self.about["dynamics_hz"], self.about["control_hz"]

    def __len__(self) -> int:
        return self.about["count"]

    @cached_property
    def scenarios(self) -> list[Scenario]:
        lines = (self.folder / "scenarios.jsonl").read_text("utf-8").splitlines()
        return [Scenario.model_validate_json(x) for x in lines]

    @cached_property
    def faults(self) -> list[dict]:
        """Every fault event, with its trajectory and times."""
        lines = (self.folder / "faults.jsonl").read_text("utf-8").splitlines()
        return [json.loads(x) for x in lines]

    @cached_property
    def sensors(self) -> dict[str, dict[str, np.ndarray]]:
        """Arrays [trajectory, sample, ...] by sensor and field."""
        out: dict[str, dict] = {name: {} for name in self.about["sensors"]}
        for path in sorted((self.folder / "sensors").glob("*.npy")):
            name, field = path.stem.rsplit(".", 1)
            out[name][field] = np.load(path, mmap_mode="r")
        return out

    def split(self, name: str) -> list[int]:
        """Trajectories in ``train``, ``validation``, ``test`` or ``all``."""
        if name == "all":
            return list(range(len(self)))
        if name not in SPLITS:
            raise ValueError(f"no split '{name}'; choose from {', '.join(SPLITS)}, all")
        return self.about["splits"][name]
