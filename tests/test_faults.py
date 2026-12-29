import math

import numpy as np
import pytest
import torch
from pydantic import ValidationError

from cubesat_adcs import frames as F
from cubesat_adcs.config import ScenarioTemplate
from cubesat_adcs.config.faults import FAULT_TYPES, SIZES, Fault
from cubesat_adcs.sensors import SensorBank
from cubesat_adcs.simulation import Simulation
from cubesat_adcs.truth import Truth

ALL = ["preset:cubesat_3u", "preset:sensors_generic", "preset:actuators_generic"]
QUIET_GYRO = {"type": "gyroscope"}


def crew(make, faults, sensor=None, n=1, **changes):
    craft = {"sensors": {"s": sensor or QUIET_GYRO}}
    return [make({"spacecraft": craft, "faults": faults} | changes, True, i) for i in range(n)]


def still(scenarios, seconds, **columns):
    from test_sensors import static

    return static(scenarios, round(seconds * 100) + 1, **columns)


def stream(scenarios, seconds, **columns):
    return SensorBank(scenarios).run(still(scenarios, seconds, **columns))["s"]


# ---------------------------------------------------------------- when faults act


def test_schedule_ramp_and_log(make):
    fault = {"type": "bias", "targets": ["s"], "start_s": 2, "duration_s": 4, "ramp_s": 2}
    scenarios = crew(make, [fault | {"size": 0.1, "severity": 0.5}])
    bank = SensorBank(scenarios)
    x = bank.run(still(scenarios, 10))["s"]
    size, t = x.value[:, 0].norm(dim=-1), x.time[:, 0]
    expected = torch.where((t >= 2) & (t < 6), 0.05 * ((t - 2) / 2).clamp(0, 1), 0.0)
    assert torch.allclose(size, expected, atol=1e-6)
    assert torch.allclose(x.bias[:, 0], x.value[:, 0], atol=1e-12)
    assert x.severity[..., FAULT_TYPES.index("bias")].max() == 0.5
    (event,) = bank.faults.events
    assert (event["target"], event["type"]) == ("s", "bias")
    assert (event["start_s"], event["end_s"]) == (2.0, 6.0)


def test_conditions_and_latching(make):
    dark = [{"quantity": "illumination", "below": 0.5}]
    base = {"type": "failure", "targets": ["s"], "when": dark}
    lit = torch.ones(1001, 1, 1, dtype=torch.float64)
    lit[200:400] = lit[600:700] = 0
    for extra, expected in (
        ({}, [(2, 4), (6, 7)]),
        ({"latch": True, "duration_s": 1.5}, [(2, 3.5)]),
        ({"latch": True}, [(2, None)]),
        ({"start_s": 3, "duration_s": 3.5}, [(3, 4), (6, 6.5)]),
    ):
        scenarios = crew(make, [base | extra])
        truth = still(scenarios, 10)
        data = truth.data.clone()
        data[..., truth.layout.slices["illumination"]] = lit
        bank = SensorBank(scenarios)
        x = bank.run(Truth(data, truth.layout), chunk=77)["s"]
        assert [(e["start_s"], e["end_s"]) for e in bank.faults.events] == expected
        dead = sum((b or 10.01) - a for a, b in expected)
        assert (~x.valid).sum() == pytest.approx(dead * 100, abs=1)


