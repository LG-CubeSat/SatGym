"""What the people who write flight software know about a spacecraft.

They know where each sensor is meant to point and how large its errors usually are. They do not
know the actual bias or misalignment of the unit that flies. ``Design`` therefore describes a
scenario template as a whole: it draws many spacecraft and keeps nominal values and typical (rms)
errors. Algorithms take a ``Design`` and a ``Mission``, never a scenario.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime

import numpy as np
import torch
from torch import Tensor

from satgym.config import ScenarioTemplate
from satgym.config.schema import Magnetorquers, Scenario

ARCSEC = math.pi / 180 / 3600
VECTOR = ("gyroscope", "accelerometer", "magnetometer")


@dataclass(frozen=True)
class SensorDesign:
    type: str
    rate_hz: float
    latency_s: float
    C_SB: np.ndarray  # nominal
    noise: np.ndarray  # one sigma per axis, in the sensor's unit; rad for directions and attitudes
    bias: float = 0.0  # typical size on each axis, same unit; rad for directions
    walk: float = 0.0  # unit per sqrt(s)
    scale: float = 0.0  # typical fraction
    shear: float = 0.0  # typical cross-axis error, a fraction
    tilt: float = 0.0  # typical misalignment on each axis, rad
    position_m: np.ndarray = field(default_factory=lambda: np.zeros(3))
    config: object = None  # nominal settings, for lens geometry and the like


@dataclass(frozen=True)
class Design:
    sensors: dict[str, SensorDesign]
    control_hz: float
    dynamics_hz: float
    inertia: np.ndarray  # [3, 3], kg m^2
    coil_axes: np.ndarray  # [coils, 3]
    coil_limit: float
    coil_drive: str
    coil_positions_m: np.ndarray | None
    wheel_axes: np.ndarray  # [wheels, 3]
    wheel_torque: float
    wheel_inertia: float
    wheel_speed: float  # rad/s, the most
    thrusters: int
    coils: Magnetorquers | None = None  # as designed

    @classmethod
    def from_template(cls, template: ScenarioTemplate, samples: int = 64) -> Design:
        crew = [template.sample(10**6 + i).spacecraft for i in range(samples)]
        timing = template.sample(10**6).timing
        first = crew[0]
        sensors = {name: _sensor([c.sensors[name] for c in crew]) for name in first.sensors}
        a = first.actuators
        coils, wheels = a.magnetorquers, a.wheels
        return cls(
            sensors=sensors,
            control_hz=timing.control_hz,
            dynamics_hz=timing.dynamics_hz,
            inertia=np.mean([c.inertia() for c in crew], 0),
            coil_axes=coils.nominal_axes() if coils else np.zeros((0, 3)),
            coil_limit=min(c.actuators.magnetorquers.max_dipole for c in crew) if coils else 0.0,
            coil_drive=coils.drive if coils else "proportional",
            coil_positions_m=np.array(coils.positions_m) if coils and coils.positions_m else None,
            wheel_axes=wheels.nominal_axes() if wheels else np.zeros((0, 3)),
            wheel_torque=wheels.max_torque_nm if wheels else 0.0,
            wheel_inertia=wheels.inertia_kg_m2 if wheels else 0.0,
            wheel_speed=wheels.max_speed_rpm * 2 * math.pi / 60 if wheels else 0.0,
            thrusters=a.thrusters.count if a.thrusters else 0,
            coils=coils,
        )

    @property
    def command_width(self) -> int:
        return len(self.coil_axes) + len(self.wheel_axes) + self.thrusters

    def named(self, kind: str) -> str | None:
        """The first sensor of a type."""
        return next((n for n, s in self.sensors.items() if s.type == kind), None)

    def coil_field(self, name: str) -> np.ndarray:
        """Field at a magnetometer per unit coil dipole [3, coils], body axes, nominal geometry."""
        if self.coils is None:
            return np.zeros((3, 0))
        s = self.sensors[name]
        return s.config.torquer_coupling * self.coils.field_at(s.position_m, true=False)

    def coil_dipole(self, command: Tensor) -> Tensor:
        """The dipoles [..., coils] that the driver makes of a command [..., width]: nothing inside
        its dead band, full strength if it only switches, and never more than the coils can."""
        u = command[..., : len(self.coil_axes)].double()
        if self.coils is None:
            return u
        u = torch.where(u.abs() <= self.coils.deadband, 0.0, u)
        if self.coil_drive == "on_off":
            return u.sign() * self.coil_limit
        return u.clamp(-self.coil_limit, self.coil_limit)


def _rms(values) -> float:
    return float(np.sqrt(np.mean(np.square(np.asarray(values, float)))))


def _sensor(configs: list) -> SensorDesign:
    c = configs[0]
    common = {
        "type": c.type,
        "rate_hz": c.rate_hz,
        "latency_s": c.latency_s,
        "C_SB": c.mounting.nominal_dcm(),
        "tilt": math.radians(_rms([x.mounting.misalignment_deg for x in configs])),
        "position_m": np.array(c.mounting.position_m),
        "config": c,
    }
    if c.type in VECTOR:
        e = [x.errors for x in configs]
        noise = math.sqrt(
            _rms([x.noise_density for x in e]) ** 2 * c.rate_hz
            + _rms([x.noise_std for x in e]) ** 2
            + _rms([x.resolution for x in e]) ** 2 / 12
        )
        return SensorDesign(
            **common,
            noise=np.full(3, noise),
            bias=_rms([x.bias for x in e]),
            walk=_rms([x.bias_walk for x in e]),
            scale=_rms([x.scale_error for x in e]),
            shear=_rms([x.cross_axis for x in e]),
        )
    if c.type in ("fine_sun_sensor", "horizon_sensor"):
        return SensorDesign(
            **common,
            noise=np.full(3, math.radians(_rms([x.noise_deg for x in configs]))),
            bias=math.radians(_rms([x.bias_deg for x in configs])),
        )
    if c.type == "star_tracker":
        cross = _rms([x.cross_noise_arcsec for x in configs]) * ARCSEC
        roll = _rms([x.roll_noise_arcsec for x in configs]) * ARCSEC
        return SensorDesign(**common, noise=np.array([cross, cross, roll]))
    if c.type == "coarse_sun_sensors":
        return SensorDesign(**common, noise=np.full(3, _rms([x.noise_std for x in configs])))
    if c.type == "star_camera":  # what a tracker reports for its images, before any fault
        pixel = 1 / c.focal_px
        return SensorDesign(**common, noise=np.array([0.05, 0.05, 0.4]) * pixel)
    return SensorDesign(**common, noise=np.zeros(3))


@dataclass(frozen=True)
class Mission:
    """What ground control uploads: the clock, an orbit with a realistic error, and the lens of
    each star camera as calibrated before launch. How the camera sits on the body stays unknown."""

    epochs: list[datetime]
    position: Tensor  # [N, 3], m, J2000 at the start
    velocity: Tensor  # [N, 3], m/s
    cameras: dict[str, list] = field(default_factory=dict)  # settings, one per spacecraft

    @classmethod
    def from_scenarios(
        cls, scenarios: Sequence[Scenario], error_m: float = 1000.0, device="cpu"
    ) -> Mission:
        """``error_m`` is one sigma on each axis, about that of a fresh TLE."""
        from satgym.physics.spacecraft_sim import initial_state

        rows = []
        for s in scenarios:
            r, v = initial_state(s, 3.986004415e14)
            draw = np.random.default_rng([s.seed, 0x0B17]).normal(size=(2, 3))
            rows.append([r + error_m * draw[0], v + 1.1e-3 * error_m * draw[1]])
        x = torch.tensor(np.array(rows), dtype=torch.float64, device=device)
        cameras = {
            name: [s.spacecraft.sensors[name] for s in scenarios]
            for name, c in scenarios[0].spacecraft.sensors.items()
            if c.type == "star_camera"
        }
        return cls([s.epoch for s in scenarios], x[:, 0], x[:, 1], cameras)
