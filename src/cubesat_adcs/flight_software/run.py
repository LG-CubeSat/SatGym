"""Fly scenarios with flight software and write down what it did."""

from __future__ import annotations

import json
import math
from collections.abc import Callable
from pathlib import Path

import torch

from cubesat_adcs import frames as F
from cubesat_adcs.config import ScenarioTemplate
from cubesat_adcs.flight_software.link import (
    InProcess,
    OverSocket,
    at_sensor_rate,
    attitude_error_deg,
)
from cubesat_adcs.simulation import Simulation

SUN_AXIS = (1.0, 0.0, 0.0)  # the side that LG points at the Sun


def fly(
    template: ScenarioTemplate,
    library: str | Path | None = None,
    address: str | None = None,
    count: int = 1,
    seed: int = 0,
    seconds: float | None = None,
    every_s: float = 1.0,
    workers: int | None = None,
    out: str | Path | None = None,
    progress: Callable[[str], None] | None = None,
) -> dict:
    """Give ``library`` for a compiled copy, or ``address`` for a running program.

    Returns lists over time, each with one value per spacecraft: ``rate_deg_s``, ``mode``,
    ``faults``, ``attitude_error_deg`` (None without an attitude) and ``sun_angle_deg``.
    """
    if (library is None) == (address is None):
        raise ValueError("give either a library or an address")
    template = at_sensor_rate(template)
    crew = [template.sample(seed + i) for i in range(count)]
    seconds = crew[0].duration_s if seconds is None else seconds
    link = InProcess(library, template, crew) if library else OverSocket(address, template, crew)
    log: dict[str, list] = {
        k: [] for k in ("time_s", "rate_deg_s", "mode", "faults", "attitude_error_deg")
    }
    log["sun_angle_deg"] = []
    axis = torch.tensor(SUN_AXIS, dtype=torch.float64)
    with link, Simulation(crew, workers) as sim:
        every = max(1, round(every_s / sim.dt))
        for k in range(round(seconds / sim.dt)):
            sim.step(link(sim.observation))
            if k % every:
                continue
            now = sim.truth[-1]
            sun = F.normalize(F.rotate(now.q_BN, now.sun_offset_N))
            angle = torch.acos(F.dot(sun, axis).clamp(-1, 1)) * 180 / math.pi
            error = attitude_error_deg(link, sim.truth).tolist()
            log["time_s"].append(round(k * sim.dt, 3))
            log["rate_deg_s"].append(torch.rad2deg(now.omega_B.norm(dim=-1)).tolist())
            log["mode"].append(link.modes)
            log["faults"].append(link.faults)
            log["attitude_error_deg"].append([None if math.isnan(e) else e for e in error])
            log["sun_angle_deg"].append(angle.tolist())
            if progress and k % (60 * every) == 0:
                rates = ", ".join(f"{m} {r:.2f}" for m, r in zip(link.modes, log["rate_deg_s"][-1]))
                progress(f"{k * sim.dt:6.0f} s  {rates}")
        log["resets"] = link.resets if isinstance(link, InProcess) else None
    if out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(json.dumps(log), encoding="utf-8")
    return log
