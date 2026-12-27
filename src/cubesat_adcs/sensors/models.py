"""The conventional sensors of the specification, section 5."""

from __future__ import annotations

import math

import numpy as np
import torch
from torch import Tensor

from cubesat_adcs import frames as F
from cubesat_adcs.optics.catalog import YEAR, years_since_catalog
from cubesat_adcs.optics.renderer import Renderer
from cubesat_adcs.optics.scene import Scene
from cubesat_adcs.sensors.base import SensorModel, VectorErrorModel, quantize
from cubesat_adcs.truth import Truth

AU = 1.495978707e11
EARTH_RADIUS = 6378136.6
EARTH_RATE = 7.292115e-5
ARCSEC = math.pi / 180 / 3600


def yes(truth: Truth) -> Tensor:
    return torch.ones(truth.shape, dtype=torch.bool, device=truth.data.device)


def blank(value: Tensor, valid: Tensor) -> Tensor:
    """Zero the values a device would not report."""
    return torch.where(valid[..., None], value, torch.zeros_like(value))


def perturb(d: Tensor, error: Tensor) -> Tensor:
    """Tilt unit vectors by small angles (rad) along two axes perpendicular to them."""
    x = torch.zeros_like(d)
    x[..., 0] = 1
    y = torch.zeros_like(d)
    y[..., 1] = 1
    # Start from sensor x unless the vector is nearly parallel to it.
    ref = torch.where(d[..., :1].abs() < 0.95, x, y)
    e1 = F.normalize(ref - F.dot(ref, d)[..., None] * d)
    e2 = F.cross(d, e1)
    return F.normalize(d + error[..., :1] * e1 + error[..., 1:] * e2)


class Gyroscope(SensorModel):
    dim = 3

    def __init__(self, *args):
        super().__init__(*args)
        self.errors = VectorErrorModel(self)

    def measure(self, truth):
        return self.errors(self.to_sensor(truth.omega_B)), yes(truth)


class Accelerometer(SensorModel):
    dim = 3

    def __init__(self, *args):
        super().__init__(*args)
        self.errors = VectorErrorModel(self)

    def measure(self, truth):
        w, arm = truth.omega_B, self.position
        force = truth.accel_B + F.cross(truth.omega_dot_B, arm) + F.cross(w, F.cross(w, arm))
        return self.errors(self.to_sensor(force)), yes(truth)


class Magnetometer(SensorModel):
    dim = 3

    def __init__(self, name, scenarios, *args):
        super().__init__(name, scenarios, *args)
        self.errors = VectorErrorModel(self)
        self.interference = None
        coils = [s.spacecraft.actuators.magnetorquers for s in scenarios]
        if coils[0] is not None:
            m = [self._coupling(c, cfg) for c, cfg in zip(coils, self.configs, strict=True)]
            self.interference = self.tensor(np.stack(m))

    @staticmethod
    def _coupling(coils, cfg) -> np.ndarray:
        """Body field at the sensor per unit coil dipole [3, coils], from the dipole formula."""
        if coils.positions_m is None or cfg.torquer_coupling == 0:
            return np.zeros((3, coils.count))
        r = np.asarray(cfg.mounting.position_m) - np.asarray(coils.positions_m)
        d = np.linalg.norm(r, axis=1, keepdims=True)
        if d.min() < 0.005:
            raise ValueError("a magnetometer is less than 5 mm from a magnetorquer")
        m = coils.true_axes() * coils.gains()[:, None]
        r = r / d
        field = 1e-7 * (3 * r * (r * m).sum(1, keepdims=True) - m) / d**3
        return cfg.torquer_coupling * field.T

    def measure(self, truth):
        field = truth.field_B
        if self.interference is not None:
            field = field + F.matvec(self.interference, truth.dipole)
        return self.errors(self.to_sensor(field)), yes(truth)


