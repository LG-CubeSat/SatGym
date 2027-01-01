"""Attitude while sensors are missing, fail, lie and come back: the learned estimators beside the
Kalman filter, on new spacecraft with Basilisk physics and real star camera images.

``python -m satgym.evaluation.robust docs/benchmarks/robust --models FOLDER``

``--part NAME`` runs one case, so that several can run at the same time, and ``--join`` writes the
report. A folder of models can hold whole systems for AKD1500 chips in folders of their own (see
``SYSTEMS``). Each has its own star tracker and estimator, and the Kalman filter also flies with the
star attitudes of that same star tracker.
"""

from __future__ import annotations

import argparse
import json
import math
from functools import partial
from pathlib import Path

import torch
from torch import Tensor

from satgym import frames as F
from satgym.algorithms.control import BDot
from satgym.algorithms.design import Design, Mission
from satgym.algorithms.determination import MEKF, CatalogTracker, FreeBodyMEKF
from satgym.algorithms.determination.star_tracker import StarFix
from satgym.algorithms.library import ESTIMATOR, SYSTEMS, models_dir
from satgym.algorithms.neural.estimator import RobustEstimator
from satgym.algorithms.neural.robust_training import FLIGHTS, load_estimator
from satgym.algorithms.neural.star_training import NAMER, spiking_star_tracker
from satgym.algorithms.neural.trust import TrustNet
from satgym.algorithms.onboard import Navigator
from satgym.config import ScenarioTemplate
from satgym.sensors.bank import Observation, Reading
from satgym.simulation import Simulation

FIRST = 30_000_000  # seeds that no training used
SUN = ["fine_sun_sensor", "coarse_sun_sensors"]


def _gone(*targets, **when) -> dict:
    return {"type": "failure", "targets": list(targets), **when}


def _during(kind: str, *targets, severity=1.0) -> dict:
    return {"type": kind, "targets": list(targets), "severity": severity, "start_s": 20, "duration_s": 20}  # fmt: skip


def _out_of_line(severity: float) -> dict:
    return {"type": "misalignment", "targets": ["camera"], "severity": severity}


# Sensors that are not on board at all, or wrong from the start.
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
    "star tracker 5 deg out of line": [_out_of_line(0.5)],
}
# Trouble from 20 to 40 s of a 60 s flight, and then all is well again.
PASSING = {
    "all but the gyro silent": [_during("failure", *SUN, "magnetometer", "camera")],
    "gyro silent": [_during("failure", "gyro")],
    "gyro and star tracker silent": [_during("failure", "gyro", "camera")],
    "everything silent": [_during("failure", *SUN, "magnetometer", "camera", "gyro")],
    "gyro frozen": [_during("frozen", "gyro")],
    "gyro biased": [_during("bias", "gyro", severity=0.5)],
    "star tracker knocked by 2 deg": [_during("misalignment", "camera", severity=0.2)],
    "star tracker knocked by 5 deg": [_during("misalignment", "camera", severity=0.5)],
    "one magnetometer lies": [_during("misalignment", "mag_a"), _during("bias", "mag_a")],
}
RANDOM = {"random faults": None}  # those of preset:train_robust, on new spacecraft
CASES = {**MISSING, **PASSING, **RANDOM}
TITLES = {
    "fair_catalog": "Fair Kalman filter, star catalogue",
    **{
        f"free_{k}": f"Fair Kalman filter, star tracker of {v.split(', ')[1]}"
        for k, v in SYSTEMS.items()
    },
    **SYSTEMS,
    **{f"plain_{k}": f"{v}, without the estimator's network" for k, v in SYSTEMS.items()},
    "free_catalog": "First fair filter, trusts the catalogue too much",
    "mekf_catalog": "Kalman filter, star catalogue",
    "mekf": "Kalman filter, spiking star tracker",
    "free": "Kalman filter, free body",
    "fixed": "Same physics, no network",
    "if": "Learned, integrate-and-fire",
    "spiking": "Learned, leaky spiking",
    "gru": "Learned, recurrent (GRU)",
    "mlp": "Learned, no memory",
}


class Recorded:
    """A star tracker that repeats the answers of a recorded flight."""

    def __init__(self, fixes: list, craft: int):
        self.fixes, self.at = fixes, 0
        self.now = StarFix(
            torch.tensor([[1.0, 0, 0, 0]], dtype=torch.float64).repeat(craft, 1),
            torch.ones(craft, 3, dtype=torch.float64),
            torch.zeros(craft, dtype=torch.bool),
            torch.zeros(craft, dtype=torch.long),
        )

    def step(self, i: int) -> None:
        while self.at < len(self.fixes) and self.fixes[self.at][0] <= i:
            _, who, *new = self.fixes[self.at]
            for old, x in zip(vars(self.now).values(), new, strict=True):
                old[who] = x.to(old)
            self.at += 1

    def __call__(self, images, years, motion=None, camera=None) -> StarFix:
        return StarFix(*(x[camera] for x in vars(self.now).values()))


