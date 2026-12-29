"""Fly the spiking attitude filter beside the other filters, and draw what it does.

``python -m cubesat_adcs.evaluation.spiking docs/benchmarks/spiking``

The flights are made by the training preset, faults included, with seeds that training never used.
Basilisk does the physics, while the training flights came from the GPU.
"""

from __future__ import annotations

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import torch

from cubesat_adcs import frames as F
from cubesat_adcs.algorithms.design import Design, Mission
from cubesat_adcs.algorithms.library import TITLES, estimators, models_dir
from cubesat_adcs.algorithms.neural.training import FLIGHTS
from cubesat_adcs.config import ScenarioTemplate
from cubesat_adcs.simulation import Simulation

FIRST_SEED = 950_000
SETTLE_S = 10.0  # left out of the summary
INK, MUTED = "#191919", "#666666"
SHOWN = {"fusion_spiking": "#257de0", "mekf": "#f47230", "fusion_gru": "#00b894"}


def fly(first: int, count: int, seconds: float) -> dict:
    """Errors [step, craft] in degrees of every filter, infinite while it has no answer."""
    torch.set_num_threads(1)
    template = ScenarioTemplate(FLIGHTS)
    crew = [template.sample(first + i) for i in range(count)]
    design, mission = Design.from_template(template), Mission.from_scenarios(crew)
    filters = {k: make(design, mission) for k, make in estimators(design).items()}
    error, inside, spikes = {k: [] for k in filters}, {k: [] for k in filters}, []
    with Simulation(crew, workers=0) as sim:
        for _ in range(round(seconds / sim.dt)):
            obs, q = sim.observation, sim.truth.q_BN[-1]
            for name, f in filters.items():
                e = f(obs)
                turn = F.to_rotvec(F.mul(F.conj(e.q_BN), q))
                angle = torch.rad2deg(turn.norm(dim=-1))
                error[name].append(torch.where(e.valid, angle, torch.inf).float())
                if e.covariance is not None:
                    s = e.covariance.diagonal(dim1=-2, dim2=-1).sqrt()
                    inside[name].append(((turn / s).abs() < 3).all(-1))
            spikes.append(torch.stack(filters["fusion_spiking"].net.spikes, 1).bool())
            sim.step()
    return {
        "dt": sim.dt,
        "error": {k: torch.stack(v) for k, v in error.items()},
        "inside": {k: torch.stack(v) for k, v in inside.items() if v},
        "spikes": torch.stack(spikes),  # [step, craft, layer, neuron]
    }


def summary(name: str, error, inside, start: int) -> dict:
    late = error[start:]
    has = late.isfinite()
    good = late[has]
    out = {
        "method": name,
        "median_deg": good.median().item(),
        "p95_deg": good.sort().values[int(0.95 * (len(good) - 1))].item(),
        "answers": has.double().mean().item(),
        "within_1_deg": (late < 1).double().mean().item(),
        "within_5_deg": (late < 5).double().mean().item(),
    }
    if inside is not None:
        # Off by more than 5 degrees and by more than the filter said it could be.
        out["confidently_wrong"] = (has & (late > 5) & ~inside[start:]).double().mean().item()
    return out


def liveliest(spikes, second: int, start: int) -> tuple[int, int]:
    """The flight and step where firing changes most from one second to the next."""
    rate = spikes.float().cumsum(0)
    each = (rate[second:] - rate[:-second]) / second  # [step, craft, layer, neuron]
    change = (each[second:] - each[:-second]).abs().mean((2, 3))
    change[: start - second] = 0
    step, craft = divmod(int(change.argmax()), change.shape[1])
    return craft, step + second


