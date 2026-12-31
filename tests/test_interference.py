"""What running magnetorquers do to a magnetometer, against calculations written out here."""

import numpy as np
import pytest
import torch

from satgym.algorithms.design import Design
from satgym.config import ScenarioTemplate
from satgym.config.schema import Magnetorquers
from satgym.physics.actuators import TorquerDriver
from satgym.simulation import Simulation

AT = [0.03, 0.03, 0.04]  # the magnetometer
COILS = {
    "axes": [[1, 0, 0], [0, 1, 0], [0, 0, 1]],
    "max_dipole": 0.2,
    "positions_m": [[0, -0.03, -0.05], [-0.03, 0, -0.05], [0, 0, -0.08]],
}


def point(moment, r):
    d = np.linalg.norm(r)
    u = r / d
    return 1e-7 * (3 * u * (u @ moment) - moment) / d**3


def test_a_rod_is_a_line_of_small_dipoles():
    rod = Magnetorquers(**COILS, rod_length_m=0.07)
    for k, (axis, place) in enumerate(zip(np.eye(3), COILS["positions_m"], strict=True)):
        along = (np.arange(4000) + 0.5) / 4000 * 0.07 - 0.035
        summed = sum(point(axis / 4000, np.array(AT) - place - s * axis) for s in along)
        assert rod.field_at(AT)[:, k] == pytest.approx(summed, rel=1e-5)


def test_a_short_rod_is_a_point_dipole():
    dot = Magnetorquers(**COILS)
    short = Magnetorquers(**COILS, rod_length_m=1e-4)
    assert short.field_at(AT) == pytest.approx(dot.field_at(AT), rel=1e-4)
    for k, place in enumerate(COILS["positions_m"]):
        expected = point(np.eye(3)[k], np.array(AT) - place)
        assert dot.field_at(AT)[:, k] == pytest.approx(expected)


def test_flight_software_knows_the_design_and_not_the_build():
    craft = {
        "sensors": {"mag": {"type": "magnetometer", "mounting": {"position_m": AT}}},
        "actuators": {"magnetorquers": COILS | {"rod_length_m": 0.07}},
    }
    errors = {"position_error_m": [[0.004, 0, 0]] * 3, "gain_error": [0.1] * 3}
    base = {
        "include": "preset:cubesat_3u",
        "epoch": "2026-03-20T12:00:00Z",
        "orbit": {"type": "keplerian", "altitude_km": 500, "inclination_deg": 51.6},
        "spacecraft": craft,
    }
    built = ScenarioTemplate(base).override(
        {"spacecraft": {"actuators": {"magnetorquers": errors}}}
    )
    real = built.sample(0).spacecraft.actuators.magnetorquers
    known = Design.from_template(built, samples=2)
    designed = Magnetorquers(**COILS, rod_length_m=0.07).field_at(AT, true=False)
    assert known.coil_field("mag") == pytest.approx(designed)
    assert np.abs(real.field_at(AT) - designed).max() > 0.05 * np.abs(designed).max()


def test_flight_software_knows_what_the_driver_makes_of_a_command():
    base = {
        "include": ["preset:cubesat_3u", "preset:actuators_generic"],
        "epoch": "2026-03-20T12:00:00Z",
        "orbit": {"type": "keplerian", "altitude_km": 500, "inclination_deg": 51.6},
    }
    command = torch.tensor([[0.001, -0.5, 5e-5, 0, 0, 0, 0]])
    plain = Design.from_template(ScenarioTemplate(base), samples=1)
    assert plain.coil_dipole(command)[0].tolist() == pytest.approx([0.001, -0.2, 0])
    switched = {"spacecraft": {"actuators": {"magnetorquers": {"drive": "on_off"}}}}
    on_off = Design.from_template(ScenarioTemplate(base).override(switched), samples=1)
    assert on_off.coil_dipole(command)[0].tolist() == pytest.approx([0.2, -0.2, 0])


