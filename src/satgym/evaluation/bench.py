"""The benchmark: every task, level and method, with fixed seeds.

``satgym bench`` regenerates every table. All methods of a task fly the same spacecraft.
Seeds start at :data:`FIRST_SEED`, which training never uses.
"""

from __future__ import annotations

import json
import math
import time
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import torch
from torch import Tensor

from satgym import frames as F
from satgym.algorithms.control import Autopilot, BDot, Pointing, Target
from satgym.algorithms.design import Design, Mission
from satgym.algorithms.determination import CatalogTracker
from satgym.algorithms.library import estimators, has_spiking_tracker, models_dir
from satgym.config import ScenarioTemplate
from satgym.config.schema import Scenario
from satgym.simulation import Simulation

FIRST_SEED = 900_000
LEVELS = ("nominal", "degraded", "severe", "held_out")
WRONG_DEG = 5.0  # an attitude this far off is a failure
GOOD_DEG = 1.0  # recovered, for estimators
SETTLED_DEG = 2.0  # settled, for controllers

BASE = {"include": "preset:train_3u", "faults": [], "duration_s": 600}


# ------------------------------------------------------------------ tasks


def _fault(kind: str, targets, severity: float = 1.0, start: float = 20, end: float | None = None):
    out = {"type": kind, "targets": targets, "severity": severity, "start_s": start}
    return out if end is None else out | {"duration_s": end - start}


# What makes each level harder. Held-out conditions never appear in any training recording:
# other fault types, and a lower, retrograde orbit.
STRESS = {
    "nominal": [],
    "degraded": [_fault("noise", ["sensors"], 0.1, 0), _fault("dropout", ["sensors"], 0.2, 0)],
    "severe": [
        _fault("noise", ["sensors"], 0.3, 0),
        _fault("dropout", ["sensors"], 0.5, 0),
        _fault("bias", ["gyro"], 0.3, 10),
    ],
    "held_out": [
        _fault("quantization", ["sensors"], 0.3, 0),
        _fault("misalignment", ["fss", "horizon", "mag"], 0.2, 0),
        _fault("corruption", ["sensors"], 0.05, 0),
    ],
}
ELSEWHERE = {
    "orbit": {
        "altitude_km": {"dist": "uniform", "low": 330, "high": 390},
        "inclination_deg": {"dist": "uniform", "low": 100, "high": 140},
    }
}
# One sensor fails for good at 25 s, or many fail together from 25 s to 45 s.
FAILURE = {
    "nominal": [_fault("failure", ["star_tracker"], start=25)],
    "degraded": [_fault("failure", ["star_tracker", "fss"], start=25)],
    "severe": [_fault("failure", ["star_tracker", "fss", "horizon", "gyro"], start=25)],
    "held_out": [_fault("frozen", ["star_tracker", "mag"], start=25)],
}
RECOVERY = {
    "nominal": [_fault("dropout", ["star_tracker", "fss"], 1.0, 25, 45)],
    "degraded": [_fault("bias", ["star_tracker"], 1.0, 25, 45)],
    "severe": [_fault("dropout", ["sensors"], 1.0, 25, 45)],
    "held_out": [_fault("frozen", ["sensors"], 1.0, 25, 45)],
}
SPEED = {"nominal": 5, "degraded": 10, "severe": 20, "held_out": 30}  # deg/s
SLOWER = {"nominal": 2, "degraded": 4, "severe": 6, "held_out": 8}  # coils need time to stop these


@dataclass(frozen=True)
class Task:
    kind: str  # determination, camera or control
    seconds: float
    about: str
    settings: Callable[[str], dict] = field(default=lambda level: {})
    eclipse: bool = False
    fault_end: float | None = None  # when to start timing the recovery


def _stressed(level: str) -> dict:
    return {"faults": STRESS[level]} | (ELSEWHERE if level == "held_out" else {})


def _tumbling(level: str) -> dict:
    rate = {"dist": "direction", "magnitude": math.radians(SPEED[level])}
    return {"attitude": {"omega_rad_s": rate}}


def _detumble(level: str) -> dict:
    rate = {"dist": "direction", "magnitude": math.radians(SLOWER[level])}
    return {"attitude": {"omega_rad_s": rate}, "duration_s": 1500}


