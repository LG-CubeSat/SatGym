"""CubeSats described by a few parameters, with everything else estimated.

A CubeSat file holds what is known, in the units of a datasheet::

    about: Our 6U, before the parts are chosen
    form: 6U
    coils: {max_dipole_a_m2: 0.5}
    sensors:
      star_tracker: {noise_arcsec: 8}
      horizon: false          # not fitted

A missing value is worked out from the ones that are given: mass from size, inertia from both, coils
and wheels from the inertia they must turn. The body needs a starting point, so at least one of
``form``, ``size_mm``, ``mass_kg`` and ``inertia_kg_m2`` is required. Every estimate is listed with
its reason in :attr:`CubeSat.why`, and marked as provisional in the scenario.

Files are looked for in ``cubesats/`` (or ``$CUBESAT_ADCS_CUBESATS``), then among those that ship
with the package. A scenario names one with ``cubesat: demo``.
"""

from __future__ import annotations

import copy
import math
import os
import re
from dataclasses import dataclass, field
from importlib.resources import files
from pathlib import Path
from typing import Annotated, Any, Literal

import numpy as np
import yaml
from pydantic import Field, ValidationError, field_validator

from cubesat_adcs.config.base import Model, NonNegative, Positive, Vec3

# Outer size in mm and units of volume. Sizes follow the CubeSat Design Specification.
FORMS: dict[str, tuple[tuple[float, float, float], float]] = {
    "1U": ((100, 100, 113.5), 1),
    "1.5U": ((100, 100, 170.2), 1.5),
    "2U": ((100, 100, 227), 2),
    "3U": ((100, 100, 340.5), 3),
    "6U": ((226.3, 100, 366), 6),
    "12U": ((226.3, 226.3, 366), 12),
    "16U": ((226.3, 226.3, 454), 16),
}
KG_PER_UNIT = 4 / 3  # typical of craft that have flown
MOST_KG_PER_UNIT = 2.0  # the specification's limit
FIELD_T = 3e-5  # the Earth's field in low orbit, on the weak side
NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,39}")

Rate = Annotated[float, Field(gt=0, le=100)]
Angle = Annotated[float, Field(gt=0, le=90)]


# ---------------------------------------------------------------- what a person may enter


class Coils(Model):
    max_dipole_a_m2: Positive | None = None
    drive: Literal["proportional", "on_off"] | None = None
    power_w: Positive | None = None


class Wheels(Model):
    count: Literal[3, 4] | None = None
    momentum_mnms: Positive | None = None  # each, at full speed
    torque_mnm: Positive | None = None
    max_rpm: Positive | None = None


class Part(Model):
    rate_hz: Rate | None = None


class Gyro(Part):
    noise_deg_s_rthz: Positive | None = None
    bias_deg_s: NonNegative | None = None


class Accel(Part):
    noise_mm_s2_rthz: Positive | None = None


class Mag(Part):
    noise_nt: Positive | None = None
    bias_nt: NonNegative | None = None
    position_mm: Vec3 | None = None


class CoarseSun(Part):
    noise_percent: Positive | None = None


class FineSun(Part):
    noise_deg: Positive | None = None
    half_angle_deg: Angle | None = None
    boresight: Vec3 | None = None


class Horizon(Part):
    noise_deg: Positive | None = None
    boresight: Vec3 | None = None


class Tracker(Part):
    noise_arcsec: Positive | None = None
    boresight: Vec3 | None = None


class Gps(Part):
    noise_m: Positive | None = None


class Sensors(Model):
    """``true`` or a mapping: fitted. ``false``: not fitted. Left out: decided for you."""

    gyro: Gyro | bool | None = None
    accel: Accel | bool | None = None
    mag: Mag | bool | None = None
    css: CoarseSun | bool | None = None
    fss: FineSun | bool | None = None
    horizon: Horizon | bool | None = None
    star_tracker: Tracker | bool | None = None
    gnss: Gps | bool | None = None


