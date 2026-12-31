"""Physics as GPU kernels. Without a GPU the same kernels run on the CPU."""

import numpy as np
import pytest
import torch

pytest.importorskip("warp")

from satgym.config import ScenarioTemplate
from satgym.envs import CubeSatVectorEnv
from satgym.evaluation.validation import against_basilisk
from satgym.physics.gpu import GpuPool
from satgym.sensors.noise import FastTape
from satgym.simulation import Simulation

DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
DEMO = ScenarioTemplate({"include": "preset:train_demo", "faults": []})


@pytest.mark.parametrize("preset", ["train_3u", "train_lg"])
def test_moves_like_basilisk(preset):
    worst = against_basilisk(preset, craft=3, seconds=20, device=DEVICE)
    assert worst["position_m"] < 1e-4 and worst["attitude_deg"] < 1e-3
    assert worst["field_nt"] < 0.1 and worst["density_%"] < 0.5
    assert worst["dipole_a_m2"] < 1e-12 and worst["torque_%"] < 0.01


@pytest.mark.parametrize(
    "environment",
    [
        {"gravity": "point", "third_body": False},
        {"gravity": "J2", "drag": False},
        {"gravity_degree": 12, "magnetic_error_nt": 300.0, "solar_pressure": False},
        {"gravity_gradient": False, "residual_dipole": False},
    ],
)
def test_every_part_of_the_environment_can_be_switched(environment):
    worst = against_basilisk("train_3u", 2, 10, DEVICE, {"environment": environment})
    assert worst["position_m"] < 1e-4 and worst["attitude_deg"] < 1e-3
    assert worst["field_nt"] < 0.1


def test_changes_during_a_flight_match_basilisk():
    changes = [
        {"time_s": 2.0, "path": "spacecraft.residual_dipole_a_m2", "value": [0.0, 0.3, 0.0]},
        {"time_s": 4.0, "path": "environment.atmosphere.f107", "value": 230.0},
    ]
    worst = against_basilisk("train_3u", 2, 10, DEVICE, {"changes": changes})
    assert worst["attitude_deg"] < 1e-3 and worst["density_%"] < 0.5


def test_a_spacecraft_flies_the_same_alone_or_in_a_batch():
    crew = [DEMO.sample(i) for i in range(5)]
    alone = GpuPool([crew[3]], DEVICE)
    many = GpuPool(crew, DEVICE)
    command = np.random.default_rng(0).normal(size=(5, 7)) * 0.1
    for _ in range(5):
        a, b = alone.step(command[3:4], 4), many.step(command, 4)
    assert torch.equal(a[:, 0], b[:, 3])


def test_reset_starts_one_spacecraft_again_and_leaves_the_rest():
    crew = [DEMO.sample(i) for i in range(3)]
    pool, other = GpuPool(crew, DEVICE), GpuPool(crew, DEVICE)
    pool.step(None, 50), other.step(None, 50)
    row = pool.reset({1: crew[1]})
    assert torch.equal(row[0], pool.initial[0, 1])
    now, then = pool.step(None, 10), other.step(None, 10)
    assert torch.equal(now[:, [0, 2]], then[:, [0, 2]])
    assert float(now[-1, 1, 0]) == pytest.approx(0.1) and float(then[-1, 1, 0]) == pytest.approx(
        0.6
    )


def test_restart_gives_a_new_tumble_only():
    pool = GpuPool([DEMO.sample(i) for i in range(3)], DEVICE)
    before = pool.step(None, 10)[-1]
    q = torch.tensor([[0.0, 1.0, 0, 0]], device=DEVICE).double()
    w = torch.tensor([[0.1, 0, 0]], dtype=torch.float64, device=DEVICE)
    row = pool.restart(torch.tensor([1], device=DEVICE), q, w)
    s = pool.layout.slices
    assert row[0, s["omega_B"]].tolist() == [0.1, 0, 0]
    assert torch.equal(row[0, s["position_N"]], before[1, s["position_N"]])
    assert torch.equal(row[0, s["time"]], before[1, s["time"]])


