"""Every estimator by name, for the benchmark and the app."""

from __future__ import annotations

import functools
import os
from collections.abc import Callable
from pathlib import Path

from cubesat_adcs.algorithms.base import Estimator
from cubesat_adcs.algorithms.design import Design, Mission
from cubesat_adcs.algorithms.determination import MEKF, FreeBodyMEKF, SingleFrame

CELLS = ("mlp", "gru", "transformer", "spiking")
# Whole systems for BrainChip AKD1500 chips. Each has a folder with its star picker, star namer and
# estimator, which hold fewer than 1.5 million weights for every chip.
SYSTEMS = {"one_chip": "Spiking, one AKD1500", "two_chips": "Spiking, two AKD1500s"}
ESTIMATOR = "estimator.pt"
TITLES = {
    **SYSTEMS,
    "triad": "TRIAD",
    "quest": "QUEST",
    "mekf": "Kalman filter",
    "fusion_mlp": "Learned, no memory",
    "fusion_gru": "Learned, recurrent",
    "fusion_transformer": "Learned, transformer",
    "fusion_spiking": "Learned, spiking",
    "catalog": "Star catalogue",
    "cnn": "Star CNN",
    "catalog_loose": "Star catalogue, loosened",
    "star_snn": "Star SNN, one network",
    "star_spiking": "Spiking star tracker",
    "mekf_spiking": "Kalman filter with spiking star tracker",
    "mekf_free": "Fair Kalman filter, star catalogue",
    "robust_if": "Fault-tolerant, integrate-and-fire",
    "robust_spiking": "Fault-tolerant, leaky spiking",
    "robust_gru": "Fault-tolerant, recurrent",
    "robust_mlp": "Fault-tolerant, no memory",
    "bdot": "B-dot",
}


def models_dir() -> Path:
    """Trained weights: those in ``$CUBESAT_ADCS_MODELS``, or those that ship with the package."""
    given = os.environ.get("CUBESAT_ADCS_MODELS")
    return Path(given) if given else Path(__file__).parents[1] / "models"


@functools.lru_cache
def _trained_rate(path: Path, changed: float) -> float:
    """Control rate in Hz that a learned filter was trained for."""
    import torch

    return 1 / torch.load(path, map_location="cpu", weights_only=True)["settings"]["dt"]


def has_spiking_tracker() -> bool:
    return all((models_dir() / f).exists() for f in ("star_picker.pt", "star_namer.pt"))


def _spiking_trackers(mission: Mission, device, folder: Path | None = None) -> dict:
    """Spiking networks that turn star camera images into attitudes, for each camera."""
    from cubesat_adcs.algorithms.neural.star_training import spiking_star_tracker

    cameras = mission.cameras.items()
    return {k: spiking_star_tracker(folder or models_dir(), c, device) for k, c in cameras}


def _spiking_mekf(design: Design, mission: Mission, device="cpu") -> Estimator:
    """The Kalman filter, with spiking networks to turn star camera images into attitudes."""
    return MEKF(design, mission, device, _spiking_trackers(mission, device))


@functools.lru_cache
def _made_for(path: Path, changed: float) -> tuple[list[int], float]:
    """The kinds of direction sensors and the seconds per decision of a fault-tolerant estimator."""
    import torch

    settings = torch.load(path, map_location="cpu", weights_only=True)["settings"]
    return settings["kinds"], settings["dt"]


def _robust(path: Path) -> Callable[[Design, Mission], Estimator]:
    """With the star tracker from the same folder."""

    def make(design: Design, mission: Mission, device="cpu") -> Estimator:
        from cubesat_adcs.algorithms.neural.estimator import RobustEstimator
        from cubesat_adcs.algorithms.neural.robust_training import load_estimator

        net, eyes = load_estimator(path, device), _spiking_trackers(mission, device, path.parent)
        return RobustEstimator(design, mission, net, device, eyes)

    return make


def _robust_ones(design: Design) -> dict[str, Callable]:
    """The fault-tolerant estimators trained for this set of sensors, spiking first."""
    from cubesat_adcs.algorithms.neural.estimator import DECISIONS_HZ, sensor_kinds

    dt = max(1, round(design.control_hz / DECISIONS_HZ)) / design.control_hz
    out = {}
    files = {k: models_dir() / k / ESTIMATOR for k in SYSTEMS}
    files |= {
        f"robust_{c}": models_dir() / f"estimator_{c}.pt" for c in ("if", "spiking", "gru", "mlp")
    }
    for name, path in files.items():
        if path.exists():
            kinds, trained = _made_for(path, path.stat().st_mtime)
            if kinds == list(sensor_kinds(design).values()) and abs(trained - dt) < 1e-6:
                out[name] = _robust(path)
    # Knows the same physics as they do, so it is the one to compare them with.
    fair = functools.partial(FreeBodyMEKF, star_floor=FreeBodyMEKF.CATALOG_FLOOR)
    return out | {"mekf_free": fair} if out else out


def _learned(path: Path) -> Callable[[Design, Mission], Estimator]:
    def make(design: Design, mission: Mission) -> Estimator:
        from cubesat_adcs.algorithms.neural.fusion import NeuralFusion
        from cubesat_adcs.algorithms.neural.training import load_fusion

        return NeuralFusion(design, mission, load_fusion(path))

    return make


def estimators(design: Design) -> dict[str, Callable[[Design, Mission], Estimator]]:
    """Those that suit a spacecraft's sensors, as functions of its design and mission.

    Learned filters need trained weights, and the same sensors and control rate as in training.
    """
    has = {s.type for s in design.sensors.values()}
    if "gyroscope" not in has:
        return {}
    sun = has & {"fine_sun_sensor", "coarse_sun_sensors"}
    out: dict[str, Callable] = {}
    if len(has & {"magnetometer", "horizon_sensor"}) + bool(sun) >= 2:
        out["triad"] = lambda d, m: SingleFrame(d, m, "triad")
        out["quest"] = lambda d, m: SingleFrame(d, m, "quest")
    out["mekf"] = MEKF
    if "star_camera" in has and has_spiking_tracker():
        out["mekf_spiking"] = _spiking_mekf
        out |= _robust_ones(design)
    every = {"fine_sun_sensor", "coarse_sun_sensors", "horizon_sensor", "magnetometer"}
    if every | {"star_tracker"} <= has:
        found = {
            p.stem: p
            for p in sorted(models_dir().glob("fusion_*.pt"))
            if abs(_trained_rate(p, p.stat().st_mtime) / design.control_hz - 1) < 0.01
        }
        usual = [f"fusion_{c}" for c in CELLS]
        for name in [*(n for n in usual if n in found), *(n for n in found if n not in usual)]:
            out[name] = _learned(found[name])
    return out