class Parameters(Model):
    about: str = ""
    form: Literal["1U", "1.5U", "2U", "3U", "6U", "12U", "16U"] | None = None
    size_mm: Annotated[list[Positive], Field(min_length=3, max_length=3)] | None = None
    mass_kg: Positive | None = None
    center_of_mass_mm: Vec3 | None = None
    inertia_kg_m2: Annotated[list[Positive], Field(min_length=3, max_length=3)] | None = None
    residual_dipole_a_m2: NonNegative | None = None  # on each axis
    control_hz: Literal[1, 2, 5, 10, 20, 25, 50, 100] | None = None
    coils: Coils | bool | None = None
    wheels: Wheels | bool | None = None
    sensors: Sensors = Sensors()
    # Anything else from the full scenario format, merged over the "spacecraft" part at the end.
    advanced: dict[str, Any] = {}

    @field_validator("sensors", mode="before")
    @classmethod
    def _none(cls, v):
        return {} if v is None else v


SENSORS = tuple(Sensors.model_fields)

# Path, label, unit, choices or None. The app draws its form from this.
FORM: dict[str, list[tuple[str, str, str, list | None]]] = {
    "Body": [
        ("form", "Form factor", "", list(FORMS)),
        ("size_mm", "Size x, y, z", "mm", None),
        ("mass_kg", "Mass", "kg", None),
        ("center_of_mass_mm", "Centre of mass x, y, z", "mm", None),
        ("inertia_kg_m2", "Inertia x, y, z", "kg m²", None),
        ("residual_dipole_a_m2", "Stray magnetism", "A m²", None),
        ("control_hz", "Control rate", "Hz", [1, 2, 5, 10, 20, 25, 50, 100]),
    ],
    "Magnetic coils": [
        ("coils", "Fitted", "", None),
        ("coils.max_dipole_a_m2", "Strength", "A m²", None),
        ("coils.drive", "Drive", "", ["proportional", "on_off"]),
        ("coils.power_w", "Power, each", "W", None),
    ],
    "Reaction wheels": [
        ("wheels", "Fitted", "", None),
        ("wheels.count", "Number", "", [3, 4]),
        ("wheels.momentum_mnms", "Momentum, each", "mN m s", None),
        ("wheels.torque_mnm", "Torque, each", "mN m", None),
        ("wheels.max_rpm", "Top speed", "rpm", None),
    ],
    "Gyro": [
        ("sensors.gyro", "Fitted", "", None),
        ("sensors.gyro.noise_deg_s_rthz", "Noise", "°/s/√Hz", None),
        ("sensors.gyro.bias_deg_s", "Offset", "°/s", None),
        ("sensors.gyro.rate_hz", "Rate", "Hz", None),
    ],
    "Accelerometer": [
        ("sensors.accel", "Fitted", "", None),
        ("sensors.accel.noise_mm_s2_rthz", "Noise", "mm/s²/√Hz", None),
        ("sensors.accel.rate_hz", "Rate", "Hz", None),
    ],
    "Magnetometer": [
        ("sensors.mag", "Fitted", "", None),
        ("sensors.mag.noise_nt", "Noise", "nT", None),
        ("sensors.mag.bias_nt", "Offset", "nT", None),
        ("sensors.mag.position_mm", "Position x, y, z", "mm", None),
        ("sensors.mag.rate_hz", "Rate", "Hz", None),
    ],
    "Coarse Sun sensors": [
        ("sensors.css", "Fitted", "", None),
        ("sensors.css.noise_percent", "Noise", "%", None),
        ("sensors.css.rate_hz", "Rate", "Hz", None),
    ],
    "Fine Sun sensor": [
        ("sensors.fss", "Fitted", "", None),
        ("sensors.fss.noise_deg", "Noise", "°", None),
        ("sensors.fss.half_angle_deg", "Half field of view", "°", None),
        ("sensors.fss.boresight", "Looks along x, y, z", "", None),
        ("sensors.fss.rate_hz", "Rate", "Hz", None),
    ],
    "Horizon sensor": [
        ("sensors.horizon", "Fitted", "", None),
        ("sensors.horizon.noise_deg", "Noise", "°", None),
        ("sensors.horizon.boresight", "Looks along x, y, z", "", None),
        ("sensors.horizon.rate_hz", "Rate", "Hz", None),
    ],
    "Star tracker": [
        ("sensors.star_tracker", "Fitted", "", None),
        ("sensors.star_tracker.noise_arcsec", "Noise across", "arcsec", None),
        ("sensors.star_tracker.boresight", "Looks along x, y, z", "", None),
        ("sensors.star_tracker.rate_hz", "Rate", "Hz", None),
    ],
    "GNSS receiver": [
        ("sensors.gnss", "Fitted", "", None),
        ("sensors.gnss.noise_m", "Position noise", "m", None),
        ("sensors.gnss.rate_hz", "Rate", "Hz", None),
    ],
}