def _still(level: str) -> dict:
    slow = {"dist": "direction", "magnitude": {"dist": "uniform", "low": 0, "high": 0.01}}
    return _stressed(level) | {"attitude": {"omega_rad_s": slow}}


TASKS = {
    "lost_in_space": Task("camera", 0, "one image, no prior knowledge"),
    "tracking": Task("determination", 60, "slow turn, attitude at every step", _stressed),
    "tumbling": Task("determination", 60, "turning at 5, 10, 20 and 30 deg/s", _tumbling),
    "eclipse": Task("determination", 90, "into or out of the shadow at 30 s", _stressed, True),
    "sensor_failure": Task(
        "determination",
        60,
        "sensors fail for good at 25 s",
        lambda level: {"faults": FAILURE[level]},
        fault_end=25,
    ),
    "fault_recovery": Task(
        "determination",
        75,
        "sensors fail from 25 s to 45 s",
        lambda level: {"faults": RECOVERY[level]},
        fault_end=45,
    ),
    "detumble": Task("control", 1500, "stop a tumble of 2, 4, 6 and 8 deg/s with coils", _detumble),
    "sun_pointing": Task("control", 300, "turn body +z to the Sun and hold", _still),
    "nadir_pointing": Task("control", 300, "turn body +z to the Earth and hold", _still),
    "inertial_pointing": Task("control", 300, "reach a random attitude and hold", _still),
    "maneuver": Task("control", 360, "hold, then turn 60 deg at 200 s", _still),
}


def near_shadow(scenario: Scenario, at: float = 30.0) -> Scenario | None:
    """The same spacecraft, moved along its orbit to cross the edge of the shadow at ``at`` s."""
    from satgym.algorithms.onboard import sun_position
    from satgym.physics.spacecraft_sim import initial_state

    tree = scenario.model_dump()
    steps, places = np.arange(0, 360, 0.5), []
    for angle in steps[::20]:
        tree["orbit"]["true_anomaly_deg"] = float(angle)
        places.append(initial_state(type(scenario).model_validate(tree), 3.986004415e14))
    r0, v0 = places[0]
    normal = np.cross(r0, v0)
    normal /= np.linalg.norm(normal)
    x = r0 / np.linalg.norm(r0)
    a = np.linalg.norm(r0)
    turn = np.radians(steps)[:, None]
    r = a * (np.cos(turn) * x + np.sin(turn) * np.cross(normal, x))
    days = (scenario.epoch.timestamp() - 946728000.0) / 86400
    sun = sun_position(torch.tensor([days], dtype=torch.float64))[0].numpy()
    sun = sun / np.linalg.norm(sun)
    along = r @ sun
    dark = (along < 0) & (np.linalg.norm(r - along[:, None] * sun, axis=1) < 6.371e6)
    edges = np.flatnonzero(dark != np.roll(dark, 1))
    if not len(edges):
        return None  # this orbit is always in sunlight
    rate = math.degrees(math.sqrt(3.986e14 / a**3))
    tree["orbit"]["true_anomaly_deg"] = float((steps[edges[scenario.seed % 2]] - rate * at) % 360)
    return type(scenario).model_validate(tree)


def crew(task: str, level: str, count: int) -> tuple[ScenarioTemplate, list[Scenario]]:
    t = TASKS[task]
    template = ScenarioTemplate(BASE).override(t.settings(level))
    out, seed = [], FIRST_SEED
    while len(out) < count:
        s = template.sample(seed)
        seed += 1
        if t.eclipse:
            s = near_shadow(s)
        if s is not None:
            out.append(s)
    return template, out


# ------------------------------------------------------------------ methods


def _spread(x: Tensor) -> dict[str, float]:
    if not len(x):
        return dict.fromkeys(("mean", "median", "p95", "max"), math.nan)
    x = x.double()
    return {
        "mean": x.mean().item(),
        "median": x.median().item(),
        "p95": x.quantile(0.95).item(),
        "max": x.max().item(),
    }


def _stays_below(error: Tensor, limit: float, start: int) -> Tensor:
    """Steps after ``start`` until the error [T, N] falls below ``limit`` for good, else inf."""
    above = error[start:] >= limit
    last = torch.where(above, torch.arange(len(above))[:, None] + 1, 0).amax(0).double()
    return torch.where(last >= len(above), torch.inf, last)


