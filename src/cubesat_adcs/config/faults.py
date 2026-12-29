"""Faults that can be injected into sensors and actuators.

A fault has a ``type``, one or more ``targets`` and a ``severity`` from 0 to 1. Severity
multiplies the size of the effect, which is in the sensor's own units. ``SIZES`` holds the
default size for each kind of sensor, chosen as a severe but believable failure, so one fault
can target different sensors. Give ``size`` to set it yourself.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from pydantic import Field, model_validator

from cubesat_adcs.config.base import Fraction, Model, NonNegative, Positive

if TYPE_CHECKING:
    from cubesat_adcs.config.schema import Spacecraft

# Effect at severity 1, and which sensors each type applies to. Units: rad/s, m/s^2, T, fraction
# of sunlight, deg, m, deg and counts, in the order the sensors appear under "noise".
SIZES: dict[str, dict[str, float]] = {
    "noise": {  # extra random error on every sample, one sigma
        "gyroscope": 0.02,
        "accelerometer": 0.5,
        "magnetometer": 5e-6,
        "coarse_sun_sensors": 0.2,
        "fine_sun_sensor": 5.0,
        "horizon_sensor": 5.0,
        "gnss": 500.0,
        "star_tracker": 0.5,
        "star_camera": 200.0,
    },
    "bias": {  # constant offset in a random direction; a ramp makes it a drift
        "gyroscope": 0.05,
        "accelerometer": 1.0,
        "magnetometer": 2e-5,
        "coarse_sun_sensors": 0.3,
        "fine_sun_sensor": 5.0,
        "horizon_sensor": 5.0,
        "gnss": 5000.0,
        "star_tracker": 1.0,
        "star_camera": 500.0,
    },
    "quantization": {  # coarser steps
        "gyroscope": 0.05,
        "accelerometer": 1.0,
        "magnetometer": 1e-5,
        "coarse_sun_sensors": 0.25,
        "gnss": 1000.0,
        "star_camera": 256.0,
    },
    "scale": {  # calibration error, a fraction, with a random sign on each axis
        "gyroscope": 0.3,
        "accelerometer": 0.3,
        "magnetometer": 0.3,
        "coarse_sun_sensors": 0.3,
    },
    "misalignment": {  # the mounting turns by this many degrees about a random axis
        "gyroscope": 10.0,
        "accelerometer": 10.0,
        "magnetometer": 10.0,
        "coarse_sun_sensors": 10.0,
        "fine_sun_sensor": 10.0,
        "horizon_sensor": 10.0,
        "star_tracker": 10.0,
        "star_camera": 10.0,
    },
    # Fraction of light, or of actuator output, that is lost.
    "sensitivity": {"coarse_sun_sensors": 1.0, "star_camera": 1.0, "actuator": 1.0},
    "interference": {"magnetometer": 10.0},  # extra coil field, as a multiple of the normal one
}
_ANY = (*SIZES["noise"],)
# Severity is the chance that any one sample is affected.
SIZES |= {kind: dict.fromkeys(_ANY, 1.0) for kind in ("dropout", "corruption")}
# On whenever severity is above zero. An actuator that is frozen repeats its last command.
SIZES |= {kind: dict.fromkeys((*_ANY, "actuator"), 1.0) for kind in ("frozen", "failure")}
# Fraction of a detector's pixels that radiation has turned hot. They stay hot.
SIZES |= {"hot_pixels": {"star_camera": 0.01}}
FAULT_TYPES = tuple(SIZES)
ACTUATORS = ("magnetorquers", "wheels", "thrusters")

Quantity = Literal[
    "illumination",
    "body_rate_deg_s",
    "altitude_km",
    "latitude_deg",
    "longitude_deg",
    "sun_angle_deg",
    "moon_angle_deg",
    "nadir_angle_deg",
    "coil_dipole_a_m2",
]


class Condition(Model):
    """Something true of the spacecraft's actual state. Angles are from the target's boresight,
    or from body +z for an actuator."""

    quantity: Quantity
    above: float | None = None
    below: float | None = None

    @model_validator(mode="after")
    def _limits(self):
        if self.above is None and self.below is None:
            raise ValueError("give above, below or both")
        return self


class Intermittent(Model):
    """Switch on and off for times drawn from exponential distributions with these means."""

    on_s: Positive
    off_s: Positive


class Fault(Model):
    """One fault, which may affect several targets at once.

    Without ``when`` it runs from ``start_s`` for ``duration_s``, or for good. With conditions
    it is active only while all of them hold inside that window. ``latch`` instead starts it the
    first time they hold, after which ``duration_s`` counts from that moment.
    """

    type: Literal[
        "noise",
        "bias",
        "quantization",
        "scale",
        "misalignment",
        "sensitivity",
        "interference",
        "dropout",
        "corruption",
        "frozen",
        "failure",
        "hot_pixels",
    ]
    targets: list[str] = Field(min_length=1)
    severity: Fraction = 1.0
    size: Positive | None = None
    start_s: NonNegative = 0.0
    duration_s: Positive | None = None
    ramp_s: NonNegative = 0.0  # time to grow from nothing to full severity
    intermittent: Intermittent | None = None
    when: list[Condition] = []
    latch: bool = False

    @model_validator(mode="after")
    def _sensible(self):
        if self.latch and not self.when:
            raise ValueError("latch needs at least one condition under when")
        if self.size is not None and self.type in ("dropout", "corruption", "frozen", "failure"):
            raise ValueError(f"a {self.type} fault has no size; use severity")
        return self


def units(craft: Spacecraft) -> list[str]:
    """Names of single actuators, in the order of a command: ``magnetorquers.0`` and so on."""
    return [f"{a}.{i}" for a, n in zip(ACTUATORS, craft.actuators.counts()) for i in range(n)]


def supports(fault: str, target: str, craft: Spacecraft) -> bool:
    if target not in craft.sensors:
        return "actuator" in SIZES[fault]
    coils = craft.actuators.magnetorquers
    if fault == "interference" and (coils is None or coils.positions_m is None):
        return False
    return craft.sensors[target].type in SIZES[fault]


def expand_targets(fault: Fault, craft: Spacecraft) -> list[str]:
    """Sensor names and actuator units a fault applies to.

    A target is a sensor, a sensor type, one of the craft's ``groups``, ``sensors``,
    ``actuators``, a kind of actuator, or one actuator such as ``wheels.2``. Members of a group
    that cannot have this fault are skipped, but naming one directly is an error.
    """
    singles = units(craft)
    found: dict[str, None] = {}

    def add(token: str, depth: int = 0) -> list[str]:
        if depth > 8:
            raise ValueError(f"group '{token}' contains itself")
        if token in craft.sensors or token in singles:
            return [token]
        if token in craft.groups:
            return [x for member in craft.groups[token] for x in add(member, depth + 1)]
        if token == "sensors":
            return list(craft.sensors)
        if token == "actuators":
            return singles
        if token in ACTUATORS:
            return [x for x in singles if x.startswith(token)]
        return [name for name, s in craft.sensors.items() if s.type == token]

    for token in fault.targets:
        members = add(token)
        if not members:
            raise ValueError(f"no sensor, group or actuator called '{token}'")
        usable = [x for x in members if supports(fault.type, x, craft)]
        if not usable:
            raise ValueError(f"a {fault.type} fault cannot apply to '{token}'")
        found |= dict.fromkeys(usable)
    return list(found)
