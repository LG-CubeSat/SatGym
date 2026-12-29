"""Compare the simulator with references that share no code with it.

Each function returns checks, and each check passes when ``measured <= limit``. Needs the
``validation`` extra.
"""

from __future__ import annotations

import json
import math
import time
import traceback
import warnings
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from multiprocessing import get_context
from pathlib import Path

import numpy as np

from cubesat_adcs.config import ScenarioTemplate
from cubesat_adcs.config.loader import merge
from cubesat_adcs.physics.spacecraft_sim import SpacecraftSim, rotate
from cubesat_adcs.physics.support_data import prefetch

MU = 3.986004418e14
RE = 6378137.0
J2 = 1.0826267e-3
AU = 1.495978707e11
SUN_RADIUS = 6.957e8
SOLAR_PRESSURE = 1361.0 / 299792458.0
EARTH_RATE = 7.292115e-5

QUIET = {
    "gravity": "point",
    "third_body": False,
    "drag": False,
    "solar_pressure": False,
    "gravity_gradient": False,
    "residual_dipole": False,
}
COARSE = {"dynamics_hz": 10, "environment_hz": 10, "control_hz": 10}


@dataclass(frozen=True)
class Check:
    name: str
    measured: float
    limit: float
    unit: str
    reference: str

    @property
    def passed(self) -> bool:
        return bool(self.measured <= self.limit)


def _scenario(changes: dict | None = None, **environment):
    base = {
        "include": "preset:cubesat_3u",
        "epoch": "2026-03-20T12:00:00Z",
        "duration_s": 86400,
        "orbit": {"type": "keplerian", "altitude_km": 500, "inclination_deg": 51.6},
        "environment": QUIET | environment,
    }
    return ScenarioTemplate(merge(base, changes or {})).sample()


def _run(scenario, seconds: float, every: int = 1) -> dict[str, np.ndarray]:
    sim = SpacecraftSim(scenario)
    rows, block = [sim.initial], every * max(1, round(6000 / every))
    for _ in range(math.ceil(round(seconds / sim.dt) / block)):
        rows.append(sim.step(None, block)[every - 1 :: every])
    rows = np.concatenate(rows)
    return {name: rows[:, s] for name, s in sim.layout.slices.items()}