def run_estimators(task: str, level: str, count: int) -> list[dict]:
    """All estimators watch the same flights."""
    t = TASKS[task]
    template, scenarios = crew(task, level, count)
    design, mission = Design.from_template(template), Mission.from_scenarios(scenarios)
    each = {k: make(design, mission) for k, make in estimators(design).items()}
    error, valid = {k: [] for k in each}, {k: [] for k in each}
    sigma = {k: [] for k in each}
    with Simulation(scenarios, workers=0) as sim:
        dt = sim.dt
        for _ in range(round(t.seconds / dt)):
            obs, q = sim.observation, sim.truth.q_BN[-1]
            for k, f in each.items():
                e = f(obs)
                turn = F.to_rotvec(F.mul(F.conj(e.q_BN), q))
                error[k].append(torch.rad2deg(turn.norm(dim=-1)))
                valid[k].append(e.valid)
                if e.covariance is not None:
                    s = e.covariance.diagonal(dim1=-2, dim2=-1).sqrt()
                    sigma[k].append((turn / s).abs() < 3)
            sim.step()
    rows = []
    for k in each:
        e, ok = torch.stack(error[k]), torch.stack(valid[k])
        settled = slice(round(10 / dt), None)  # the first seconds are for starting up
        good = torch.where(ok, e, torch.inf)
        wrong = (e > WRONG_DEG) & ok
        if sigma[k]:  # it may admit to a large error
            wrong &= ~torch.stack(sigma[k]).all(-1)
        begin = round((t.fault_end or 0) / dt)
        back = _stays_below(good, GOOD_DEG, begin) * dt
        row = {
            "task": task,
            "level": level,
            "method": k,
            "spacecraft": count,
            **{f"{n}_deg": v for n, v in _spread(e[settled][ok[settled]]).items()},
            "available": ok[settled].double().mean().item(),
            "within_1_deg": (good[settled] < GOOD_DEG).double().mean().item(),
            # Lost at the end, or sure of a wrong answer.
            "failure_rate": (good[-round(5 / dt) :].amax(0) > WRONG_DEG).double().mean().item(),
            "confidently_wrong": wrong[settled].double().mean().item(),
            "recovery_s": back[back.isfinite()].median().item() if back.isfinite().any() else None,
            "recovered": back.isfinite().double().mean().item(),
        }
        if sigma[k]:
            inside = torch.stack(sigma[k])[settled]
            row["in_3_sigma"] = inside[ok[settled]].double().mean().item()
        rows.append(row)
    return rows


# ------------------------------------------------------------------ star images

CAMERA = {
    "nominal": {},
    "degraded": {
        "defocus_px": 1.0,
        "read_noise_e": 20,
        "column_noise_e": 10,
        "hot_pixel_fraction": 5e-3,
        "false_stars": 3,
        "calibration_error_px": 0.3,
    },
    "severe": {
        "defocus_px": 2.0,
        "read_noise_e": 40,
        "column_noise_e": 30,
        "row_noise_e": 5,
        "hot_pixel_fraction": 2e-2,
        "blinking_pixel_fraction": 1e-2,
        "false_stars": 10,
        "missing_star_fraction": 0.15,
        "calibration_error_px": 1.0,
    },
    # Never trained on: other optics errors, and the radiation above the South Atlantic.
    "held_out": {
        "vignetting": 0.6,
        "radiation_hits_cm2_s": 1000,
        "missing_star_fraction": 0.3,
        "prnu": 0.05,
        "calibration_error_px": 0.3,
    },
}