# ---------------------------------------------------------------- filling in the rest


@dataclass
class CubeSat:
    """A complete spacecraft. ``values`` holds every parameter by path, ``why`` the reason for
    each one that was estimated, and ``tree`` the scenario it amounts to."""

    name: str
    about: str
    values: dict[str, Any]
    why: dict[str, str]
    warnings: list[str]
    tree: dict = field(repr=False, default_factory=dict)


class NotEnough(ValueError):
    """Too little is known to estimate the rest."""


def box_inertia(size_m, mass: float) -> np.ndarray:
    x, y, z = np.square(np.asarray(size_m, float))
    return mass / 12 * np.array([y + z, x + z, x + y])


def _round(x):
    """Three significant digits: an estimate deserves no more."""
    if isinstance(x, (list, tuple, np.ndarray)):
        return [_round(v) for v in x]
    return float(f"{float(x):.3g}")


def _units_text(form: str | None, size_mm) -> str:
    return form or " x ".join(f"{s:g}" for s in size_mm) + " mm"


class _Filler:
    def __init__(self, p: Parameters):
        self.p, self.values, self.why, self.warnings = p, {}, {}, []

    def take(self, path: str, given, estimate, reason: str):
        """The given value, or else the estimate with its reason."""
        if given is None:
            given = estimate() if callable(estimate) else estimate
            self.why[path] = reason
        self.values[path] = given
        return given

    # ------------------------------------------------------------ body

    def body(self) -> None:
        p = self.p
        size, mass, inertia, form = p.size_mm, p.mass_kg, p.inertia_kg_m2, p.form
        if form is None and size is None and mass is None and inertia is None:
            raise NotEnough(
                "Not enough to go on. Give at least one of: form factor, size, mass, inertia."
            )
        if size is None and form is None and mass is not None and inertia is not None:
            # A uniform box has x² = 6 (Iy + Iz - Ix) / m, and so on.
            i = np.array(inertia)
            square = 6 * (i.sum() - 2 * i) / mass
            if square.min() <= 0:
                raise ValueError("no box has this inertia: each value must be below the other two")
            size = self.take("size_mm", None, _round(1e3 * np.sqrt(square)), "from mass, inertia")
        if form is None and size is not None:
            close = [f for f, (s, _) in FORMS.items() if np.allclose(sorted(s), sorted(size), 0.05)]
            form = close[0] if close else None
            if form:
                self.take("form", None, form, "has this size")
        elif form is None and mass is not None:
            form = min(FORMS, key=lambda f: abs(math.log(mass / (KG_PER_UNIT * FORMS[f][1]))))
            self.take("form", None, form, f"nearest to {mass:g} kg at {KG_PER_UNIT:.2f} kg a unit")
        elif form is None:

            def off(f: str) -> float:
                usual = box_inertia(np.array(FORMS[f][0]) / 1e3, KG_PER_UNIT * FORMS[f][1])
                return float(np.abs(np.log(np.sort(inertia) / np.sort(usual))).sum())

            form = self.take("form", None, min(FORMS, key=off), "nearest to this inertia")
        else:
            self.values["form"] = form
        if "size_mm" not in self.values:
            standard = list(FORMS[form][0]) if form else None
            size = self.take("size_mm", size, standard, f"standard {form}")
        if form and p.form and p.size_mm:
            usual = np.array(sorted(FORMS[form][0]))
            if np.abs(np.sort(size) / usual - 1).max() > 0.25:
                self.warnings.append(f"The size given is not that of a {form}. The size is used.")
        size_m = np.array(size) / 1e3
        # A crate of standard size holds fewer units than its volume suggests, because of the rails.
        self.units = FORMS[form][1] if form else float(np.prod(size_m) / 1.135e-3)
        usual = KG_PER_UNIT * self.units
        guess, reason = usual, f"{KG_PER_UNIT:.2f} kg for each unit"
        if mass is None and inertia is not None:
            implied = 6 * sum(inertia) / float(np.square(size_m).sum())
            if 0.4 < implied / usual < 2.5:  # otherwise the inertia is not to be trusted
                guess, reason = implied, "from size, inertia"
        mass = self.take("mass_kg", mass, _round(guess), reason)
        if mass > 1.05 * MOST_KG_PER_UNIT * self.units:
            self.warnings.append(
                f"{mass:g} kg is a lot for {_units_text(form, size)}: "
                f"the CubeSat standard allows {MOST_KG_PER_UNIT * self.units:g} kg."
            )
        uniform = box_inertia(size_m, mass)
        inertia = self.take(
            "inertia_kg_m2", inertia, lambda: _round(uniform), "a uniform box of this size and mass"
        )
        ratio = np.array(inertia) / uniform
        if ratio.min() < 0.4 or ratio.max() > 2.5:
            self.warnings.append(
                "The inertia is far from that of a uniform box, "
                f"{', '.join(f'{x:.2g}' for x in uniform)} kg m². Check its unit."
            )
        self.take(
            "center_of_mass_mm",
            p.center_of_mass_mm,
            lambda: _round([2e-2 * size[0], -2e-2 * size[1], 2e-2 * size[2]]),
            "2% of each side off centre",
        )
        self.take(
            "residual_dipole_a_m2",
            p.residual_dipole_a_m2,
            lambda: _round(0.005 / 3 * self.units),
            "grows with size: 0.005 for a 3U",
        )
        self.take("control_hz", p.control_hz, 50, "usual here, and what learned filters need")
        self.most = float(max(inertia))
        self.half = size_m / 2

    # ------------------------------------------------------------ actuators

    def actuators(self) -> dict:
        p, out = self.p, {}
        fitted = self.take(
            "coils",
            None if p.coils is None else p.coils is not False,
            True,
            "nearly every CubeSat has them",
        )
        if fitted:
            c = p.coils if isinstance(p.coils, Coils) else Coils()
            power = c.power_w
            # Stop a tumble of 5 deg/s in ten minutes of pushing straight across a weak field.
            need = max(self.most * math.radians(5) / (600 * FIELD_T), 0.05)
            dipole = self.take(
                "coils.max_dipole_a_m2",
                c.max_dipole_a_m2,
                _round(power if power else need),
                "from their power, at 1 W for each A m²"
                if power
                else "enough torque to stop 5°/s in 10 min",
            )
            drive = self.take("coils.drive", c.drive, "proportional", "usual")
            power = self.take(
                "coils.power_w", power, lambda: _round(dipole), "1 W for each A m² of strength"
            )
            hx, hy, hz = self.half
            out["magnetorquers"] = {
                "axes": [[1, 0, 0], [0, 1, 0], [0, 0, 1]],
                "max_dipole": dipole,
                "drive": drive,
                "time_constant_s": 0.005,
                "power_w": power,
                "positions_m": [
                    [0, -0.6 * hy, -0.3 * hz],
                    [-0.6 * hx, 0, -0.3 * hz],
                    [0, 0, -0.5 * hz],
                ],
            }
        given = isinstance(p.wheels, Wheels)
        fitted = self.take(
            "wheels",
            None if p.wheels is None else p.wheels is not False,
            False,
            "only if you say so",
        )
        if fitted:
            w = p.wheels if given else Wheels()
            count = self.take("wheels.count", w.count, 4, "a pyramid, so that one may fail")
            if count == 4:
                axes = [[1, 1, 1], [-1, 1, 1], [-1, -1, 1], [1, -1, 1]]
                along = 4 / math.sqrt(3)  # wheels' worth of momentum along a body axis
            else:
                axes, along = [[1, 0, 0], [0, 1, 0], [0, 0, 1]], 1.0
            if w.momentum_mnms is None and w.torque_mnm is not None:
                guess, reason = 8 * w.torque_mnm, "8 s at the torque given"
            else:
                guess = 1e3 * self.most * math.radians(4) / along
                reason = "to turn the craft at 4°/s"
            momentum = self.take("wheels.momentum_mnms", w.momentum_mnms, _round(guess), reason)
            torque = self.take(
                "wheels.torque_mnm",
                w.torque_mnm,
                lambda: _round(momentum / 8),
                "to reach full speed in 8 s",
            )
            rpm = self.take("wheels.max_rpm", w.max_rpm, 6000.0, "usual for small wheels")
            speed = rpm * 2 * math.pi / 60
            turns = self.most and momentum * 1e-3 * along / self.most
            if turns < math.radians(0.3):
                self.warnings.append(
                    f"These wheels can turn the craft at only {math.degrees(turns):.2g}°/s."
                )
            out["wheels"] = {
                "axes": axes,
                "inertia_kg_m2": momentum * 1e-3 / speed,
                "max_torque_nm": torque * 1e-3,
                "max_speed_rpm": rpm,
                "coulomb_friction_nm": 2e-3 * torque * 1e-3,
                "viscous_friction_nm_s": 6e-4 * torque * 1e-3 / speed,
            }
        if not out:
            self.warnings.append("Without coils or wheels nothing can steer this craft.")
        return out

    # ------------------------------------------------------------ sensors

    def sensors(self, wheels: bool) -> dict:
        usual = {"gyro", "accel", "mag", "css"} | ({"fss", "star_tracker"} if wheels else set())
        out = {}
        for name in SENSORS:
            given = getattr(self.p.sensors, name)
            path = f"sensors.{name}"
            if name in usual:
                reason = "wheels are for fine pointing" if name in ("fss", "star_tracker") else ""
                reason = reason or "nearly every CubeSat has one"
            else:
                reason = "only if you say so"
            fitted = self.take(
                path, None if given is None else given is not False, name in usual, reason
            )
            if fitted:
                part = given if isinstance(given, Part) else None
                out[name] = self._sensor(name, path, part)
        return out

    def _sensor(self, name: str, path: str, part) -> dict:
        tree = copy.deepcopy(_typical()[name])
        given = part.model_dump() if part else {}
        rate = self.take(
            f"{path}.rate_hz", given.get("rate_hz"), float(tree["rate_hz"]), "typical part"
        )
        tree["rate_hz"] = rate
        if "boresight" in type(part or _PARTS[name]()).model_fields:
            typical = tree["mounting"]["boresight"]
            tree["mounting"]["boresight"] = self.take(
                f"{path}.boresight", given.get("boresight"), typical, "usual place"
            )
        if name == "fss":
            tree["half_angle_deg"] = self.take(
                f"{path}.half_angle_deg", given.get("half_angle_deg"), 60.0, "typical part"
            )
        if name == "mag":
            here = self.take(
                f"{path}.position_mm",
                given.get("position_mm"),
                lambda: _round(self.half * [600, 600, 700]),
                "at the far end from the coils",
            )
            tree["mounting"]["position_m"] = [x / 1e3 for x in here]
        # A part that is better or worse than typical in one way usually is in the others too.
        knobs = _KNOBS[name]
        factors = [given[k] / typical for k, (typical, _) in knobs.items() if given.get(k)]
        grade = math.exp(np.mean(np.log(factors))) if factors else 1.0
        reason = "typical part" if not factors else f"scaled by {grade:.2g}, like its other errors"
        used = {}
        for key, (typical, _) in knobs.items():
            value = self.take(f"{path}.{key}", given.get(key), _round(typical * grade), reason)
            used[key] = value / typical
        for key, (_, targets) in knobs.items():
            for target in targets:
                _scale(tree, target, used[key])
        for target in _OTHERS.get(name, ()):
            _scale(tree, target, grade)
        return tree


