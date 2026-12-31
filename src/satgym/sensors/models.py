"""The conventional sensors of the specification, section 5."""

from __future__ import annotations

import math
import zlib

import numpy as np
import torch
from torch import Tensor

from satgym import frames as F
from satgym.batching import put
from satgym.optics.bodies import earthshine
from satgym.optics.catalog import YEAR, years_since_catalog
from satgym.optics.renderer import Renderer, normal, scatter
from satgym.optics.scene import Scene
from satgym.sensors.base import DTYPE, SensorModel, VectorErrorModel, quantize
from satgym.truth import Truth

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
    dim, normals = 3, VectorErrorModel.normals
    garbage = 40.0  # rad/s

    def __init__(self, *args):
        super().__init__(*args)
        self.errors = VectorErrorModel(self)

    def measure(self, truth):
        return self.errors(self, self.to_sensor(truth.omega_B)), yes(truth)


class Accelerometer(SensorModel):
    dim, normals = 3, VectorErrorModel.normals
    garbage = 20.0  # m/s^2

    def __init__(self, *args):
        super().__init__(*args)
        self.errors = VectorErrorModel(self)

    def measure(self, truth):
        w, arm = truth.omega_B, self.position
        force = truth.accel_B + F.cross(truth.omega_dot_B, arm) + F.cross(w, F.cross(w, arm))
        return self.errors(self, self.to_sensor(force)), yes(truth)


class Magnetometer(SensorModel):
    """The Earth's field and the coils' own, which flight software has to take off again.

    The coils' part can be averaged over the time a reading takes, and can jitter with the
    ripple of their drive.
    """

    dim, normals = 3, VectorErrorModel.normals
    garbage = 1e-3  # T

    def __init__(self, name, scenarios, *args):
        super().__init__(name, scenarios, *args)
        self.errors = VectorErrorModel(self)
        self.interference = None
        coils = [s.spacecraft.actuators.magnetorquers for s in scenarios]
        if coils[0] is not None:
            m = [self._coupling(c, cfg) for c, cfg in zip(coils, self.configs, strict=True)]
            self.interference = self.tensor(np.stack(m))
            self.ripple = self.tensor([c.ripple for c in coils])
            self.tau = self.tensor([c.time_constant_s for c in coils])
            self.window = self.param("integration_s")
            if self.interference.any():
                longest = float(self.window.max()) * self.dynamics_hz
                self.history = math.ceil(longest - 1e-9)

    @staticmethod
    def _coupling(coils, cfg) -> np.ndarray:
        """Body field at the sensor per unit coil dipole [3, coils], for the coils as built."""
        if cfg.torquer_coupling == 0:
            return np.zeros((3, coils.count))
        return cfg.torquer_coupling * coils.field_at(cfg.mounting.position_m)

    def _averaged(self, dipole: Tensor) -> Tensor:
        """Mean dipole over the measurement time before each sample, [K, N, coils], from the
        dipoles [K, H + 1, N, coils] at the ticks up to it. Between two ticks the current goes
        exponentially towards its goal, which the two values give away."""
        dt, ticks = 1 / self.dynamics_hz, dipole.shape[1] - 1
        # Rows from before the episode began repeat its first one.
        age = torch.round(self.now.time * self.dynamics_hz).long()
        row = torch.arange(ticks + 1, device=self.device)[None, :, None]
        row = torch.maximum(row, (ticks - age).clamp_min(0)[:, None])
        dipole = dipole.gather(1, row[..., None].expand_as(dipole))
        before, after = dipole[:, :-1], dipole[:, 1:]
        # How much of the end of each interval is inside the window.
        later = torch.arange(ticks - 1, -1, -1, dtype=DTYPE, device=self.device) * dt
        inside = (self.window - later[:, None]).clamp(0, dt)  # [H, N]
        lag = self.tau > 0
        tau = torch.where(lag, self.tau, 1.0)
        decay = torch.where(lag, torch.exp(-dt / tau), 0.0)
        tail = torch.where(lag, tau * (torch.exp(-(dt - inside) / tau) - decay), 0.0)
        decay = decay[:, None]
        goal = (after - before * decay) / (1 - decay)
        total = (goal * inside[..., None] + (before - goal) * tail[..., None]).sum(1)
        time = inside.sum(0)[:, None]
        return torch.where(time > 0, total / time, after[:, -1])

    def measure(self, truth):
        if self.history:
            truth, dipole = truth[:, -1], self._averaged(truth.dipole)
        else:
            dipole = truth.dipole
        field = truth.field_B
        if self.interference is not None:
            if self.ripple.any():
                jitter = self.random("ripple", dipole.shape[-1])[0]
                dipole = dipole * (1 + self.ripple[:, None] * jitter)
            coils = F.matvec(self.interference, dipole)
            if self.faults is not None and self.faults.coupling is not None:
                coils = coils * (1 + self.faults.coupling)[..., None]
            field = field + coils
        return self.errors(self, self.to_sensor(field)), yes(truth)

    def absorb(self, index, other):
        super().absorb(index, other)
        self.history = max(self.history, other.history)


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
    look, strength = earthshine(truth.position_N, truth.sun_N, albedo, points)
    look_S = F.rotate(truth.q_BN[..., None, :], look) @ C_SB.transpose(-1, -2)
    cosine = look_S @ normals_S.transpose(-1, -2)  # [K, N, points, heads]
    seen = torch.where(cosine > cos_fov[:, None, None], cosine.clamp_min(0), 0.0)
    return (strength[..., None] * seen).sum(-2)


