"""Attitude while sensors are missing, fail, lie and come back: the learned estimators beside the
Kalman filter, on new spacecraft with Basilisk physics and real star camera images.

``python -m cubesat_adcs.evaluation.robust docs/benchmarks/robust --models FOLDER``

``--part NAME`` runs one case, so that several can run at the same time, and ``--join`` writes the
report. All methods get the same star attitudes from the spiking star tracker, except the first,
which uses the star catalogue.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import torch
from torch import Tensor

from cubesat_adcs import frames as F
from cubesat_adcs.algorithms.design import Design, Mission
from cubesat_adcs.algorithms.determination import MEKF
from cubesat_adcs.algorithms.library import models_dir
from cubesat_adcs.algorithms.neural.estimator import RobustEstimator
from cubesat_adcs.algorithms.neural.robust_training import FLIGHTS, load_estimator
from cubesat_adcs.algorithms.neural.star_training import spiking_star_tracker
from cubesat_adcs.config import ScenarioTemplate
from cubesat_adcs.simulation import Simulation

FIRST = 30_000_000  # seeds that no training used
SUN = ["fine_sun_sensor", "coarse_sun_sensors"]


def _gone(*targets, **when) -> dict:
    return {"type": "failure", "targets": list(targets), **when}


def _during(kind: str, *targets, severity=1.0) -> dict:
    return {"type": kind, "targets": list(targets), "severity": severity, "start_s": 20, "duration_s": 20}  # fmt: skip


# Sensors that are not on board at all.
MISSING = {
    "everything": [],
    "no star tracker": [_gone("camera")],
    "no gyro": [_gone("gyro")],
    "no Sun sensors": [_gone(*SUN)],
    "no magnetometers": [_gone("magnetometer")],
    "one magnetometer": [_gone("mag_b", "mag_c")],
    "gyro and star tracker only": [_gone(*SUN, "magnetometer")],
    "star tracker only": [_gone(*SUN, "magnetometer", "gyro")],
    "no gyro, no star tracker": [_gone("gyro", "camera")],
}
# Trouble from 20 to 40 s of a 60 s flight, and then all is well again.
PASSING = {
    "all but the gyro silent": [_during("failure", *SUN, "magnetometer", "camera")],
    "gyro silent": [_during("failure", "gyro")],
    "gyro and star tracker silent": [_during("failure", "gyro", "camera")],
    "everything silent": [_during("failure", *SUN, "magnetometer", "camera", "gyro")],
    "gyro frozen": [_during("frozen", "gyro")],
    "gyro biased": [_during("bias", "gyro", severity=0.5)],
    "star tracker knocked by 5 deg": [_during("misalignment", "camera", severity=0.5)],
    "one magnetometer lies": [_during("misalignment", "mag_a"), _during("bias", "mag_a")],
}
RANDOM = {"random faults": None}  # those of preset:train_robust, on new spacecraft
CASES = {**MISSING, **PASSING, **RANDOM}
TITLES = {
    "mekf_catalog": "Kalman filter, star catalogue",
    "mekf": "Kalman filter, spiking star tracker",
    "fixed": "Same physics, no network",
    "if": "Learned, integrate-and-fire",
    "spiking": "Learned, leaky spiking",
    "gru": "Learned, recurrent (GRU)",
    "mlp": "Learned, no memory",
}


class Once:
    """A star tracker shared by several estimators, which solves each batch of images once."""

    def __init__(self, tracker):
        self.tracker, self.saved = tracker, {}

    def forget(self) -> None:
        self.saved = {}

    def __call__(self, images, years, motion=None, camera=None):
        key = tuple(camera.tolist())
        if key not in self.saved:
            self.saved[key] = self.tracker(images, years, motion, camera)
        return self.saved[key]


def fly(case: str, craft: int, seconds: float, models: Path, device: str):
    """Error, own opinion of it and validity [method, step, craft, 3], and the methods."""
    tree = dict(FLIGHTS)
    if CASES[case] is not None:
        tree["faults"] = CASES[case]
    template = ScenarioTemplate(tree)
    crew = [template.sample(FIRST + i) for i in range(craft)]
    design, mission = Design.from_template(template), Mission.from_scenarios(crew, device=device)
    ((name, cameras),) = mission.cameras.items()
    shared = Once(spiking_star_tracker(models, cameras, device))
    ways = {
        "mekf_catalog": MEKF(design, mission, device),
        "mekf": MEKF(design, mission, device, {name: shared}),
    }
    for path in sorted(models.glob("estimator_*.pt")):
        if ".unfinished" not in path.name:
            net = load_estimator(path, device)
            cell = path.stem.removeprefix("estimator_")
            ways[cell] = RobustEstimator(design, mission, net, device, {name: shared})
    log: dict[str, list[Tensor]] = {k: [] for k in ways}
    with Simulation(crew, workers=8, device=device) as sim:
        dt = sim.dt
        for i in range(round(seconds / dt)):
            obs = sim.step()
            shared.forget()
            truth = sim.truth.q_BN[-1].to(device)
            for k, f in ways.items():
                e = f(obs)
                if i % 5:
                    continue
                error = torch.rad2deg(F.error_angle(e.q_BN, truth))
                spread = torch.rad2deg(e.covariance.diagonal(dim1=-2, dim2=-1).sum(-1).sqrt())
                log[k].append(torch.stack([error, spread, e.valid.double()], -1).cpu())
    return {"dt": 5 * dt}, torch.stack([torch.stack(log[k]) for k in ways]), list(ways)


def summary(case: str, about: dict, data: Tensor, names: list[str]) -> list[dict]:
    rows, dt = [], about["dt"]
    time = torch.arange(1, data.shape[1] + 1) * dt
    spans = {"flight": (10, 1e9)}
    if case in PASSING:
        spans |= {"trouble": (20, 40), "after": (45, 1e9)}
    for name, d in zip(names, data, strict=True):
        for span, (low, high) in spans.items():
            error, spread, valid = d[(time > low) & (time <= high)].flatten(0, 1).unbind(-1)
            valid = valid > 0
            e = error[valid]
            every = torch.where(valid, error, math.inf).sort().values
            rows.append(
                {
                    "case": case,
                    "method": name,
                    "span": span,
                    "median_deg": e.median().item() if len(e) else None,
                    "p95_deg": e.quantile(0.95).item() if len(e) else None,
                    "available": valid.double().mean().item(),
                    "within_1": (every < 1).double().mean().item(),
                    "within_5": (every < 5).double().mean().item(),
                    "sure_but_wrong": (valid & (error > 1) & (error > 3 * spread))
                    .double()
                    .mean()
                    .item(),
                }
            )
    return rows


def table(rows: list[dict], cases, span: str, value) -> str:
    """One line for each case and one column for each method."""
    of = {(r["case"], r["method"]): r for r in rows if r["span"] == span}
    methods = [m for m in TITLES if any(k[1] == m for k in of)]
    lines = ["| Case | " + " | ".join(TITLES[m] for m in methods) + " |"]
    lines.append("|---" * (len(methods) + 1) + "|")
    for case in cases:
        lines.append("| " + " | ".join([case, *(value(of[case, m]) for m in methods)]) + " |")
    return "\n".join(lines)


def _cell(r: dict) -> str:
    if r["median_deg"] is None:
        return "no answer"
    wrong = f", {r['sure_but_wrong']:.0%} wrong" if r["sure_but_wrong"] >= 0.005 else ""
    return f"{r['within_1']:.0%} ({r['median_deg']:.2f}°{wrong})"


def report(rows: list[dict]) -> str:
    about = (
        "Share of the time with an answer within 1°. In brackets: the median error of all answers, "
        "and how often the method was sure of an answer that was wrong."
    )
    text = [
        about,
        "## Sensors that are not on board",
        table(rows, MISSING, "flight", _cell),
        "## Trouble from 20 to 40 s: while it lasts",
        table(rows, PASSING, "trouble", _cell),
        "## Trouble from 20 to 40 s: from 5 s after it ends",
        table(rows, PASSING, "after", _cell),
        "## Several random faults on every flight",
        table(rows, RANDOM, "flight", _cell),
    ]
    return "\n\n".join(text) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("out", type=Path)
    parser.add_argument("--models", type=Path, default=None)
    parser.add_argument("--part", choices=list(CASES), action="append")
    parser.add_argument("--craft", type=int, default=48)
    parser.add_argument("--seconds", type=float, default=60)
    parser.add_argument("--join", action="store_true")
    parser.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    a = parser.parse_args()
    parts = a.out / "parts"
    parts.mkdir(parents=True, exist_ok=True)
    file = lambda case: parts / f"{case.replace(' ', '_').replace(',', '')}"
    for case in [] if a.join else a.part or list(CASES):
        about, data, names = fly(case, a.craft, a.seconds, a.models or models_dir(), a.device)
        rows = summary(case, about, data, names)
        torch.save([about, data.float(), names], file(case).with_suffix(".pt"))
        file(case).with_suffix(".json").write_text(json.dumps(rows), encoding="utf-8")
        for r in rows:
            print("  ".join(f"{v:.3g}" if isinstance(v, float) else str(v) for v in r.values()))
    if a.part and not a.join:
        return
    rows = [r for c in CASES for r in json.loads(file(c).with_suffix(".json").read_text("utf-8"))]
    data = {"craft": a.craft, "seconds": a.seconds, "rows": rows}
    text = json.dumps(data, indent=1) + "\n"
    (a.out / "robust.json").write_text(text, encoding="utf-8", newline="\n")
    (a.out / "table.md").write_text(report(rows), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