def draw(data: dict, history: list, path: Path) -> None:
    from matplotlib.figure import Figure
    from matplotlib.ticker import FixedLocator, FuncFormatter, NullFormatter

    fig = Figure(figsize=(12, 8), dpi=130, layout="constrained", facecolor="white")
    (learn, time), (share, raster) = fig.subplots(2, 2)
    dt, error = data["dt"], data["error"]
    steps = len(next(iter(error.values())))

    learn.set_title("Learning: error on flights kept out of training")
    if history:
        minutes, median, p95 = zip(*history, strict=True)
        for y, label, style in ((p95, "95% of the time below", ":"), (median, "Median", "-")):
            learn.plot(minutes, y, style, color=SHOWN["fusion_spiking"], lw=2, label=label)
        learn.legend(frameon=False, labelcolor=INK)
    learn.set_yscale("log")
    learn.set(xlabel="Minutes of training", ylabel="Attitude error (deg)")

    time.set_title("Median error during a flight")
    t = torch.arange(steps) * dt
    for name, color in SHOWN.items():
        time.plot(t, error[name].median(1).values, color=color, lw=2, label=TITLES[name])
    time.set_yscale("log")
    time.set(xlabel="Flight time (s)", ylabel="Attitude error (deg)")
    time.legend(frameon=False, labelcolor=INK)

    share.set_title("Share of the time that the error is below a limit")
    limits = torch.logspace(-2, 2, 200)
    for name, color in SHOWN.items():
        late = error[name][round(SETTLE_S / dt) :].flatten().sort().values
        below = torch.searchsorted(late, limits, right=True) / len(late)
        share.plot(limits, 100 * below, color=color, lw=2, label=TITLES[name])
    share.set_xscale("log")
    share.set(xlabel="Limit (deg)", ylabel="Time below the limit (%)", ylim=(0, 100))
    share.legend(frameon=False, labelcolor=INK, loc="upper left")

    raster.set_title("Spikes around the largest change in firing, 40 neurons a layer")
    craft, begin = liveliest(data["spikes"], round(1 / dt), round(SETTLE_S / dt))
    begin, long = max(0, begin - round(5 / dt)), round(10 / dt)
    pick = torch.linspace(0, data["spikes"].shape[-1] - 1, 40).long()
    for layer, color in ((0, "#257de0"), (1, "#f47230")):
        at, neuron = data["spikes"][begin : begin + long, craft, layer][:, pick].nonzero().T
        raster.scatter((begin + at) * dt, neuron + 44 * layer, s=1.6, color=color, lw=0)
    raster.set_yticks([20, 64], ["Layer 1", "Layer 2"])
    raster.set_xlabel("Flight time (s)")
    for ax in (learn, time, share, raster):
        ax.title.set(color=INK, fontsize=11, fontweight="bold")
        ax.spines[["top", "right"]].set_visible(False)
        ax.spines[["left", "bottom"]].set_color("#cfcfcf")
        ax.tick_params(colors=MUTED, which="both", length=0)
        ax.xaxis.label.set_color(MUTED)
        ax.yaxis.label.set_color(MUTED)
        if ax is not raster:
            ax.grid(color="#ebebeb", lw=0.8)
    plain = FuncFormatter(lambda x, _: f"{x:g}")
    for axis, marks in (
        (learn.yaxis, (0.5, 1, 2, 5, 10, 20)),
        (time.yaxis, (0.1, 0.2, 0.5, 1, 2, 5, 10, 20)),
        (share.xaxis, (0.01, 0.1, 1, 10, 100)),
    ):
        axis.set_major_locator(FixedLocator(marks))
        axis.set_major_formatter(plain)
        axis.set_minor_formatter(NullFormatter())
    fig.savefig(path)


def run(out: str | Path, craft: int = 256, seconds: float = 60, jobs: int = 8, say=print) -> dict:
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    each = craft // jobs
    with ProcessPoolExecutor(jobs) as pool:
        waiting = [pool.submit(fly, FIRST_SEED + each * k, each, seconds) for k in range(jobs)]
        parts = [w.result() for w in waiting]
    data = {"dt": parts[0]["dt"], "spikes": parts[0]["spikes"]}
    for key in ("error", "inside"):
        data[key] = {k: torch.cat([p[key][k] for p in parts], 1) for k in parts[0][key]}
    start = round(SETTLE_S / data["dt"])
    rows = [summary(k, e, data["inside"].get(k), start) for k, e in data["error"].items()]
    settled = [p["spikes"][start:].double().mean((0, 1)) for p in parts]
    rate = torch.stack(settled).mean(0)
    saved = torch.load(models_dir() / "fusion_spiking.pt", map_location="cpu", weights_only=True)
    about = saved["about"]
    report = {
        "flights": each * jobs,
        "seconds": seconds,
        "first_seed": FIRST_SEED,
        "trained_minutes": about.get("minutes"),
        "trained_flights": about.get("flights"),
        "neurons": rate.numel(),
        "firing_rate": rate.mean().item(),
        "neurons_never_firing": int((rate == 0).sum()),
        "busiest_neuron_rate": rate.max().item(),
        "results": rows,
    }
    text = json.dumps(report, indent=1) + "\n"
    (out / "spiking.json").write_text(text, encoding="utf-8", newline="\n")
    draw(data, about.get("history", []), out / "spiking.png")
    for r in rows:
        say("  ".join(f"{k} {v:.3g}" if isinstance(v, float) else f"{v:20s}" for k, v in r.items()))
    return report


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else "runs/spiking")