# The coils in a flight: off as in the results above, or slowing the rotation with B-dot, on
# hardware that is as designed or that has the errors of preset:coil_errors.
COILS = ("off", "ideal", "real")
INTEGRATION_S = 0.008  # s that one magnetometer reading takes on the real hardware


def _crew(case: str, first: int, craft: int, coils: str = "off"):
    tree = dict(FLIGHTS)
    if CASES[case] is not None:
        tree["faults"] = CASES[case]
    if coils == "real":
        tree["include"] = [*tree["include"], "preset:coil_errors"]
    template = ScenarioTemplate(tree)
    if coils == "real":
        slow = {"integration_s": INTEGRATION_S}
        sensors = dict.fromkeys(("mag_a", "mag_b", "mag_c"), slow)
        template = template.override({"spacecraft": {"sensors": sensors}})
    return template, [template.sample(first + i) for i in range(craft)]


@torch.no_grad()
def record(
    case: str, craft: int, seconds: float, models: Path, device: str, first=FIRST, coils="off"
) -> dict:
    """One flight of every craft: all readings, the truth, and what every star tracker says about
    each image. Any number of estimators can then be tried on exactly the same flights."""
    template, crew = _crew(case, first, craft, coils)
    design, mission = Design.from_template(template), Mission.from_scenarios(crew, device=device)
    ((name, cameras),) = mission.cameras.items()
    # A folder of newly trained chip systems has no large star networks: those of the package fly.
    large = models if (models / NAMER).exists() else models_dir()
    trackers = {
        "spiking": spiking_star_tracker(large, cameras, device),
        "catalog": CatalogTracker(cameras, device),
    } | {k: spiking_star_tracker(models / k, cameras, device) for k in systems(models)}
    navigate = Navigator(design, mission, device)
    fixes, rows, truth = {k: [] for k in trackers}, [], []
    seen = torch.full((craft,), -math.inf, dtype=torch.float64, device=device)
    with Simulation(crew, workers=6, device=device) as sim:
        law = None if coils == "off" else BDot(crew, magnetometer="mag_a", device=device)
        command, commands = None, []
        for i in range(round(seconds / sim.dt)):
            obs = sim.step(command)
            if law:
                # What was applied up to now goes with the readings; the law then answers them.
                applied = torch.zeros(craft, sim.command_width) if command is None else command
                commands.append(applied.cpu())
                command = law(obs)
            ref, r = navigate(obs), obs[name]
            who = (r.valid & (r.timestamp > seen + 1e-9)).nonzero()[:, 0]
            if len(who):
                seen[who] = r.timestamp[who]
                years = (navigate.days + 0.5) / 365.25 + 8.7502  # since J1991.25
                for k, f in trackers.items():
                    fix = f(r.value.int()[who], years[who], ref.motion[who], who)
                    fixes[k].append([i, *(x.cpu() for x in (who, *vars(fix).values()))])
            parts = {k: [x.cpu() for x in v] for k, v in obs.items()}
            parts[name][0] = torch.zeros(craft, 1)  # images are large, and solved already
            rows.append((obs.time.cpu(), parts))
            truth.append(sim.truth.q_BN[-1].cpu())
        dt = sim.dt
    readings = {k: [torch.stack([p[k][j] for _, p in rows]) for j in range(4)] for k in rows[0][1]}
    extra = {"coils": coils, "command": torch.stack(commands)} if commands else {}
    return extra | {
        "case": case, "first": first, "craft": craft, "dt": dt, "camera": name, "fixes": fixes,
        "time": torch.stack([t for t, _ in rows]), "readings": readings, "truth": torch.stack(truth),
    }  # fmt: skip


def systems(models: Path) -> list[str]:
    return [k for k in SYSTEMS if (models / k / ESTIMATOR).exists()]


def methods(models: Path) -> dict:
    """What to compare: a star tracker and something that makes the estimator."""
    ways = {
        "mekf_catalog": ("catalog", MEKF),
        "mekf": ("spiking", MEKF),
        "free": ("spiking", FreeBodyMEKF),
        "free_catalog": ("catalog", FreeBodyMEKF),
        "fair_catalog": (
            "catalog",
            partial(FreeBodyMEKF, star_floor=FreeBodyMEKF.CATALOG_FLOOR),
        ),
    }
    for k in systems(models):
        ways[f"free_{k}"] = (k, FreeBodyMEKF)
        ways[k] = (k, partial(_learned, models / k / ESTIMATOR))
        ways[f"plain_{k}"] = (k, partial(_without_network, models / k / ESTIMATOR))
    for path in sorted(models.glob("estimator_*.pt")):
        if ".unfinished" not in path.name:
            net = partial(_learned, path)
            ways[path.stem.removeprefix("estimator_")] = ("spiking", net)
    return ways


