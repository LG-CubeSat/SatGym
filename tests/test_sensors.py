import math

import numpy as np
import pytest
import torch

from cubesat_adcs import frames as F
from cubesat_adcs.sensors import SensorBank
from cubesat_adcs.sensors.models import AU, EARTH_RADIUS, earth_albedo
from cubesat_adcs.simulation import Simulation
from cubesat_adcs.truth import Truth, load_truth, save_truth

G = torch.Generator().manual_seed(1)


def one(make, sensor, n=1, quiet=True, **changes):
    """``n`` copies of a craft with one sensor called ``s``."""
    craft = {"spacecraft": {"sensors": {"s": sensor}}} | changes
    return [make(craft, quiet=quiet, seed=i) for i in range(n)]


def static(scenarios, rows, **columns):
    """Constant truth. Columns not given are zero, except a sensible orbit and attitude."""
    from cubesat_adcs.physics.spacecraft_sim import layout_for

    layout, n = layout_for(scenarios[0]), len(scenarios)
    data = torch.zeros(1, n, layout.width, dtype=torch.float64)
    base = {
        "position_N": [EARTH_RADIUS + 5e5, 0, 0],
        "velocity_N": [0, 7600.0, 0],
        "q_BN": [1.0, 0, 0, 0],
        "sun_N": [0, AU, 0],
        "moon_N": [0, 0, 3.8e8],
        "dcm_PN": torch.eye(3).flatten().tolist(),
        "illumination": [1.0],
    }
    for name, value in (base | columns).items():
        data[..., layout.slices[name]] = torch.as_tensor(value, dtype=torch.float64)
    return Truth(data.expand(rows, n, layout.width), layout)


# ---------------------------------------------------------------- timing


def test_sample_times_latency_and_hold(make):
    sensor = {"type": "gyroscope", "rate_hz": 20, "latency_s": 0.07}
    scenarios = one(make, sensor, timing={"control_hz": 100})
    with Simulation(scenarios) as sim:
        assert not sim.observation["s"].valid and sim.observation["s"].age == math.inf
        seen = []
        for _ in range(30):
            r = sim.step()["s"]
            seen.append((round(sim.observation.time.item(), 6), round(r.timestamp.item(), 6)))
    for now, stamp in seen:
        # Samples every 0.05 s, each usable 0.07 s later.
        newest = math.floor((now - 0.07) / 0.05 + 1e-6) * 0.05
        assert stamp == pytest.approx(newest) if now >= 0.07 - 1e-9 else stamp == -math.inf


def test_rates_that_do_not_divide_the_dynamics_rate(make):
    bank = SensorBank(one(make, {"type": "gyroscope", "rate_hz": 30}))
    due, number = bank.sensors["s"].due(np.arange(1000)[:, None])
    ticks = np.flatnonzero(due)
    assert len(ticks) == 300 and set(np.diff(ticks)) == {3, 4}
    assert (number[ticks, 0] == np.arange(300)).all()


def test_live_and_offline_sampling_agree(make):
    sensors = {
        "gyro": {"type": "gyroscope", "rate_hz": 100, "latency_s": 0.02},
        "mag": {"type": "magnetometer", "rate_hz": 20},
        "css": {"type": "coarse_sun_sensors", "rate_hz": 10, "normals": [[1, 0, 0], [0, 0, -1]]},
        "gnss": {
            "type": "gnss",
            "position_noise_m": 0,
            "velocity_noise_m_s": 0,
            "clock_noise_s": 0,
        },
    }
    scenarios = [make({"spacecraft": {"sensors": sensors}}, seed=i) for i in range(2)]
    live = {k: {} for k in sensors}
    with Simulation(scenarios) as sim:
        rows = [sim.truth.data]
        for _ in range(100):
            for k, r in sim.step().items():
                if r.timestamp[0] >= 0:
                    live[k][round(r.timestamp[0].item(), 6)] = r.value
            rows.append(sim.truth.data)
        truth = Truth(torch.cat(rows), sim.pool.layout)
    for k, stream in SensorBank(scenarios).run(truth, chunk=37).items():
        stored = {
            round(t, 6): v for t, v in zip(stream.time[:, 0].tolist(), stream.value, strict=True)
        }
        assert live[k] and set(live[k]) <= set(stored)
        for t, v in live[k].items():
            assert torch.equal(v, stored[t]), (k, t)


