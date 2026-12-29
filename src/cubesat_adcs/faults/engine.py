"""Decides at every tick how strongly each fault acts, and logs it as ground truth.

One fault on one target of one spacecraft is a channel. All channels of a batch live in flat
arrays, so a step costs about the same however many there are. This part uses NumPy, because the
physics rows arrive there and the arrays are small.
"""

from __future__ import annotations

import zlib
from collections.abc import Sequence
from dataclasses import dataclass, fields

import numpy as np
import torch
from torch import Tensor

from cubesat_adcs.config.faults import ACTUATORS, FAULT_TYPES, SIZES, Fault, expand_targets, units
from cubesat_adcs.config.schema import EARTH_RADIUS_KM, Scenario, Spacecraft
from cubesat_adcs.physics.layout import TruthLayout
from cubesat_adcs.physics.spacecraft_sim import rotate

TYPE = {name: i for i, name in enumerate(FAULT_TYPES)}
DIRECTION_SENSORS = ("fine_sun_sensor", "horizon_sensor")
DIMENSIONS = {"gnss": 7, "fine_sun_sensor": 2, "horizon_sensor": 2, "star_camera": 1}


def dimension(craft: Spacecraft, target: str) -> int:
    """How many numbers describe an offset of this sensor's reading."""
    if target not in craft.sensors:
        return 1
    sensor = craft.sensors[target]
    if sensor.type == "coarse_sun_sensors":
        return len(sensor.normals)
    return DIMENSIONS.get(sensor.type, 3)


@dataclass
class Effects:
    """What the faults do to one sensor's samples [K, N]. None means nothing of that kind."""

    severity: Tensor  # [K, N, types], the truth label
    noise: Tensor | None = None  # [K, N], one sigma
    bias: Tensor | None = None  # [K, N, D]
    step: Tensor | None = None  # [K, N], quantization
    scale: Tensor | None = None  # [K, N, D], a fraction
    tilt: Tensor | None = None  # [K, N, 3], rotation vector of the mounting (rad)
    passed: Tensor | None = None  # [K, N], fraction of light that still arrives
    coupling: Tensor | None = None  # [K, N], extra coil field as a multiple of the normal one
    drop: Tensor | None = None  # [K, N], chance that a sample is lost
    corrupt: Tensor | None = None  # [K, N], chance that a sample is garbage
    hot: Tensor | None = None  # [K, N], fraction of pixels that turned hot
    frozen: Tensor | None = None  # [K, N], bool
    dead: Tensor | None = None  # [K, N], bool

    def map(self, change) -> Effects:
        values = {f.name: getattr(self, f.name) for f in fields(self)}
        return Effects(**{k: None if v is None else change(v) for k, v in values.items()})


