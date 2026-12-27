"""The resolved scenario: every value concrete and checked. SI units unless a name says otherwise."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

EARTH_RADIUS_KM = 6378.1366
MIN_ALTITUDE_KM, MAX_ALTITUDE_KM = 150.0, 2000.0
# WMM2025, the bundled field model, is only valid in this window.
FIELD_MODEL_START = datetime(2025, 1, 1, tzinfo=UTC)
FIELD_MODEL_END = datetime(2030, 1, 1, tzinfo=UTC)

Vec3 = Annotated[list[float], Field(min_length=3, max_length=3)]
Fraction = Annotated[float, Field(ge=0, le=1)]
NonNegative = Annotated[float, Field(ge=0)]
Positive = Annotated[float, Field(gt=0)]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


def unit(v) -> np.ndarray:
    v = np.asarray(v, float)
    n = np.linalg.norm(v)
    if n < 1e-9:
        raise ValueError("a direction cannot be the zero vector")
    return v / n


def rotvec_dcm(phi) -> np.ndarray:
    """[SB] for a frame S that is B turned by the rotation vector ``phi`` (rad)."""
    phi = np.asarray(phi, float)
    a = np.linalg.norm(phi)
    x, y, z = phi
    k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3) - np.sinc(a / np.pi) * k + 0.5 * np.sinc(a / (2 * np.pi)) ** 2 * (k @ k)


# ---------------------------------------------------------------- timing, orbit, attitude


class Timing(Model):
    dynamics_hz: Positive = 100.0
    environment_hz: Positive = 10.0
    control_hz: Positive = 50.0

    @model_validator(mode="after")
    def _divides(self):
        for name in ("environment_hz", "control_hz"):
            ratio = self.dynamics_hz / getattr(self, name)
            if ratio < 1 or abs(ratio - round(ratio)) > 1e-9:
                raise ValueError(f"dynamics_hz must be a whole multiple of {name}")
        if abs(1e9 / self.dynamics_hz - round(1e9 / self.dynamics_hz)) > 1e-6:
            raise ValueError("the dynamics step must be a whole number of nanoseconds")
        return self


class KeplerianOrbit(Model):
    type: Literal["keplerian"] = "keplerian"
    altitude_km: Positive  # semi-major axis minus the equatorial radius
    eccentricity: Annotated[float, Field(ge=0, lt=1)] = 0.0
    inclination_deg: Annotated[float, Field(ge=0, le=180)]
    raan_deg: float = 0.0
    arg_perigee_deg: float = 0.0
    true_anomaly_deg: float = 0.0

    @model_validator(mode="after")
    def _leo(self):
        a = EARTH_RADIUS_KM + self.altitude_km
        low = a * (1 - self.eccentricity) - EARTH_RADIUS_KM
        high = a * (1 + self.eccentricity) - EARTH_RADIUS_KM
        if low < MIN_ALTITUDE_KM or high > MAX_ALTITUDE_KM:
            raise ValueError(
                f"orbit spans {low:.0f}-{high:.0f} km; "
                f"supported range is {MIN_ALTITUDE_KM:.0f}-{MAX_ALTITUDE_KM:.0f} km"
            )
        return self


class CartesianOrbit(Model):
    type: Literal["cartesian"]
    position_m: Vec3  # centre of mass, J2000 inertial
    velocity_m_s: Vec3

    @model_validator(mode="after")
    def _leo(self):
        altitude = np.linalg.norm(self.position_m) / 1e3 - EARTH_RADIUS_KM
        if not MIN_ALTITUDE_KM <= altitude <= MAX_ALTITUDE_KM:
            raise ValueError(f"initial altitude {altitude:.0f} km is outside the supported range")
        return self


class TleOrbit(Model):
    type: Literal["tle"]
    line1: Annotated[str, Field(min_length=69, max_length=69)]
    line2: Annotated[str, Field(min_length=69, max_length=69)]


Orbit = Annotated[KeplerianOrbit | CartesianOrbit | TleOrbit, Field(discriminator="type")]


class InitialAttitude(Model):
    q_BN: Annotated[list[float], Field(min_length=4, max_length=4)] = [1.0, 0.0, 0.0, 0.0]
    omega_rad_s: Vec3 = [0.0, 0.0, 0.0]

    @field_validator("q_BN")
    @classmethod
    def _unit(cls, q):
        n = np.linalg.norm(q)
        if abs(n - 1) > 1e-3:
            raise ValueError("q_BN must be a unit quaternion, scalar first")
        return [float(x) for x in np.asarray(q) / n]


class Atmosphere(Model):
    """NRLMSISE-00 with constant solar and geomagnetic activity."""

    f107: Positive = 150.0
    f107_average: Positive = 150.0
    ap: NonNegative = 15.0
    density_scale: NonNegative = 1.0


class Environment(Model):
    gravity: Literal["point", "J2", "GGM03S"] = "GGM03S"
    gravity_degree: Annotated[int, Field(ge=2, le=100)] = 8
    third_body: bool = True
    drag: bool = True
    solar_pressure: bool = True
    gravity_gradient: bool = True
    residual_dipole: bool = True
    atmosphere: Atmosphere = Atmosphere()


# ---------------------------------------------------------------- mounting


class Mounting(Model):
    """Where a sensor sits. Its +z axis is the boresight.

    Give either ``boresight`` (body components) or ``rotation_deg``, the rotation vector that
    turns the body axes into the sensor axes. ``misalignment_deg`` is a small extra rotation
    that flight software does not know about.
    """

    position_m: Vec3 = [0.0, 0.0, 0.0]
    boresight: Vec3 | None = None
    rotation_deg: Vec3 | None = None
    misalignment_deg: Vec3 = [0.0, 0.0, 0.0]

    @model_validator(mode="after")
    def _one(self):
        if self.boresight is not None and self.rotation_deg is not None:
            raise ValueError("give boresight or rotation_deg, not both")
        if self.boresight is not None:
            unit(self.boresight)
        return self

    def nominal_dcm(self) -> np.ndarray:
        """[SB] as flight software believes it to be."""
        if self.boresight is None:
            return rotvec_dcm(np.radians(self.rotation_deg or [0.0, 0.0, 0.0]))
        z = unit(self.boresight)
        x = np.eye(3)[np.argmin(np.abs(z))]
        x = unit(x - (x @ z) * z)
        return np.stack([x, np.cross(z, x), z])

    def true_dcm(self) -> np.ndarray:
        return rotvec_dcm(np.radians(self.misalignment_deg)) @ self.nominal_dcm()


# ---------------------------------------------------------------- sensors


class SensorBase(Model):
    rate_hz: Positive
    latency_s: NonNegative = 0.0
    dropout_probability: Fraction = 0.0  # chance that any one sample never arrives
    temperature_c: float = 20.0
    power_w: NonNegative = 0.0
    mounting: Mounting = Mounting()


class VectorErrors(Model):
    """Error model shared by three-axis sensors. Units are the sensor's own.

    ``noise_density`` is in unit/sqrt(Hz) and gives a sample sigma of density * sqrt(rate).
    ``noise_std`` is a direct per-sample sigma; the two add in quadrature. ``bias_walk`` is in
    unit/sqrt(s). ``bias_tempco`` is in unit/degC, relative to 20 degC.
    """

    bias: Vec3 = [0.0, 0.0, 0.0]
    bias_walk: NonNegative = 0.0
    bias_tempco: Vec3 = [0.0, 0.0, 0.0]
    noise_density: NonNegative = 0.0
    noise_std: NonNegative = 0.0
    scale_error: Vec3 = [0.0, 0.0, 0.0]
    cross_axis: Vec3 = [0.0, 0.0, 0.0]  # xy, xz, yz non-orthogonality (rad)
    range: Positive | None = None
    resolution: NonNegative = 0.0


class Gyroscope(SensorBase):
    """Angular velocity, rad/s."""

    type: Literal["gyroscope"]
    rate_hz: Positive = 100.0
    errors: VectorErrors = VectorErrors()


class Accelerometer(SensorBase):
    """Specific force at the sensor's own position, m/s^2."""

    type: Literal["accelerometer"]
    rate_hz: Positive = 100.0
    errors: VectorErrors = VectorErrors()


