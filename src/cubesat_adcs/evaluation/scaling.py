"""How speed grows with batch size, for training environments and datasets.

cubesat-adcs scaling [--out runs/scaling] [--gpu]
"""

from __future__ import annotations

import itertools
import json
import os
import platform
import tempfile
import time
from pathlib import Path

import numpy as np
import torch

from cubesat_adcs.config import ScenarioTemplate
from cubesat_adcs.data import FrameDataset, SequenceDataset, record
from cubesat_adcs.envs import CubeSatVectorEnv
from cubesat_adcs.evaluation.validation import BLUE, ORANGE, _axes
from cubesat_adcs.simulation import Simulation

TARGET = 50_000  # control steps per second, physics only, from docs/phase0.md
CASES = {
    "LG, coils": ("preset:train_lg", "detumble"),
    "3U, all sensors": ("preset:train_3u", "sun"),
}


def _rate(step, size: int, window: float) -> dict[str, float]:
    """Items per second: the median step, which other programs disturb least, and the mean."""
    for _ in range(5):
        step()
    laps, start = [], time.perf_counter()
    while time.perf_counter() - start < window or len(laps) < 5:
        lap = time.perf_counter()
        step()
        laps.append(time.perf_counter() - lap)
    return {"median": size / float(np.median(laps)), "mean": size * len(laps) / sum(laps)}


def _environment(label: str, n: int, window: float) -> dict:
    scenario, task = CASES[label]
    env = CubeSatVectorEnv(scenario, n, task)
    env.reset(seed=0)
    sim, action = env.sim, np.zeros(env.action_space.shape)
    whole = _rate(lambda: env.step(action), n, window)
    physics = _rate(lambda: sim.pool.step(action, sim.ticks), n, window / 2)
    env.close()
    print(
        f"{label:16s} {n:4d} craft  environment {whole['median']:9,.0f}"
        f"  physics alone {physics['median']:9,.0f} steps/s",
        flush=True,
    )
    return {
        "case": label,
        "size": n,
        "workers": sim.pool.workers,
        "environment": whole,
        "physics": physics,
    }


def _batches(dataset, size: int, window: float) -> dict[str, float]:
    """Items per second for random batches, waiting for the GPU to finish each."""
    pick = np.random.default_rng(0).integers(len(dataset), size=(64, size))
    turn = itertools.cycle(pick)

    def step():
        dataset[next(turn)]
        if torch.cuda.is_available():
            torch.cuda.synchronize()

    return _rate(step, size, window)


def datasets(window: float) -> list[dict]:
    rows = []

    def add(what, size, rate):
        rows.append({"what": what, "size": size, **rate})
        print(f"{what:32s} batch {size:4d}  {rate['median']:12,.0f}/s", flush=True)

    template = ScenarioTemplate({"include": ["preset:train_3u", "preset:camera_mock"]})
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        done: list[float] = []  # leave out the first batch, which starts the worker processes
        store = record(
            template,
            Path(folder) / "r",
            384,
            seconds=10,
            progress=lambda _: done.append(time.perf_counter()),
        )
        rate = 256 * 10 / (done[-1] - done[0])
        add("recording, simulated seconds", 128, {"median": rate, "mean": rate})
        windows = SequenceDataset(store, "train", steps=100)
        for size in (16, 64, 256):
            add("sensor windows of 2 s", size, _batches(windows, size, window))
        if torch.cuda.is_available():
            frames = FrameDataset(store, "train", device="cuda", reorient=True)
            for size in (16, 64, 256, 512):
                add("512x512 frames from a recording", size, _batches(frames, size, window))
            del frames
        del windows, store  # lets go of the files, so that Windows can delete them
    return rows


def plot(rows: list[dict], out: Path) -> None:
    fig, ax = _axes("Training environment speed", "Spacecraft stepped together", "Control steps/s")
    # Names go beside the middle of each line: above the upper one and below the lower one.
    for label, color, shift, side in (
        ("LG, coils", BLUE, (8, -14), "left"),
        ("3U, all sensors", ORANGE, (-8, 8), "right"),
    ):
        mine = [r for r in rows if r["case"] == label]
        x = [r["size"] for r in mine]
        y = [r["environment"]["median"] for r in mine]
        ax.plot(x, y, "-o", color=color, lw=2, ms=6)
        ax.plot(x, [r["physics"]["median"] for r in mine], ":", color=color, lw=2)
        k = len(x) // 2
        ax.annotate(
            label, (x[k], y[k]), shift, textcoords="offset points", ha=side, color="#404040"
        )
    ax.axhline(TARGET, color="#8c8c8c", lw=1)
    ax.annotate(
        "target for physics alone",
        (1, TARGET),
        (0, 4),
        textcoords="offset points",
        color="#666666",
        fontsize=9,
    )
    ax.set_xscale("log", base=2)
    ax.set_yscale("log")
    sizes = sorted({r["size"] for r in rows})
    ax.set_xticks(sizes, sizes)
    solid = ax.plot([], [], "-o", color="#404040", lw=2, ms=6, label="whole environment")
    dotted = ax.plot([], [], ":", color="#404040", lw=2, label="physics alone")
    ax.legend(handles=[*solid, *dotted], frameon=False, loc="lower right", labelcolor="#404040")
    fig.savefig(out / "environment_scaling.png")