def test_every_condition_reads_the_right_quantity(make):
    """Each is true just inside its limits and false just outside them."""
    from cubesat_adcs.sensors.models import AU, EARTH_RADIUS

    up = [0.0, 0.0, 1.0]
    columns = {
        "position_N": [0, EARTH_RADIUS + 5e5, 0],
        "sun_N": [AU, EARTH_RADIUS + 5e5, AU],
        "moon_N": [0, EARTH_RADIUS + 5e5, -3.8e8],
        "omega_B": [0, math.radians(3), math.radians(4)],
        "illumination": [0.7],
        "dipole": [0.3, 0.4, 0.0],
    }
    true = {
        "illumination": 0.7,
        "body_rate_deg_s": 5.0,
        "altitude_km": 500.0,
        "latitude_deg": 0.0,
        "longitude_deg": 90.0,
        "sun_angle_deg": 45.0,
        "moon_angle_deg": 180.0,
        "nadir_angle_deg": 90.0,
        "coil_dipole_a_m2": 0.5,
    }
    coils = {"axes": [[1, 0, 0], [0, 1, 0], [0, 0, 1]], "max_dipole": 1}
    for quantity, value in true.items():
        for limits, active in (
            ({"above": value - 0.05, "below": value + 0.05}, True),
            ({"above": value + 0.05}, False),
            ({"below": value - 0.05}, False),
        ):
            fault = {"type": "failure", "targets": ["s"], "when": [{"quantity": quantity} | limits]}
            craft = {
                "sensors": {"s": QUIET_GYRO | {"mounting": {"boresight": up}}},
                "actuators": {"magnetorquers": coils},
            }
            scenarios = [make({"spacecraft": craft, "faults": [fault]}, True)]
            x = SensorBank(scenarios).run(still(scenarios, 0.05, **columns))["s"]
            assert x.valid.any().item() is not active, (quantity, limits)


def test_intermittent_faults_switch_at_the_requested_rate(make):
    fault = {"type": "failure", "targets": ["s"], "intermittent": {"on_s": 1, "off_s": 3}}
    x = stream(crew(make, [fault], n=40), 200)
    assert (~x.valid).double().mean() == pytest.approx(0.25, abs=0.02)
    starts = ((~x.valid[1:]) & x.valid[:-1]).sum() / 40
    assert starts == pytest.approx(200 / 4, rel=0.1)


def test_probability_and_random_choice():
    fault = {
        "dist": "choice",
        "values": [
            {
                "type": "dropout",
                "targets": ["gyro"],
                "severity": {"dist": "uniform", "low": 0.2, "high": 0.4},
            },
            {"type": "frozen", "targets": ["mag"], "start_s": 5},
        ],
    }
    template = ScenarioTemplate(
        {
            "include": ALL,
            "epoch": "2026-03-20T12:00:00Z",
            "orbit": {"type": "keplerian", "altitude_km": 500, "inclination_deg": 51.6},
            "faults": [fault, {"type": "failure", "targets": ["gnss"], "probability": 0.3}],
        }
    )
    drawn = [template.sample(i).faults for i in range(300)]
    assert template.sample(7).faults == drawn[7]
    first = [f[0] for f in drawn]
    assert np.mean([f.type == "dropout" for f in first]) == pytest.approx(0.5, abs=0.1)
    levels = {f.severity for f in first if f.type == "dropout"}
    assert len(levels) > 100 and 0.2 <= min(levels) <= max(levels) <= 0.4
    assert np.mean([len(f) == 2 for f in drawn]) == pytest.approx(0.3, abs=0.08)
    rare = template.override({"faults": [fault | {"probability": 0.2}]})
    assert np.mean([len(rare.sample(i).faults) for i in range(300)]) == pytest.approx(0.2, abs=0.07)
    with pytest.raises(ValueError, match="does not take"):
        template.override({"faults": [{**fault, "wieghts": [1, 2]}]}).sample(0)


# ---------------------------------------------------------------- what faults do


def test_noise_scale_quantization_and_interference(make):
    x = stream(
        crew(make, [{"type": "noise", "targets": ["s"], "size": 0.04, "severity": 0.5}]), 200
    )
    assert x.value.std() == pytest.approx(0.02, rel=0.02)
    x = stream(
        crew(make, [{"type": "scale", "targets": ["s"], "size": 0.1}]), 1, omega_B=[1.0, 2, 3]
    )
    assert (x.value[0, 0] / torch.tensor([1.0, 2, 3])).sub(1).abs().tolist() == pytest.approx(
        [0.1] * 3
    )
    x = stream(
        crew(make, [{"type": "quantization", "targets": ["s"], "size": 0.5}]),
        1,
        omega_B=[0.3, 0.9, 0.2],
    )
    assert x.value[0, 0].tolist() == [0.5, 1.0, 0.0]

    coils = {"axes": [[0, 0, 1]], "max_dipole": 0.2, "positions_m": [[0, 0, 0]]}
    sensor = {"type": "magnetometer", "mounting": {"position_m": [0, 0, 0.1]}}
    fault = {"type": "interference", "targets": ["s"], "size": 4}
    craft = {"sensors": {"s": sensor}, "actuators": {"magnetorquers": coils}}
    scenarios = [make({"spacecraft": craft, "faults": [fault]}, True)]
    field = stream(scenarios, 0.05, dipole=[0.2]).value[0, 0, 2]
    assert field == pytest.approx(5 * 1e-7 * 2 * 0.2 / 0.1**3)