def _learned(path: Path, design, mission, device, trackers):
    return RobustEstimator(design, mission, load_estimator(path, device), device, trackers)


def _chosen(path: Path) -> dict:
    settings = load_estimator(path).settings
    return {k: v for k, v in settings.items() if k != "net"}


def _without_network(path: Path, design, mission, device, trackers):
    """The same filter as in the estimator, which believes every sensor as designed."""
    net = TrustNet(**{**_chosen(path), "hidden": 0}).to(device).eval()
    return RobustEstimator(design, mission, net, device, trackers)


@torch.no_grad()
def replay(flight: dict, ways: dict) -> tuple[dict, Tensor, list[str]]:
    """Error, own opinion of it and validity [method, step, craft, 3], and the methods."""
    crew_of = flight["case"], flight["first"], flight["craft"], flight.get("coils", "off")
    template, crew = _crew(*crew_of)
    design, mission = Design.from_template(template), Mission.from_scenarios(crew)
    name, craft, log = flight["camera"], flight["craft"], {}
    for way, (source, make) in ways.items():
        tracker, log[way] = Recorded(flight["fixes"][source], craft), []
        f = make(design, mission, "cpu", {name: tracker})
        for i, now in enumerate(flight["time"]):
            tracker.step(i)
            readings = {k: Reading(*(x[i] for x in v)) for k, v in flight["readings"].items()}
            command = flight["command"][i] if "command" in flight else None
            e = f(Observation(now, readings), command)
            if i % 5 == 0:
                error = torch.rad2deg(F.error_angle(e.q_BN, flight["truth"][i]))
                spread = torch.rad2deg(e.covariance.diagonal(dim1=-2, dim2=-1).sum(-1).sqrt())
                log[way].append(torch.stack([error, spread, e.valid.double()], -1))
    return {"dt": 5 * flight["dt"]}, torch.stack([torch.stack(x) for x in log.values()]), list(ways)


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


MEASURES = {
    "Within 1°": lambda e, s, v: v & (e < 1),
    "Within 5°": lambda e, s, v: v & (e < 5),
    "Sure but wrong": lambda e, s, v: v & (e > 1) & (e > 3 * s),
}


def versus(parts: Path, pairs: list[tuple[str, str]], draws: int = 4000) -> list[dict]:
    """How much better the first method of each pair is than the second, as a mean over all cases,
    with the range that holds 95% of repeats with other spacecraft.

    The same spacecraft fly in every case and with every method, so whole spacecraft are drawn."""
    share = {}
    for case in CASES:
        about, data, names = torch.load(parts / f"{_file(case)}.pt", weights_only=True)
        time = torch.arange(1, data.shape[1] + 1) * about["dt"]
        error, spread, valid = data[:, time > (20 if case in PASSING else 10)].unbind(-1)
        for what, f in MEASURES.items():
            each = f(error, spread, valid > 0).double().mean(1)  # method, craft
            for name, x in zip(names, each, strict=True):
                share.setdefault((name, what), []).append(x)
    share = {k: torch.stack(x).mean(0) for k, x in share.items()}
    craft = len(next(iter(share.values())))
    draw = torch.randint(craft, (draws, craft), generator=torch.Generator().manual_seed(0))
    rows = []
    for one, other in pairs:
        for what in MEASURES:
            a, b = share[one, what], share[other, what]
            low, high = (a - b)[draw].mean(1).quantile(torch.tensor([0.025, 0.975]).double())
            rows.append(
                {"method": one, "against": other, "measure": what, "share": a.mean().item(),
                 "other": b.mean().item(), "low": low.item(), "high": high.item()}
            )  # fmt: skip
    return rows