def sky_images(level: str | dict, count: int, device: str = "cpu", first: int = FIRST_SEED):
    """The camera model, then ``count`` images and their scenes, 16 at a time, facing anywhere.

    ``level`` is a benchmark level, or camera settings to change. With them, ``rate_deg_s`` sets
    how fast the spacecraft turns. ``first`` is the seed of the first of 16 cameras.
    """
    from satgym.sensors.models import StarCamera

    camera = dict(level if isinstance(level, dict) else CAMERA[level])
    rate, turning = camera.pop("rate_deg_s", None), {}
    if rate is not None:
        speed = {"dist": "direction", "magnitude": math.radians(rate)}
        turning = {"attitude": {"omega_rad_s": speed}}
    template = ScenarioTemplate(
        {"include": ["preset:train_3u", "preset:camera_mock"], "faults": []}
        | turning
        | {"spacecraft": {"sensors": {"camera": camera}}}
    )
    scenarios = [template.sample(first + i) for i in range(16)]
    model = StarCamera("camera", scenarios, device)
    yield model
    g = torch.Generator().manual_seed(first)
    noise = torch.Generator(device).manual_seed(first)
    with Simulation(scenarios, workers=0, draw=False) as sim:
        history, recent = model.history + 1, []  # physics ticks that an exposure spans
        for _ in range(math.ceil(count / 16)):
            steps = 0
            while steps < 4 or len(recent) < history:  # a step holds only a few ticks
                sim.step()
                steps += 1
                rows = sim.truth
                recent = [*recent, *rows.data][-history:]
            data = torch.stack(recent, 1).to(device)  # [craft, tick, ...]
            turn = F.normalize(torch.randn(16, 1, 4, generator=g, dtype=torch.float64)).to(device)
            part = rows.layout.slices["q_BN"]
            data[..., part] = F.mul(turn, data[..., part])
            scene = model.scene(type(rows)(data, rows.layout), torch.arange(16, device=device))
            yield model.renderer.render(scene, noise), scene


def star_trackers(cameras, device: str = "cpu") -> dict[str, Callable]:
    from satgym.algorithms.neural.star_training import spiking_star_tracker
    from satgym.algorithms.neural.tracker import NeuralTracker
    from satgym.algorithms.neural.training import load_tracker

    trackers: dict[str, Callable] = {
        "catalog": CatalogTracker(cameras, device),
        "catalog_loose": CatalogTracker(cameras, device, tolerance=2),
    }
    if has_spiking_tracker():
        trackers["star_spiking"] = spiking_star_tracker(models_dir(), cameras, device)
    for name, file in (("cnn", "star_cnn.pt"), ("star_snn", "star_snn.pt")):
        if (models_dir() / file).exists():
            trackers[name] = NeuralTracker(load_tracker(models_dir() / file), device)
    return trackers


def run_images(level: str, count: int, device: str = "cpu") -> list[dict]:
    """Attitude from single images with no prior knowledge."""
    images = sky_images(level, count, device)
    trackers = star_trackers(next(images).configs, device)
    error, valid = {k: [] for k in trackers}, {k: [] for k in trackers}
    for image, scene in images:
        for k, f in trackers.items():
            fix = f(image, scene.years, scene.velocity, scene.camera)
            error[k].append(torch.rad2deg(F.error_angle(fix.q_SN, scene.middle)).cpu())
            valid[k].append(fix.valid.cpu())
    out = []
    for k in trackers:
        e, ok = torch.cat(error[k]), torch.cat(valid[k])
        out.append(
            {
                "task": "lost_in_space",
                "level": level,
                "method": k,
                "images": len(e),
                **{f"{n}_deg": v for n, v in _spread(e[ok]).items()},
                "available": ok.double().mean().item(),
                "within_1_deg": (ok & (e < GOOD_DEG)).double().mean().item(),
                "failure_rate": (~ok | (e > WRONG_DEG)).double().mean().item(),
                "confidently_wrong": (ok & (e > WRONG_DEG)).double().mean().item(),
            }
        )
    return out


# ------------------------------------------------------------------ control


def controllers(task: str) -> list[str]:
    if task == "detumble":
        return ["bdot"]
    learned = models_dir() / "fusion_gru.pt"
    return ["mekf", "fusion_gru"] if learned.exists() else ["mekf"]