def test_lost_samples_keep_the_previous_one(make):
    scenarios = one(make, {"type": "gyroscope", "dropout_probability": 0.3}, n=200)
    truth = static(scenarios, 101)
    arrived = SensorBank(scenarios).run(truth)["s"].arrived
    assert arrived.double().mean() == pytest.approx(0.7, abs=0.01)
    ages = SensorBank(scenarios).step(truth)["s"].age
    assert (ages > 0).double().mean() == pytest.approx(0.3, abs=0.1)
    assert ages.isfinite().all()


def test_noise_repeats_with_the_seed_and_differs_between_sensors(make):
    gyro = {"type": "gyroscope", "errors": {"noise_std": 1.0}}
    scenarios = [make({"spacecraft": {"sensors": {"a": gyro, "b": gyro}}}, seed=s) for s in (0, 1)]
    truth = static(scenarios, 50)
    x, y = SensorBank(scenarios).run(truth), SensorBank(scenarios).run(truth)
    assert torch.equal(x["a"].value, y["a"].value)
    assert not torch.equal(x["a"].value, x["b"].value)
    assert not torch.equal(x["a"].value[:, 0], x["a"].value[:, 1])


# ---------------------------------------------------------------- vector sensors


def test_vector_error_terms(make):
    errors = {
        "bias": [0.1, 0, 0],
        "bias_tempco": [0, 0.01, 0],
        "scale_error": [0, 0, 0.1],
        "cross_axis": [0, 0.02, 0],
        "range": 2.0,
        "resolution": 0.001,
    }
    scenarios = one(make, {"type": "gyroscope", "temperature_c": 30, "errors": errors})
    value = SensorBank(scenarios).run(static(scenarios, 1, omega_B=[0.2, 5.0, 1.0]))["s"].value
    assert value[0, 0].tolist() == pytest.approx([0.2 + 0.1 + 0.02, 2.0, 1.1], abs=1e-9)


def test_noise_and_bias_walk_statistics(make):
    errors = {"noise_density": 0.02, "bias_walk": 0.05}
    scenarios = one(make, {"type": "gyroscope", "errors": errors}, n=400)
    x = SensorBank(scenarios).run(static(scenarios, 1001))["s"].value
    step = x.diff(dim=0)
    expected = math.sqrt(2 * (0.02 * 10) ** 2 + 0.05**2 / 100)
    assert step.std() == pytest.approx(expected, rel=0.01)
    assert x[-1].std() == pytest.approx(math.hypot(0.05 * math.sqrt(10), 0.2), rel=0.06)


def test_mounting_and_misalignment_turn_the_reading(make):
    mounting = {"boresight": [1, 0, 0], "misalignment_deg": [0, 0, 90]}
    scenarios = one(make, {"type": "gyroscope", "mounting": mounting})
    value = (
        SensorBank(scenarios).run(static(scenarios, 1, omega_B=[1.0, 2.0, 3.0]))["s"].value[0, 0]
    )
    expected = scenarios[0].spacecraft.sensors["s"].mounting.true_dcm() @ [1.0, 2.0, 3.0]
    assert value.tolist() == pytest.approx(expected.tolist())
    assert value[2] == pytest.approx(1.0)  # still along the boresight


def test_accelerometer_feels_rotation_about_its_offset(make):
    scenarios = one(make, {"type": "accelerometer", "mounting": {"position_m": [0.1, 0, 0]}})
    truth = static(scenarios, 1, omega_B=[0, 0, 2.0], omega_dot_B=[0, 0, 3.0])
    value = SensorBank(scenarios).run(truth)["s"].value[0, 0]
    assert value.tolist() == pytest.approx([-0.4, 0.3, 0.0])


def test_torquer_field_on_the_magnetometer(make):
    coils = {"axes": [[0, 0, 1]], "max_dipole": 0.2, "positions_m": [[0, 0, 0]]}
    sensor = {"type": "magnetometer", "mounting": {"position_m": [0, 0, 0.1]}}
    craft = {"sensors": {"s": sensor}, "actuators": {"magnetorquers": coils}}
    scenarios = [make({"spacecraft": craft}, quiet=True)]
    truth = static(scenarios, 1, dipole=[0.2], field_N=[1e-5, 0, 0])
    value = SensorBank(scenarios).run(truth)["s"].value[0, 0]
    on_axis = 1e-7 * 2 * 0.2 / 0.1**3  # mu0 / 4 pi * 2 m / r^3
    assert value.tolist() == pytest.approx([1e-5, 0, on_axis])


# ---------------------------------------------------------------- optical sensors