def earth_albedo(
    truth: Truth,
    normals_S: Tensor,
    C_SB: Tensor,
    albedo: Tensor,
    cos_fov: Tensor,
    points: int = 200,
) -> Tensor:
    """Sunlight reflected by the Earth onto flat detectors, as a fraction of 1 AU sunlight.

    The Earth is a uniform Lambertian sphere, integrated over the cap the spacecraft can see.
    ``normals_S`` is [N, heads, 3]; the result is [K, N, heads].
    """
    device, dtype = truth.data.device, truth.data.dtype
    r = truth.position_N.norm(dim=-1, keepdim=True)
    up = truth.position_N / r
    cos_cap = EARTH_RADIUS / r
    k = torch.arange(points, device=device, dtype=dtype)
    z = 1 - (1 - cos_cap) * (k + 0.5) / points
    phi = k * math.pi * (3 - math.sqrt(5))
    rho = torch.sqrt((1 - z**2).clamp_min(0))
    e1 = F.cross(up, up.roll(1, -1) + 0.5)
    e1 = F.normalize(e1)
    e2 = F.cross(up, e1)
    ground = (
        z[..., None] * up[..., None, :]
        + (rho * torch.cos(phi))[..., None] * e1[..., None, :]
        + (rho * torch.sin(phi))[..., None] * e2[..., None, :]
    )
    to_ground = EARTH_RADIUS * ground - truth.position_N[..., None, :]
    distance = to_ground.norm(dim=-1)
    look = to_ground / distance[..., None]
    sun = truth.sun_N
    sun_distance = sun.norm(dim=-1, keepdim=True)
    lit = (ground @ (sun / sun_distance)[..., None])[..., 0].clamp_min(0)
    leaving = -F.dot(ground, look).clamp_max(0)
    area = 2 * math.pi * EARTH_RADIUS**2 * (1 - cos_cap) / points
    strength = (albedo[:, None] / math.pi) * lit * leaving * area / distance**2
    strength = strength * (AU / sun_distance) ** 2
    look_S = F.rotate(truth.q_BN[..., None, :], look) @ C_SB.transpose(-1, -2)
    cosine = look_S @ normals_S.transpose(-1, -2)  # [K, N, points, heads]
    seen = torch.where(cosine > cos_fov[:, None, None], cosine.clamp_min(0), 0.0)
    return (strength[..., None] * seen).sum(-2)


class CoarseSunSensors(SensorModel):
    def __init__(self, *args):
        super().__init__(*args)
        if len({len(c.normals) for c in self.configs}) > 1:
            raise ValueError(f"sensor '{self.name}' must have the same number of heads")
        self.normals = F.normalize(self.param("normals"))
        self.dim = self.normals.shape[1]
        gains = [c.gain_error or [0.0] * self.dim for c in self.configs]
        self.gain = 1 + self.tensor(gains)
        self.cos_fov = torch.cos(torch.deg2rad(self.param("half_angle_deg")))
        self.albedo = self.param("earth_albedo")
        self.bias, self.sigma, self.top, self.step = (
            self.param(k)[:, None] for k in ("bias", "noise_std", "saturation", "resolution")
        )

    def measure(self, truth):
        offset = truth.sun_offset_N
        (sun,) = self.directions(truth, offset)
        cosine = F.matvec(self.normals, sun)
        direct = torch.where(cosine > self.cos_fov[:, None], cosine.clamp_min(0), 0.0)
        direct = direct * (truth.illumination * (AU / offset.norm(dim=-1)) ** 2)[..., None]
        glow = earth_albedo(truth, self.normals, self.C_SB, self.albedo, self.cos_fov)
        y = self.gain * (direct + glow) + self.bias + self.sigma * self.randn(*direct.shape)
        zero = torch.zeros((), dtype=y.dtype, device=y.device)
        return quantize(torch.minimum(torch.maximum(y, zero), self.top), self.step), yes(truth)


class DirectionSensor(SensorModel):
    """Common parts of sensors that report a unit vector inside a cone about +z."""

    dim = 3

    def __init__(self, *args):
        super().__init__(*args)
        self.cos_fov = torch.cos(torch.deg2rad(self.param("half_angle_deg")))
        self.sigma = torch.deg2rad(self.param("noise_deg"))[:, None]
        self.bias = torch.deg2rad(self.param("bias_deg"))

    def report(self, direction: Tensor, valid: Tensor) -> tuple[Tensor, Tensor]:
        error = self.bias + self.sigma * self.randn(*direction.shape[:-1], 2)
        valid = valid & (direction[..., 2] >= self.cos_fov)
        return blank(perturb(direction, error), valid), valid


class FineSunSensor(DirectionSensor):
    def __init__(self, *args):
        super().__init__(*args)
        self.threshold = self.param("min_illumination")

    def measure(self, truth):
        (sun,) = self.directions(truth, truth.sun_offset_N)
        return self.report(sun, truth.illumination >= self.threshold)


class HorizonSensor(DirectionSensor):
    def __init__(self, *args):
        super().__init__(*args)
        self.cos_sun = torch.cos(torch.deg2rad(self.param("sun_exclusion_deg")))

    def measure(self, truth):
        nadir, sun = self.directions(truth, -truth.position_N, truth.sun_offset_N)
        dazzled = (sun[..., 2] > self.cos_sun) & (truth.illumination > 0)
        return self.report(nadir, ~dazzled)