def run_control(task: str, level: str, method: str, count: int) -> list[dict]:
    t = TASKS[task]
    template, scenarios = crew(task, level, count)
    design, mission = Design.from_template(template), Mission.from_scenarios(scenarios)
    g = torch.Generator().manual_seed(FIRST_SEED)
    goal = F.normalize(torch.randn(count, 4, generator=g, dtype=torch.float64))
    axis = F.normalize(torch.randn(count, 3, generator=g, dtype=torch.float64))
    what = {"sun_pointing": "sun", "nadir_pointing": "nadir"}.get(task, "inertial")
    target = Target(what, wanted=goal)
    if method == "bdot":
        law = BDot(scenarios)
    else:
        law = Autopilot(estimators(design)[method](design, mission), Pointing(design, target))
    begin = 200.0 if task == "maneuver" else 0.0
    error, energy = [], torch.zeros(count, dtype=torch.float64)
    idle = sum(c.power_w for c in scenarios[0].spacecraft.sensors.values())
    with Simulation(scenarios, workers=0) as sim:
        dt = sim.dt
        for k in range(round(t.seconds / dt)):
            if task == "maneuver" and k == round(begin / dt):
                target.wanted = goal = F.mul(goal, F.from_rotvec(axis * math.radians(60)))
            sim.step(law(sim.observation))
            x = sim.truth[-1]
            if k * dt >= begin:
                energy += (sim.truth.power.mean(0) - idle) * dt
            if task == "detumble":
                error.append(torch.rad2deg(x.omega_B.norm(dim=-1)))
                continue
            if what == "inertial":
                error.append(torch.rad2deg(F.error_angle(goal, x.q_BN)))
            else:
                to = F.normalize(x.sun_offset_N if what == "sun" else -x.position_N)
                seen = F.rotate(x.q_BN, to)
                off = torch.atan2(seen[:, :2].norm(dim=-1), seen[:, 2])
                error.append(torch.rad2deg(off))
    e = torch.stack(error)
    limit = 0.5 if task == "detumble" else SETTLED_DEG
    start = round(begin / dt)
    settle = _stays_below(e, limit, start) * dt
    first = torch.where((e[start:] < limit).any(0), (e[start:] < limit).double().argmax(0), -1)
    over = [
        e[start + int(f) :, i].max().item() if f >= 0 else math.nan
        for i, f in enumerate(first.tolist())
    ]
    late = e[-round(30 / dt) :]
    unit = "deg_s" if task == "detumble" else "deg"
    done = settle.isfinite()
    return [
        {
            "task": task,
            "level": level,
            "method": method if method == "bdot" else f"pointing+{method}",
            "spacecraft": count,
            **{f"{n}_{unit}": v for n, v in _spread(late.flatten()).items()},
            "settled": done.double().mean().item(),
            "settling_s": settle[done].median().item() if done.any() else None,
            # The largest error after first arriving.
            f"overshoot_{unit}": float(np.nanmedian(over)) if (first >= 0).any() else None,
            "energy_j": energy.median().item(),
            "failure_rate": (~done).double().mean().item(),
        }
    ]


# ------------------------------------------------------------------ cost


class GpuMeter:
    """Energy of the whole GPU in joules, with the draw while idle taken off."""

    def __init__(self):
        import pynvml

        pynvml.nvmlInit()
        self.nvml, self.gpu = pynvml, pynvml.nvmlDeviceGetHandleByIndex(0)
        before, start = self.read(), time.perf_counter()
        time.sleep(3)
        self.idle_w = (self.read() - before) / (time.perf_counter() - start)

    def read(self) -> float:
        return self.nvml.nvmlDeviceGetTotalEnergyConsumption(self.gpu) / 1e3


def _time(f: Callable, seconds: float = 1.0, sync: bool = False) -> tuple[float, int]:
    """Median seconds per call, and the number of calls."""
    for _ in range(5):
        f()
    took, start = [], time.perf_counter()
    while time.perf_counter() - start < seconds or len(took) < 5:
        a = time.perf_counter()
        f()
        if sync:
            torch.cuda.synchronize()
        took.append(time.perf_counter() - a)
    return float(np.median(took)), len(took)


def _size(model) -> tuple[int, float]:
    n = sum(p.numel() for p in model.parameters())
    return n, sum(p.numel() * p.element_size() for p in model.parameters()) / 1e3


def _state_kb(x, depth: int = 0) -> float:
    """Memory held by tensors inside an object."""
    if isinstance(x, Tensor):
        return x.numel() * x.element_size() / 1e3
    if depth > 4:
        return 0.0
    if isinstance(x, dict):
        x = list(x.values())
    elif not isinstance(x, (list, tuple)):
        x = list(vars(x).values()) if hasattr(x, "__dict__") else []
    return sum(_state_kb(v, depth + 1) for v in x)