def test_earth_albedo_matches_the_view_factor():
    """Averaged over every Sun direction, a nadir plate sees albedo * (R / r)^2 / 4."""
    k = torch.arange(2000, dtype=torch.float64)
    z, phi = 1 - 2 * (k + 0.5) / 2000, k * math.pi * (3 - math.sqrt(5))
    rho = torch.sqrt(1 - z**2)
    sun = AU * torch.stack([rho * torch.cos(phi), rho * torch.sin(phi), z], -1)
    from cubesat_adcs.physics.layout import TruthLayout

    layout = TruthLayout()
    data = torch.zeros(2000, 1, layout.width, dtype=torch.float64)
    r = EARTH_RADIUS + 5e5
    data[..., layout.slices["position_N"]] = torch.tensor([0, 0, r], dtype=torch.float64)
    data[..., layout.slices["q_BN"]] = torch.tensor([1.0, 0, 0, 0], dtype=torch.float64)
    data[:, 0, layout.slices["sun_N"]] = sun
    normals = torch.tensor([[[0, 0, -1.0], [0, 0, 1.0]]], dtype=torch.float64)
    glow = earth_albedo(
        Truth(data, layout),
        normals,
        torch.eye(3, dtype=torch.float64)[None],
        torch.tensor([0.3], dtype=torch.float64),
        torch.zeros(1, dtype=torch.float64),
    ).mean((0, 1))
    assert glow[0] == pytest.approx(0.3 * (EARTH_RADIUS / r) ** 2 / 4, rel=0.01)
    assert glow[1] == 0


def test_coarse_sun_sensor_cosine_shadow_and_limits(make):
    sensor = {
        "type": "coarse_sun_sensors",
        "normals": [[0, 1, 0], [1, 1, 0], [0, -1, 0]],
        "earth_albedo": 0,
        "gain_error": [0.5, 0, 0],
    }
    scenarios = one(make, sensor)
    sunlit = SensorBank(scenarios).run(static(scenarios, 1))["s"].value[0, 0]
    assert sunlit.tolist() == pytest.approx([1.2, math.sqrt(0.5), 0], abs=1e-3)  # 1.5 saturates
    dark = SensorBank(scenarios).run(static(scenarios, 1, illumination=[0.0]))["s"].value
    assert dark.abs().max() == 0


def test_fine_sun_sensor_noise_field_of_view_and_eclipse(make):
    looks = {"boresight": [0, 1, 0.5]}
    scenarios = one(make, {"type": "fine_sun_sensor", "noise_deg": 0.5, "mounting": looks})
    r = SensorBank(scenarios).run(static(scenarios, 100_001))["s"]
    true = F.matvec(SensorBank(scenarios).sensors["s"].C_SB, torch.tensor([0, 1.0, 0]).double())
    angle = torch.rad2deg(torch.acos(F.dot(r.value, true).clamp(max=1)))
    assert r.valid.all() and angle.square().mean().sqrt() == pytest.approx(0.5 * 2**0.5, rel=0.02)
    for change in ({"illumination": [0.0]}, {"sun_N": [0, -AU, 0]}):
        out = SensorBank(scenarios).run(static(scenarios, 1, **change))["s"]
        assert not out.valid.any() and out.value.abs().max() == 0


def test_horizon_sensor_points_at_the_earth(make):
    sensor = {"type": "horizon_sensor", "noise_deg": 0, "mounting": {"boresight": [-1, 0.3, 0]}}
    scenarios = one(make, sensor)
    r = SensorBank(scenarios).run(static(scenarios, 1))["s"]
    nadir_B = F.matvec(SensorBank(scenarios).sensors["s"].C_SB.mT, r.value[0])
    assert r.valid.all() and nadir_B[0].tolist() == pytest.approx([-1, 0, 0], abs=1e-9)


def test_star_tracker_noise_is_per_axis_in_its_own_frame(make):
    sensor = {
        "type": "star_tracker",
        "cross_noise_arcsec": 10,
        "roll_noise_arcsec": 60,
        "mounting": {"boresight": [0.5, 0, 0.7]},
    }
    scenarios = one(make, sensor)
    q_BN = F.normalize(torch.randn(4, generator=G, dtype=torch.float64))
    # Point the Sun, Earth and Moon behind the tracker so only noise is left.
    away = F.rotate(F.conj(q_BN), F.normalize(torch.tensor([-0.5, 0, -0.7]).double()))
    truth = static(
        scenarios,
        200_001,
        q_BN=q_BN.tolist(),
        position_N=(-away * 6.9e6).tolist(),
        sun_N=(away * AU).tolist(),
        moon_N=(away * 3.8e8).tolist(),
    )
    r = SensorBank(scenarios).run(truth)["s"]
    assert r.valid.all()
    q_SN = F.mul(q_BN, SensorBank(scenarios).sensors["s"].q_SB[0])
    error = F.to_rotvec(F.mul(F.conj(q_SN), r.value[:, 0])) * 180 / math.pi * 3600
    assert error.std(0).tolist() == pytest.approx([10, 10, 60], rel=0.03)