def test_what_it_cannot_do_is_an_error():
    thrusters = {
        "axes": [[1, 0, 0]], "positions_m": [[0, 0, 0]], "max_thrust_n": 0.01,
    }  # fmt: skip
    with pytest.raises(ValueError, match="thrusters"):
        GpuPool(
            [DEMO.override({"spacecraft": {"actuators": {"thrusters": thrusters}}}).sample(0)],
            DEVICE,
        )
    with pytest.raises(ValueError, match="degree"):
        GpuPool([DEMO.override({"environment": {"gravity_degree": 40}}).sample(0)], DEVICE)
    with pytest.raises(ValueError, match="basilisk"):
        Simulation([DEMO.sample(0)], physics="warp")


def test_random_numbers_are_random_and_belong_to_their_spacecraft():
    seeds = list(range(200))
    tape = FastTape("gyro.own", seeds, 3, 2, DEVICE)
    number = np.arange(300)[:, None].repeat(200, 1)
    z, u = tape.draw(number)
    assert z.shape == (300, 200, 3) and u.shape == (300, 200, 2)
    assert abs(float(z.mean())) < 0.01 and float(z.std()) == pytest.approx(1, abs=0.01)
    assert float((z**4).mean()) == pytest.approx(3, abs=0.1)
    assert 0 <= float(u.min()) and float(u.max()) < 1
    assert float(u.mean()) == pytest.approx(0.5, abs=0.01)
    flat = z.reshape(-1, 3)
    assert (torch.corrcoef(flat.T) - torch.eye(3, device=DEVICE)).abs().max() < 0.02
    assert abs(float((z[1:] * z[:-1]).mean())) < 0.01  # one sample to the next
    assert abs(float((z[:, 1:] * z[:, :-1]).mean())) < 0.01  # one spacecraft to the next
    alone = FastTape("gyro.own", [seeds[7]], 3, 2, DEVICE).draw(number[:, :1])
    assert torch.equal(alone[0][:, 0], z[:, 7])
    assert not torch.equal(FastTape("mag.own", seeds, 3, 2, DEVICE).draw(number)[0], z)


def test_sensors_read_the_same_alone_or_in_a_batch_and_after_a_restart():
    template = ScenarioTemplate({"include": "preset:train_demo"})  # with faults
    crew = [template.sample(i) for i in range(4)]
    with (
        Simulation([crew[2]], device=DEVICE, physics="gpu") as alone,
        Simulation(crew, device=DEVICE, physics="gpu") as many,
    ):
        for k in range(30):
            if k == 10:
                many.reset({0: template.sample(9)})
            a, b = alone.step(None), many.step(None)
        for name, r in a.items():
            # On a GPU a batched matrix product may round the last bit differently.
            one, other = r.value[0], b[name].value[2]
            assert torch.allclose(one, other, rtol=1e-14, atol=0, equal_nan=True), name
            assert torch.equal(r.valid[0], b[name].valid[2])


def test_environment_runs_on_the_gpu():
    env = CubeSatVectorEnv(
        DEMO.override({"duration_s": 0.2}), 4, physics="gpu", device=DEVICE, output="torch"
    )
    obs, _ = env.reset(seed=0)
    for _ in range(12):  # past the end of the first episodes
        obs, reward, *_ = env.step(torch.zeros(4, 7, device=DEVICE))
    assert obs.device.type == DEVICE and obs.isfinite().all() and reward.isfinite().all()
    env.close()


def test_training_on_the_gpu_makes_a_policy_that_flies(tmp_path):
    from satgym.rl.compare import fly_together
    from satgym.rl.gpu_ppo import train

    path = train(
        tmp_path / "x.pt", num_envs=32, horizon=4, decisions=256, episode_s=30, device=DEVICE
    )
    flights = fly_together("demo", (2.0,), 20, 2, path, DEVICE)
    assert set(flights) == {("bdot", 2.0), ("gyro", 2.0), ("ppo", 2.0)}
    rate = np.array(flights["ppo", 2.0]["rate_deg_s"])
    assert rate.shape == (2, 2) and np.allclose(rate[0], 2.0)


def test_coil_cores_keep_magnetism_as_on_the_cpu():
    coils = {"remanence": 0.02, "rod_length_m": 0.07}
    changes = {"spacecraft": {"actuators": {"magnetorquers": coils}}}
    worst = against_basilisk("train_3u", 2, 10, DEVICE, changes)
    assert worst["dipole_a_m2"] < 1e-12 and worst["torque_%"] < 0.01