class Gnss(SensorModel):
    dim = 7

    def __init__(self, *args):
        super().__init__(*args)
        sigma = [self.param(k) for k in ("position_noise_m", "velocity_noise_m_s", "clock_noise_s")]
        self.sigma = torch.stack([sigma[0]] * 3 + [sigma[1]] * 3 + [sigma[2]], -1)

    def measure(self, truth):
        r = F.matvec(truth.dcm_PN, truth.position_N)
        v = F.matvec(truth.dcm_PN, truth.velocity_N)
        spin = torch.stack([-r[..., 1], r[..., 0], torch.zeros_like(r[..., 0])], -1)
        value = torch.cat([r, v - EARTH_RATE * spin, truth.time[..., None]], -1)
        return value + self.sigma * self.randn(*value.shape), yes(truth)


class StarTracker(SensorModel):
    dim = 4

    def __init__(self, *args):
        super().__init__(*args)
        self.q_SB = F.from_dcm(self.C_SB)
        cross, roll = self.param("cross_noise_arcsec"), self.param("roll_noise_arcsec")
        self.sigma = torch.stack([cross, cross, roll], -1) * ARCSEC
        for body in ("sun", "earth", "moon"):
            setattr(self, body, torch.deg2rad(self.param(f"{body}_exclusion_deg")))
        self.max_rate = torch.deg2rad(self.param("max_rate_deg_s"))

    def measure(self, truth):
        offsets = truth.sun_offset_N, truth.moon_offset_N, -truth.position_N
        sun, moon, earth = (
            torch.acos(d[..., 2].clamp(-1, 1)) for d in self.directions(truth, *offsets)
        )
        limb = earth - torch.asin(EARTH_RADIUS / truth.position_N.norm(dim=-1))
        valid = (
            ((sun > self.sun) | (truth.illumination == 0))
            & (moon > self.moon)
            & (limb > self.earth)
            & (truth.omega_B.norm(dim=-1) < self.max_rate)
        )
        noise = F.from_rotvec(self.sigma * self.randn(*truth.shape, 3))
        q = F.canonical(F.mul(F.mul(truth.q_BN, self.q_SB), noise))
        return blank(q, valid), valid


class StarCamera(SensorModel):
    """Raw frames from :class:`cubesat_adcs.optics.renderer.Renderer`."""

    dtype = torch.uint16

    def __init__(self, name, scenarios, device, seed):
        super().__init__(name, scenarios, device, seed)
        self.renderer = Renderer(self.configs, [s.seed for s in scenarios], device)
        exposure = self.param("exposure_s")
        self.ticks = exposure * self.dynamics_hz  # exposure length in dynamics steps
        self.history = math.ceil(float(self.ticks.max()) - 1e-9)
        self.lag = exposure / 2
        self.q_SB = F.from_dcm(self.C_SB)
        self.epoch = self.tensor([years_since_catalog(s.epoch) for s in scenarios])

    @property
    def shape(self):
        return self.renderer.height, self.renderer.width

    def scene(self, truth: Truth) -> Scene:
        """Exposures ending at the last of the truth rows [K, H + 1, N], as K * N frames."""
        q = F.mul(truth.q_BN, self.q_SB).transpose(1, 2).flatten(0, 1)
        end = truth[:, -1]
        k = len(end.data)

        def each(x: Tensor) -> Tensor:
            return x.expand(k, self.n).flatten()

        return Scene(
            camera=each(torch.arange(self.n, device=self.device)),
            q_SN=q,
            span=each(self.ticks),
            years=(self.epoch + end.time / YEAR).flatten(),
            position=end.position_N.flatten(0, 1),
            velocity=(end.velocity_N - end.sun_velocity_N).flatten(0, 1),
            sun=end.sun_N.flatten(0, 1),
            moon=end.moon_N.flatten(0, 1),
            pole=end.dcm_PN[..., 2, :].flatten(0, 1),
            illumination=end.illumination.flatten(),
        )

    def measure(self, truth):
        frames = self.renderer.render(self.scene(truth), self.generator)
        shape = truth.shape[0], self.n
        return frames.unflatten(0, shape), torch.ones(shape, dtype=torch.bool, device=self.device)


MODELS: dict[str, type[SensorModel]] = {
    "gyroscope": Gyroscope,
    "accelerometer": Accelerometer,
    "magnetometer": Magnetometer,
    "coarse_sun_sensors": CoarseSunSensors,
    "fine_sun_sensor": FineSunSensor,
    "horizon_sensor": HorizonSensor,
    "gnss": Gnss,
    "star_tracker": StarTracker,
    "star_camera": StarCamera,
}