@pytest.mark.parametrize(
    "change, valid",
    [
        ({}, True),
        ({"sun_N": [0, 0.1 * AU, AU]}, False),
        ({"sun_N": [0, 0.1 * AU, AU], "illumination": [0.0]}, True),
        ({"moon_N": [0, 3e7, 3.8e8]}, False),
        ({"position_N": [0, 0, -(EARTH_RADIUS + 5e5)]}, False),
        ({"omega_B": [0.05, 0, 0]}, False),
    ],
)
def test_star_tracker_exclusions(make, change, valid):
    scenarios = one(make, {"type": "star_tracker"})
    clear = {"moon_N": [0, 0, -3.8e8]}
    r = SensorBank(scenarios).run(static(scenarios, 1, **(clear | change)))["s"]
    assert r.valid.item() is valid


def test_gnss_is_earth_fixed(make):
    quiet = {"position_noise_m": 0, "velocity_noise_m_s": 0, "clock_noise_s": 0}
    scenarios = one(make, {"type": "gnss", **quiet})
    with Simulation(scenarios) as sim:
        truth = sim.run(seconds=20, log_hz=100)
    x = SensorBank(scenarios).run(truth)["s"].value[:, 0]
    r = F.matvec(truth.dcm_PN, truth.position_N)[:, 0]
    velocity = (r[2:] - r[:-2]) / 0.02  # what Earth-fixed velocity means
    assert x[1:-1, 3:6] == pytest.approx(velocity[99:-1:100], abs=0.02)
    assert x[:, 6].tolist() == pytest.approx(list(range(21)))


# ---------------------------------------------------------------- batches, truth, leaks


def test_batches_must_match(make):
    a = one(make, {"type": "gyroscope"})[0]
    b = one(make, {"type": "accelerometer"})[0]
    with pytest.raises(ValueError, match="same type"):
        SensorBank([a, b])
    with pytest.raises(ValueError, match="same sensors"):
        SensorBank([a, make()])


def test_observations_carry_no_truth(make):
    with Simulation([make(include=["preset:cubesat_3u", "preset:sensors_generic"])]) as sim:
        obs = sim.step()
    assert set(vars(type(obs))["__slots__"]) == {"_readings", "time"} and not hasattr(
        obs, "__dict__"
    )
    for reading in obs.values():
        assert reading._fields == ("value", "timestamp", "age", "valid")
        for x in reading:
            assert type(x) is torch.Tensor and not hasattr(x, "layout_") and x._base is None


def test_truth_round_trip(tmp_path, make):
    scenarios = [make(seed=i) for i in range(2)]
    with Simulation(scenarios) as sim:
        truth = sim.run(seconds=1, log_hz=10)
    assert truth.time[:, 0].tolist() == pytest.approx([0.1 * i for i in range(11)])
    save_truth(tmp_path / "x.npz", truth, scenarios)
    again, stored = load_truth(tmp_path / "x.npz")
    assert torch.equal(again.data, truth.data) and stored == scenarios
    with pytest.raises(AttributeError, match="no truth column"):
        _ = truth.attitude


@pytest.mark.gpu
@pytest.mark.skipif(not torch.cuda.is_available(), reason="no CUDA device")
def test_cuda_matches_cpu_without_noise(make):
    include = ["preset:cubesat_3u", "preset:sensors_generic"]
    clean = {"errors": {"noise_std": 0, "noise_density": 0, "bias_walk": 0}}
    changes = {
        "spacecraft": {
            "sensors": {
                "gyro": clean,
                "accel": clean,
                "mag": clean,
                "css": {"noise_std": 0},
                "fss": {"noise_deg": 0},
                "horizon": {"noise_deg": 0},
                "gnss": {"position_noise_m": 0, "velocity_noise_m_s": 0, "clock_noise_s": 0},
                "star_tracker": {"cross_noise_arcsec": 0, "roll_noise_arcsec": 0},
            }
        }
    }
    scenarios = [make(changes, include=include, seed=i) for i in range(2)]
    with Simulation(scenarios) as sim:
        truth = sim.run(seconds=2, log_hz=100)
    cpu = SensorBank(scenarios).run(truth)
    gpu = SensorBank(scenarios, "cuda").run(Truth(truth.data.cuda(), truth.layout))
    for name in cpu:
        assert torch.equal(cpu[name].valid, gpu[name].valid.cpu())
        assert torch.allclose(cpu[name].value, gpu[name].value.cpu(), rtol=1e-9, atol=1e-9), name