def test_dropout_freezing_corruption_and_failure(make):
    noisy = QUIET_GYRO | {"errors": {"noise_std": 0.01}}
    x = stream(
        crew(make, [{"type": "dropout", "targets": ["s"], "severity": 0.3}], noisy, n=20), 20
    )
    assert x.arrived.double().mean() == pytest.approx(0.7, abs=0.01)

    fault = {"type": "frozen", "targets": ["s"], "start_s": 1, "duration_s": 2}
    scenarios = crew(make, [fault], noisy, n=3)
    truth = still(scenarios, 5)
    x = SensorBank(scenarios).run(truth, chunk=33)["s"].value
    clean = SensorBank(crew(make, [], noisy, n=3)).run(truth)["s"].value
    assert (x[100:300] == x[100]).all()
    # Everything else, noise included, is what it would have been without the fault.
    assert torch.equal(x[:101], clean[:101]) and torch.equal(x[300:], clean[300:])

    x = stream(crew(make, [{"type": "corruption", "targets": ["s"], "severity": 0.2}], n=20), 20)
    wrong = (x.value != 0).any(-1)
    assert wrong.double().mean() == pytest.approx(0.2, abs=0.01)
    assert x.valid.all() and x.value.abs().max() > 20  # the device does not know

    x = stream(crew(make, [{"type": "failure", "targets": ["s"]}], noisy), 1)
    assert x.arrived.all() and not x.valid.any() and x.value.abs().max() == 0


@pytest.mark.parametrize("sensor", SIZES["misalignment"])
def test_misalignment_turns_every_sensor_by_its_size(make, sensor):
    """Compare with the same craft whose mounting is turned by the configured misalignment."""
    if sensor == "star_camera":
        pytest.skip("covered by test_camera_faults")
    extra = (
        {"normals": [[1, 0, 0], [0, 1, 0], [0, 0, 1]], "earth_albedo": 0}
        if "coarse" in sensor
        else {}
    )
    quiet = {
        "fine_sun_sensor": {"noise_deg": 0},
        "horizon_sensor": {"noise_deg": 0, "half_angle_deg": 180, "sun_exclusion_deg": 0},
        "star_tracker": {
            "cross_noise_arcsec": 0,
            "roll_noise_arcsec": 0,
            "earth_exclusion_deg": 0,
            "sun_exclusion_deg": 0,
        },
    }.get(sensor, {})
    cfg = {"type": sensor, "mounting": {"boresight": [0.2, 1, 0.3]}} | extra | quiet
    fault = {"type": "misalignment", "targets": ["s"], "size": 8}
    tilted = crew(make, [fault], cfg)
    bank = SensorBank(tilted)
    axis = bank.faults._table["vector"][0, :3]
    twin = cfg | {"mounting": cfg["mounting"] | {"misalignment_deg": (8 * axis).tolist()}}
    columns = {
        "omega_B": [0.01, 0.02, 0.015],
        "accel_B": [1.0, 2, 3],
        "field_N": [1e-5, 3e-5, 2e-5],
    }
    a = bank.run(still(tilted, 0.05, **columns))["s"]
    b = stream(crew(make, [], twin), 0.05, **columns)
    assert a.valid.all() and torch.allclose(a.value, b.value, atol=1e-12)
    straight = stream(crew(make, [], cfg), 0.05, **columns).value
    assert not torch.allclose(a.value, straight, atol=1e-6 * float(straight.abs().max()))