# What each number a person can give stands for in the typical part, and its typical value.
_DEG = math.degrees(1)
_KNOBS: dict[str, dict[str, tuple[float, tuple[str, ...]]]] = {
    "gyro": {
        "noise_deg_s_rthz": (1e-4 * _DEG, ("errors.noise_density",)),
        "bias_deg_s": (1e-3 * _DEG, ("errors.bias",)),
    },
    "accel": {"noise_mm_s2_rthz": (1.0, ("errors.noise_density",))},
    "mag": {"noise_nt": (50.0, ("errors.noise_std",)), "bias_nt": (500.0, ("errors.bias",))},
    "css": {"noise_percent": (1.0, ("noise_std",))},
    "fss": {"noise_deg": (0.1, ("noise_deg",))},
    "horizon": {"noise_deg": (0.2, ("noise_deg",))},
    "star_tracker": {"noise_arcsec": (10.0, ("cross_noise_arcsec", "roll_noise_arcsec"))},
    "gnss": {"noise_m": (5.0, ("position_noise_m", "velocity_noise_m_s"))},
}
# Errors that nobody is asked about. They follow the grade of the part.
_OTHERS: dict[str, tuple[str, ...]] = {
    "gyro": ("errors.bias_walk", "errors.scale_error"),
    "accel": ("errors.bias", "errors.scale_error"),
    "mag": ("errors.scale_error", "errors.cross_axis"),
    "css": ("gain_error",),
    "fss": ("bias_deg",),
    "horizon": ("bias_deg",),
}
_PARTS = {
    "gyro": Gyro, "accel": Accel, "mag": Mag, "css": CoarseSun, "fss": FineSun,
    "horizon": Horizon, "star_tracker": Tracker, "gnss": Gps,
}  # fmt: skip