class FaultEngine:
    """Faults of N spacecraft. ``events`` lists what happened, with times since each episode began."""

    def __init__(self, scenarios: Sequence[Scenario], layout: TruthLayout):
        self.scenarios, self.layout = list(scenarios), layout
        self.n = len(scenarios)
        self.targets = [*scenarios[0].spacecraft.sensors, *units(scenarios[0].spacecraft)]
        self.dimensions = {
            t: max(dimension(s.spacecraft, t) for s in scenarios) for t in self.targets
        }
        self.events: list[dict] = []
        self._open: dict[int, dict] = {}  # channel id -> its unfinished event
        self._next_id = 0
        self._special: dict[int, tuple[Fault, _Switching | None]] = {}  # with when/intermittent
        self._table = self._empty()
        self._add([(i, k) for i, s in enumerate(scenarios) for k in range(len(s.faults))])

    @property
    def count(self) -> int:
        return len(self._table["craft"])

    # ------------------------------------------------------------ building channels

    def _empty(self) -> dict[str, np.ndarray]:
        whole = np.zeros(0, np.int64)
        real = np.zeros(0)
        return {
            **{k: whole for k in ("id", "craft", "target", "type", "fault")},
            **{
                k: real for k in ("severity", "size", "start", "duration", "ramp", "onset", "level")
            },
            **{k: np.zeros(0, bool) for k in ("latch", "conditional", "holding", "on")},
            "vector": np.zeros((0, max([3, *self.dimensions.values()]))),
            "boresight": np.zeros((0, 3)),
        }

    def _add(self, which: list[tuple[int, int]]) -> None:
        rows: list[dict] = []
        for i, k in which:
            scenario = self.scenarios[i]
            fault, craft = scenario.faults[k], scenario.spacecraft
            for target in expand_targets(fault, craft):
                rows.append(self._channel(scenario, i, k, fault, craft, target))
        if rows:
            new = {key: np.array([r[key] for r in rows]) for key in self._table}
            self._table = {k: np.concatenate([v, new[k]]) for k, v in self._table.items()}
        self._index()

    def _channel(self, scenario, i, k, fault: Fault, craft: Spacecraft, target: str) -> dict:
        rng = np.random.default_rng([scenario.seed, zlib.crc32(f"fault.{k}.{target}".encode())])
        d, width = self.dimensions[target], self._table["vector"].shape[1]
        sensor = craft.sensors.get(target)
        kind = sensor.type if sensor else "actuator"
        vector = np.zeros(width)
        draw = rng.normal(size=width)
        if fault.type == "bias" and kind == "gnss":
            vector[:3] = draw[:3] / np.linalg.norm(draw[:3])
            vector[3:6] = 1e-3 * draw[3:6] / np.linalg.norm(draw[3:6])
        elif fault.type in ("bias", "misalignment"):
            d = 3 if fault.type == "misalignment" else d
            vector[:d] = draw[:d] / np.linalg.norm(draw[:d])
            if kind == "star_camera" and fault.type == "bias":
                vector[:d] = 1.0  # a light leak or a drifting black level, never less than black
        elif fault.type == "scale":
            vector[:d] = np.sign(draw[:d])
        size = fault.size or SIZES[fault.type][kind]
        in_degrees = kind in (*DIRECTION_SENSORS, "star_tracker")
        if fault.type == "misalignment" or (in_degrees and fault.type in ("noise", "bias")):
            size = np.radians(size)
        self._next_id += 1
        if fault.when or fault.intermittent:
            key = zlib.crc32(f"switch.{k}.{target}".encode())
            gate = _Switching([scenario.seed, key], fault) if fault.intermittent else None
            self._special[self._next_id] = fault, gate
        return {
            "id": self._next_id,
            "craft": i,
            "target": self.targets.index(target),
            "type": TYPE[fault.type],
            "fault": k,
            "severity": fault.severity,
            "size": size,
            "start": fault.start_s,
            "duration": fault.duration_s or np.inf,
            "ramp": fault.ramp_s,
            "onset": np.inf if fault.when else fault.start_s,
            "level": 0.0,  # severity at the last tick
            "latch": fault.latch,
            "conditional": bool(fault.when),
            "holding": False,
            "on": False,
            "vector": vector,
            "boresight": sensor.mounting.nominal_dcm()[2] if sensor else np.array([0, 0, 1.0]),
        }

    def _index(self) -> None:
        """Lookups that only change when channels do."""
        t = self._table
        self._by_target = {
            name: {
                kind: at
                for kind, j in TYPE.items()
                if len(at := np.flatnonzero((t["target"] == i) & (t["type"] == j)))
            }
            for i, name in enumerate(self.targets)
            if (t["target"] == i).any()
        }
        found: dict[str, list] = {}
        gates = []
        for m in np.flatnonzero(np.isin(t["id"], list(self._special))):
            fault, gate = self._special[int(t["id"][m])]
            for c in fault.when:
                low = -np.inf if c.above is None else c.above
                high = np.inf if c.below is None else c.below
                found.setdefault(c.quantity, []).append((m, low, high))
            if gate:
                gates.append((m, gate))
        self._conditions = {
            q: (np.array([r[0] for r in rows]), *np.array([r[1:] for r in rows]).T)
            for q, rows in found.items()
        }
        self._gates = [g for _, g in gates]
        self._gate_at = np.array([m for m, _ in gates], np.int64)

    def reset(self, scenarios: dict[int, Scenario]) -> None:
        """Start new episodes. Events of the old ones are dropped."""
        keep = ~np.isin(self._table["craft"], list(scenarios))
        for m in np.flatnonzero(~keep):
            self._open.pop(int(self._table["id"][m]), None)
            self._special.pop(int(self._table["id"][m]), None)
        self.events = [e for e in self.events if e["spacecraft"] not in scenarios]
        self._table = {k: v[keep] for k, v in self._table.items()}
        for i, s in scenarios.items():
            self.scenarios[i] = s
        self._add([(i, k) for i, s in scenarios.items() for k in range(len(s.faults))])

    def inject(self, craft: int, fault: Fault, start_s: float) -> None:
        """Add a fault to a running episode. It joins the scenario, so a replay includes it."""
        s = self.scenarios[craft]
        expand_targets(fault, s.spacecraft)
        fault = fault.model_copy(update={"start_s": max(fault.start_s, start_s)})
        self.scenarios[craft] = s.model_copy(update={"faults": [*s.faults, fault]})
        self._add([(craft, len(s.faults))])

    def clear(self, craft: int, now: float) -> None:
        """End every fault of one spacecraft at ``now``."""
        t, faults = self._table, []
        for f in self.scenarios[craft].faults:
            left = now - f.start_s
            if left > 0 and (f.latch or f.duration_s is None or f.duration_s > left):
                # A latched fault's clock starts at an unknown moment, so give it a plain window.
                f = f.model_copy(update={"duration_s": left, "latch": False})
            if left > 0:
                faults.append(f)
        mine = t["craft"] == craft
        t["duration"][mine] = np.minimum(t["duration"][mine], np.maximum(now - t["start"][mine], 0))
        t["duration"][mine & t["latch"]] = 0
        self.scenarios[craft] = self.scenarios[craft].model_copy(update={"faults": faults})

    # ------------------------------------------------------------ running

    def advance(self, rows: np.ndarray, time: np.ndarray) -> np.ndarray:
        """Severity of every channel [K, M] at truth ``rows`` [K, N, width], and log changes.

        ``time`` [K, N] counts from the start of each spacecraft's episode.
        """
        if not self.count:
            return np.zeros((len(rows), 0))
        t, now = self._table, time[:, self._table["craft"]] + 1e-9
        holds = np.ones(now.shape, bool)
        for quantity, (at, low, high) in self._conditions.items():
            x = self._quantity(quantity, at, rows)
            np.logical_and.at(holds, (slice(None), at), (x >= low) & (x <= high))

        latch, end = t["latch"], t["start"] + t["duration"]
        started = now >= t["start"]
        window = started & (now < end)
        # Latched: from the first moment the conditions hold. Otherwise: from their latest onset.
        first = np.minimum.accumulate(np.where(started & holds, now, np.inf), 0)
        latched = np.minimum(first, np.where(latch, t["onset"], np.inf))
        holding = window & holds
        before = np.concatenate([t["holding"][None], holding[:-1]])
        onset = np.where(holding & ~before, now, -np.inf)
        onset = np.maximum.accumulate(onset, 0)
        onset = np.where(np.isfinite(onset), onset, t["onset"])
        onset = np.where(t["conditional"], np.where(latch, latched, onset), t["start"])
        on = np.where(latch, (now >= latched) & (now < latched + t["duration"]), holding)
        t["holding"], t["onset"] = holding[-1], onset[-1]

        if self._gates:
            last = now[-1, self._gate_at]
            state = np.array([g.on for g in self._gates])
            for j in np.flatnonzero(last >= [g.next for g in self._gates]):
                on[:, self._gate_at[j]] &= self._gates[j](now[:, self._gate_at[j]])
                state[j] = True  # already applied
            on[:, self._gate_at] &= state
        ramp = t["ramp"]
        with np.errstate(invalid="ignore"):
            grown = np.where(ramp > 0, (now - onset) / np.where(ramp > 0, ramp, 1.0), 1.0)
        levels = np.where(on, t["severity"] * np.clip(grown, 0, 1), 0.0)
        self._log(on, now)
        t["level"] = levels[-1]
        return levels

    def _log(self, on: np.ndarray, now: np.ndarray) -> None:
        t = self._table
        flips = on != np.concatenate([t["on"][None], on[:-1]])
        if flips.any():
            for k, m in np.argwhere(flips):
                key, when = int(t["id"][m]), round(float(now[k, m]), 6)
                if on[k, m]:
                    event = {
                        "spacecraft": int(t["craft"][m]),
                        "target": self.targets[t["target"][m]],
                        "type": FAULT_TYPES[t["type"][m]],
                        "severity": float(t["severity"][m]),
                        "start_s": when,
                        "end_s": None,
                    }
                    self.events.append(event)
                    self._open[key] = event
                elif key in self._open:
                    self._open.pop(key)["end_s"] = when
        t["on"] = on[-1]

    def _quantity(self, name: str, at: np.ndarray, rows: np.ndarray) -> np.ndarray:
        """One property of the true state for the spacecraft of channels ``at`` [K, len(at)]."""
        x, col = rows[:, self._table["craft"][at]], self.layout.slices
        r = x[..., col["position_N"]]
        if name == "illumination":
            return x[..., col["illumination"]][..., 0]
        if name == "body_rate_deg_s":
            return np.degrees(np.linalg.norm(x[..., col["omega_B"]], axis=-1))
        if name == "altitude_km":
            return np.linalg.norm(r, axis=-1) / 1e3 - EARTH_RADIUS_KM
        if name == "coil_dipole_a_m2":
            return np.linalg.norm(x[..., col["dipole"]], axis=-1)
        if name in ("latitude_deg", "longitude_deg"):
            axes = x[..., col["dcm_PN"]].reshape(*x.shape[:-1], 3, 3)
            p = np.einsum("...ij,...j->...i", axes, r)
            if name == "longitude_deg":
                return np.degrees(np.arctan2(p[..., 1], p[..., 0]))
            return np.degrees(np.arcsin(p[..., 2] / np.linalg.norm(p, axis=-1)))
        body = name.removesuffix("_angle_deg")
        v = -r if body == "nadir" else x[..., col[f"{body}_N"]] - r
        shape = v.shape
        v = rotate(x[..., col["q_BN"]].reshape(-1, 4), v.reshape(-1, 3)).reshape(shape)
        cosine = (v * self._table["boresight"][at]).sum(-1) / np.linalg.norm(v, axis=-1)
        return np.degrees(np.arccos(np.clip(cosine, -1, 1)))

    # ------------------------------------------------------------ what faults do

    def effects(self, target: str, levels: np.ndarray, device) -> Effects | None:
        """Combined effect on one sensor, given the severity of every channel [K, M]."""
        kinds = self._by_target.get(target)
        if kinds is None:
            return None
        t, shape = self._table, (len(levels), self.n)
        d = self.dimensions[target]
        severity = np.zeros((*shape, len(FAULT_TYPES)))
        out = {}

        def gather(ufunc, start, values, at, width=()):
            total = np.full((*shape, *width), start)
            ufunc.at(total, (slice(None), t["craft"][at]), values)
            return total

        for kind, at in kinds.items():
            level = levels[:, at]
            severity[..., TYPE[kind]] = gather(np.maximum, 0.0, level, at)
            amount = level * t["size"][at]
            if kind == "noise":
                out["noise"] = np.sqrt(gather(np.add, 0.0, amount**2, at))
            elif kind == "quantization":
                out["step"] = gather(np.maximum, 0.0, amount, at)
            elif kind in ("bias", "scale", "misalignment"):
                w = 3 if kind == "misalignment" else d
                vector = amount[..., None] * t["vector"][at, :w]
                name = {"misalignment": "tilt"}.get(kind, kind)
                out[name] = gather(np.add, 0.0, vector, at, (w,))
            elif kind == "sensitivity":
                out["passed"] = gather(np.multiply, 1.0, 1 - amount.clip(0, 1), at)
            elif kind == "hot_pixels":
                out["hot"] = gather(np.maximum, 0.0, amount, at)
            elif kind == "interference":
                out["coupling"] = gather(np.add, 0.0, amount, at)
            elif kind in ("dropout", "corruption"):
                name = "drop" if kind == "dropout" else "corrupt"
                out[name] = 1 - gather(np.multiply, 1.0, 1 - level, at)
            else:
                out["frozen" if kind == "frozen" else "dead"] = severity[..., TYPE[kind]] > 0
        effects = {k: torch.from_numpy(v).to(device) for k, v in out.items()}
        return Effects(torch.from_numpy(severity).float().to(device), **effects)

    def actuators(self) -> tuple[np.ndarray, np.ndarray] | None:
        """For each actuator now: the output fraction it still delivers, and whether it is stuck."""
        names = [x for x in self._by_target if x.split(".")[0] in ACTUATORS]
        if not names:
            return None
        first = len(self.scenarios[0].spacecraft.sensors)
        shape = (self.n, len(self.targets) - first)
        health, stuck = np.ones(shape), np.zeros(shape, bool)
        t = self._table
        for name in names:
            column = self.targets.index(name) - first
            for kind, at in self._by_target[name].items():
                level, craft = t["level"][at], t["craft"][at]
                if kind == "sensitivity":
                    np.multiply.at(health[:, column], craft, 1 - (level * t["size"][at]).clip(0, 1))
                elif kind == "failure":
                    health[craft[level > 0], column] = 0
                else:
                    stuck[craft[level > 0], column] = True
        return health, stuck

    def active(self, craft: int = 0) -> list[dict]:
        """Faults acting on one spacecraft right now, with their present severity."""
        t, out = self._table, []
        for m in np.flatnonzero((t["craft"] == craft) & t["on"]):
            kind, target = FAULT_TYPES[t["type"][m]], self.targets[t["target"][m]]
            out.append({"target": target, "type": kind, "severity": float(t["level"][m])})
        return out


class _Switching:
    """On and off times of an intermittent fault, the same however time is split into steps."""

    def __init__(self, key: list[int], fault: Fault):
        self.rng = np.random.default_rng(key)
        self.mean = [fault.intermittent.on_s, fault.intermittent.off_s]
        self.edges = np.array([fault.start_s])
        self.on, self.next = False, fault.start_s  # state until the next edge

    def __call__(self, t: np.ndarray) -> np.ndarray:
        while self.edges[-1] <= t[-1]:
            steps = self.rng.exponential(self.mean, (64, 2)).ravel()
            self.edges = np.concatenate([self.edges, self.edges[-1] + np.cumsum(steps)])
        passed = np.searchsorted(self.edges, t, side="right")
        self.on, self.next = bool(passed[-1] % 2), self.edges[passed[-1]]
        return passed % 2 == 1