class CoarseSunSensors(SensorModel):
    def __init__(self, *args):
        super().__init__(*args)
        if len({len(c.normals) for c in self.configs}) > 1:
            raise ValueError(f"sensor '{self.name}' must have the same number of heads")
        self.heads = F.normalize(self.param("normals"))
        self.dim = self.normals = self.heads.shape[1]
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
        cosine = F.matvec(self.heads, sun)
        direct = torch.where(cosine > self.cos_fov[:, None], cosine.clamp_min(0), 0.0)
        direct = direct * (truth.illumination * (AU / offset.norm(dim=-1)) ** 2)[..., None]
        glow = earth_albedo(truth, self.heads, self.C_SB, self.albedo, self.cos_fov)
        light, bias, step, e = self.gain * (direct + glow), self.bias, self.step, self.faults
        noise = self.sigma * self.z
        if e is not None:
            if e.passed is not None:
                light = light * e.passed[..., None]
            if e.scale is not None:
                light = light * (1 + e.scale)
            if e.bias is not None:
                bias = bias + e.bias
            if e.noise is not None:
                noise = noise + e.noise[..., None] * self.random("noise", self.dim)[0]
            if e.step is not None:
                step = torch.maximum(step, e.step[..., None])
        self.bias_now = bias.expand_as(light)
        y = light + bias + noise
        zero = torch.zeros((), dtype=y.dtype, device=y.device)
        return quantize(torch.minimum(torch.maximum(y, zero), self.top), step), yes(truth)


