"""Thousands of spacecraft on a GPU, with the interface of :class:`~satgym.physics.pool.SimPool`.

Truth rows stay on the GPU as PyTorch tensors, so sensors and networks can use them without a copy.
Basilisk stays the reference: this gives the same motion to within the limits that
``satgym validate`` checks. It has no thrusters and no Vizard recordings.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Self

import numpy as np
import torch
from torch import Tensor

from satgym.config.schema import FIELD_MODEL_END, FIELD_MODEL_START, Scenario
from satgym.physics.spacecraft_sim import initial_state, layout_for, spice_time
from satgym.physics.support_data import prefetch

try:
    import pymsis
    import warp as wp
except ImportError as e:
    raise ImportError("GPU physics needs two more packages: pip install -e .[gpu]") from e

wp.config.quiet = True
wp.init()
from satgym.physics import kernels as K

NODE_S = 21600.0  # Hermite interpolation of the Moon is then good to 11 m
AIR_S = 30.0  # between calls of the atmosphere model, which runs on the CPU
LEGENDRE = [
    (n, m) for n in range(K.DEGREE + 1) for m in range(n + 1)
]  # every term a harmonic field may have


def ephemeris() -> dict[str, np.ndarray]:
    """Position and velocity of the Sun and Moon from SPICE, every 6 h over the supported years."""
    from Basilisk.utilities.supportDataTools.dataFetcher import DataFile, get_path

    data = DataFile.EphemerisData
    kernels = [str(get_path(f)) for f in (data.de430, data.naif0012)]
    saved = Path(kernels[0]).with_name("satgym_sun_moon_v1.npz")
    if saved.exists():
        with np.load(saved) as f:
            return dict(f)
    from Basilisk.topLevelModules import pyswice as spice

    for path in kernels:
        spice.furnsh_c(path)
    et, light, state = spice.new_doubleArray(1), spice.new_doubleArray(1), spice.new_doubleArray(6)
    spice.str2et_c(spice_time(FIELD_MODEL_START), et)
    first = spice.doubleArray_getitem(et, 0)
    count = round((FIELD_MODEL_END - FIELD_MODEL_START).total_seconds() / NODE_S) + 2
    out = {}
    for body in ("sun", "moon"):
        rows = np.empty((count, 2, 3))
        for k in range(count):
            spice.spkezr_c(body, first + k * NODE_S, "J2000", "NONE", "earth", state, light)
            rows[k] = 1e3 * np.reshape(
                [spice.doubleArray_getitem(state, j) for j in range(6)], (2, 3)
            )
        out[body] = rows
    for path in reversed(kernels):
        spice.unload_c(path)
    part = saved.with_suffix(f".{np.random.default_rng().integers(2**62)}.npz")
    np.savez(part, **out)
    part.replace(saved)  # several processes may do this at once
    return out


def gravity_field(degree: int) -> tuple[np.ndarray, np.ndarray]:
    """GGM03S coefficients without normalisation, at ``degree * ORDERS + order``."""
    from Basilisk.utilities.supportDataTools.dataFetcher import DataFile, get_path

    c, s = np.zeros((2, (K.DEGREE + 2) * K.ORDERS))
    for line in Path(get_path(DataFile.LocalGravData.GGM03S)).read_text().splitlines()[1:]:
        n, m, a, b, *_ = line.split(",")
        n, m = int(n), int(m)
        if n > degree:
            break
        size = (1 if m == 0 else 2) * (2 * n + 1) * math.factorial(n - m) / math.factorial(n + m)
        at = n * K.ORDERS + m
        c[at], s[at] = float(a) * math.sqrt(size), float(b) * math.sqrt(size)
    return c, s


class FieldModel:
    """WMM2025 coefficients at a date, with the same random errors that Basilisk's file gets."""

    def __init__(self):
        from Basilisk.utilities.supportDataTools.dataFetcher import DataFile, get_path

        lines = Path(get_path(DataFile.MagneticFieldData.WMM)).read_text().splitlines()
        rows = [x.split() for x in lines[1:]]
        rows = np.array([[float(v) for v in x] for x in rows if len(x) == 6 and int(x[0]) < 99])
        self.n, self.m = rows[:, 0].astype(int), rows[:, 1].astype(int)
        self.g, self.h, self.g_rate, self.h_rate = rows[:, 2:].T
        self.at = self.n * K.ORDERS + self.m
        self.size = np.array(
            [
                math.sqrt((1 if m == 0 else 2) * math.factorial(n - m) / math.factorial(n + m))
                for n, m in zip(self.n, self.m, strict=True)
            ]
        )
        low = self.n <= 6
        self.low = np.flatnonzero(low)
        n = self.n[low]
        self.spread = 1 / np.sqrt(6 * (n + 1) * (2 * n + 1))
        # One draw for g and, unless the order is zero, one for h, term after term.
        self.g_draw = np.cumsum([0, *(1 + (self.m[low] > 0))])[:-1]
        self.draws = int((1 + (self.m[low] > 0)).sum())

    def __call__(self, scenario: Scenario) -> tuple[np.ndarray, np.ndarray]:
        g, h = self.g.copy(), self.h.copy()
        error = scenario.environment.magnetic_error_nt
        if error:
            z = np.random.default_rng([scenario.seed, 0x3A6]).normal(size=self.draws)
            g[self.low] = np.round(g[self.low] + error * self.spread * z[self.g_draw], 4)
            later = np.minimum(self.g_draw + 1, self.draws - 1)
            off = np.where(self.m[self.low] > 0, error * self.spread * z[later], 0.0)
            h[self.low] = np.round(h[self.low] + off, 4)
        t = scenario.epoch
        begins = datetime(t.year, 1, 1, tzinfo=UTC)
        length = (datetime(t.year + 1, 1, 1, tzinfo=UTC) - begins).total_seconds()
        years = t.year - 2025 + (t - begins).total_seconds() / length
        out = np.zeros((2, 13 * K.ORDERS))
        out[0, self.at] = (g + years * self.g_rate) * self.size
        out[1, self.at] = (h + years * self.h_rate) * self.size
        return out[0], out[1]