def shared(parts: Path, pairs: list[tuple[str, str]], draws: int = 400) -> list[dict]:
    """The errors of the first method of each pair as a share of the second one's, only at moments
    when both have an answer: the geometric mean over all cases, and the range as in ``versus``.

    A method that answers less often may leave out the hard moments, and this takes that away."""
    flown = []
    for case in CASES:
        about, data, names = torch.load(parts / f"{_file(case)}.pt", weights_only=True)
        time = torch.arange(1, data.shape[1] + 1) * about["dt"]
        during = (time > 20) & (time <= 40) if case in PASSING else time > 10
        flown.append((data[:, during], names))
    craft = data.shape[2]
    g = torch.Generator().manual_seed(0)
    draw = [
        torch.arange(craft),
        *(torch.randint(craft, (craft,), generator=g) for _ in range(draws)),
    ]
    rows = []
    for one, other in pairs:
        for what, part in {"Median error": 0.5, "95% error": 0.95}.items():
            ratios = torch.zeros(len(draw), len(flown), dtype=torch.float64)
            for j, (d, names) in enumerate(flown):
                a, b = d[names.index(one)], d[names.index(other)]
                for i, who in enumerate(draw):
                    x, y = a[:, who], b[:, who]
                    both = (x[..., 2] > 0) & (y[..., 2] > 0)
                    x, y = (z[..., 0][both].quantile(part).log() for z in (x, y))
                    ratios[i, j] = x - y
            ratios = ratios.mean(1).exp()
            low, high = ratios[1:].quantile(torch.tensor([0.025, 0.975]).double())
            rows.append(
                {"method": one, "against": other, "measure": what, "ratio": ratios[0].item(),
                 "low": low.item(), "high": high.item()}
            )  # fmt: skip
    return rows


def _versus_table(rows: list[dict]) -> str:
    lines = ["| Method | Against | Measure | Method | Against | Difference, 95% range |"]
    lines.append("|---" * 6 + "|")
    for r in rows:
        gap = f"{100 * (r['share'] - r['other']):+.1f} ({100 * r['low']:+.1f} to {100 * r['high']:+.1f})"
        lines.append(
            f"| {TITLES[r['method']]} | {TITLES[r['against']]} | {r['measure']} | "
            f"{r['share']:.1%} | {r['other']:.1%} | {gap} |"
        )
    return "\n".join(lines)


def _file(case: str) -> str:
    return case.replace(" ", "_").replace(",", "")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("out", type=Path)
    parser.add_argument("--models", type=Path, default=None)
    parser.add_argument("--part", choices=list(CASES), action="append")
    parser.add_argument("--flights", type=Path, default=Path("runs/robust_flights"))
    parser.add_argument("--first", type=int, default=FIRST, help="the first seed")
    parser.add_argument("--record", action="store_true", help="only record the flights")
    parser.add_argument("--craft", type=int, default=48, help="spacecraft in each batch")
    parser.add_argument("--batches", type=int, default=1)
    parser.add_argument("--batch", type=int, help="only this batch, counted from 0")
    parser.add_argument("--seconds", type=float, default=60)
    parser.add_argument("--join", action="store_true")
    parser.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    a = parser.parse_args()
    parts = a.out / "parts"
    parts.mkdir(parents=True, exist_ok=True)
    file = lambda case: parts / _file(case)
    for case in [] if a.join else a.part or list(CASES):
        flown = []
        for k in range(a.batches) if a.batch is None else [a.batch]:
            saved = a.flights / f"{file(case).name}{f'_{k}' if k else ''}.pt"
            if not saved.exists():
                a.flights.mkdir(parents=True, exist_ok=True)
                first = a.first + k * a.craft
                flight = record(case, a.craft, a.seconds, a.models or models_dir(), a.device, first)
                torch.save(flight, saved)
            flown.append(saved)
        if a.record:
            continue
        replays = []
        for saved in flown:
            flight = torch.load(saved, weights_only=True)
            replays.append(replay(flight, methods(a.models or models_dir())))
        about, _, names = replays[0]
        data = torch.cat([r[1] for r in replays], 2)
        rows = summary(case, about, data, names)
        torch.save([about, data.float(), names], file(case).with_suffix(".pt"))
        file(case).with_suffix(".json").write_text(json.dumps(rows), encoding="utf-8")
        for r in rows:
            print("  ".join(f"{v:.3g}" if isinstance(v, float) else str(v) for v in r.values()))
    if a.part and not a.join:
        return
    rows = [r for c in CASES for r in json.loads(file(c).with_suffix(".json").read_text("utf-8"))]
    data = {"craft": a.craft * a.batches, "seconds": a.seconds, "first": a.first, "rows": rows}
    have = {r["method"] for r in rows}
    pairs = [
        (k, o) for k in SYSTEMS for o in ("fair_catalog", "free_catalog", f"free_{k}", f"plain_{k}")
    ]
    pairs = [p for p in [*pairs, tuple(reversed(SYSTEMS))] if have.issuperset(p)]
    if pairs:
        data["shared"] = shared(parts, pairs)
        data["versus"] = versus(parts, pairs)
    text = json.dumps(data, indent=1) + "\n"
    (a.out / "robust.json").write_text(text, encoding="utf-8", newline="\n")
    text = report(rows)
    if pairs:
        text = (
            "## All cases together\n\nMean over the cases, in points of a percent. From 20 s where "
            "trouble starts then, else from 10 s.\n\n"
            + _versus_table(data["versus"])
            + "\n\n"
            + text
        )
    (a.out / "table.md").write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