def test_a_core_keeps_some_magnetism():
    driver = TorquerDriver(Magnetorquers(**COILS, time_constant_s=0, remanence=0.02))
    steps = [(0.2, 0.2), (0, 0.004), (0.05, 0.05 + 0.004 * 0.75), (0, 0.004)]  # weaker: kept
    steps += [(-0.1, -0.1 - 0.002 * 0.5), (0, -0.002)]  # the other way: replaced
    for command, dipole in steps:
        history, mean = driver.step(np.array([command, 0, 0]), np.array([0.01]))
        assert history[-1] == pytest.approx([dipole, 0, 0])
        assert mean == pytest.approx([dipole, 0, 0])
    assert driver.power(driver.current[-1]) == 0  # nothing flows, though a dipole is left


def build(make, sensor, coils=None, control_hz=50):
    craft = {
        "sensors": {
            "mag": {"type": "magnetometer", "rate_hz": 20, "mounting": {"position_m": AT}} | sensor,
            "blind": {
                "type": "magnetometer",
                "rate_hz": 20,
                "mounting": {"position_m": AT},
                "torquer_coupling": 0,
            },
        },
        "actuators": {"magnetorquers": COILS | {"time_constant_s": 0.005} | (coils or {})},
    }
    return make({"spacecraft": craft, "timing": {"control_hz": control_hz}}, quiet=True)


def coil_readings(scenario, commands):
    """(sample time, coil field) pairs, one for every new magnetometer sample."""
    with Simulation([scenario]) as sim:
        seen, out = None, []
        for command in commands:
            obs = sim.step(command[None])
            stamp = float(obs["mag"].timestamp[0])
            if stamp != seen:
                seen = stamp
                out.append((stamp, (obs["mag"].value[0] - obs["blind"].value[0]).numpy()))
    return out


@pytest.mark.parametrize("window", [0.004, 0.025])  # inside one physics step, and over several
def test_a_reading_averages_the_field_over_its_measurement(make, window):
    rng = np.random.default_rng(1)
    commands = np.repeat(rng.uniform(-0.2, 0.2, (40, 3)), 3, axis=0)
    scenario = build(make, {"integration_s": window})
    field = scenario.spacecraft.actuators.magnetorquers.field_at(AT)

    # The same dipole, stepped exactly on a grid of 0.1 ms.
    fine, dipole, out = 1e-4, np.zeros(3), []
    for command in commands:
        for _ in range(round(0.02 / fine)):
            dipole = command + (dipole - command) * np.exp(-fine / 0.005)
            out.append(dipole)
    out = np.array(out)

    for stamp, got in coil_readings(scenario, commands):
        end = round(stamp / fine)
        if end < round(window / fine):
            continue
        inside = out[end - round(window / fine) : end]
        assert got == pytest.approx(field @ inside.mean(0), abs=1e-7)  # 0.1 uT


def test_ripple_adds_noise_only_while_a_coil_runs(make):
    scenario = build(make, {}, {"ripple": 0.02, "time_constant_s": 0})
    field = scenario.spacecraft.actuators.magnetorquers.field_at(AT)
    command = np.array([0.2, 0.0, 0.0])
    running = np.array([v for _, v in coil_readings(scenario, [command] * 1500)])[1:]
    mean = field @ command
    assert running.mean(0) == pytest.approx(mean, abs=3e-8)
    assert running.std(0) == pytest.approx(0.02 * np.abs(mean), rel=0.1)
    idle = coil_readings(scenario, [np.zeros(3)] * 100)
    assert max(np.abs(v).max() for _, v in idle) == 0


def test_the_coil_errors_preset_only_touches_the_coils():
    base = ScenarioTemplate({"include": "preset:train_robust"}).sample(5).model_dump()
    with_errors = {"include": ["preset:train_robust", "preset:coil_errors"]}
    built = ScenarioTemplate(with_errors).sample(5).model_dump()
    coils = built["spacecraft"]["actuators"].pop("magnetorquers")
    base["spacecraft"]["actuators"].pop("magnetorquers")
    assert built == base
    assert coils["rod_length_m"] == 0.07 and coils["remanence"] > 0 and coils["ripple"] > 0