def earth_axes(t: np.ndarray) -> np.ndarray:
    """[PN] at seconds since 2025-01-01 UTC. Same formula as the kernel."""
    angle, spin, century = _EARTH
    c = century + t / 3155760000.0
    lean, node = np.radians(0.557 * c), np.pi / 2 - np.radians(0.641 * c)
    cn, sn, cl, sl = np.cos(node), np.sin(node), np.cos(lean), np.sin(lean)
    x = np.stack([cn, sn, 0 * cn], -1)
    y = np.stack([-sn * cl, cn * cl, sl], -1)
    z = np.stack([sn * sl, -cn * sl, cl], -1)
    c, s = np.cos(angle + spin * t)[..., None], np.sin(angle + spin * t)[..., None]
    return np.stack([c * x + s * y, c * y - s * x, z], -2)


def _earth_angle() -> tuple[float, float, float]:
    """From earth_rotation.tpc. SPICE counts days of dynamical time, 69.184 s ahead of UTC."""
    text = (Path(__file__).parent / "earth_rotation.tpc").read_text()
    prime, rate = (float(x) for x in text.split("BODY399_PM = (")[1].split(")")[0].split()[:2])
    days = (FIELD_MODEL_START - datetime(2000, 1, 1, 12, tzinfo=UTC)).total_seconds() / 86400
    days += 69.184 / 86400
    angle = math.radians((prime + rate * days) % 360)
    return angle, math.radians(rate) / 86400, days / 36525


_EARTH = _earth_angle()


def two_body(r: np.ndarray, v: np.ndarray, dt: np.ndarray, steps: int = 3):
    """Where spacecraft will be, near enough to look up the air there."""
    h = (dt / steps)[:, None]

    def pull(x):
        return -K.MU_EARTH * x / np.linalg.norm(x, axis=-1, keepdims=True) ** 3

    for _ in range(steps):
        a = pull(r)
        middle = r + h / 2 * v
        b = pull(middle)
        r, v = (
            r + h * v + h * h / 6 * (a + 2 * b),
            v + h / 6 * (a + 4 * b + pull(r + h * v + h * h / 2 * b)),
        )
    return r