def run_cost() -> list[dict]:
    """Speed, size and energy of every method, one after another with nothing else running."""
    torch.set_num_threads(1)
    template = ScenarioTemplate(BASE)
    design = Design.from_template(template)
    gpu = GpuMeter() if torch.cuda.is_available() else None
    rows = []
    with Simulation([template.sample(FIRST_SEED)], workers=0) as sim:
        obs = sim.observation
        for _ in range(60):
            obs = sim.step()
        mission = Mission.from_scenarios([template.sample(FIRST_SEED)])
        for name, make in estimators(design).items():
            f = make(design, mission)
            seconds, _ = _time(lambda f=f: f(obs))
            row = {"method": name, "runs_on": "one CPU core", "latency_ms": seconds * 1e3}
            row |= {"update_hz": 1 / seconds, "parameters": 0, "storage_kb": 0.0}
            row["state_kb"] = _state_kb(f)
            if hasattr(f, "net"):
                row["parameters"], row["storage_kb"] = _size(f.net)
                row["state_kb"] = _state_kb(list(f.state))
                if gpu:
                    row |= _batch_cost(f.net, design, gpu)
                if name == "fusion_spiking":
                    row["spike_rate"] = _spike_rate(f.net, template, design)
            rows.append(row)
    return rows + _image_cost(gpu)