class Magnetometer(SensorBase):
    """Magnetic field, tesla."""

    type: Literal["magnetometer"]
    rate_hz: Positive = 20.0
    errors: VectorErrors = VectorErrors()
    # Fraction of each magnetorquer's dipole field reaching the sensor, computed from the two
    # positions. 1 is the free-space field; 0 disables interference.
    torquer_coupling: NonNegative = 1.0


class CoarseSunSensors(SensorBase):
    """One light level per head, as a fraction of full sunlight at 1 AU."""

    type: Literal["coarse_sun_sensors"]
    rate_hz: Positive = 20.0
    normals: Annotated[list[Vec3], Field(min_length=1)]
    half_angle_deg: Annotated[float, Field(gt=0, le=90)] = 90.0
    gain_error: list[float] | None = None
    bias: float = 0.0
    noise_std: NonNegative = 0.0
    saturation: Positive = 1.2
    earth_albedo: Fraction = 0.3
    resolution: NonNegative = 0.0

    @model_validator(mode="after")
    def _sizes(self):
        for n in self.normals:
            unit(n)
        if self.gain_error is not None and len(self.gain_error) != len(self.normals):
            raise ValueError("gain_error needs one value per head")
        return self


class FineSunSensor(SensorBase):
    """Unit vector to the Sun in the sensor frame."""

    type: Literal["fine_sun_sensor"]
    rate_hz: Positive = 20.0
    half_angle_deg: Annotated[float, Field(gt=0, le=90)] = 60.0
    noise_deg: NonNegative = 0.1  # per axis
    bias_deg: Annotated[list[float], Field(min_length=2, max_length=2)] = [0.0, 0.0]
    min_illumination: Fraction = 0.2