class DirectionSensor(SensorModel):
    """Common parts of sensors that report a unit vector inside a cone about +z."""

    dim, normals = 3, 2

    def __init__(self, *args):
        super().__init__(*args)
        self.cos_fov = torch.cos(torch.deg2rad(self.param("half_angle_deg")))
        self.sigma = torch.deg2rad(self.param("noise_deg"))[:, None]
        self.bias = torch.deg2rad(self.param("bias_deg"))

    def report(self, direction: Tensor, valid: Tensor) -> tuple[Tensor, Tensor]:
        bias, noise, e = self.bias, self.sigma * self.z, self.faults
        if e is not None and e.bias is not None:
            bias = bias + e.bias
        if e is not None and e.noise is not None:
            noise = noise + e.noise[..., None] * self.random("noise", 2)[0]
        self.bias_now = bias.expand_as(noise)
        error = bias + noise
        valid = valid & (direction[..., 2] >= self.cos_fov)
        return blank(perturb(direction, error), valid), valid

    def corrupted(self, value, hit):
        junk = F.normalize(self.random("junk", 3)[0])
        return torch.where(hit[..., None], junk, value)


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
    dim, normals = 7, 7
    garbage = 1e7

    def __init__(self, *args):
        super().__init__(*args)
        sigma = [self.param(k) for k in ("position_noise_m", "velocity_noise_m_s", "clock_noise_s")]
        self.sigma = torch.stack([sigma[0]] * 3 + [sigma[1]] * 3 + [sigma[2]], -1)
        # Faults are sized in metres. Velocity suffers a thousandth as much, and time not at all.
        self.per_metre = self.tensor([1.0] * 3 + [1e-3] * 3 + [0.0])

    def measure(self, truth):
        r = F.matvec(truth.dcm_PN, truth.position_N)
        v = F.matvec(truth.dcm_PN, truth.velocity_N)
        spin = torch.stack([-r[..., 1], r[..., 0], torch.zeros_like(r[..., 0])], -1)
        value = torch.cat([r, v - EARTH_RATE * spin, truth.time[..., None]], -1)
        value, e = value + self.sigma * self.z, self.faults
        if e is not None:
            if e.bias is not None:
                value = value + e.bias
                self.bias_now = e.bias
            if e.noise is not None:
                extra = self.random("noise", 6)[0] * self.per_metre[:6]
                value[..., :6] += e.noise[..., None] * extra
            if e.step is not None:
                value = quantize(value, e.step[..., None] * self.per_metre)
        return value, yes(truth)


class StarTracker(SensorModel):
    dim, normals = 4, 3

    def __init__(self, *args):
        super().__init__(*args)
        self.q_SB = F.from_dcm(self._C_SB)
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
        turn, e, q_SB = self.sigma * self.z, self.faults, self.q_SB
        if e is not None:
            if e.tilt is not None:
                q_SB = F.mul(q_SB, F.from_rotvec(e.tilt))
            if e.noise is not None:
                turn = turn + e.noise[..., None] * self.random("noise", 3)[0]
            if e.bias is not None:
                turn = turn + e.bias
                self.bias_now = e.bias
        q = F.canonical(F.mul(F.mul(truth.q_BN, q_SB), F.from_rotvec(turn)))
        return blank(q, valid), valid

    def corrupted(self, value, hit):
        junk = F.canonical(F.normalize(self.random("junk", 4)[0]))
        return torch.where(hit[..., None], junk, value)