def _typical() -> dict:
    """One of every sensor with typical errors, from the generic preset."""
    text = (files("cubesat_adcs") / "presets" / "sensors_generic.yaml").read_text("utf-8")
    parts = yaml.safe_load(text)["spacecraft"]["sensors"]
    parts["star_tracker"] |= {"cross_noise_arcsec": 10.0, "roll_noise_arcsec": 60.0}
    parts["gnss"] |= {"position_noise_m": 5.0, "velocity_noise_m_s": 0.05}
    return parts


def _scale(tree: dict, path: str, by: float) -> None:
    *parents, last = path.split(".")
    for key in parents:
        tree = tree[key]
    value = tree[last]
    tree[last] = value | {"std": value["std"] * by} if isinstance(value, dict) else value * by


# Where an estimate ends up in the scenario, to mark it there as provisional.
_PLACES = {
    "size_mm": "size_m",
    "center_of_mass_mm": "center_of_mass_m",
    "coils.max_dipole_a_m2": "actuators.magnetorquers.max_dipole",
    "wheels.momentum_mnms": "actuators.wheels.inertia_kg_m2",
    "wheels.torque_mnm": "actuators.wheels.max_torque_nm",
}


def complete(parameters: dict | Parameters, name: str = "cubesat") -> CubeSat:
    """Fill in everything that ``parameters`` leaves out."""
    from cubesat_adcs.config.loader import merge

    p = parameters
    if not isinstance(p, Parameters):
        p = Parameters.model_validate(p)
    fill = _Filler(p)
    fill.body()
    actuators = fill.actuators()
    sensors = fill.sensors("wheels" in actuators)
    v = fill.values
    provisional = []
    for path in fill.why:
        parts = path.split(".")
        if parts[0] == "sensors":  # one line for a sensor, not one for each of its numbers
            path = ".".join(parts[:2])
            if parts[1] not in sensors:
                continue
        elif path not in _PLACES and path not in (
            "mass_kg", "inertia_kg_m2", "residual_dipole_a_m2"
        ):  # fmt: skip
            continue
        provisional.append(_PLACES.get(path, path))
    craft = {
        "name": name,
        "provisional": list(dict.fromkeys(provisional)),
        "mass_kg": v["mass_kg"],
        "size_m": [x / 1e3 for x in v["size_mm"]],
        "center_of_mass_m": [x / 1e3 for x in v["center_of_mass_mm"]],
        "residual_dipole_a_m2": [v["residual_dipole_a_m2"]] * 3,
        "sensors": sensors,
        "actuators": actuators,
    }
    if "inertia_kg_m2" not in fill.why:  # an estimate follows a mass that a scenario may vary
        craft["inertia_kg_m2"] = v["inertia_kg_m2"]
    tree = {"timing": {"control_hz": v["control_hz"]}, "spacecraft": merge(craft, p.advanced)}
    return CubeSat(name, p.about, v, fill.why, fill.warnings, tree)