def _closed_loop(crew, physics: str, window: float) -> dict[str, dict]:
    """Physics alone, and with every sensor, waiting for the GPU after each control step."""
    where = "cuda" if physics == "gpu" else "cpu"
    with Simulation(crew, device=where, physics=physics) as sim:
        command = torch.zeros(len(crew), sim.command_width, dtype=torch.float64, device=where)
        given = command if physics == "gpu" else command.numpy()

        def finish():
            if physics == "gpu":
                torch.cuda.synchronize()

        def alone():
            sim.pool.step(given, sim.ticks)
            finish()

        def whole():
            sim.step(command)
            finish()

        # The first steps ask for the atmosphere, which happens every 30 s of simulated time.
        return {
            "sensors": _rate(whole, len(crew), window),
            "physics": _rate(alone, len(crew), window),
        }


def plot_physics(rows: list[dict], out: Path) -> None:
    fig, ax = _axes("Physics on the GPU", "Spacecraft stepped together", "Control steps/s")
    for physics, label, color in (("basilisk", "Basilisk, CPU", BLUE), ("gpu", "GPU", ORANGE)):
        mine = [r for r in rows if r["engine"] == physics]
        x = [r["size"] for r in mine]
        y = [r["physics"]["median"] for r in mine]
        ax.plot(x, y, "-o", color=color, lw=2, ms=6)
        ax.plot(x, [r["sensors"]["median"] for r in mine], ":", color=color, lw=2)
        # Beside the last point, or above it at the edge of the plot.
        near, side = ((9, -4), "left") if physics == "basilisk" else ((0, 9), "right")
        ax.annotate(
            label, (x[-1], y[-1]), near, textcoords="offset points", ha=side, color="#404040"
        )
    ax.set_xscale("log", base=2)
    ax.set_yscale("log")
    sizes = sorted({r["size"] for r in rows} - {512})
    ax.set_xticks(sizes, [f"{s:,}" for s in sizes])
    solid = ax.plot([], [], "-o", color="#404040", lw=2, ms=6, label="physics alone")
    dotted = ax.plot([], [], ":", color="#404040", lw=2, label="with all sensors")
    ax.legend(handles=[*solid, *dotted], frameon=False, loc="lower right", labelcolor="#404040")
    fig.savefig(out / "gpu_scaling.png")


def compare_physics(out: Path, window: float = 1.0) -> dict:
    """Basilisk on all processor cores against the kernels on the GPU, on the same spacecraft."""
    import psutil

    out.mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(1)
    busy = psutil.cpu_percent(1.0)
    template = ScenarioTemplate({"include": "preset:train_3u", "faults": []})
    some = [template.sample(i) for i in range(256)]
    rows = []
    for physics, sizes in (
        ("basilisk", (1, 16, 64, 256, 512)),
        ("gpu", (1, 16, 256, 1024, 4096, 16384)),
    ):
        for n in sizes:
            rate = _closed_loop([some[i % 256] for i in range(n)], physics, window)
            rows.append({"engine": physics, "size": n, **rate})
            print(
                f"{physics:9s} {n:6d} craft  physics alone {rate['physics']['median']:12,.0f}"
                f"  with sensors {rate['sensors']['median']:12,.0f} steps/s",
                flush=True,
            )
    report = {
        "gpu": torch.cuda.get_device_name(),
        "logical_cpus": os.cpu_count(),
        "cpu_busy_before_percent": busy,
        "window_s": window,
        "rows": rows,
    }
    text = json.dumps(report, indent=1) + "\n"
    (out / "gpu_scaling.json").write_text(text, encoding="utf-8", newline="\n")

    plot_physics(rows, out)
    print(f"saved to {out}")
    return report


def run(out: Path, window: float = 1.0) -> dict:
    torch.set_num_threads(1)
    out.mkdir(parents=True, exist_ok=True)
    try:
        import psutil

        busy = psutil.cpu_percent(1.0)  # before anything of ours runs
    except ImportError:
        busy = None
    print(f"other programs are using {busy}% of the CPU")
    report = {
        "cpu": platform.processor(),
        "logical_cpus": os.cpu_count(),
        "gpu": torch.cuda.get_device_name() if torch.cuda.is_available() else None,
        "cpu_busy_before_percent": busy,
        "window_s": window,
        "environments": [
            _environment(label, n, window) for label in CASES for n in (1, 4, 16, 64, 256, 512)
        ],
        "datasets": datasets(window),
    }
    plot(report["environments"], out)
    text = json.dumps(report, indent=1) + "\n"
    (out / "scaling.json").write_text(text, encoding="utf-8", newline="\n")
    print(f"saved to {out}")
    return report