def test_camera_faults(make):
    camera = {
        "type": "star_camera",
        "resolution": [64, 64],
        "sky_mag_arcsec2": 16,
        "stars": False,
        "bodies": False,
        "stray_light": {"at_30_deg": 0, "floor": 0},
        "vignetting": 0,
        "read_noise_e": 0,
        "shot_noise": False,
        "prnu": 0,
        "dsnu": 0,
        "dark_current_e_s": 0,
        "hot_pixel_fraction": 0,
        "dead_pixel_fraction": 0,
        "radiation_hits_cm2_s": 0,
    }

    def signal(*faults, seconds=0.4):
        x = stream(crew(make, [{"targets": ["s"]} | f for f in faults], camera), seconds)
        return x.value.double() - 64

    clean = signal()
    assert clean.mean() > 100
    dim = signal({"type": "sensitivity", "severity": 0.25})
    assert (dim / clean).mean() == pytest.approx(0.75, abs=0.01)
    loud = signal({"type": "noise", "size": 20})
    assert (loud - clean).std() == pytest.approx(20, rel=0.05)
    shifted = (signal({"type": "bias", "size": 30}) - clean).mean().abs()
    assert shifted == pytest.approx(30, abs=0.01)
    assert (signal({"type": "bias", "size": 30}) - clean).mean() > 0  # never darker than black
    # Half of the extra noise is a pattern that stays, the rest changes with every image.
    a, b = (loud - clean).flatten(1)[-2:]
    assert torch.corrcoef(torch.stack([a, b]))[0, 1] == pytest.approx(0.5, abs=0.1)
    junk = signal({"type": "corruption"})
    rows = ((junk - clean).abs().amax(-1) > 0).float().mean(-1)
    assert ((rows > 0) & (rows <= 0.55)).all()
    assert rows.max() - rows.min() < 0.05  # the same rows every time
    assert (signal({"type": "failure"}) + 64).max() == 0

    turned = crew(make, [{"type": "misalignment", "targets": ["s"], "size": 3}], camera)
    bank = SensorBank(turned)
    truth = still(turned, 0.3)
    model, rows = bank.sensors["s"], Truth(truth.data[:11].transpose(0, 1), truth.layout)
    tilt = torch.from_numpy(bank.faults._table["vector"][:1, :3] * math.radians(3))
    a, b = (model.scene(rows, torch.zeros(1, dtype=torch.long), t).middle for t in (None, tilt))
    assert torch.rad2deg(F.error_angle(a, b)).item() == pytest.approx(3)


def test_actuator_faults(make):
    faults = [
        {"type": "failure", "targets": ["magnetorquers.0"], "start_s": 0.5},
        {"type": "sensitivity", "targets": ["magnetorquers.1"], "severity": 0.4, "start_s": 0.5},
        {"type": "frozen", "targets": ["magnetorquers.2"], "start_s": 0.5, "duration_s": 0.5},
        {"type": "failure", "targets": ["wheels"], "start_s": 0.5},
    ]
    scenarios = [make({"faults": faults}, True, include=ALL)]
    with Simulation(scenarios) as sim:
        for k in range(75):  # 1.5 s at 50 Hz
            u = np.array([[0.1, 0.1, 0.1 if k < 30 else -0.1, *[1e-4] * 4]])
            sim.step(u)
            if k == 20:
                before = sim.truth[-1, 0]
            if k == 45:
                during = sim.truth[-1, 0]
        after = sim.truth[-1, 0]
    assert before.dipole.tolist() == pytest.approx([0.1] * 3, rel=0.03)
    assert during.dipole.tolist() == pytest.approx([0, 0.06, 0.1], abs=0.003)  # 2 is stuck
    assert after.dipole.tolist() == pytest.approx([0, 0.06, -0.1], abs=0.003)
    assert before.wheel_torque.abs().min() > 5e-5 and during.wheel_torque.abs().max() < 1e-5


def test_faults_overlap(make):
    faults = [
        {"type": "bias", "targets": ["s"], "size": 0.1},
        {"type": "bias", "targets": ["s"], "size": 0.1, "start_s": 1},
        {"type": "dropout", "targets": ["s"], "severity": 0.5, "start_s": 2},
        {"type": "dropout", "targets": ["s"], "severity": 0.5, "start_s": 2},
    ]
    scenarios = crew(make, faults, n=30)
    vectors = SensorBank(scenarios).faults._table["vector"][:2, :3]
    x = stream(scenarios, 20)
    assert x.value[50, 0].tolist() == pytest.approx((0.1 * vectors[0]).tolist())
    assert x.value[150, 0].tolist() == pytest.approx((0.1 * vectors.sum(0)).tolist())
    assert x.arrived[200:].double().mean() == pytest.approx(0.25, abs=0.01)


