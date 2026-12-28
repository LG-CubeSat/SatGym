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
    for cubesat in cubesats:
        plot(data, cubesat, Path(out) / f"{cubesat}.png")
    return data


def plot(data: dict, cubesat: str, path: str | Path) -> None:
    """Body rate against time: the median flight, and the rate that 90% of flights are below."""
    try:
        from matplotlib.figure import Figure
    except ImportError:  # it comes with the validation extra
        return
    rows = [r for r in data["rows"] if r["cubesat"] == cubesat]
    starts = sorted({r["start_deg_s"] for r in rows}, reverse=True)
    ink, quiet = "#0b0b0b", "#6b6a66"
    colors = dict(zip(LAWS, ("#2a78d6", "#1baf7a", "#eda100"), strict=True))
    fig = Figure(figsize=(9.5, 4.2), layout="constrained")
    axes = np.atleast_1d(fig.subplots(1, len(starts), sharey=True))
    for ax, start in zip(axes, starts, strict=True):
        for r in (r for r in rows if r["start_deg_s"] == start):
            rate = np.array(r["rate_deg_s"])
            minutes = np.arange(len(rate)) * data["every_s"] / 60
            ax.plot(minutes, np.median(rate, 1), color=colors[r["law"]], lw=2, label=LAWS[r["law"]])
            ax.plot(
                minutes, np.percentile(rate, 90, axis=1), color=colors[r["law"]], lw=1.2, ls=":"
            )
        ax.axhline(DONE_DEG_S, color=quiet, lw=0.8)
        ax.text(0.5, DONE_DEG_S * 0.94, "target", color=quiet, fontsize=8, va="top")
        ax.set_title(f"Starting at {start:g}°/s", loc="left", fontsize=10, color=ink)
        ax.set_yscale("log")
        ax.set_yticks([0.1, 0.2, 0.5, 1, 2, 5], ["0.1", "0.2", "0.5", "1", "2", "5"])
        ax.minorticks_off()
        ax.set_xlabel("Minutes", color=quiet)
        ax.grid(axis="y", color="#e8e7e3", lw=0.7)
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.tick_params(colors=quiet, length=0)
    axes[0].set_ylabel("Body rate, °/s", color=quiet)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="outside upper left", ncols=3, frameon=False, fontsize=9)
    fig.supxlabel(
        f"Solid: median of {data['count']} flights. Dotted: 90% of flights are below this.",
        fontsize=8,
        color=quiet,
    )
    fig.savefig(path, dpi=150)
