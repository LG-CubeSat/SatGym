from pathlib import Path

import numpy as np
import pytest

from cubesat_adcs.config.schema import Magnetorquers
from cubesat_adcs.physics.actuators import TorquerDriver, valve_times
from cubesat_adcs.physics.pool import SimPool, WorkerError
from cubesat_adcs.physics.spacecraft_sim import SpacecraftSim, reference_radius, rotate

DEMO = Path(__file__).parents[1] / "configs/scenarios/demo_detumble.yaml"
AXES = [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
MTB = {"axes": AXES, "max_dipole": 0.2}
WHEELS = {
    "axes": AXES,
    "inertia_kg_m2": 2e-6,
    "max_torque_nm": 1e-3,
    "max_speed_rpm": 6000,
}


def to_inertial(q, v_B):
    return rotate(q * [1, -1, -1, -1], v_B)


def columns(sim, rows):
    return {k: rows[..., s] for k, s in sim.layout.slices.items()}


def craft(**actuators):
    return {"spacecraft": {"actuators": actuators}}


# ---------------------------------------------------------------- coil driver


def test_coil_current_rises_exponentially_and_mean_is_exact():
    d = TorquerDriver(Magnetorquers(**MTB, time_constant_s=0.02))
    fine = np.linspace(0, 0.05, 20001)[1:]
    history, mean = d.step(np.array([0.1, -0.5, 0.0]), fine)
    assert history[-1] == pytest.approx(np.array([0.1, -0.2, 0]) * (1 - np.exp(-2.5)))
    assert mean == pytest.approx(history.mean(0), rel=1e-3)
    history, _ = d.step(np.zeros(3), fine)
    assert history[-1, 0] == pytest.approx(0.1 * (1 - np.exp(-2.5)) * np.exp(-2.5))


def test_on_off_drive_has_three_levels():
    d = TorquerDriver(Magnetorquers(**MTB, drive="on_off", time_constant_s=0))
    history, _ = d.step(np.array([0.001, -0.15, 5e-5]), np.array([0.01]))
    assert history[0].tolist() == [0.2, -0.2, 0.0]
    assert d.power(history)[0] == pytest.approx(0.4)


def test_valves_have_a_minimum_impulse():
    assert valve_times(np.array([-1, 0.005, 0.01, 0.5]), 0.01, 0.1).tolist() == [0, 0, 0.01, 0.1]


# ---------------------------------------------------------------- dynamics


def test_splitting_a_run_changes_nothing(make):
    a, b = SpacecraftSim(make()), SpacecraftSim(make())
    whole = a.step(None, 100)
    parts = np.concatenate([b.step(None, 5) for _ in range(20)])
    assert np.array_equal(whole, parts)


def test_torquer_torque_is_perpendicular_to_the_field_and_moves_the_body(make):
    s = SpacecraftSim(make(craft(magnetorquers={**MTB, "time_constant_s": 0}), quiet=True))
    inertia = s.scenario.spacecraft.inertia()
    rows = np.concatenate([s.initial, s.step(np.array([0.2, -0.1, 0.15]), 2000)])
    c = columns(s, rows)
    field_B = rotate(c["q_BN"], c["field_N"])
    torque = c["actuator_torque_B"][1:]
    cosine = (torque * field_B[1:]).sum(1) / np.linalg.norm(torque, axis=1)
    assert np.abs(cosine).max() < 1e-12 * 5e-5 / 1e-5
    momentum = to_inertial(c["q_BN"], c["omega_B"] @ inertia)
    impulse = to_inertial(c["q_BN"][1:], torque).sum(0) * s.dt
    assert momentum[-1] - momentum[0] == pytest.approx(impulse, rel=5e-3)


def test_wheels_exchange_momentum_with_the_body(make):
    s = SpacecraftSim(make(craft(wheels=WHEELS), quiet=True))
    rows = np.concatenate([s.initial, s.step(np.array([2e-5, -1e-5, 3e-5]), 1000)])
    c = columns(s, rows)
    inertia, js = s.scenario.spacecraft.inertia(), 2e-6
    wheels = js * c["wheel_speed"]
    momentum = to_inertial(c["q_BN"], c["omega_B"] @ inertia + wheels)
    assert np.abs(wheels[-1]).min() > 5e-5  # the wheels really did spin up
    drift = np.linalg.norm(momentum - momentum[0], axis=1).max()
    assert drift < 2e-3 * np.linalg.norm(wheels[-1])


def test_wheel_limits(make):
    s = SpacecraftSim(make(craft(wheels={**WHEELS, "max_speed_rpm": 1000}), quiet=True))
    c = columns(s, s.step(np.array([1.0, 0, 0]), 100))
    assert c["wheel_torque"][0, 0] == pytest.approx(1e-3)
    s.step(np.array([1.0, 0, 0]), 400)
    top = columns(s, s.step(np.array([1.0, 0, 0]), 10))["wheel_speed"][:, 0]
    assert top.max() <= 1000 * 2 * np.pi / 60 * 1.06


def test_wheel_friction_slows_a_coasting_wheel(make):
    w = {**WHEELS, "initial_speed_rpm": [3000, 0, 0], "coulomb_friction_nm": 2e-6}
    s = SpacecraftSim(make(craft(wheels=w), quiet=True))
    speed = columns(s, s.step(None, 1000))["wheel_speed"][:, 0]
    assert speed[-1] - speed[0] == pytest.approx(-2e-6 / 2e-6 * 9.99, rel=0.02)


def test_thruster_impulse(make):
    t = {
        "axes": [[0, 0, 1]],
        "positions_m": [[0.0, 0.0, -0.17]],
        "max_thrust_n": 0.05,
        "min_on_time_s": 0.02,
    }
    change = craft(thrusters=t) | {"attitude": {"omega_rad_s": [0, 0, 0]}}
    change["spacecraft"]["center_of_mass_m"] = [0, 0, 0]
    on, off = SpacecraftSim(make(change, quiet=True)), SpacecraftSim(make(change, quiet=True))
    a, b = on.step(np.array([0.5]), 100), off.step(np.array([0.01]), 100)
    va, vb = columns(on, a)["velocity_N"][-1], columns(off, b)["velocity_N"][-1]
    assert np.linalg.norm(va - vb) == pytest.approx(0.05 * 0.5 / 4.0, rel=0.03)
    assert columns(off, b)["thrust"].max() == 0  # shorter than the minimum: no pulse
    again = columns(on, on.step(np.array([0.5]), 100))["velocity_N"][-1]  # repeated command
    twice = np.linalg.norm(again - columns(off, off.step(None, 100))["velocity_N"][-1])
    assert twice == pytest.approx(2 * 0.05 * 0.5 / 4.0, rel=0.03)


def test_accelerometer_truth_is_rotation_only_in_free_fall(make):
    s = SpacecraftSim(make({"spacecraft": {"center_of_mass_m": [0.01, -0.02, 0.03]}}, quiet=True))
    c = columns(s, s.step(None, 200))
    w, wd, arm = c["omega_B"], c["omega_dot_B"], -np.array([0.01, -0.02, 0.03])
    expected = np.cross(wd, arm) + np.cross(w, np.cross(w, arm))
    assert np.linalg.norm(expected, axis=1).min() > 1e-5
    assert c["accel_B"][10:] == pytest.approx(expected[10:], abs=2e-6)


def test_third_body_switch_keeps_sun_and_moon_visible(make):
    base = {"gravity": "point", "drag": False, "solar_pressure": False}
    on = SpacecraftSim(make({"environment": base}))
    off = SpacecraftSim(make({"environment": base | {"third_body": False}}))
    a, b = columns(on, on.step(None, 30000)), columns(off, off.step(None, 30000))
    assert np.array_equal(a["sun_N"], b["sun_N"]) and np.array_equal(a["moon_N"], b["moon_N"])
    shift = np.linalg.norm(a["position_N"][-1] - b["position_N"][-1])
    assert 1e-3 < shift < 1.0  # about 1e-6 m/s^2 for 300 s


def test_earth_rotation_is_smooth_between_ephemeris_updates(make):
    s = SpacecraftSim(make())
    dcm = columns(s, s.step(None, 50))["dcm_PN"].reshape(-1, 3, 3)
    lon = np.unwrap(np.arctan2(dcm[:, 0, 1], dcm[:, 0, 0]))
    assert np.diff(lon) == pytest.approx(7.2921e-5 * s.dt, rel=1e-3)


def test_tle_start_matches_astropy(make):
    from astropy import units as u
    from astropy.coordinates import GCRS, TEME, CartesianDifferential, CartesianRepresentation
    from astropy.time import Time
    from astropy.utils import iers
    from sgp4.api import Satrec

    iers.conf.auto_download = False
    # Checksums are not used by SGP4.
    l1 = "1 25544U 98067A   26079.50000000  .00016717  00000-0  10270-3 0  9008"
    l2 = "2 25544  51.6400 208.9163 0006703  69.9862  25.2906 15.49560532    17"
    scenario = make()
    data = scenario.model_dump(mode="json") | {"orbit": {"type": "tle", "line1": l1, "line2": l2}}
    sim = SpacecraftSim(type(scenario).model_validate(data))
    t = Time("2026-03-20T12:00:00", scale="utc")
    _, r, v = Satrec.twoline2rv(l1, l2).sgp4(t.jd1, t.jd2)
    rep = CartesianRepresentation(r * u.km, differentials=CartesianDifferential(v * u.km / u.s))
    ref = TEME(rep, obstime=t).transform_to(GCRS(obstime=t)).cartesian
    c = columns(sim, sim.initial)
    assert c["position_N"][0] == pytest.approx(ref.xyz.to_value(u.m), abs=20)
    assert c["velocity_N"][0] == pytest.approx(
        ref.differentials["s"].d_xyz.to_value(u.m / u.s), abs=0.05
    )


# ---------------------------------------------------------------- pool


def test_pool_matches_separate_sims_and_routes_commands(make):
    scenarios = [make(craft(magnetorquers=MTB), seed=i) for i in range(5)]
    scenarios = [
        s.model_copy(
            update={"attitude": s.attitude.model_copy(update={"omega_rad_s": [0.01 * i] * 3})}
        )
        for i, s in enumerate(scenarios)
    ]
    commands = np.random.default_rng(0).uniform(-0.2, 0.2, (4, 5, 3))
    alone = [SpacecraftSim(s) for s in scenarios]
    expected = [np.stack([s.step(c[i], 2) for i, s in enumerate(alone)], 1) for c in commands]
    with SimPool(scenarios, workers=2) as pool:
        assert pool.initial.shape == (1, 5, pool.layout.width)
        for c, e in zip(commands, expected, strict=True):
            assert np.array_equal(pool.step(c, 2), e)
        first = pool.reset({3: scenarios[1]})
        assert np.array_equal(first[0], pool.initial[0, 1])


def test_pool_reports_worker_failures(make):
    with SimPool([make(craft(magnetorquers=MTB)) for _ in range(3)], workers=2) as pool:
        with pytest.raises(WorkerError, match="finite command"):
            pool.step(np.full((3, 3), np.nan))
        assert np.isfinite(pool.step(None, 1)).all()  # and still works afterwards


def test_pool_rejects_mixed_hardware(make):
    with pytest.raises(ValueError, match="must share"):
        SimPool([make(), make(craft(magnetorquers=MTB))])


def test_workers_stop_when_the_parent_is_killed(tmp_path):
    import subprocess
    import sys

    script = tmp_path / "main.py"
    script.write_text(
        "import os, signal, torch\n"
        "from cubesat_adcs.config import load_scenario\n"
        "from cubesat_adcs.physics.pool import SimPool\n"
        "if __name__ == '__main__':\n"
        f"    s = load_scenario({str(DEMO)!r})\n"
        "    pool = SimPool([s] * 3, workers=3)\n"
        "    print(pool.step().shape, flush=True)\n"
        "    os.kill(os.getpid(), signal.SIGTERM)\n"
    )
    # Workers inherit stdout, so this only returns once every one of them has gone.
    r = subprocess.run(
        [sys.executable, str(script)], capture_output=True, text=True, timeout=60, check=False
    )
    assert "(1, 3, " in r.stdout


def test_reference_radius_matches_astropy():
    from astropy import units as u
    from astropy.coordinates import EarthLocation

    for lat in (-90, -51.6, 0, 30, 89):
        place = EarthLocation.from_geodetic(20 * u.deg, lat * u.deg, 480 * u.km)
        r = np.array([x.to_value(u.m) for x in place.geocentric])
        height = np.linalg.norm(r) - reference_radius(r, np.array([0, 0, 1.0]))
        assert height == pytest.approx(480e3, abs=1e-3)


def test_earth_rotation_correction_survives_other_sims_coming_and_going(make):
    keep = SpacecraftSim(make())
    first = keep.initial[0, keep.layout.slices["dcm_PN"]].copy()
    for _ in range(3):
        s = SpacecraftSim(make())
        assert np.array_equal(s.initial[0, s.layout.slices["dcm_PN"]], first)
        del s
    lon = np.degrees(np.arctan2(first[1], first[0]))
    # Sidereal angle at 2026-03-20 12:00 UTC from the usual GMST polynomial. It counts from
    # the equinox of date, which has moved 1.2812 deg per century since J2000.
    d = 9575.0
    angle = 280.46061837 + 360.98564736629 * d - 1.2812 * d / 36525
    assert abs((lon - angle + 180) % 360 - 180) < 0.01