# ---------------------------------------------------------------- one value per line, for the app

PATHS = {path for rows in FORM.values() for path, *_ in rows}
FITTED = {"coils", "wheels", *(f"sensors.{name}" for name in SENSORS)}
VECTORS = {
    p for p in PATHS if p.rsplit(".")[-1] in
    ("size_mm", "center_of_mass_mm", "inertia_kg_m2", "position_mm", "boresight")
}  # fmt: skip


def flatten(parameters: dict) -> dict[str, Any]:
    """``{"coils": {"power_w": 1}}`` as ``{"coils": True, "coils.power_w": 1}``."""
    out: dict[str, Any] = {}

    def walk(tree: dict, prefix: str) -> None:
        for key, value in tree.items():
            path = prefix + key
            if path in FITTED:
                if value is not None:
                    out[path] = value is not False
                if isinstance(value, dict):
                    walk(value, f"{path}.")
            elif path == "sensors":
                walk(value or {}, "sensors.")
            elif value is not None:
                out[path] = value

    walk(parameters, "")
    return out


def unflatten(flat: dict[str, Any]) -> dict:
    """The opposite. Details of a part that is not fitted are dropped."""
    if unknown := set(flat) - PATHS - {"about", "advanced"}:
        raise ValueError(f"unknown parameters {sorted(unknown)}")
    out: dict[str, Any] = {}
    flat = {k: v for k, v in flat.items() if v is not None and v != ""}
    for path, value in flat.items():
        *parents, last = path.split(".")
        part = ".".join(parents)
        if path in FITTED or (part in FITTED and flat.get(part) is False):
            continue
        node = out
        for key in parents:
            node = node.setdefault(key, {})
        node[last] = value
    for path in FITTED & set(flat):
        *parents, last = path.split(".")
        node = out
        for key in parents:
            node = node.setdefault(key, {})
        if not flat[path]:
            node[last] = False
        else:
            node.setdefault(last, True)
    return out