def log_density(r_P: np.ndarray, epochs: np.ndarray, activity: np.ndarray) -> np.ndarray:
    """Logarithm of the NRLMSISE-00 density (kg/m^3) at Earth-fixed positions."""
    a, e2 = 6378137.0, 6.69437999014e-3
    rho = np.hypot(r_P[:, 0], r_P[:, 1])
    lat = np.arctan2(r_P[:, 2], rho * (1 - e2))
    for _ in range(4):
        n = a / np.sqrt(1 - e2 * np.sin(lat) ** 2)
        lat = np.arctan2(r_P[:, 2] + e2 * n * np.sin(lat), rho)
    s, c = np.sin(lat), np.cos(lat)
    height = (rho * c + r_P[:, 2] * s - a * np.sqrt(1 - e2 * s * s)) / 1e3
    out = pymsis.calculate(
        epochs,
        np.degrees(np.arctan2(r_P[:, 1], r_P[:, 0])),
        np.degrees(lat),
        height,
        activity[:, 0],
        activity[:, 1],
        np.repeat(activity[:, 2:3], 7, 1),
        version=0,
    )
    return np.log(np.asarray(out).reshape(len(r_P), -1)[:, 0])


class GpuPool:
    """Step ``len(scenarios)`` spacecraft in lockstep on ``device``, which may also be ``"cpu"``.

    All scenarios must share rates and actuator counts. :meth:`step` returns truth rows
    [ticks, n, width] as a tensor. It is a new one each time, so callers may keep it.
    """

    def __init__(self, scenarios: Sequence[Scenario], device="cuda"):
        if not scenarios:
            raise ValueError("no scenarios")
        self.layout, self.n = layout_for(scenarios[0]), len(scenarios)
        self.device = torch.device(device)
        if self.device.type == "cuda" and self.device.index is None:
            self.device = torch.device("cuda", torch.cuda.current_device())
        timing = scenarios[0].timing
        self._timing = timing.dynamics_hz, timing.control_hz, timing.environment_hz
        if self.layout.n_thrusters:
            raise ValueError("GPU physics has no thrusters; use physics='basilisk'")
        if max(self.layout.n_torquers, self.layout.n_wheels) > K.UNITS:
            raise ValueError(f"GPU physics has at most {K.UNITS} coils and {K.UNITS} wheels")
        prefetch()
        self.dt = 1 / timing.dynamics_hz
        self._field = FieldModel()
        self._activity = np.zeros((self.n, 3))  # f107, its average, ap
        self._scale = np.zeros(self.n)
        self._magnetic = np.zeros(self.n)  # 0 where the residual dipole is switched off
        self._epochs = np.zeros(self.n, "datetime64[ms]")
        self._offset = np.zeros(self.n)
        self._changes: dict[int, list] = {}
        self._next = np.full(self.n, np.inf)  # when each spacecraft's next change is due, s
        self._ticks = np.zeros(self.n, np.int64)
        self._air_until = 0.0  # how long the present densities last, s
        self._facets = max(len(s.spacecraft.facets()) for s in scenarios)
        self._degree = 0
        self._allocate(scenarios)
        self._build_world(timing, max(self._gravity(s)[0] for s in scenarios))
        self.initial = self.reset(dict(enumerate(scenarios)))[None]

    # ------------------------------------------------------------ memory

    def _allocate(self, scenarios: Sequence[Scenario]) -> None:
        """Tensors for constants and state. The kernels see the same memory."""
        n, f = self.n, self._facets
        c, w = max(1, self.layout.n_torquers), max(1, self.layout.n_wheels)
        terms = 13 * K.ORDERS
        constants = {
            "epoch": (n,), "mass": (n,), "com": (n, 3), "inertia": (n, 3, 3), "turn": (n, 3, 3),
            "switches": (n, 6), "residual": (n, 3), "sensor_power": (n,), "drag_coefficient": (n,),
            "facet_area": (n, f), "facet_normal": (n, f, 3), "facet_position": (n, f, 3),
            "facet_specular": (n, f), "facet_diffuse": (n, f), "field_g": (n, terms),
            "field_h": (n, terms), "coil_axis": (n, c, 3), "coil": (n, 6), "wheel_axis": (n, w, 3),
            "wheel_gain": (n, w), "wheel": (n, 6 * w),
        }  # fmt: skip
        state = {
            "tick": (n,), "r": (n, 3), "v": (n, 3), "q": (n, 4), "w": (n, 3), "speed": (n, w),
            "dipole": (n, c), "core": (n, c), "field": (n, 3), "sun": (n, 3), "sun_velocity": (n, 3),
            "moon": (n, 3), "light": (n,), "density": (n,), "air": (n, 3), "basis": (n, 3, 3),
        }  # fmt: skip
        self.constants = {k: self._new(K.Craft, k, shape) for k, shape in constants.items()}
        self.state = {k: self._new(K.State, k, shape) for k, shape in state.items()}
        self._craft = self._fill(K.Craft, self.constants)
        self._state = self._fill(K.State, self.state)

    def _new(self, kind, name: str, shape: tuple[int, ...]) -> Tensor:
        return torch.zeros(shape, dtype=self._number(kind, name), device=self.device)

    @staticmethod
    def _number(kind, name: str) -> torch.dtype:
        """The PyTorch type of the numbers in one array of a kernel struct."""
        dtype = kind.vars[name].type.dtype
        return wp.dtype_to_torch(getattr(dtype, "_wp_scalar_type_", dtype))

    @staticmethod
    def _fill(kind, tensors: dict[str, Tensor]):
        """A kernel struct whose arrays share memory with ``tensors``."""
        struct = kind()
        for name, x in tensors.items():
            setattr(struct, name, wp.from_torch(x, dtype=kind.vars[name].type.dtype))
        return struct

    def _build_world(self, timing, degree: int) -> None:
        self._degree = degree
        c, s = gravity_field(degree)
        sky = ephemeris()
        from Basilisk.utilities.simIncludeGravBody import BODY_DATA

        self._shared = {
            k: torch.as_tensor(v, dtype=self._number(K.World, k), device=self.device)
            for k, v in {"gravity_c": c, "gravity_s": s, **sky}.items()
        }
        w = self._world = self._fill(K.World, self._shared)
        w.dt, w.env_ticks = self.dt, round(timing.dynamics_hz / timing.environment_hz)
        w.n_coils, w.n_wheels = self.layout.n_torquers, self.layout.n_wheels
        w.n_facets, w.node_s = self._facets, NODE_S
        w.mu_sun, w.mu_moon = BODY_DATA["sun"].mu, BODY_DATA["moon"].mu
        w.earth_angle = wp.vec3d(*_EARTH)

    # ------------------------------------------------------------ scenarios

    @staticmethod
    def _gravity(s: Scenario) -> tuple[int, bool]:
        env = s.environment
        degree = {"point": 0, "J2": 2}.get(env.gravity, env.gravity_degree)
        if degree > K.DEGREE:
            raise ValueError(f"GPU physics has gravity up to degree {K.DEGREE}")
        return degree, env.gravity == "J2"

    def _describe(self, i: int, s: Scenario) -> dict[str, np.ndarray]:
        """Constants and starting state of one spacecraft."""
        craft, env, act = s.spacecraft, s.environment, s.spacecraft.actuators
        degree, only_j2 = self._gravity(s)
        facets = craft.facets()
        if layout_for(s) != self.layout or len(facets) > self._facets or degree > self._degree:
            raise ValueError(f"scenario for spacecraft {i} does not fit this batch")
        t = s.timing
        if self._timing != (t.dynamics_hz, t.control_hz, t.environment_hz):
            raise ValueError(f"scenario for spacecraft {i} has other rates than this batch")
        inertia = craft.inertia()
        r, v = initial_state(s, K.MU_EARTH)
        air = env.atmosphere
        self._activity[i] = air.f107, air.f107_average, air.ap
        self._scale[i] = air.density_scale
        self._magnetic[i] = env.residual_dipole
        self._epochs[i] = np.datetime64(s.epoch.replace(tzinfo=None), "ms")
        self._offset[i] = (s.epoch - FIELD_MODEL_START).total_seconds()
        plans = [
            c for c in s.changes
            if c.path == "spacecraft.residual_dipole_a_m2" or c.path.startswith("environment.atmosphere.")
        ]  # fmt: skip
        self._changes[i] = sorted(plans, key=lambda c: c.time_s)
        self._next[i] = min((c.time_s for c in plans), default=np.inf)
        q = np.array(s.attitude.q_BN, float)
        pad = self._facets - len(facets)

        def column(values, blank) -> np.ndarray:
            return np.array([*values, *[blank] * pad], float)

        g, h = self._field(s)
        out = {
            "epoch": self._offset[i], "mass": craft.mass_kg, "com": craft.center_of_mass_m,
            "inertia": inertia, "residual": np.array(craft.residual_dipole_a_m2) * env.residual_dipole,
            "switches": [degree, only_j2, env.third_body, env.drag, env.solar_pressure, env.gravity_gradient],
            "sensor_power": sum(x.power_w for x in craft.sensors.values()),
            "drag_coefficient": craft.drag_coefficient, "field_g": g, "field_h": h,
            "facet_area": column((f.area_m2 for f in facets), 0.0),
            "facet_normal": column((np.array(f.normal) / np.linalg.norm(f.normal) for f in facets), [0.0] * 3),
            "facet_position": column((f.position_m for f in facets), [0.0] * 3),
            "facet_specular": column((craft.specular if f.specular is None else f.specular for f in facets), 0.0),
            "facet_diffuse": column((craft.diffuse if f.diffuse is None else f.diffuse for f in facets), 0.0),
            "tick": 0, "r": r, "v": v, "q": q / np.linalg.norm(q) * (1 if q[0] >= 0 else -1),
            "w": s.attitude.omega_rad_s,
        }  # fmt: skip
        if m := act.magnetorquers:
            out["coil_axis"] = m.true_axes() * m.gains()[:, None]
            out["coil"] = [
                m.max_dipole,
                m.time_constant_s,
                m.deadband,
                m.drive == "on_off",
                m.power_w,
                m.remanence,
            ]
        if w := act.wheels:
            axes = w.true_axes()
            top = w.max_speed_rpm * np.pi / 30
            one = [
                w.inertia_kg_m2,
                w.max_torque_nm,
                top,
                w.coulomb_friction_nm,
                w.viscous_friction_nm_s,
                w.idle_power_w,
            ]
            out["wheel_axis"], out["wheel_gain"], out["wheel"] = axes, w.gains(), one * w.count
            out["speed"] = np.array(w.initial_speed_rpm or [0.0] * w.count) * np.pi / 30
            inertia = inertia - w.inertia_kg_m2 * axes.T @ axes
        out["turn"] = np.linalg.inv(inertia)
        return out

    def reset(self, scenarios: Mapping[int, Scenario]) -> Tensor:
        """Restart the given spacecraft. Returns their first truth rows, in the order given."""
        index = list(scenarios)
        rows = [self._describe(i, s) for i, s in scenarios.items()]
        at = torch.tensor(index, device=self.device)
        self.state["dipole"][at] = 0
        self.state["core"][at] = 0
        for name in rows[0]:
            target = self.constants.get(name, self.state.get(name))
            values = torch.from_numpy(np.stack([np.asarray(r[name], float) for r in rows]))
            target[at] = values.to(self.device, target.dtype).reshape(len(index), *target.shape[1:])
        self._ticks[index] = 0
        self._breathe(np.array(index))
        return self._begin(at)

    def _begin(self, at: Tensor) -> Tensor:
        rows = self._rows(1)
        self._launch(
            K.begin,
            len(at),
            [wp.from_torch(at.int()), self._craft, self._world, self._state, wp.from_torch(rows)],
        )
        return rows[0, at]

    def restart(self, index: Tensor, q_BN: Tensor, omega_B: Tensor) -> Tensor:
        """Give some spacecraft a new attitude and body rate, and leave everything else as it is.

        Much faster than :meth:`reset`, because nothing leaves the GPU. Returns truth rows.
        """
        self.state["q"][index], self.state["w"][index] = q_BN, omega_B
        return self._begin(index)

    # ------------------------------------------------------------ running

    def _breathe(self, index: np.ndarray) -> None:
        """Ask the atmosphere model for the density now and ``AIR_S`` later, for some spacecraft."""
        r = self.state["r"].cpu().numpy()[index]
        v = self.state["v"].cpu().numpy()[index]
        now = self._ticks[index] * self.dt
        logs = []
        for later in (0.0, AIR_S):
            p = two_body(r, v, np.full(len(index), later)) if later else r
            seconds = now + later
            p = np.einsum("nij,nj->ni", earth_axes(self._offset[index] + seconds), p)
            dates = self._epochs[index] + (seconds * 1e3).astype("timedelta64[ms]")
            logs.append(log_density(p, dates, self._activity[index]))
        with np.errstate(divide="ignore"):
            scale = np.log(self._scale[index])
        air = np.stack([now, logs[0] + scale, (logs[1] - logs[0]) / AIR_S], -1)
        at = torch.from_numpy(index).to(self.device)
        self.state["air"][at] = torch.from_numpy(air).to(self.device)

    def _apply_changes(self) -> None:
        """Values that change during an episode, for the spacecraft whose time has come."""
        breathe = []
        for i in np.flatnonzero(self._next <= self._ticks * self.dt + 1e-9):
            plan, now = self._changes[i], self._ticks[i] * self.dt + 1e-9
            while plan and plan[0].time_s <= now:
                c = plan.pop(0)
                if c.path.startswith("environment.atmosphere."):
                    self._activity[i, {"f107": 0, "ap": 2}[c.path.split(".")[-1]]] = c.value
                    breathe.append(i)
                else:
                    x = torch.tensor(c.value, dtype=torch.float32, device=self.device)
                    self.constants["residual"][i] = x * self._magnetic[i]
            self._next[i] = plan[0].time_s if plan else np.inf
        if breathe:
            self._breathe(np.unique(breathe))

    def step(self, commands=None, ticks: int = 1, health=None) -> Tensor:
        """Hold ``commands`` [n, command_width] for ``ticks``. Returns rows [ticks, n, width].

        ``health`` is the fraction of its output that each actuator still delivers.
        """
        shape = self.n, self.layout.command_width
        commands = self._matrix(commands, 0.0, shape)
        health = self._matrix(health, 1.0, shape)
        self._apply_changes()
        if self._air_until < ticks * self.dt - 1e-9:
            self._breathe(np.arange(self.n))
            # Without drag the density only fills a column of the truth.
            drag = bool(self.constants["switches"][:, 3].any())
            self._air_until = AIR_S if drag else 20 * AIR_S
        rows = self._rows(ticks)
        self._launch(
            K.advance,
            self.n,
            [
                ticks,
                wp.from_torch(commands),
                wp.from_torch(health),
                self._craft,
                self._world,
                self._state,
                wp.from_torch(rows),
            ],
        )
        self._ticks += ticks
        self._air_until -= ticks * self.dt
        return rows

    def _matrix(self, x, blank: float, shape: tuple[int, int]) -> Tensor:
        if x is None:
            return torch.full(shape, blank, dtype=torch.float64, device=self.device)
        x = torch.as_tensor(x, dtype=torch.float64, device=self.device).contiguous()
        if x.shape != shape:
            raise ValueError(f"expected an array of shape {shape}")
        return x

    def _rows(self, ticks: int) -> Tensor:
        size = ticks, self.n, self.layout.width
        return torch.zeros(size, dtype=torch.float64, device=self.device)

    def _launch(self, kernel, count: int, inputs: list) -> None:
        device = wp.device_from_torch(self.device)
        if device.is_cuda:  # in line with PyTorch's own work
            with wp.ScopedStream(wp.stream_from_torch(self.device)):
                wp.launch(kernel, count, inputs, device=device)
        else:
            wp.launch(kernel, count, inputs, device=device)

    def close(self) -> None:
        """Nothing to stop. Here because other pools need it."""

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc) -> None:
        self.close()