class StarCamera(SensorModel):
    """Raw frames from :class:`satgym.optics.renderer.Renderer`.

    With ``draw`` off, samples keep their times and flags but the images are empty.
    """

    dtype = torch.uint16
    draw = True

    def __init__(self, name, scenarios, device):
        super().__init__(name, scenarios, device)
        self.exposure = self.param("exposure_s")
        self.first = np.ceil(self.exposure.cpu().numpy() * self.dynamics_hz - 1e-9).astype(np.int64)
        self.history = int(self.first.max())
        self.lag = self.exposure / 2
        self.q_SB = F.from_dcm(self._C_SB)
        self.epoch = self.tensor([years_since_catalog(s.epoch) for s in scenarios])
        self.renderer = Renderer(self.configs, self.seeds, device)
        # Pixel noise comes from one generator per batch. A stream per camera would be far slower.
        seed = np.random.SeedSequence([zlib.crc32(name.encode()), *self.seeds])
        state = int(seed.generate_state(1, np.uint64)[0] >> np.uint64(1))
        self.generator = torch.Generator(self.device).manual_seed(state)

    @property
    def shape(self):
        return (self.renderer.height, self.renderer.width) if self.draw else (0, 0)

    def scene(self, rows: Truth, camera: Tensor, tilt: Tensor | None = None) -> Scene:
        """Exposures of cameras [B] that end at the last of the truth rows [B, T]."""
        q_SB = self.q_SB[camera]
        if tilt is not None:
            q_SB = F.mul(q_SB, F.from_rotvec(tilt))
        end = rows[:, -1]
        return Scene(
            camera=camera,
            q_SN=F.mul(rows.q_BN, q_SB[:, None]),
            span=self.exposure[camera] * self.dynamics_hz,
            years=self.epoch[camera] + end.time / YEAR,
            position=end.position_N,
            velocity=end.velocity_N - end.sun_velocity_N,
            sun=end.sun_N,
            moon=end.moon_N,
            pole=end.dcm_PN[..., 2, :],
            illumination=end.illumination,
        )

    def frames(
        self,
        rows: Truth,
        camera: Tensor,
        generator: torch.Generator | None,
        faults: dict[str, Tensor] | None = None,
        temperature: Tensor | None = None,
    ) -> Tensor:
        """Images [B, H, W] for truth rows [B, T]. ``faults`` holds fields of ``Effects`` [B]."""
        e = faults or {}
        scene = self.scene(rows, camera, e.get("tilt"))
        frames = self.renderer.render(scene, generator, e.get("passed"), temperature, e.get("hot"))
        if generator is not None and any(k in e for k in ("bias", "noise", "step", "corrupt")):
            frames = self._disturb(frames, camera, e, generator)
        return frames

    def _disturb(self, frames: Tensor, camera: Tensor, e: dict[str, Tensor], generator) -> Tensor:
        def each(name: str) -> Tensor:
            return e[name].reshape(-1, 1, 1).float()

        x = frames.float()
        if "bias" in e:
            x += each("bias")
        if "noise" in e:
            # Failing electronics: half of it stays in place, as stripes and grain, for good.
            pixel, column = self._pattern(camera)
            flicker = torch.randn_like(x, generator=generator)
            x += each("noise") * (math.sqrt(0.5) * flicker + 0.5 * pixel + 0.5 * column)
        if "step" in e:
            x = quantize(x, each("step"))
        out = x.round_().clamp_(0, self.renderer.top).to(torch.uint16)
        if "corrupt" in e:  # a band of rows holds random counts, always the same rows of a camera
            chance = torch.rand(len(x), generator=generator, dtype=DTYPE, device=x.device)
            where = [scatter(self.renderer.seeds[camera], torch.tensor(k)) for k in (71, 72)]
            for i in (chance < e["corrupt"]).nonzero()[:, 0].tolist():
                first = int(where[0][i] * x.shape[1])
                last = first + 1 + int(where[1][i] * x.shape[1] / 2)
                band = out[i, first:last]
                band.copy_(
                    torch.randint(
                        0, self.renderer.top + 1, band.shape, generator=generator, device=x.device
                    ).to(torch.uint16)
                )
        return out

    def _pattern(self, camera: Tensor) -> tuple[Tensor, Tensor]:
        """Lasting grain [B, H, W] and stripes [B, 1, W] of failing electronics, one sigma each."""
        h, w = self.renderer.height, self.renderer.width
        seed = self.renderer.seeds[camera][:, None, None]
        at = torch.arange((h + 1) * w, device=camera.device).view(1, h + 1, w)
        both = normal(at, seed, 40).float()
        return both[:, 1:], both[:, :1]

    def corrupted(self, value, hit):
        return value  # already done in frames()

    def measure(self, truth):
        shape = truth.shape[0], self.n
        valid = torch.ones(shape, dtype=torch.bool, device=self.device)
        if not self.draw:
            return torch.zeros(*shape, 0, 0, dtype=self.dtype, device=self.device), valid
        wanted = torch.ones_like(valid) if self.now.due is None else self.now.due
        sample, camera = wanted.nonzero(as_tuple=True)
        rows = Truth(truth.data[sample, :, camera], truth.layout)
        e, faults = self.faults, {}
        if e is not None:
            chosen = {
                k: getattr(e, k)
                for k in ("tilt", "passed", "hot", "bias", "noise", "step", "corrupt")
            }
            faults = {k: v[sample, camera] for k, v in chosen.items() if v is not None}
        warm = self.temperature().expand(shape)[sample, camera] if self.warm_at.size else None
        frames = self.frames(rows, camera, self.generator, faults, warm)
        if self.now.due is None:
            return frames.unflatten(0, shape), valid
        out = torch.zeros(*shape, *self.shape, dtype=self.dtype, device=self.device)
        return put(out, (sample, camera), frames), valid

    def absorb(self, index, other):
        super().absorb(index, other)
        self.history = max(self.history, other.history)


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
