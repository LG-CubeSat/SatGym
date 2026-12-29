"""Every estimator by name, for the benchmark and the app."""

from __future__ import annotations

import functools
import os
from collections.abc import Callable
from pathlib import Path

from cubesat_adcs.algorithms.base import Estimator
from cubesat_adcs.algorithms.design import Design, Mission
from cubesat_adcs.algorithms.determination import MEKF, SingleFrame

CELLS = ("mlp", "gru", "transformer", "spiking")
TITLES = {
    "triad": "TRIAD",
    "quest": "QUEST",
    "mekf": "Kalman filter",
    "fusion_mlp": "Learned, no memory",
    "fusion_gru": "Learned, recurrent",
    "fusion_transformer": "Learned, transformer",
    "fusion_spiking": "Learned, spiking",
    "catalog": "Star catalogue",
    "cnn": "Star CNN",
    "star_snn": "Star SNN",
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