@pytest.mark.parametrize(
    "fault, message",
    [
        ({"type": "bias", "targets": ["nope"]}, "called 'nope'"),
        ({"type": "interference", "targets": ["gyro"]}, "cannot apply"),
        ({"type": "bias", "targets": ["wheels"]}, "cannot apply"),
        ({"type": "frozen", "targets": ["mag"], "latch": True}, "latch needs"),
        ({"type": "dropout", "targets": ["mag"], "size": 3}, "no size"),
    ],
)
def test_impossible_faults_are_refused(make, fault, message):
    with pytest.raises(ValidationError, match=message):
        make({"faults": [fault]}, include=ALL)


def test_groups_and_types_as_targets(make):
    from cubesat_adcs.config.faults import expand_targets

    s = make(
        {"spacecraft": {"groups": {"inertial": ["gyro", "accel"], "most": ["inertial", "mag"]}}},
        include=ALL,
    )

    def targets(kind, *names):
        return expand_targets(Fault(type=kind, targets=list(names)), s.spacecraft)

    assert targets("noise", "most") == ["gyro", "accel", "mag"]
    assert targets("noise", "fine_sun_sensor") == ["fss"]
    assert targets("scale", "sensors") == ["gyro", "accel", "mag", "css"]  # skips the others
    assert targets("failure", "magnetorquers", "wheels.3")[-2:] == ["magnetorquers.2", "wheels.3"]


# ---------------------------------------------------------------- replay and independence

MANY = [
    {"type": "noise", "targets": ["sensors"], "start_s": 0.5, "ramp_s": 1},
    {"type": "bias", "targets": ["gyro", "star_tracker"], "ramp_s": 2},
    {"type": "frozen", "targets": ["mag", "gnss"], "intermittent": {"on_s": 0.3, "off_s": 0.3}},
    {"type": "corruption", "targets": ["css", "horizon", "fss"], "severity": 0.3},
    {"type": "dropout", "targets": ["accel"], "severity": 0.4},
    {
        "type": "failure",
        "targets": ["gyro"],
        "when": [{"quantity": "body_rate_deg_s", "above": 6.2}],
    },
]


def test_a_recording_replays_exactly_with_faults(make):
    """Live, in one piece or in odd chunks, the same samples come out."""
    walk = {"spacecraft": {"sensors": {"gyro": {"errors": {"bias_walk": 1e-3}}}}}
    scenarios = [make(walk | {"faults": MANY}, include=ALL, seed=i) for i in range(3)]
    live = {}
    with Simulation(scenarios) as sim:
        rows = [sim.truth.data]
        for _ in range(100):
            obs = sim.step()
            rows.append(sim.truth.data)
            for name, r in obs.items():
                for i in range(3):
                    if r.timestamp[i].isfinite():
                        key = name, i, round(r.timestamp[i].item(), 6)
                        live[key] = r.value[i].tolist(), r.valid[i].item()
        truth, log = Truth(torch.cat(rows), sim.pool.layout), sim.fault_log
    one, many = SensorBank(scenarios), SensorBank(scenarios)
    a, b = one.run(truth), many.run(truth, chunk=41)
    assert one.faults.events == many.faults.events == log and len(log) > 20
    seen = 0
    for name in a:
        for x, y in zip(a[name][:-1], b[name][:-1], strict=True):
            assert (x is None and y is None) or torch.equal(x, y), name
        for k, i in a[name].arrived.nonzero().tolist():
            key = name, i, round(a[name].time[k, i].item(), 6)
            if key in live:
                assert live[key] == (a[name].value[k, i].tolist(), a[name].valid[k, i].item()), key
                seen += 1
    assert seen > 800