class HorizonSensor(SensorBase):
    """Unit vector to nadir in the sensor frame."""

    type: Literal["horizon_sensor"]
    rate_hz: Positive = 5.0
    half_angle_deg: Annotated[float, Field(gt=0, le=180)] = 60.0  # nadir to boresight
    noise_deg: NonNegative = 0.2
    bias_deg: Annotated[list[float], Field(min_length=2, max_length=2)] = [0.0, 0.0]
    sun_exclusion_deg: Annotated[float, Field(ge=0, le=180)] = 20.0


class Gnss(SensorBase):
    """Earth-fixed position (m), velocity (m/s) and time since the scenario epoch (s)."""

    type: Literal["gnss"]
    rate_hz: Positive = 1.0
    latency_s: NonNegative = 0.1
    position_noise_m: NonNegative = 5.0
    velocity_noise_m_s: NonNegative = 0.05
    clock_noise_s: NonNegative = 5e-8


class StarTracker(SensorBase):
    """A conventional tracker that reports ``q_SN``. The raw camera is a separate sensor."""

    type: Literal["star_tracker"]
    rate_hz: Positive = 5.0
    latency_s: NonNegative = 0.1
    cross_noise_arcsec: NonNegative = 10.0
    roll_noise_arcsec: NonNegative = 60.0
    sun_exclusion_deg: Annotated[float, Field(ge=0, le=180)] = 40.0
    earth_exclusion_deg: Annotated[float, Field(ge=0, le=180)] = 20.0  # from the limb
    moon_exclusion_deg: Annotated[float, Field(ge=0, le=180)] = 10.0
    max_rate_deg_s: Positive = 2.0


Sensor = Annotated[
    Gyroscope
    | Accelerometer
    | Magnetometer
    | CoarseSunSensors
    | FineSunSensor
    | HorizonSensor
    | Gnss
    | StarTracker,
    Field(discriminator="type"),
]


# ---------------------------------------------------------------- actuators


class ActuatorAxes(Model):
    axes: Annotated[list[Vec3], Field(min_length=1, max_length=8)]
    misalignment_deg: list[Vec3] | None = None
    gain_error: list[float] | None = None

    @model_validator(mode="after")
    def _sizes(self):
        for name in ("misalignment_deg", "gain_error"):
            value = getattr(self, name)
            if value is not None and len(value) != len(self.axes):
                raise ValueError(f"{name} needs one entry per axis")
        return self

    @property
    def count(self) -> int:
        return len(self.axes)

    def nominal_axes(self) -> np.ndarray:
        return np.stack([unit(a) for a in self.axes])

    def true_axes(self) -> np.ndarray:
        nominal = self.nominal_axes()
        if self.misalignment_deg is None:
            return nominal
        turns = np.radians(self.misalignment_deg)
        return np.stack([rotvec_dcm(-t) @ a for t, a in zip(turns, nominal, strict=True)])

    def gains(self) -> np.ndarray:
        return 1 + np.asarray(self.gain_error or [0.0] * self.count, float)


class Magnetorquers(ActuatorAxes):
    max_dipole: Positive  # A m^2, per axis
    drive: Literal["proportional", "on_off"] = "proportional"
    deadband: NonNegative = 1e-4  # A m^2; smaller commands switch the coil off
    time_constant_s: NonNegative = 0.005
    power_w: NonNegative = 0.2  # per coil at full dipole
    positions_m: list[Vec3] | None = None

    @model_validator(mode="after")
    def _positions(self):
        if self.positions_m is not None and len(self.positions_m) != self.count:
            raise ValueError("positions_m needs one entry per axis")
        return self


