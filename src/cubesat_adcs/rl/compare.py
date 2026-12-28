"""Compare the learned detumble policy with the classical laws on the same flights."""

from __future__ import annotations

import json
import math
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import torch

from cubesat_adcs.rl.detumble import SHIPPED, LearnedDetumble, training_scenario

LAWS = {
    "bdot": "B-dot (magnetometer)",
    "gyro": "Rate damping (gyro and magnetometer)",
    "ppo": "PPO (gyro and magnetometer)",
}
FIRST_SEED = 700_000  # training uses seeds from 0 and hashes of them
DONE_DEG_S = 0.5


def flights(cubesat: str, rate_deg_s: float, seconds: float):
    """Full-rate physics, every uncertain value drawn at random, and a given starting rate."""
    return training_scenario(cubesat, seconds).override(
        {
            "spacecraft": {"sensors": {"gyro": {"rate_hz": 100}, "mag": {"rate_hz": 20}}},
            "timing": {"dynamics_hz": 100, "environment_hz": 10, "control_hz": 20},
            "attitude": {
                "omega_rad_s": {"dist": "direction", "magnitude": math.radians(rate_deg_s)}
            },
        }
    )


def fly(law: str, cubesat: str, rate_deg_s: float, seconds: float, count: int, weights) -> dict:
    """Body rate every 10 s, and the coils' energy."""
    from cubesat_adcs.algorithms.control import BDot
    from cubesat_adcs.simulation import Simulation

    torch.set_num_threads(1)
    template = flights(cubesat, rate_deg_s, seconds)
    crew = [template.sample(FIRST_SEED + i) for i in range(count)]
    if law == "ppo":
        control = LearnedDetumble(crew, weights)
    else:
        control = BDot(crew, gyro="gyro" if law == "gyro" else None)
    rates, energy = [], torch.zeros(count, dtype=torch.float64)
    with Simulation(crew, workers=4) as sim:
        every = round(10 / sim.dt)
        for k in range(round(seconds / sim.dt)):
            if k % every == 0:
                rates.append(torch.rad2deg(sim.truth.omega_B[-1].norm(dim=-1)))
            command = control(sim.observation)
            energy += (command[:, :3].abs() / control.limit).sum(-1) * sim.dt
            sim.step(command)
    return {"rate_deg_s": torch.stack(rates).tolist(), "full_coil_s": energy.tolist()}


def summary(flight: dict) -> dict:
    """Time until the rate stays below the target, over all flights."""
    rate = np.array(flight["rate_deg_s"])
    high = rate > DONE_DEG_S
    last = np.where(high.any(0), len(rate) - high[::-1].argmax(0), 0) * 10.0
    never = high[-1]
    last[never] = np.nan
    ordered = np.sort(np.where(never, np.inf, last))
    n = len(ordered)
    return {
        "median_s": float(ordered[(n - 1) // 2]),
        "p90_s": float(ordered[math.ceil(0.9 * n) - 1]),
        "settled": float(1 - never.mean()),
        "end_deg_s": float(np.median(rate[-1])),
        "full_coil_s": float(np.mean(flight["full_coil_s"])),
    }


def run(
    out: str | Path,
    cubesats=("demo",),
    rates=(6.0, 2.0),
    seconds: float = 5000,
    count: int = 32,
    weights: str | Path = SHIPPED,
    say: Callable[[str], None] = print,
) -> dict:
    """Fly every law on every CubeSat and starting rate, and write ``detumble.json``."""
    cases = [(law, c, r) for c in cubesats for r in rates for law in LAWS]
    with ProcessPoolExecutor(min(6, len(cases))) as pool:
        jobs = [pool.submit(fly, *case, seconds, count, weights) for case in cases]
        rows = []
        for (law, cubesat, rate), job in zip(cases, jobs, strict=True):
            flight = job.result()
            rows.append({"law": law, "cubesat": cubesat, "start_deg_s": rate, **summary(flight)})
            rows[-1]["rate_deg_s"] = np.round(flight["rate_deg_s"], 3)[::6].tolist()
            s = rows[-1]
            say(
                f"{cubesat:10s} {rate:4.1f} deg/s  {LAWS[law]:38s} median {s['median_s']:6.0f} s  "
                f"90% {s['p90_s']:6.0f} s  settled {100 * s['settled']:3.0f}%"
            )
    data = {"count": count, "seconds": seconds, "every_s": 60, "rows": rows}
    Path(out).mkdir(parents=True, exist_ok=True)
    (Path(out) / "detumble.json").write_text(json.dumps(data), encoding="utf-8")
    return data