def _angle(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Angle between rows, in degrees, accurate when small."""
    a = a / np.linalg.norm(a, axis=-1, keepdims=True)
    b = b / np.linalg.norm(b, axis=-1, keepdims=True)
    return np.degrees(
        2 * np.arctan2(np.linalg.norm(a - b, axis=-1), np.linalg.norm(a + b, axis=-1))
    )


def _astropy_time(epoch: datetime, seconds):
    from astropy import units as u
    from astropy.time import Time
    from astropy.utils import iers

    iers.conf.auto_download = False
    return Time(epoch.replace(tzinfo=None), scale="utc") + np.asarray(seconds) * u.s


def _astropy_body(name: str, t) -> np.ndarray:
    """Position relative to the Earth's centre (m), ICRF axes, no light time."""
    from astropy import units as u
    from astropy.coordinates import get_body_barycentric

    d = get_body_barycentric(name, t) - get_body_barycentric("earth", t)
    return d.xyz.to_value(u.m).T


def _axes(title: str, x: str, y: str):
    from matplotlib.figure import Figure

    fig = Figure(figsize=(7.2, 4.0), dpi=150, layout="constrained", facecolor="white")
    ax = fig.subplots()
    ax.set_title(title, loc="left", fontsize=11, color="#191919")
    ax.set_xlabel(x, color="#666666")
    ax.set_ylabel(y, color="#666666")
    ax.tick_params(colors="#666666", length=0, which="both")
    ax.grid(color="#e6e6e6", linewidth=0.6)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color("#b3b3b3")
    return fig, ax


BLUE, ORANGE = "#257de0", "#f47230"

# ---------------------------------------------------------------- dynamics and orbit


def torque_free(plots: Path | None = None) -> list[Check]:
    inertia = np.diag([0.042, 0.038, 0.0067])
    s = _scenario(
        {
            "spacecraft": {"inertia_kg_m2": np.diag(inertia).tolist()},
            "attitude": {"omega_rad_s": [0.08, -0.06, 0.045]},
        }
    )
    c = _run(s, 5677, every=100)
    back = c["q_BN"] * [1, -1, -1, -1]
    h = rotate(back, c["omega_B"] @ inertia)
    energy = ((c["omega_B"] @ inertia) * c["omega_B"]).sum(1)
    drift = np.linalg.norm(h - h[0], axis=1).max() / np.linalg.norm(h[0])
    return [
        Check("Torque-free angular momentum drift, one orbit", drift, 1e-8, "", "conservation law"),
        Check(
            "Torque-free rotational energy drift, one orbit",
            np.abs(energy / energy[0] - 1).max(),
            1e-8,
            "",
            "conservation law",
        ),
    ]


def nodal_regression(plots: Path | None = None) -> list[Check]:
    c = _run(_scenario({"timing": COARSE}, gravity="J2"), 8 * 5677, every=100)
    r, v = c["position_N"], c["velocity_N"]
    pole = c["dcm_PN"][:, 6:9]
    h = np.cross(r, v)
    node = np.cross(pole, h)
    x = np.array([1.0, 0, 0])
    e1 = x - (pole @ x)[:, None] * pole
    e1 /= np.linalg.norm(e1, axis=1, keepdims=True)
    raan = np.unwrap(np.arctan2((node * np.cross(pole, e1)).sum(1), (node * e1).sum(1)))
    a = 1 / (2 / np.linalg.norm(r, axis=1) - (v * v).sum(1) / MU)
    ecc = np.linalg.norm(np.cross(v, h) / MU - r / np.linalg.norm(r, axis=1)[:, None], axis=1)
    inc = np.arccos((h * pole).sum(1) / np.linalg.norm(h, axis=1))
    a, ecc, inc = a.mean(), ecc.mean(), inc.mean()
    t = c["time"][:, 0]
    period = 2 * np.pi * np.sqrt(a**3 / MU)
    whole = t <= period * math.floor(t[-1] / period)
    measured = np.polyfit(t[whole], raan[whole], 1)[0]
    p = a * (1 - ecc**2)
    analytic = -1.5 * J2 * np.sqrt(MU / a**3) * (RE / p) ** 2 * np.cos(inc)
    if plots:
        fig, ax = _axes(
            "J2 turns the orbit plane at the predicted rate", "Time (h)", "Change in node (deg)"
        )
        ax.plot(t / 3600, np.degrees(raan - raan[0]), color=BLUE, lw=2, label="Simulator")
        line = np.degrees(analytic) * t
        ax.plot(t / 3600, line, color=ORANGE, lw=1.5, ls=(0, (4, 3)), label="First-order theory")
        ax.legend(frameon=False, labelcolor="#191919", loc="upper right")
        fig.savefig(plots / "nodal_regression.png")
    error = 100 * abs(measured / analytic - 1)
    return [Check("J2 nodal regression rate", error, 1.0, "%", "first-order secular theory")]


def tle(plots: Path | None = None) -> list[Check]:
    from astropy import units as u
    from astropy.coordinates import GCRS, TEME, CartesianDifferential, CartesianRepresentation
    from sgp4.api import Satrec

    # ISS-like elements at the scenario epoch. SGP4 ignores the checksums.
    l1 = "1 25544U 98067A   26079.50000000  .00016717  00000-0  10270-3 0  9008"
    l2 = "2 25544  51.6400 208.9163 0006703  69.9862  25.2906 15.49560532    17"
    base = _scenario()
    orbit = {"type": "tle", "line1": l1, "line2": l2}
    scenario = type(base).model_validate(base.model_dump(mode="json") | {"orbit": orbit})
    c = SpacecraftSim(scenario)
    row, col = c.initial[0], c.layout.slices
    t = _astropy_time(scenario.epoch, 0.0)
    _, r, v = Satrec.twoline2rv(l1, l2).sgp4(t.jd1, t.jd2)
    rep = CartesianRepresentation(r * u.km, differentials=CartesianDifferential(v * u.km / u.s))
    ref = TEME(rep, obstime=t).transform_to(GCRS(obstime=t)).cartesian.xyz.to_value(u.m)
    error = np.linalg.norm(row[col["position_N"]] - ref)
    return [Check("Start position from a TLE", error, 20, "m", "sgp4 and astropy frames")]


# ---------------------------------------------------------------- environment


def ephemeris(plots: Path | None = None) -> list[Check]:
    import erfa

    start = datetime(2025, 1, 2, tzinfo=UTC)
    sun, moon, earth = [], [], []
    for i in range(40):
        epoch = start + timedelta(days=45.3 * i)
        sim = SpacecraftSim(_scenario({"epoch": epoch.isoformat()}))
        c = {k: sim.initial[0, v] for k, v in sim.layout.slices.items()}
        t = _astropy_time(epoch, 0.0)
        r = c["position_N"]
        sun.append(_angle(c["sun_N"] - r, _astropy_body("sun", t) - r))
        moon.append(_angle(c["moon_N"] - r, _astropy_body("moon", t) - r))
        # UT1 is taken as UTC, which is within 0.9 s, or 0.004 deg of rotation.
        ref = erfa.c2t06a(t.tt.jd1, t.tt.jd2, t.utc.jd1, t.utc.jd2, 0.0, 0.0)
        turn = c["dcm_PN"].reshape(3, 3) @ ref.T
        skew = [turn[2, 1] - turn[1, 2], turn[0, 2] - turn[2, 0], turn[1, 0] - turn[0, 1]]
        earth.append(np.degrees(np.arcsin(np.linalg.norm(skew) / 2)))
    return [
        Check("Sun direction, 40 dates in 2025-2029", max(sun), 0.01, "deg", "astropy"),
        Check("Moon direction, 40 dates in 2025-2029", max(moon), 0.01, "deg", "astropy"),
        Check("Earth orientation, 40 dates in 2025-2029", max(earth), 0.01, "deg", "ERFA IAU 2006"),
    ]


def magnetic_field(plots: Path | None = None) -> list[Check]:
    import ppigrf

    orbit = {"altitude_km": 500, "inclination_deg": 97.5, "raan_deg": 40}
    s = _scenario({"timing": COARSE, "orbit": orbit})
    c = _run(s, 3 * 5677, every=100)
    dcm = c["dcm_PN"].reshape(-1, 3, 3)
    r = np.einsum("tij,tj->ti", dcm, c["position_N"])
    field = np.einsum("tij,tj->ti", dcm, c["field_N"])
    d = np.linalg.norm(r, axis=1)
    theta, phi = np.arccos(r[:, 2] / d), np.arctan2(r[:, 1], r[:, 0])
    parts = ppigrf.igrf_gc(
        d / 1e3, np.degrees(theta), np.degrees(phi), s.epoch.replace(tzinfo=None)
    )
    br, bt, bp = (np.asarray(x).ravel() * 1e-9 for x in parts)
    st, ct, sp, cp = np.sin(theta), np.cos(theta), np.sin(phi), np.cos(phi)
    ref = np.stack(
        [
            br * st * cp + bt * ct * cp - bp * sp,
            br * st * sp + bt * ct * sp + bp * cp,
            br * ct - bt * st,
        ],
        -1,
    )
    error = 100 * np.linalg.norm(field - ref, axis=1) / np.linalg.norm(ref, axis=1)
    if plots:
        fig, ax = _axes(
            "WMM2025 in the simulator against IGRF-14, three polar orbits",
            "Geocentric latitude (deg)",
            "Vector difference (% of field)",
        )
        ax.plot(90 - np.degrees(theta), error, ".", color=BLUE, ms=3)
        ax.set_ylim(0)
        fig.savefig(plots / "magnetic_field.png")
    return [Check("Magnetic field vector, polar orbit", error.max(), 1.0, "%", "IGRF-14, ppigrf")]


def eclipse(plots: Path | None = None) -> list[Check]:
    s = _scenario({"timing": COARSE})
    c = _run(s, 3 * 5677)
    t, r, lit = c["time"][:, 0], c["position_N"], c["illumination"][:, 0]
    # The Sun moves 4e-5 deg/s, so a coarse grid interpolates well.
    grid = np.linspace(t[0], t[-1], 200)
    at_grid = _astropy_body("sun", _astropy_time(s.epoch, grid))
    sun = np.stack([np.interp(t, grid, at_grid[:, i]) for i in range(3)], -1) - r
    d, to_sun = np.linalg.norm(r, axis=1), np.linalg.norm(sun, axis=1)
    apart = np.radians(_angle(-r, sun))
    earth, disc = np.arcsin(RE / d), np.arcsin(SUN_RADIUS / to_sun)
    out = []
    for name, gap, state in (
        ("penumbra", apart - earth - disc, lit < 1 - 1e-12),
        ("umbra", apart - earth + disc, lit <= 1e-12),
    ):
        i = np.flatnonzero(np.diff(np.sign(gap)))
        reference = t[i] + (t[i + 1] - t[i]) * gap[i] / (gap[i] - gap[i + 1])
        j = np.flatnonzero(np.diff(state.astype(int)))
        simulated = (t[j] + t[j + 1]) / 2
        same = len(simulated) == len(reference) >= 4
        error = np.abs(simulated - reference).max() if same else math.inf
        out.append(Check(f"Eclipse {name} entry and exit", error, 1.0, "s", "conical shadow"))
    return out


def density(plots: Path | None = None) -> list[Check]:
    import pymsis
    from astropy import units as u
    from astropy.coordinates import EarthLocation

    s = _scenario({"timing": COARSE})
    c = _run(s, 5677, every=300)
    dcm = c["dcm_PN"].reshape(-1, 3, 3)
    place = EarthLocation.from_geocentric(
        *np.einsum("tij,tj->ti", dcm, c["position_N"]).T, unit=u.m
    )
    start = np.datetime64(s.epoch.replace(tzinfo=None))
    dates = start + (c["time"][:, 0] * 1e3).astype("timedelta64[ms]")
    n, air = len(dates), s.environment.atmosphere
    out = pymsis.calculate(
        dates,
        place.lon.deg,
        place.lat.deg,
        place.height.to_value(u.km),
        np.full(n, air.f107),
        np.full(n, air.f107_average),
        np.full((n, 7), air.ap),
        version=0,
    )
    ref = np.asarray(out).reshape(n, -1)[:, 0]
    error = 100 * np.abs(c["density"][:, 0] / ref - 1).max()
    return [Check("Air density over one orbit", error, 1.0, "%", "NRLMSISE-00, pymsis")]


def disturbances(plots: Path | None = None) -> list[Check]:
    """Force and torque of each disturbance, one at a time, from hand-written formulas."""
    s = _scenario(
        {
            "attitude": {"q_BN": [0.8, 0.36, -0.48, 0.0]},
            "orbit": {"altitude_km": 400, "true_anomaly_deg": 60},
            "spacecraft": {"center_of_mass_m": [0.01, -0.015, 0.02]},
        }
    )
    craft = s.spacecraft
    inertia, com, mass = craft.inertia(), np.array(craft.center_of_mass_m), craft.mass_kg
    sides = [(np.array(f.normal), f.area_m2, np.array(f.position_m)) for f in craft.facets()]

    def gradient(r, v, b, sun, rho):
        n = r / np.linalg.norm(r)
        return np.zeros(3), 3 * MU / np.linalg.norm(r) ** 3 * np.cross(n, inertia @ n)

    def dipole(r, v, b, sun, rho):
        return np.zeros(3), np.cross(craft.residual_dipole_a_m2, b)

    def plates(force):
        f = np.array([force(n, a) for n, a, _ in sides])
        arms = np.array([p for _, _, p in sides]) - com
        return f.sum(0), np.cross(arms, f).sum(0)

    def drag(r, v, b, sun, rho):
        speed = np.linalg.norm(v)
        k = 0.5 * rho * craft.drag_coefficient * speed
        return plates(lambda n, a: -k * a * max(n @ v / speed, 0) * v)

    def sunlight(r, v, b, sun, rho):
        distance = np.linalg.norm(sun - r)
        d, p = (sun - r) / distance, SOLAR_PRESSURE * (AU / distance) ** 2

        def force(n, a):
            c = max(n @ d, 0)
            bounce = 2 * (craft.specular * c + craft.diffuse / 3) * n
            return -p * a * c * ((1 - craft.specular) * d + bounce)

        return plates(force)

    out = []
    for name, switch, model in (
        ("Gravity gradient", "gravity_gradient", gradient),
        ("Residual dipole", "residual_dipole", dipole),
        ("Drag", "drag", drag),
        ("Solar pressure", "solar_pressure", sunlight),
    ):
        environment = s.environment.model_copy(update={switch: True})
        sim = SpacecraftSim(s.model_copy(update={"environment": environment}))
        row = sim.step(None, 1)[0]
        c = {k: row[v] for k, v in sim.layout.slices.items()}
        q = c["q_BN"][None]
        r, v, b, sun = (
            rotate(q, c[k][None])[0] for k in ("position_N", "velocity_N", "field_N", "sun_N")
        )
        spin = rotate(q, np.array([[0, 0, EARTH_RATE]]))[0]
        force, torque = model(r, v - np.cross(spin, r), b, sun, c["density"][0])
        wd = c["omega_dot_B"]
        got = inertia @ wd
        error = np.linalg.norm(got - torque) / np.linalg.norm(torque)
        if force.any():
            pushed = mass * (c["accel_B"] + np.cross(wd, com))
            error = max(error, np.linalg.norm(pushed - force) / np.linalg.norm(force))
        out.append(Check(f"{name} force and torque", 100 * error, 1.0, "%", "hand formula"))
    return out


# ---------------------------------------------------------------- sensors and closed loop


def gyro_noise(plots: Path | None = None) -> list[Check]:
    """Allan deviation of LG's gyro at rest: 32 units, 3 axes, 2000 s."""
    import torch

    from cubesat_adcs.sensors import SensorBank
    from cubesat_adcs.truth import Truth

    torch.set_num_threads(4)
    still = {"spacecraft": {"sensors": {"accel": None, "mag": None, "sun": None}}}
    template = ScenarioTemplate(
        {
            "include": "preset:lg_3u",
            "epoch": "2026-03-20T12:00:00Z",
            "orbit": {"type": "keplerian", "altitude_km": 500, "inclination_deg": 51.6},
        }
    ).override(still)
    scenarios = [template.sample(i) for i in range(32)]
    sim = SpacecraftSim(scenarios[0])
    row = torch.as_tensor(sim.initial)[None].expand(200_000, 32, -1)
    rate = SensorBank(scenarios).run(Truth(row, sim.layout))["gyro"].value.numpy()
    dt = 0.01
    angle = np.cumsum(rate - rate.mean(0), axis=0) * dt
    m = np.unique(np.geomspace(1, 20_000, 24).astype(int))
    tau = m * dt
    spread = [
        np.sqrt(np.mean((angle[2 * k :] - 2 * angle[k:-k] + angle[: -2 * k]) ** 2) / 2) / (k * dt)
        for k in m
    ]
    errors = scenarios[0].spacecraft.sensors["gyro"].errors
    n, k = errors.noise_density, errors.bias_walk
    model = np.sqrt(n**2 / tau + k**2 * tau / 3)
    if plots:
        fig, ax = _axes(
            "LG gyro noise matches its configuration",
            "Averaging time (s)",
            "Allan deviation (rad/s)",
        )
        ax.loglog(tau, model, color=ORANGE, lw=2, label="Configured noise and bias walk")
        ax.loglog(tau, spread, "o", color=BLUE, ms=5, mec="white", label="Simulated gyro")
        ax.legend(frameon=False, labelcolor="#191919", loc="upper right")
        fig.savefig(plots / "gyro_allan.png")
    error = 100 * np.abs(np.array(spread) / model - 1).max()
    return [Check("Gyro Allan deviation, 0.01-200 s", error, 10, "%", "configured values")]


def detumble(plots: Path | None = None, craft: int = 8, seconds: float = 3000) -> list[Check]:
    """B-dot on LG from its firmware simulator's tumble, over random orbits and attitudes."""
    import torch

    from cubesat_adcs.algorithms.control import BDot
    from cubesat_adcs.simulation import Simulation

    torch.set_num_threads(1)
    # B-dot reads only the magnetometer. Leaving out the rest does not change the motion.
    unused = {"spacecraft": {"sensors": {"gyro": None, "accel": None, "sun": None}}}
    template = ScenarioTemplate(
        {
            "include": "preset:lg_3u",
            "epoch": "2026-03-20T12:00:00Z",
            "duration_s": seconds,
            "orbit": {
                "type": "keplerian",
                "altitude_km": 500,
                "eccentricity": 0.001,
                "inclination_deg": 51.6,
                "raan_deg": {"dist": "uniform", "low": 0, "high": 360},
                "true_anomaly_deg": {"dist": "uniform", "low": 0, "high": 360},
            },
            "attitude": {"q_BN": {"dist": "attitude"}, "omega_rad_s": [0.08, -0.06, 0.045]},
        }
    ).override(unused)
    scenarios = [template.sample(i) for i in range(craft)]
    with Simulation(scenarios, workers=craft) as sim:
        log = sim.run(BDot(scenarios), log_hz=0.2)
    rate = np.degrees(np.linalg.norm(log.omega_B.numpy(), axis=-1))
    t = log.time[:, 0].numpy()
    free = _run(scenarios[0], seconds, every=500)
    free = np.degrees(np.linalg.norm(free["omega_B"], axis=1))[: len(t)]
    if plots:
        fig, ax = _axes(
            f"B-dot slows LG's tumble in {craft} random orbits", "Time (min)", "Body rate (deg/s)"
        )
        for i in range(craft):
            label = "B-dot, each orbit" if i == 0 else None
            ax.plot(t / 60, rate[:, i], color=BLUE, lw=1.2, alpha=0.8, label=label)
        ax.plot(t[: len(free)] / 60, free, color=ORANGE, lw=2, label="No control")
        ax.set_ylim(0)
        ax.legend(frameon=False, labelcolor="#191919", loc="upper right", bbox_to_anchor=(1, 0.92))
        fig.savefig(plots / "lg_detumble.png")
    last = t > seconds - 300
    worst = rate[last].mean(0).max() / rate[0].min()
    return [
        Check(
            f"LG body rate left after {seconds:.0f} s of B-dot, worst of {craft}",
            100 * worst,
            20,
            "%",
            f"start {rate[0].mean():.1f} deg/s; {free[-1]:.1f} deg/s uncontrolled",
        )
    ]


# ---------------------------------------------------------------- star camera


CLEAN = {
    "prnu": 0,
    "dsnu": 0,
    "hot_pixel_fraction": 0,
    "dead_pixel_fraction": 0,
    "radiation_hits_cm2_s": 0,
    "sky_mag_arcsec2": None,
    "dark_current_e_s": 0,
    "vignetting": 0,
    "bodies": False,
    "stray_light": {"at_30_deg": 0, "floor": 0},
}


def _camera(count: int = 1, device: str = "cpu", scenario: dict | None = None, **changes):
    """A renderer for ``count`` cameras, and the scenario they belong to."""
    from cubesat_adcs.optics.renderer import Renderer

    camera = {"type": "star_camera", "mounting": {"boresight": [0, 0, 1]}} | changes
    s = _scenario(merge(scenario or {}, {"spacecraft": {"sensors": {"camera": camera}}}))
    config = s.spacecraft.sensors["camera"]
    return Renderer([config] * count, range(count), device), s


def _still(renderer, s, q_SN, **changes):
    """Exposures of the sky from a fixed spacecraft with no rotation."""
    import torch

    from cubesat_adcs.optics.catalog import years_since_catalog
    from cubesat_adcs.optics.scene import Scene

    sim = SpacecraftSim(s)
    row = {k: torch.from_numpy(sim.initial[0, v].copy()) for k, v in sim.layout.slices.items()}
    n = len(q_SN)

    def each(x):
        return x.to(renderer.device).expand(n, *x.shape)

    one = torch.ones((), dtype=torch.float64)
    values = {
        "camera": torch.arange(n, device=renderer.device) % len(renderer.configs),
        "q_SN": q_SN.to(renderer.device)[:, None],
        "span": each(0 * one),
        "years": each(one * years_since_catalog(s.epoch)),
        "position": each(row["position_N"]),
        "velocity": each(row["velocity_N"] - row["sun_velocity_N"]),
        "sun": each(row["sun_N"]),
        "moon": each(row["moon_N"]),
        "pole": each(row["dcm_PN"][6:9]),
        "illumination": each(row["illumination"][0]),
    }
    return Scene(**(values | changes))


def _attitudes(n: int, seed: int = 0):
    import torch

    q = torch.randn(n, 4, dtype=torch.float64, generator=torch.Generator().manual_seed(seed))
    return q / q.norm(dim=-1, keepdim=True)


def star_positions(plots: Path | None = None) -> list[Check]:
    """Centroids measured in rendered images against star positions from astropy alone."""
    from astropy import units as u
    from astropy.coordinates import GCRS, CartesianRepresentation, SkyCoord
    from astropy.time import Time
    from astropy.wcs import WCS

    from cubesat_adcs import frames as F
    from cubesat_adcs.optics.catalog import fetch_catalog

    renderer, s = _camera(**CLEAN)
    q = _attitudes(60)
    scene = _still(renderer, s, q)
    images = renderer.light(scene).numpy().astype(float)

    rows = np.load(fetch_catalog())
    rows = rows[rows[:, 6] <= renderer.configs[0].faintest_magnitude]
    t = _astropy_time(s.epoch, 0.0)
    sim = SpacecraftSim(s)
    place, motion = (
        CartesianRepresentation(sim.initial[0, sim.layout.slices[name]], unit=unit)
        for name, unit in (("position_N", u.m), ("velocity_N", u.m / u.s))
    )
    stars = SkyCoord(
        rows[:, 1] * u.deg,
        rows[:, 2] * u.deg,
        pm_ra_cosdec=rows[:, 3] * u.mas / u.yr,
        pm_dec=rows[:, 4] * u.mas / u.yr,
        obstime=Time(1991.25, format="jyear"),
    )
    # Proper motion, then aberration and light bending for an observer in this orbit.
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        apparent = stars.apply_space_motion(new_obstime=t)
        apparent = SkyCoord(apparent.ra, apparent.dec).transform_to(
            GCRS(obstime=t, obsgeoloc=place, obsgeovel=motion)
        )
    ra, dec = apparent.ra.deg, apparent.dec.deg
    focal, height, width = float(renderer.lens.focal[0]), renderer.height, renderer.width
    errors = []
    for image, axes in zip(images, F.to_dcm(q).numpy(), strict=True):
        x, y, z = axes  # camera axes in inertial components
        a0, d0 = np.arctan2(z[1], z[0]), np.arcsin(z[2])
        east = np.array([-np.sin(a0), np.cos(a0), 0])
        north = np.cross(z, east)
        w = WCS(naxis=2)
        w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
        w.wcs.crval = np.degrees([a0, d0])
        w.wcs.crpix = [(width + 1) / 2, (height + 1) / 2]
        turn = np.array([[x @ east, x @ north], [y @ east, y @ north]])
        w.wcs.cd = np.degrees(1 / focal) * turn.T
        near = np.cos(np.radians(dec)) * np.cos(np.radians(ra) - a0) * np.cos(d0)
        near = near + np.sin(np.radians(dec)) * np.sin(d0) > np.cos(np.radians(16))
        px, py = w.wcs_world2pix(ra[near], dec[near], 0)
        magnitude = rows[near, 6]
        inside = (px > 8) & (px < width - 9) & (py > 8) & (py < height - 9) & (magnitude < 6)
        for i in np.flatnonzero(inside):
            gap = np.hypot(px - px[i], py - py[i])
            gap[i] = np.inf
            if gap.min() < 14:  # another star would pull the centroid
                continue
            r, c = round(py[i]), round(px[i])
            box = image[r - 6 : r + 7, c - 6 : c + 7]
            grid = np.arange(-6, 7)
            cx, cy = (box.sum(0) @ grid) / box.sum(), (box.sum(1) @ grid) / box.sum()
            errors.append(np.hypot(c + cx - px[i], r + cy - py[i]))
    errors = np.array(errors)
    if plots:
        fig, ax = _axes(
            f"Star images land where astropy puts them ({len(errors)} stars)",
            "Distance from the predicted position (thousandths of a pixel)",
            "Stars",
        )
        ax.hist(errors * 1e3, bins=30, color=BLUE, edgecolor="white", linewidth=1.5)
        fig.savefig(plots / "star_positions.png")
    worst = errors.max() if len(errors) > 100 else math.inf
    return [Check(f"Star image position, worst of {len(errors)}", worst, 0.05, "px", "astropy WCS")]


def photon_transfer(plots: Path | None = None) -> list[Check]:
    """Recover gain and read noise from pairs of evenly lit frames, as in a lab."""
    import torch

    renderer, _ = _camera(**CLEAN)
    config = renderer.configs[0]
    generator = torch.Generator().manual_seed(0)
    camera = torch.zeros(2, dtype=torch.long)
    levels = np.concatenate([[0.0], np.geomspace(5, 0.7 * config.full_well_e, 24)])
    mean, variance = [], []
    for level in levels:
        light = torch.full((2, renderer.height, renderer.width), float(level))
        a, b = renderer.expose(light, camera, generator).double()
        mean.append(float((a + b).mean() / 2) - config.black_level_dn)
        # Differencing removes fixed patterns. Rounding to whole counts adds 1/12.
        variance.append(float((a - b).var() / 2) - 1 / 12)
    mean, variance = np.array(mean), np.array(variance)
    slope, offset = np.polyfit(mean, variance, 1, w=1 / (variance + 1))
    gain, read = 1 / slope, math.sqrt(offset) / slope
    if plots:
        fig, ax = _axes(
            "Noise grows with signal as configured", "Mean signal (counts)", "Variance (counts²)"
        )
        x = np.geomspace(0.5, mean[-1], 100)
        model = x / config.gain + (config.read_noise_e / config.gain) ** 2
        ax.loglog(x, model, color=ORANGE, lw=2, label="Configured gain and read noise")
        ax.loglog(mean[1:], variance[1:], "o", color=BLUE, ms=5, mec="white", label="Images")
        ax.legend(frameon=False, labelcolor="#191919", loc="upper left")
        fig.savefig(plots / "photon_transfer.png")
    return [
        Check("Camera gain", 100 * abs(gain / config.gain - 1), 5, "%", "photon transfer curve"),
        Check(
            "Camera read noise",
            100 * abs(read / config.read_noise_e - 1),
            5,
            "%",
            "photon transfer curve",
        ),
    ]


def camera_bodies(plots: Path | None = None) -> list[Check]:
    """Sizes of the Earth and Moon in the image, and brightness of the Moon and Sun."""
    import torch

    from cubesat_adcs import frames as F
    from cubesat_adcs.optics.photometry import photon_flux

    away = {"stars": False, "bodies": True, "limb_glow": 0, "distortion": [0, 0, 0, 0]}
    plain = CLEAN | away

    def looking(direction):
        z = direction / np.linalg.norm(direction)
        x = np.cross(z, [0.3, 0.5, 0.8])
        x /= np.linalg.norm(x)
        return F.from_dcm(torch.from_numpy(np.stack([x, np.cross(z, x), z])))[None]

    # Full Moon on 2026-03-03, from astropy.
    s0 = {"epoch": "2026-03-03T11:38:00Z"}
    renderer, s = _camera(scenario=s0, resolution=[128, 128], focal_length_mm=80, **plain)
    scene = _still(renderer, s, _attitudes(1))
    r, moon, sun = (x[0].numpy() for x in (scene.position, scene.moon, scene.sun))
    r = -r if r @ moon < 0 else r  # keep the Earth out of the way
    scene = _still(renderer, s, looking(moon - r), position=torch.from_numpy(r)[None])
    image = renderer.light(scene)[0].double()
    d = np.linalg.norm(moon - r)
    f = float(renderer.lens.focal[0])
    middle = image[60:68, 60:68].mean()  # the limb can be brighter than the rest
    radius = math.sqrt(float((image > middle / 2).sum()) / math.pi)
    expected = f * math.tan(math.asin(1737.4e3 / d))
    collect = float(renderer.collect[0])
    zero = torch.zeros(())
    band = tuple(renderer.configs[0].band_nm)
    total = float(image.sum()) / (float(photon_flux(zero, zero + 0.65, band)) * collect)
    phase = np.degrees(
        np.arccos(np.clip((r - moon) @ (sun - moon) / d / np.linalg.norm(sun - moon), -1, 1))
    )
    # Allen: V = -12.73 at mean distance and zero phase, fading 0.026 mag per degree.
    v = (
        -12.73
        + 0.026 * phase
        + 5 * math.log10(d / 384400e3)
        + 5 * math.log10(np.linalg.norm(sun - moon) / AU)
    )

    # The Earth's edge, looking at the horizon along the equator and over a pole.
    edge = []
    renderer, s = _camera(**plain)
    pole = _still(renderer, s, _attitudes(1)).pole[0].numpy()
    side = np.cross(pole, [1.0, 0, 0])
    side /= np.linalg.norm(side)
    for up, along, bulge in (
        (side, np.cross(pole, side), 6378137.0),
        (pole, side, None),
    ):
        r = up * 6.9e6
        sunward = up * AU
        if bulge:  # the equator is a circle
            dip = math.acos(bulge / 6.9e6)
        else:  # tangent from a point on the axis to an ellipse
            y = 6356752.3142**2 / 6.9e6
            x = 6378137.0 * math.sqrt(1 - (y / 6356752.3142) ** 2)
            dip = math.atan2(6.9e6 - y, x)
        z = along * math.cos(dip) - up * math.sin(dip)
        x_axis = np.cross(up, z)
        x_axis /= np.linalg.norm(x_axis)
        q = F.from_dcm(torch.from_numpy(np.stack([x_axis, np.cross(z, x_axis), z])))[None]
        scene = _still(
            renderer,
            s,
            q,
            position=torch.from_numpy(r)[None],
            sun=torch.from_numpy(sunward)[None],
        )
        image = renderer.light(scene)[0].double().numpy()
        # The horizon should cross the central columns half way down, at row 255.5.
        column = image[::-1, 255:257].mean(1)  # +y is up here, so flip to put sky first
        half = column[260] / 2  # just inside the edge, where the ground is as bright
        k = int(np.argmax(column > half))
        crossing = k - (column[k] - half) / (column[k] - column[k - 1])
        edge.append(abs(crossing - 255.5))
    irradiance = 1361.0  # W/m^2; photons in the band from a 5772 K blackbody
    lam = np.linspace(100e-9, 20e-6, 400000)
    power = lam**-5 / np.expm1(6.62607015e-34 * 299792458 / (1.380649e-23 * 5772 * lam))
    inside = (lam > band[0] * 1e-9) & (lam < band[1] * 1e-9)
    photons = (power * lam)[inside].sum() / power.sum() * irradiance / (6.62607015e-34 * 299792458)
    ours = float(photon_flux(zero - 26.74, zero + 0.65, band))
    return [
        Check("Moon radius in the image", 100 * abs(radius / expected - 1), 1, "%", "geometry"),
        Check(
            "Full Moon brightness", abs(-2.5 * math.log10(total) - v), 0.15, "mag", "Allen's tables"
        ),
        Check("Earth horizon, equator and pole", max(edge), 0.5, "px", "tangent to an ellipse"),
        Check(
            "Sunlight in the camera's band",
            100 * abs(ours / photons - 1),
            10,
            "%",
            "solar constant",
        ),
    ]


def camera_speed(plots: Path | None = None) -> list[Check]:
    """CPU and GPU must agree, and the GPU must be fast enough for training."""
    import torch

    if not torch.cuda.is_available():
        return []
    images = []
    for device in ("cpu", "cuda"):
        renderer, s = _camera(device=device, distortion=[-0.08, 0.05, 0, 0])
        scene = _still(renderer, s, _attitudes(24, 3))
        images.append(renderer.render(scene).cpu().long())
    worst = float((images[0] - images[1]).abs().max())
    renderer, s = _camera(256, "cuda")
    scene = _still(renderer, s, _attitudes(1024, 4))
    generator = torch.Generator("cuda").manual_seed(0)
    renderer.render(scene, generator)
    torch.cuda.synchronize()
    laps = []
    for _ in range(12):
        start = time.perf_counter()
        renderer.render(scene, generator)
        torch.cuda.synchronize()
        laps.append(time.perf_counter() - start)
    # The fastest lap is the least disturbed by other programs.
    rate = len(scene) / min(laps)
    return [
        Check("CPU and GPU frames without noise", worst, 1, "counts", "each other"),
        Check(
            "Time per 512x512 frame on the GPU",
            1e3 / rate,
            0.2,
            "ms",
            f"target 5,000 frames/s; got {rate:,.0f}",
        ),
    ]


def faults(plots: Path | None = None) -> list[Check]:
    """Fly the same episodes with and without each fault, and measure the difference."""
    from cubesat_adcs.simulation import Simulation

    template = ScenarioTemplate({"include": "preset:train_lg", "duration_s": 40})
    size, craft = 1e-5, 12  # T
    fault = {"targets": ["mag"], "size": size}
    cases = [
        [],
        [fault | {"type": "noise"}],
        [fault | {"type": "bias", "severity": 0.5}],
        [fault | {"type": "bias", "ramp_s": 40}],
        [{"type": "dropout", "targets": ["mag"], "severity": 0.3}],
    ]
    crew = [template.override({"faults": f}).sample(i) for f in cases for i in range(craft)]
    values, stamps = [], []
    with Simulation(crew, workers=4) as sim:
        for _ in range(round(40 / sim.dt)):
            r = sim.step()["mag"]
            values.append(r.value.reshape(len(cases), craft, 3).numpy())
            stamps.append(r.timestamp.reshape(len(cases), craft).numpy())
    values, stamps = np.stack(values, 1), np.stack(stamps, 1)  # [case, step, craft]
    change = values - values[0]
    offset = np.linalg.norm(change, axis=-1)
    half_way = offset[3, len(offset[3]) // 2 - 1]
    # A lost sample leaves the old reading in place, so its timestamp does not move.
    arrived = np.diff(stamps, axis=1) > 0
    lost = 1 - arrived[4].sum() / arrived[0].sum()

    def percent(x, expected):
        return 100 * float(np.abs(x / expected - 1).max())

    return [
        Check("Injected noise", percent(change[1].std(), size), 3, "%", "configured size"),
        Check(
            "Injected offset at half severity",
            percent(offset[2], size / 2),
            3,
            "%",
            "configured size",
        ),
        Check(
            "Drift half way through its ramp",
            percent(half_way, size / 2),
            3,
            "%",
            "configured ramp",
        ),
        Check(
            "Lost samples at 30% severity", 100 * abs(lost - 0.3), 3, "points", "configured rate"
        ),
    ]


def episodes(plots: Path | None = None) -> list[Check]:
    """A seed must give the same episode every time, and splits must share no trajectory."""
    import tempfile

    from cubesat_adcs.data import FrameDataset, SequenceDataset, record
    from cubesat_adcs.envs import CubeSatEnv, CubeSatVectorEnv

    template = ScenarioTemplate({"include": "preset:train_lg", "duration_s": 5})
    actions = np.random.default_rng(0).uniform(-1, 1, (100, 3))

    def fly(env, pick=None):
        out = [env.reset(seed=40 if pick is None else 40 + pick)[0]]
        for a in actions:
            out.append(env.step(a if pick is not None else np.tile(a, (8, 1)))[0])
        env.close()
        return np.stack(out)

    # The step that ends an episode shows the next one, so leave it out.
    first = fly(CubeSatVectorEnv(template, 8, workers=2))[:-1]
    again = fly(CubeSatVectorEnv(template, 8, workers=0))[:-1]
    alone = fly(CubeSatEnv(scenario=template), 5)[:-1]
    apart = max(np.abs(first - again).max(), np.abs(first[:, 5] - alone).max())

    camera = template.override({"include": ["preset:train_lg", "preset:camera_mock"]})
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        store = record(camera, Path(folder) / "r", 40, seconds=2, workers=0)
        used = []
        for split in ("train", "validation", "test"):
            sets = FrameDataset(store, split, device="cpu"), SequenceDataset(store, split, steps=20)
            used.append({int(i) for d in sets for i in d.trajectories[d.craft]})
        starts = {i: store.truth[i, 0].tobytes() for i in range(len(store))}
        del store, sets
    pairs = [(a, b) for i, a in enumerate(used) for b in used[i + 1 :]]
    shared = sum(len(a & b) for a, b in pairs)
    shared += sum(len({starts[i] for i in a} & {starts[i] for i in b}) for a, b in pairs)
    shared += 40 - len(set.union(*used))  # none may be missing either
    return [
        Check("Same seed, episode differs by", float(apart), 0, "", "alone, and other processes"),
        Check("Trajectories found in two splits", shared, 0, "", "contents of each split"),
    ]


SHARE = 16  # spacecraft per process


def _filter_errors(preset: str, craft: int, seconds: float, seed: int, fly: bool = False):
    """Errors [step, craft, axis] of the Kalman filter, its own sigma, and when it is valid.

    With ``fly`` the filter also steers the spacecraft to the Sun, which runs the coils.
    """
    import torch

    from cubesat_adcs import frames as F
    from cubesat_adcs.algorithms.control import Autopilot, Pointing, Target
    from cubesat_adcs.algorithms.design import Design, Mission
    from cubesat_adcs.algorithms.determination import MEKF
    from cubesat_adcs.simulation import Simulation

    torch.set_num_threads(1)
    template = ScenarioTemplate({"include": f"preset:{preset}", "faults": []})
    scenarios = [template.sample(seed + i) for i in range(craft)]
    design = Design.from_template(template)
    mekf = MEKF(design, Mission.from_scenarios(scenarios))
    pilot = Autopilot(mekf, Pointing(design, Target("sun"))) if fly else None
    rows = []
    with Simulation(scenarios, workers=0) as sim:
        for k in range(round(seconds / sim.dt)):
            command = pilot(sim.observation) if fly else None
            e = pilot.last if fly else mekf(sim.observation)
            if k % 5 == 0:
                error = F.to_rotvec(F.mul(F.conj(e.q_BN), sim.truth.q_BN[-1]))
                sigma = e.covariance.diagonal(dim1=-2, dim2=-1).sqrt()
                rows.append((error.numpy(), sigma.numpy(), e.valid.numpy()))
            sim.step(command)
    return tuple(np.stack(x) for x in zip(*rows, strict=True))


def _consistency(
    preset: str, name: str, craft: int, seconds: float, plots: Path | None, fly: bool = False
):
    share = SHARE // 2 if fly else SHARE
    # Seeds that were never used to tune the filter. An error often lasts for a whole flight, so
    # one unlucky spacecraft counts for a lot, and only many spacecraft give a steady share.
    blocks = [(preset, share, seconds, 1_000_000 + k, fly) for k in range(0, craft, share)]
    with ProcessPoolExecutor(4, get_context("spawn")) as pool:
        parts = list(pool.map(_filter_errors, *zip(*blocks, strict=True)))
    error, sigma, valid = (np.concatenate(x, axis=1) for x in zip(*parts, strict=True))
    outside = np.abs(error[valid] / sigma[valid]) > 3
    if plots is not None:
        fig, ax = _axes(f"Kalman filter, {name}", "Time (s)", "Error about body x (deg)")
        time_s = np.arange(len(error)) * seconds / len(error)
        # A spacecraft of ordinary accuracy, not the best one.
        final = np.where(valid[-1], np.linalg.norm(error[-1], axis=-1), np.inf)
        i = int(np.argsort(final)[int(valid[-1].sum()) // 2])
        on = valid[:, i]
        ax.plot(time_s[on], np.degrees(error[on, i, 0]), lw=1, label="error")
        limit = np.degrees(3 * sigma[on, i, 0])
        ax.fill_between(time_s[on], -limit, limit, alpha=0.2, label="its own 3 sigma")
        ax.set_yscale("symlog", linthresh=0.01)
        ax.legend()
        fig.savefig(plots / f"kalman_{preset}{'_flying' if fly else ''}.png", bbox_inches="tight")
    return Check(
        f"Filter errors beyond its 3 sigma, {name}",
        100 * float(outside.mean()),
        1.0,
        "%",
        f"truth, {craft} new spacecraft for {seconds:g} s, answering {100 * valid.mean():.0f}% of the "
        f"time and {100 * valid[-1].mean():.0f}% at the end (0.27% outside if perfectly normal)",
    )


def kalman_filter(plots: Path | None = None) -> list[Check]:
    return [_consistency("train_3u", "3U with all sensors", 128, 60, plots)]


def kalman_filter_lg(plots: Path | None = None) -> list[Check]:
    return [_consistency("train_lg", "LG", 64, 240, plots)]


def kalman_filter_flying(plots: Path | None = None) -> list[Check]:
    return [_consistency("train_lg", "LG while its coils steer", 32, 480, plots, fly=True)]


def star_identification(plots: Path | None = None) -> list[Check]:
    """The catalogue star tracker with no starting guess, anywhere the Sun does not blind it.

    Closer than about 20 degrees to the Sun, stray light washes out the mock camera's image.
    """
    import torch

    from cubesat_adcs import frames as F
    from cubesat_adcs.algorithms.determination import CatalogTracker

    renderer, s = _camera(bodies=False)
    q = _attitudes(400, 11)
    scene = _still(renderer, s, q)
    sun = F.normalize(scene.sun - scene.position)
    axis = F.rotate(F.conj(q), q.new_tensor([0.0, 0.0, 1.0]).expand(len(q), 3))
    q = q[F.dot(axis, sun) < math.cos(math.radians(25))][:256]
    scene = _still(renderer, s, q)
    image = renderer.render(scene, torch.Generator().manual_seed(0))
    fix = CatalogTracker(renderer.configs)(image, scene.years, scene.velocity)
    error = np.degrees(F.error_angle(fix.q_SN, q).numpy()) * 3600
    good = fix.valid.numpy()
    return [
        Check(
            "Star images not solved",
            100 * float(1 - good.mean()),
            1.0,
            "%",
            "256 random views over 25 deg from the Sun",
        ),
        Check("Star images solved wrongly", float((error[good] > 600).sum()), 0, "", "truth"),
        Check("Star tracker error, median", float(np.median(error[good])), 10, "arcsec", "truth"),
    ]


def against_basilisk(
    preset: str, craft: int, seconds: float, device: str, changes: dict | None = None
) -> dict[str, float]:
    """Largest differences between the GPU physics and Basilisk under the same random commands."""
    from cubesat_adcs.physics.gpu import GpuPool
    from cubesat_adcs.physics.pool import SimPool

    template = ScenarioTemplate({"include": f"preset:{preset}", "faults": []})
    template = template.override(changes or {})
    crew = [template.sample(i) for i in range(craft)]
    timing, act = crew[0].timing, crew[0].spacecraft.actuators
    ticks = round(timing.dynamics_hz / timing.control_hz)
    reference, pool = SimPool(crew, 0), GpuPool(crew, device)
    at = pool.layout.slices
    # Wheels are commanded gently, so that they stay below their top speed.
    limit = np.zeros(pool.layout.command_width)
    limit[: pool.layout.n_torquers] = act.magnetorquers.max_dipole
    if act.wheels:
        first = pool.layout.n_torquers
        limit[first : first + pool.layout.n_wheels] = 0.2 * act.wheels.max_torque_nm
    rng, seen, torque = np.random.default_rng(0), [], 0.0
    for k in range(round(seconds * timing.control_hz)):
        if k % timing.control_hz == 0:
            command = rng.uniform(-1, 1, (craft, len(limit))) * limit
        a = reference.step(command, ticks)
        b = pool.step(command, ticks).cpu().numpy()
        gap = {n: np.abs(a[..., s] - b[..., s]) for n, s in at.items() if s.stop > s.start}
        torque = max(torque, np.abs(a[..., at["actuator_torque_B"]]).max())
        dot = np.abs((a[..., at["q_BN"]] * b[..., at["q_BN"]]).sum(-1))
        density = gap["density"] / np.maximum(a[..., at["density"]], 1e-30)
        seen.append(
            {
                "position_m": gap["position_N"].max(),
                "attitude_deg": np.degrees(2 * np.arccos(np.clip(dot, 0, 1))).max(),
                "rate_deg_s": np.degrees(gap["omega_B"].max()),
                "field_nt": 1e9 * gap["field_N"].max(),
                "density_%": 100 * density.max(),
                "illumination_%": 100 * gap["illumination"].max(),
                "dipole_a_m2": gap["dipole"].max(),
                "torque": gap["actuator_torque_B"].max(),
            }
        )
    reference.close(), pool.close()
    worst = {name: float(max(s[name] for s in seen)) for name in seen[0]}
    return worst | {"torque_%": 100 * worst.pop("torque") / max(torque, 1e-30)}


def gpu_physics(plots: Path | None = None) -> list[Check]:
    """The GPU kernels against Basilisk. They run on the CPU where there is no GPU."""
    import torch

    device = "cuda" if torch.cuda.is_available() else "cpu"
    out = []
    for preset in ("train_demo", "train_lg"):
        worst = against_basilisk(preset, 4, 60, device)
        where = f"GPU physics on {device}, {preset}"
        out += [
            Check(f"{where}: position", 1e3 * worst["position_m"], 0.1, "mm", "Basilisk, 60 s"),
            Check(f"{where}: attitude", worst["attitude_deg"], 0.001, "deg", "Basilisk, 60 s"),
            Check(f"{where}: field", worst["field_nt"], 0.1, "nT", "Basilisk, 60 s"),
            Check(f"{where}: density", worst["density_%"], 0.5, "%", "Basilisk, 60 s"),
        ]
    return out


CHECKS: dict[str, Callable[..., list[Check]]] = {
    f.__name__: f
    for f in (
        detumble,
        nodal_regression,
        torque_free,
        gyro_noise,
        eclipse,
        ephemeris,
        magnetic_field,
        density,
        disturbances,
        tle,
        star_positions,
        photon_transfer,
        camera_bodies,
        camera_speed,
        faults,
        episodes,
        kalman_filter,
        kalman_filter_lg,
        kalman_filter_flying,
        star_identification,
        gpu_physics,
    )
}


def _call(name: str, plots: Path | None) -> tuple[str, list[Check], float]:
    start = time.perf_counter()
    warnings.filterwarnings("ignore", message=".*dubious year")  # no leap seconds known yet
    try:
        checks = CHECKS[name](plots)
    except Exception as e:  # noqa: BLE001  a crash is a failed check, not the end of the run
        traceback.print_exc()
        checks = [Check(f"{name} crashed: {type(e).__name__}", math.inf, 0, "", "")]
    return name, checks, time.perf_counter() - start


def run(out: Path, names: list[str] | None = None, jobs: int = 6) -> list[Check]:
    """Run checks in parallel, print them, and write ``report.md`` and plots to ``out``."""
    names = names or list(CHECKS)
    out.mkdir(parents=True, exist_ok=True)
    prefetch()
    results: dict[str, list[Check]] = {}
    with ProcessPoolExecutor(min(jobs, len(names)), get_context("spawn")) as pool:
        for future in as_completed([pool.submit(_call, name, out) for name in names]):
            name, checks, seconds = future.result()
            results[name] = checks
            for c in checks:
                state = "PASS" if c.passed else "FAIL"
                print(
                    f"{state}  {c.name}: {c.measured:.3g} {c.unit} (limit {c.limit:g})", flush=True
                )
            print(f"      {name} took {seconds:.0f} s", flush=True)
    checks = [c for name in names for c in results[name]]
    lines = [
        "# Validation report",
        "",
        "Written by `cubesat-adcs validate`. Every reference is independent of the simulator.",
        "",
        "| Check | Measured | Limit | Result | Reference |",
        "|---|---|---|---|---|",
    ]
    for c in checks:
        result = "pass" if c.passed else "**FAIL**"
        lines.append(
            f"| {c.name} | {c.measured:.2g} {c.unit} | {c.limit:g} {c.unit} | {result} | {c.reference} |"
        )
    for png in sorted(out.glob("*.png")):
        lines += ["", f"![{png.stem.replace('_', ' ')}]({png.name})"]
    results_json = [asdict(c) | {"passed": c.passed} for c in checks]
    for r in results_json:
        r["measured"] = r["measured"] if math.isfinite(r["measured"]) else None
    when = datetime.now(UTC).isoformat(timespec="seconds")
    text = json.dumps({"finished": when, "checks": results_json}, indent=1)
    (out / "results.json").write_text(text + "\n", encoding="utf-8", newline="\n")
    (out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return checks
