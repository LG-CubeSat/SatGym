import numpy as np
import pytest
import torch

from cubesat_adcs.config import ScenarioTemplate
from cubesat_adcs.envs import CubeSatVectorEnv
from cubesat_adcs.rl.bskrl import sat_args
from cubesat_adcs.rl.compare import summary
from cubesat_adcs.rl.detumble import SHIPPED, LearnedDetumble, _from_flat, features
from cubesat_adcs.simulation import Simulation

DEMO = ScenarioTemplate({"include": "preset:train_demo", "faults": []})


def adapter(**settings):
    pytest.importorskip("stable_baselines3")
    from cubesat_adcs.rl.adapter import SB3VecEnv

    env = CubeSatVectorEnv(DEMO.override({"duration_s": 1.0}), 3, workers=0)
    return SB3VecEnv(env, **settings)


def test_adapter_holds_and_rests_and_reports_the_end_of_episodes():
    env = adapter(hold=20, rest=5)
    seen = []
    step = env.env.step
    env.env.step = lambda a: (seen.append(np.array(a)), step(a))[1]
    env.reset()
    action = np.ones((3, 7), np.float32)
    for k in range(3):
        obs, reward, done, infos = env.step(action)
        assert obs.shape == (3, 55) and obs.dtype == np.float32 and (reward < 0).all()
        assert done.all() == (k == 2)
    # 50 steps in an episode: two and a half decisions, and nothing on after the end.
    used = np.array(seen)[:, 0, 0]
    assert used[:15].all() and not used[15:20].any() and used[20:35].all()
    assert used[40:50].all() and not used[50:].any()
    assert infos[0]["TimeLimit.truncated"] and infos[0]["episode"]["l"] == 50
    assert infos[0]["terminal_observation"].shape == (55,)
    env.close()


def test_adapter_passes_the_library_checks():
    env = adapter()
    from stable_baselines3 import PPO

    PPO("MlpPolicy", env, n_steps=8, batch_size=8, device="cpu").learn(48)
    env.close()


def test_the_policy_sees_the_same_in_training_and_in_flight():
    rate, field = torch.randn(4, 3).double() * 0.05, torch.randn(4, 3).double() * 3e-5
    flat = np.zeros((4, 13), np.float32)
    flat[:, :3], flat[:, 5:8] = rate / 0.1, field / 5e-5
    assert np.allclose(_from_flat(flat), features(rate, field), atol=1e-4)


@pytest.mark.parametrize("craft", ["demo", "lg_3u", "large_12u"])
def test_learned_policy_slows_a_tumble(craft):
    crew = [
        DEMO.with_cubesat(craft).override({"attitude": {"omega_rad_s": [0.05, 0.08, -0.03]}})
        .sample(i) for i in range(4)
    ]  # fmt: skip
    law = LearnedDetumble(crew, SHIPPED)
    with Simulation(crew, workers=0) as sim:
        start = _energy(sim)
        used = []
        for _ in range(round(60 / sim.dt)):
            command = law(sim.observation)
            used.append(command[:, 3:].abs().max() if command.shape[1] > 3 else torch.tensor(0.0))
            assert (command[:, :3].abs() <= law.limit + 1e-12).all()
            sim.step(command)
        assert (_energy(sim) < start).all()
    assert max(used) == 0  # wheels are left alone


def _energy(sim):
    w = sim.truth.omega_B[-1]
    inertia = torch.tensor(np.stack([s.spacecraft.inertia() for s in sim.scenarios]))
    return torch.einsum("ni,nij,nj->n", w, inertia, w)


def test_summary_of_flights():
    rate = [[6.0, 6.0], [0.4, 3.0], [0.6, 2.0], [0.3, 1.0], [0.2, 0.9]]
    s = summary({"rate_deg_s": rate, "full_coil_s": [1, 3]})
    assert s["median_s"] == 30 and s["settled"] == 0.5 and s["p90_s"] == np.inf


def test_bskrl_arguments_describe_the_same_cubesat():
    s = ScenarioTemplate({"include": "preset:train_demo"}).sample(1)
    a = sat_args(s)
    m, w, d, h = (a[k] for k in ("mass", "width", "depth", "height"))
    box = m / 12 * np.array([w**2 + d**2, d**2 + h**2, w**2 + h**2])
    x, y, z = s.spacecraft.size_m
    ours = m / 12 * np.array([y**2 + z**2, x**2 + z**2, x**2 + y**2])
    assert np.allclose(box, ours)
    assert len(a["wheelSpeeds"]) == 4 and 6.6e6 < np.linalg.norm(a["rN"]) < 7.6e6