class ReactionWheels(ActuatorAxes):
    inertia_kg_m2: Positive  # about the spin axis
    max_torque_nm: Positive
    max_speed_rpm: Positive
    coulomb_friction_nm: NonNegative = 0.0
    viscous_friction_nm_s: NonNegative = 0.0
    initial_speed_rpm: list[float] | None = None
    idle_power_w: NonNegative = 0.05

    @model_validator(mode="after")
    def _speeds(self):
        if self.initial_speed_rpm is not None and len(self.initial_speed_rpm) != self.count:
            raise ValueError("initial_speed_rpm needs one entry per wheel")
        return self


class Thrusters(ActuatorAxes):
    """``axes`` are the directions of the force on the spacecraft."""

    positions_m: list[Vec3]
    max_thrust_n: Positive
    min_on_time_s: NonNegative = 0.01  # sets the minimum impulse
    specific_impulse_s: Positive = 60.0
    power_w: NonNegative = 1.0

    @model_validator(mode="after")
    def _positions(self):
        if len(self.positions_m) != self.count:
            raise ValueError("positions_m needs one entry per thruster")
        return self


class Actuators(Model):
    magnetorquers: Magnetorquers | None = None
    wheels: ReactionWheels | None = None
    thrusters: Thrusters | None = None

    def counts(self) -> tuple[int, int, int]:
        return tuple(a.count if a else 0 for a in (self.magnetorquers, self.wheels, self.thrusters))


# ---------------------------------------------------------------- spacecraft and scenario


class Facet(Model):
    area_m2: Positive
    normal: Vec3
    position_m: Vec3
    specular: Fraction | None = None
    diffuse: Fraction | None = None


class Spacecraft(Model):
    """Body frame origin is the geometric centre of the box."""

    name: str
    provisional: list[str] = []  # values that are placeholders, not measurements
    mass_kg: Positive
    size_m: Vec3
    center_of_mass_m: Vec3 = [0.0, 0.0, 0.0]
    inertia_kg_m2: list[Vec3] | Vec3 | None = None  # about the centre of mass; None: uniform box
    drag_coefficient: NonNegative = 2.2
    specular: Fraction = 0.2
    diffuse: Fraction = 0.3
    extra_facets: list[Facet] = []  # panels beyond the box itself
    residual_dipole_a_m2: Vec3 = [0.0, 0.0, 0.0]
    sensors: dict[str, Sensor] = {}
    actuators: Actuators = Actuators()

    @model_validator(mode="after")
    def _physical(self):
        if min(self.size_m) <= 0:
            raise ValueError("size_m must be positive")
        if any(abs(c) > s / 2 for c, s in zip(self.center_of_mass_m, self.size_m, strict=True)):
            raise ValueError("the center of mass is outside the box")
        i = self.inertia()
        if not np.allclose(i, i.T, atol=1e-12):
            raise ValueError("the inertia tensor must be symmetric")
        a, b, c = np.linalg.eigvalsh(i)
        if a <= 0 or a + b < c * (1 - 1e-9):
            raise ValueError("no rigid body has this inertia tensor (triangle inequality)")
        return self

    def inertia(self) -> np.ndarray:
        if self.inertia_kg_m2 is None:
            x, y, z = np.square(self.size_m)
            return np.diag([y + z, x + z, x + y]) * self.mass_kg / 12
        i = np.asarray(self.inertia_kg_m2, float)
        return np.diag(i) if i.ndim == 1 else i

    def facets(self) -> list[Facet]:
        out = []
        for axis in range(3):
            area = float(np.prod(self.size_m) / self.size_m[axis])
            for sign in (1.0, -1.0):
                n = [0.0, 0.0, 0.0]
                n[axis] = sign
                p = [0.5 * self.size_m[axis] * x for x in n]
                out.append(Facet(area_m2=area, normal=n, position_m=p))
        return out + self.extra_facets


class Scenario(Model):
    name: str = "scenario"
    seed: int = 0
    epoch: datetime
    duration_s: Positive = 60.0
    timing: Timing = Timing()
    orbit: Orbit
    attitude: InitialAttitude = InitialAttitude()
    environment: Environment = Environment()
    spacecraft: Spacecraft

    @field_validator("epoch")
    @classmethod
    def _utc(cls, t):
        return t.replace(tzinfo=UTC) if t.tzinfo is None else t.astimezone(UTC)

    @model_validator(mode="after")
    def _checks(self):
        end = self.epoch + timedelta(seconds=self.duration_s)
        if self.epoch < FIELD_MODEL_START or end >= FIELD_MODEL_END:
            raise ValueError("the scenario must lie within 2025-2029, where WMM2025 is valid")
        for name, s in self.spacecraft.sensors.items():
            if s.rate_hz > self.timing.dynamics_hz * (1 + 1e-9):
                raise ValueError(f"sensor '{name}' samples faster than the dynamics rate")
        return self