def test_spacecraft_do_not_affect_each_other(make):
    """One craft gives the same readings alone, in a batch, and after others restart."""

    def craft(i):
        rate = {
            "spacecraft": {
                "sensors": {"mag": {"rate_hz": 10 + 7 * (i % 3), "latency_s": 0.01 * (i % 2)}}
            }
        }
        return make(rate | {"faults": MANY}, include=ALL, seed=i)

    def collect(sim, i, steps, out):
        for _ in range(steps):
            obs = sim.step()
            now = {
                k: (r.value[i].tolist(), r.age[i].item(), r.valid[i].item()) for k, r in obs.items()
            }
            out.append((round(obs.time[i].item(), 6), now))

    alone, together, restarted = [], [], []
    with Simulation([craft(4)]) as sim:
        first = sim.observation["mag"].value[0].tolist()
        collect(sim, 0, 60, alone)
    with Simulation([craft(i) for i in range(6)], workers=2) as sim:
        collect(sim, 4, 25, together)
        sim.reset({1: craft(11), 5: craft(12)})
        collect(sim, 4, 35, together)
        obs = sim.reset({2: craft(4), 0: craft(13)})
        assert obs["mag"].value[2].tolist() == first and obs.time.tolist()[2] == 0
        collect(sim, 2, 60, restarted)
        assert {e["spacecraft"] for e in sim.fault_log} <= set(range(6))
    assert alone == together == restarted


def test_faults_can_be_injected_while_running(make):
    scenarios = [make(include=ALL, seed=i) for i in range(2)]
    with Simulation(scenarios, workers=0) as sim:
        rows = [sim.truth.data]
        for k in range(60):
            if k == 10:
                sim.inject(Fault(type="failure", targets=["gyro"]), craft=1)
                sim.inject(Fault(type="failure", targets=["wheels"]), craft=1)
            if k == 40:
                sim.clear_faults(1)
            obs = sim.step()
            rows.append(sim.truth.data)
            assert obs["gyro"].valid.tolist() == [True, not 10 <= k < 40]
        assert [round(e["end_s"] - e["start_s"], 6) for e in sim.fault_log] == [0.6] * 5
        truth = Truth(torch.cat(rows), sim.pool.layout)
        replay = SensorBank(sim.scenarios).run(truth)["gyro"]
    assert (~replay.valid).sum(0).tolist() == [0, 60]


# ---------------------------------------------------------------- changes within an episode


def test_values_that_change_within_an_episode(make):
    base = {
        "include": ALL,
        "epoch": "2026-03-20T12:00:00Z",
        "duration_s": 10,
        "orbit": {"type": "keplerian", "altitude_km": 500, "inclination_deg": 51.6},
        "spacecraft": {
            "sensors": {"gyro": {"errors": {"bias": [0, 0, 0], "bias_tempco": [0.01, 0, 0]}}}
        },
        "within_episode": [
            {
                "path": "spacecraft.sensors.gyro.temperature_c",
                "every_s": 2,
                "value": {"dist": "uniform", "low": 0, "high": 40},
            }
        ],
    }
    s = ScenarioTemplate(base).sample(3)
    assert [c.time_s for c in s.changes] == [2, 4, 6, 8, 10] and len(
        {c.value for c in s.changes}
    ) == 5
    x = SensorBank([s]).run(still([s], 10))["gyro"]
    steps = [20.0, *[c.value for c in s.changes]]
    assert [x.bias[k, 0, 0].item() for k in range(100, 1100, 200)] == pytest.approx(
        [0.01 * (t - 20) for t in steps[:5]], abs=1e-4
    )
    with pytest.raises(ValidationError, match="does not change during"):
        make({"changes": [{"time_s": 1, "path": "spacecraft.mass_kg", "value": 3}]})


def test_physics_changes_within_an_episode(make):
    """A dipole that appears after 1 s turns a craft that nothing else disturbs."""
    change = {"time_s": 1, "path": "spacecraft.residual_dipole_a_m2", "value": [0.5, 0, 0]}
    quiet = {
        "environment": {"residual_dipole": True},
        "attitude": {"omega_rad_s": [0, 0, 0]},
        "spacecraft": {"residual_dipole_a_m2": [0, 0, 0]},
    }
    with Simulation([make(quiet | {"changes": [change]}, True)]) as sim:
        truth = sim.run(seconds=2, log_hz=100)
    rate = truth.omega_B.norm(dim=-1)[:, 0]
    assert rate[:101].max() < 1e-9 and rate[-1] > 1e-5