def form() -> list[dict]:
    """The input fields, for a program that draws them."""

    def kind(path: str, choices) -> str:
        if path in FITTED:
            return "fitted"
        return "vector" if path in VECTORS else "choice" if choices else "number"

    return [
        {
            "title": title,
            "fields": [
                {"path": p, "label": label, "unit": u, "choices": c, "kind": kind(p, c)}
                for p, label, u, c in rows
            ],
        }
        for title, rows in FORM.items()
    ]


def explain(error: Exception) -> str:
    """What is wrong with some parameters, in words."""
    if not isinstance(error, ValidationError):
        return str(error)
    labels = {path: f"{group}, {label.lower()}" for group, rows in FORM.items()
              for path, label, *_ in rows}  # fmt: skip
    lines = []
    for e in error.errors():
        where = [str(x) for x in e["loc"] if isinstance(x, int) or not str(x)[0].isupper()]
        if where[-1:] == ["bool"]:  # the other way to write a part, which was not meant
            continue
        path = ".".join(x for x in where if not x.isdigit())
        lines.append(f"{labels.get(path, path)}: {e['msg'].removeprefix('Value error, ')}")
    return "\n".join(lines) or str(error)


# ---------------------------------------------------------------- files


def shipped_dir() -> Path:
    return Path(str(files("cubesat_adcs") / "cubesats"))