def _spike_rate(net, template, design, craft: int = 16, steps: int = 400) -> float:
    """Mean share of neurons that fire at a step, over real flights and after the start."""
    from satgym.algorithms.neural.fusion import NeuralFusion

    crew = [template.sample(FIRST_SEED + i) for i in range(craft)]
    rates = []
    with Simulation(crew, workers=0) as sim:
        f = NeuralFusion(design, Mission.from_scenarios(crew), net)
        for _ in range(steps):
            f(sim.step())
            rates.append(float(net.cell.activity))
    return float(np.mean(rates[steps // 4 :]))


def _batch_cost(net, design: Design, gpu: GpuMeter, batch: int = 1024) -> dict:
    """One step of a network for many spacecraft on the GPU."""
    from satgym.algorithms.neural.training import blank_evidence

    net = net.cuda()
    e, state = blank_evidence(batch, net.k, "cuda"), net.start(batch, "cuda")
    with torch.no_grad():
        joules, start = gpu.read(), time.perf_counter()
        seconds, calls = _time(lambda: net(e, state), 3.0, sync=True)
        joules = gpu.read() - joules - gpu.idle_w * (time.perf_counter() - start)
    net.cpu()
    return {
        "gpu_batch": batch,
        "gpu_latency_ms": seconds * 1e3,
        "gpu_uj_per_inference": max(joules, 0) / (calls + 5) / batch * 1e6,
    }


def _image_cost(gpu: GpuMeter | None) -> list[dict]:
    from satgym.algorithms.neural.star_training import spiking_star_tracker
    from satgym.algorithms.neural.training import load_tracker

    template = ScenarioTemplate({"include": ["preset:train_3u", "preset:camera_mock"]})
    camera = template.sample(FIRST_SEED).spacecraft.sensors["camera"]
    g = torch.Generator().manual_seed(0)
    # Not a real sky, which would need a renderer here, but the same number of stars.
    image = 64 + 3 * torch.randn(16, 512, 512, generator=g)
    for k in range(16):
        r, c = torch.randint(8, 504, (2, 30), generator=g)
        image[k, r, c] += 800
        image[k, r, c + 1] += 500
        image[k, r + 1, c] += 500
        image[k, r, c - 1] += 500
        image[k, r - 1, c] += 500
    image, rows = image.round().clamp(0, 4095).to(torch.uint16), []
    path = models_dir() / "star_cnn.pt"
    makers: dict[str, Callable] = {"catalog": lambda d: CatalogTracker([camera], d)}
    if path.exists():
        makers["cnn"] = lambda d: load_tracker(path, d)
    if (models_dir() / "star_snn.pt").exists():
        makers["star_snn"] = lambda d: load_tracker(models_dir() / "star_snn.pt", d)
    if has_spiking_tracker():
        makers["star_spiking"] = lambda d: spiking_star_tracker(models_dir(), [camera], d)
    timed = ("catalog", "star_spiking")  # those that need to know the date
    years = torch.full((16,), 36.0, dtype=torch.float64)
    for name, make in makers.items():

        def call(f, x, name=name):
            with torch.no_grad():
                return f(x, years[: len(x)]) if name in timed else f(x)

        f = make("cpu")
        seconds, _ = _time(lambda f=f: call(f, image[:1]), 2.0)
        row = {"method": name, "runs_on": "one CPU core", "latency_ms": seconds * 1e3}
        row |= {"update_hz": 1 / seconds, "parameters": 0}
        if name == "star_spiking":
            files = [models_dir() / n for n in ("star_picker.pt", "star_namer.pt")]
            row["parameters"] = _size(f.net)[0] + _size(f.finder.net)[0]
            row["storage_kb"] = sum(p.stat().st_size for p in files) / 1e3
        elif name != "catalog":
            row["parameters"], row["storage_kb"] = _size(f)
        else:
            from satgym.algorithms.determination.star_tracker import sky_index

            wide = math.radians(2 * camera.half_diagonal_deg)
            sky = sky_index(tuple(camera.band_nm), 6.5, wide, 36, "cpu")
            row["storage_kb"] = _state_kb(sky)
        if gpu:
            f, x = make("cuda"), image.cuda()
            joules, start = gpu.read(), time.perf_counter()
            seconds, calls = _time(lambda f=f, x=x: call(f, x), 3.0, sync=True)
            joules = gpu.read() - joules - gpu.idle_w * (time.perf_counter() - start)
            row |= {
                "gpu_batch": 16,
                "gpu_latency_ms": seconds * 1e3,
                "gpu_uj_per_inference": max(joules, 0) / (calls + 5) / 16 * 1e6,
            }
        rows.append(row)
    return rows


# ------------------------------------------------------------------ everything


def _job(item: tuple) -> tuple[tuple, list[dict], float]:
    torch.set_num_threads(1)
    start = time.perf_counter()
    kind, task, level, method, count = item
    if kind == "camera":
        rows = run_images(level, count)
    elif kind == "control":
        rows = run_control(task, level, method, count)
    else:
        rows = run_estimators(task, level, count)
    return item, rows, time.perf_counter() - start


def run(
    out: str | Path,
    tasks=None,
    levels=None,
    spacecraft: int = 32,
    images: int = 256,
    jobs: int = 8,
    cost: bool = True,
    say: Callable[[str], None] = print,
) -> dict:
    """Run the benchmark and write ``results.json`` and ``report.md`` to ``out``."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    start, items = time.perf_counter(), []
    for name in tasks or TASKS:
        for level in levels or LEVELS:
            t = TASKS[name]
            if t.kind == "control":
                # Control flights are long, so fly half as many.
                n = max(1, spacecraft // 2)
                items += [("control", name, level, m, n) for m in controllers(name)]
            else:
                items.append(
                    (t.kind, name, level, "", images if t.kind == "camera" else spacecraft)
                )
    rows: list[dict] = []
    # The cost is measured first, while this program leaves the machine alone.
    costs = run_cost() if cost else []
    order = {item: i for i, item in enumerate(items)}
    items.sort(key=lambda i: -TASKS[i[1]].seconds)  # the longest first
    done, crashed = [], []
    with ProcessPoolExecutor(jobs) as pool:
        waiting = {pool.submit(_job, i): i for i in items}
        for future in as_completed(waiting):
            if error := future.exception():
                # One broken case must not cost the others, but it must not go unnoticed.
                name = " ".join(str(x) for x in waiting[future][1:4]).strip()
                crashed.append(f"{name}: {type(error).__name__}: {error}")
                say(f"CRASHED  {crashed[-1]}")
                continue
            item, result, took = future.result()
            done.append((order[item], result))
            say(f"{len(done)}/{len(items)}  {item[1]} {item[2]} {item[3]}  {took:.0f} s")
    for _, result in sorted(done, key=lambda d: d[0]):
        rows += result
    data = {
        "first_seed": FIRST_SEED,
        "spacecraft": spacecraft,
        "images": images,
        "took_s": round(time.perf_counter() - start),
        "results": rows,
        "crashed": crashed,
        "cost": costs,
    }
    (out / "results.json").write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    (out / "report.md").write_text(report(data), encoding="utf-8")
    return data


def _show(x) -> str:
    if x is None or (isinstance(x, float) and not math.isfinite(x)):
        return "–"
    if isinstance(x, (int, str)):
        return f"{x:,}" if isinstance(x, int) else x
    return f"{x:,.0f}" if abs(x) >= 100 else f"{x:.3g}"


def _table(rows: list[dict], columns: dict[str, str]) -> str:
    share = {"available", "within_1_deg", "failure_rate", "confidently_wrong", "settled"}
    share |= {"recovered", "in_3_sigma", "spike_rate"}
    lines = ["| " + " | ".join(columns.values()) + " |", "|" + "---|" * len(columns)]
    for r in rows:
        cells = [
            f"{100 * r[k]:.0f}%" if k in share and r.get(k) is not None else _show(r.get(k))
            for k in columns
        ]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def report(data: dict) -> str:
    """The tables as Markdown."""
    rows, parts = data["results"], ["# Benchmark results\n"]
    parts.append(
        f"Made by `satgym bench` in {data['took_s']} s. Each estimator case flies "
        f"{data['spacecraft']} spacecraft, control cases half as many. Seeds start at "
        f"{data['first_seed']}. Errors count only while the method calls itself valid, so read "
        "them together with *available*.\n\n"
        "*Under 1° for good* counts from the moment the sensors fail or recover, or from the start "
        "where none do. *Largest after arriving* counts from when the error first drops below 2° "
        "(0.5°/s for detumble), so a value equal to that limit means no overshoot.\n"
    )
    if data.get("crashed"):
        parts.append("**These cases crashed and are missing below:**\n")
        parts.append("\n".join(f"- {x}" for x in data["crashed"]) + "\n")
    first = {"level": "Level", "method": "Method"}
    estimate = first | {
        "mean_deg": "Mean °",
        "median_deg": "Median °",
        "p95_deg": "95% °",
        "max_deg": "Max °",
        "available": "Available",
        "within_1_deg": "Within 1°",
        "failure_rate": "Failed",
        "confidently_wrong": "Sure but wrong",
    }
    for name, t in TASKS.items():
        mine = [r for r in rows if r["task"] == name]
        if not mine:
            continue
        parts.append(f"## {name.replace('_', ' ').capitalize()}\n\n{t.about.capitalize()}.\n")
        columns = estimate
        if t.kind == "determination":
            columns = estimate | {"in_3_sigma": "Inside 3σ"}
            columns |= {"recovery_s": "Under 1° for good after s", "recovered": "Got there"}
        elif t.kind == "control":
            unit, sign = ("deg_s", "°/s") if name == "detumble" else ("deg", "°")
            columns = first | {
                f"mean_{unit}": f"Mean {sign}",
                f"median_{unit}": f"Median {sign}",
                f"p95_{unit}": f"95% {sign}",
                f"max_{unit}": f"Max {sign}",
                "settling_s": "Settling s",
                f"overshoot_{unit}": f"Largest after arriving {sign}",
                "energy_j": "Energy J",
                "failure_rate": "Not settled",
            }
        parts.append(_table(mine, columns))
    general = generalization(rows)
    if general:
        parts.append(
            "## Generalization\n\nHow many times larger the 95% error is than at the nominal "
            "level. Held-out conditions were never trained on.\n"
        )
        columns = {"task": "Task", "method": "Method"}
        parts.append(_table(general, columns | {x: x.replace("_", " ") for x in LEVELS[1:]}))
    if data["cost"]:
        parts.append(
            "## Cost\n\nOne spacecraft or image at a time on one CPU core, and batches on the "
            "GPU. GPU energy is for the whole card with its idle draw taken off, so another "
            "program using the card adds noise.\n"
        )
        parts.append(
            _table(
                data["cost"],
                {
                    "method": "Method",
                    "latency_ms": "Latency ms",
                    "update_hz": "Updates/s",
                    "parameters": "Parameters",
                    "storage_kb": "Storage kB",
                    "state_kb": "Memory kB",
                    "gpu_batch": "GPU batch",
                    "gpu_latency_ms": "GPU ms",
                    "gpu_uj_per_inference": "GPU µJ each",
                    "spike_rate": "Spike rate",
                },
            )
        )
    return "\n".join(parts)


def generalization(rows: list[dict]) -> list[dict]:
    out = []
    for task in TASKS:
        for method in dict.fromkeys(r["method"] for r in rows if r["task"] == task):
            each = {r["level"]: r for r in rows if r["task"] == task and r["method"] == method}
            key = "p95_deg_s" if task == "detumble" else "p95_deg"
            base = each.get("nominal", {}).get(key)
            if not base or not math.isfinite(base):
                continue
            row = {"task": task.replace("_", " "), "method": method}
            row |= {x: each[x][key] / base for x in LEVELS[1:] if x in each}
            out.append(row)
    return out