def own_dir() -> Path:
    return Path(os.environ.get("CUBESAT_ADCS_CUBESATS", "cubesats"))


def cubesats() -> dict[str, Path]:
    """Every CubeSat file by name. The demo comes first, and your own hide shipped ones."""
    found = {}
    for folder in (shipped_dir(), own_dir()):
        found |= {p.stem: p for p in sorted(folder.glob("*.yaml")) if NAME.fullmatch(p.stem)}
    return dict(sorted(found.items(), key=lambda kv: (kv[0] != "demo", kv[0])))


def read(name: str) -> dict:
    """The parameters in a CubeSat file, as written."""
    known = cubesats()
    if name not in known:
        raise FileNotFoundError(f"no CubeSat '{name}'; there are {', '.join(known)}")
    tree = yaml.safe_load(known[name].read_text(encoding="utf-8")) or {}
    if not isinstance(tree, dict):
        raise TypeError(f"{known[name]} must hold a YAML mapping")
    return tree


def load(ref: str | dict) -> CubeSat:
    """A CubeSat by name, or from its parameters."""
    if isinstance(ref, str):
        return complete(read(ref), ref)
    return complete(ref)


def save(name: str, parameters: dict, replace: bool = False) -> Path:
    """Check parameters and write them to your own folder. Estimates are not written."""
    if not NAME.fullmatch(name):
        raise ValueError("a name has lower-case letters, digits, - and _, and at most 40 of them")
    if (shipped_dir() / f"{name}.yaml").exists():
        raise ValueError(f"'{name}' ships with the simulator; choose another name")
    path = own_dir() / f"{name}.yaml"
    if path.exists() and not replace:
        raise FileExistsError(f"there already is a CubeSat called '{name}'")
    check(complete(parameters, name))
    path.parent.mkdir(parents=True, exist_ok=True)
    text = yaml.safe_dump(tidy(parameters), sort_keys=False, allow_unicode=True)
    path.write_text(text or "{}\n", encoding="utf-8", newline="\n")
    return path


def tidy(tree: dict) -> dict:
    """Without entries that say nothing."""
    out = {}
    for key, value in tree.items():
        value = tidy(value) if isinstance(value, dict) else value
        if value is not None and value != "" and value != {}:
            out[key] = value
    return out


def check(craft: CubeSat) -> None:
    """Raise if the full simulator would refuse this craft."""
    from cubesat_adcs.config.loader import ScenarioTemplate

    orbit = {"type": "keplerian", "altitude_km": 500, "inclination_deg": 51.6}
    try:
        ScenarioTemplate(craft.tree | {"epoch": "2026-01-01T00:00:00Z", "orbit": orbit}).sample()
    except ValidationError as e:
        raise ValueError("; ".join(x["msg"].removeprefix("Value error, ") for x in e.errors()))
