import gymnasium
import numpy as np
import pytest
import torch
from gymnasium.utils.env_checker import check_env

from cubesat_adcs.config import ScenarioTemplate
from cubesat_adcs.envs import IDS, CubeSatEnv, CubeSatVectorEnv, Pointing

SHORT = ScenarioTemplate({"include": "preset:train_lg", "duration_s": 3})
ALL = ScenarioTemplate({"include": "preset:train_3u", "duration_s": 3})


def play(env, steps, policy):
    """Observations, rewards and endings of a vector environment."""
    out = []
    for k in range(steps):
        obs, reward, terminated, truncated, info = env.step(policy(k))
        out.append((obs, reward, terminated | truncated, info))
    return out


@pytest.mark.parametrize("name", IDS)
def test_registered_environments_pass_gymnasiums_checker(name):
    env = gymnasium.make(name)
    check_env(env.unwrapped, skip_render_check=True)
    env.close()


def test_make_vec():
    env = gymnasium.make_vec("CubeSat/Detumble-v0", num_envs=3, workers=0)
    obs, _ = env.reset(seed=1)
    assert obs.shape == env.observation_space.shape == (3, 55) and obs in env.observation_space
    assert env.metadata["autoreset_mode"] is gymnasium.vector.AutoresetMode.SAME_STEP
    env.close()


@pytest.mark.parametrize("task", ["sun", "inertial"])
def test_a_seed_gives_the_same_episode_alone_or_in_a_batch(task):
    actions = np.random.default_rng(0).uniform(-1, 1, (300, 7)).astype(np.float32)
    many = CubeSatVectorEnv(ALL, 4, task, workers=2)
    start, _ = many.reset(seed=10)
    batch = play(many, 220, lambda k: np.stack([actions[k + i] for i in range(4)]))
    many.close()
    one = CubeSatEnv(scenario=ALL, task=task)
    for i in (0, 3):
        obs, _ = one.reset(seed=10 + i)
        assert np.array_equal(obs, start[i])
        for k in range(150):  # one whole episode: 3 s at 50 Hz
            obs, reward, terminated, truncated, _ = one.step(actions[k + i])
            theirs, their_reward, over, info = batch[k]
            assert reward == pytest.approx(their_reward[i], abs=1e-12)  # sums round differently
            assert (terminated or truncated) == over[i] == (k == 149)
            expected = info["final_obs"][i] if k == 149 else theirs[i]
            assert np.array_equal(obs, expected)
    one.close()
    assert not np.array_equal(batch[149][0][0], start[0])  # the next episode is a new one


def test_restarts_and_final_observations():
    """Episodes of different lengths end at different times, each at its own limit."""
    mixed = SHORT.override({"duration_s": {"dist": "choice", "values": [1, 2, 3]}})
    env = CubeSatVectorEnv(mixed, 6, workers=0)
    env.reset(seed=0)
    ends = {i: [] for i in range(6)}
    clock = np.zeros(6)
    for _ in range(120):
        length = [s.duration_s for s in env.sim.scenarios]
        obs, _, _, truncated, info = env.step(env.action_space.sample())
        clock += 0.05
        for i in np.flatnonzero(truncated):
            assert clock[i] == pytest.approx(length[i])
            assert info["final_obs"][i].shape == obs[i].shape and info["_final_obs"][i]
            assert info["final_info"]["rate_deg_s"][i] == info["rate_deg_s"][i]
            ends[i].append(env.sim.scenarios[i].seed)
            clock[i] = 0
        assert np.allclose(env.sim.sensors.time, clock)
        assert obs in env.observation_space
    seeds = [s for x in ends.values() for s in x]
    assert len(seeds) == len(set(seeds)) > 12 and any(len(x) > 3 for x in ends.values())
    env.close()


def test_manual_restart_with_a_mask():
    env = CubeSatVectorEnv(SHORT, 3, workers=0, autoreset=False)
    env.reset(seed=5)
    for _ in range(60):
        *_, truncated, _ = env.step(np.zeros((3, 3)))
    assert truncated.all()
    with pytest.raises(RuntimeError, match="reset them"):
        env.step(np.zeros((3, 3)))
    env.reset(options={"reset_mask": np.array([True, True, False])})
    assert env.sim.sensors.time.tolist() == [0, 0, 3]
    env.reset(options={"reset_mask": np.array([False, False, True])})
    env.step(np.zeros((3, 3)))
    env.close()


def test_observations_and_info_reveal_no_faults():
    """Two episodes that differ only in a fault that has not acted look the same."""
    late = {"type": "failure", "targets": ["sensors"], "start_s": 2}
    seen = []
    for faults in ([], [late]):
        env = CubeSatVectorEnv(SHORT.override({"faults": faults}), 2, workers=0)
        start, info = env.reset(seed=3)
        assert info == {}
        steps = play(env, 50, lambda k: np.full((2, 3), 0.5))
        seen.append((start, steps))
        env.close()
    (a, before), (b, after) = seen
    assert np.array_equal(a, b)
    for k, (x, y) in enumerate(zip(before, after, strict=True)):
        assert x[3].keys() == {"rate_deg_s"} == y[3].keys()  # the metric, and nothing on faults
        assert np.array_equal(x[0], y[0]) == (k < 39), k


def test_observations_are_what_the_sensors_said():
    env = CubeSatVectorEnv(ALL, 2, "inertial", observation="dict", workers=0)
    env.reset(seed=0)
    for _ in range(30):
        obs, *_ = env.step(env.action_space.sample())
    assert obs in env.observation_space
    raw = env.sim.observation
    for i, s in enumerate(env.sim.scenarios):
        mounting = s.spacecraft.sensors["fss"].mounting.nominal_dcm()
        assert obs["fss"][i, :3] == pytest.approx(
            mounting.T @ raw["fss"].value[i].numpy(), abs=1e-6
        )
        assert obs["gnss"][i, :3] == pytest.approx(raw["gnss"].value[i, :3].numpy() / 7e6, abs=1e-6)
        assert obs["mag"][i, 3] == raw["mag"].valid[i]
    assert np.linalg.norm(obs["goal"], axis=1) == pytest.approx([1, 1])
    truth = env.sim.truth[-1]
    ok = raw["star_tracker"].valid
    q = torch.from_numpy(obs["star_tracker"][:, :4]).double()
    assert ((q * truth.q_BN).sum(-1).abs()[ok] > 0.999).all()
    env.close()


def test_pointing_reward_prefers_the_target():
    env = CubeSatVectorEnv(ALL, 1, Pointing("nadir"), workers=0)
    env.reset(seed=0)
    env.step(np.zeros((1, 7)))
    task, truth = env.task, env.sim.truth
    data = truth.data.clone()
    up = data[..., truth.layout.slices["position_N"]]
    from cubesat_adcs import frames as F
    from cubesat_adcs.truth import Truth

    # Attitude whose body z axis points down, then the opposite.
    z = -F.normalize(up)
    x = F.normalize(torch.linalg.cross(z, torch.tensor([0.3, 0.5, 0.8]).double().expand_as(z)))
    down = F.from_dcm(torch.stack([x, torch.linalg.cross(z, x), z], -2))
    flipped = F.from_dcm(torch.stack([x, -torch.linalg.cross(z, x), -z], -2))
    data[..., truth.layout.slices["omega_B"]] = 0
    scores = []
    for q in (down, flipped):
        data[..., truth.layout.slices["q_BN"]] = q
        scores.append(task.judge(Truth(data, truth.layout), torch.zeros(1, 7), 0.02))
    assert scores[0].metrics["error_deg"].item() == pytest.approx(0, abs=1e-5)
    assert scores[1].metrics["error_deg"].item() == pytest.approx(180, abs=1e-5)
    assert scores[0].reward.item() == pytest.approx(0.02) and scores[1].reward.item() < 0
    env.close()


def test_detumble_ends_when_calm():
    slow = SHORT.override({"attitude": {"omega_rad_s": [0, 0, 0.001]}, "faults": []})
    env = CubeSatEnv(scenario=slow, task="detumble")
    env.many.task.hold = 1.0
    env.reset(seed=0)
    for k in range(60):
        *_, reward, terminated, truncated, _ = env.step(np.zeros(3))
        if terminated:
            break
    assert (k, truncated) == (19, False) and reward > 9
    env.close()


@pytest.mark.gpu
@pytest.mark.skipif(not torch.cuda.is_available(), reason="no CUDA device")
def test_camera_observations_on_the_gpu():
    camera = {"resolution": [64, 64], "rate_hz": 10}
    scenario = {
        "include": ["preset:train_3u", "preset:camera_mock"],
        "duration_s": 1,
        "spacecraft": {"sensors": {"camera": camera}},
    }
    env = CubeSatVectorEnv(
        scenario, 3, "inertial", ["camera", "gyro"], "dict", "torch", "cuda", workers=0
    )
    obs, _ = env.reset(seed=0)
    for _ in range(70):  # through a restart
        obs, reward, *_ = env.step(torch.zeros(3, 7, device="cuda"))
    assert obs["camera"].shape == (3, 64, 64) and obs["camera"].dtype == torch.uint16
    assert obs["camera"].device.type == reward.device.type == "cuda"
    assert (obs["camera_status"][:, 0] == 1).all()
    env.close()


@pytest.mark.parametrize(
    "settings, message",
    [
        ({"sensors": ["nope"]}, "no sensors called"),
        ({"observation": "raw"}, "flat or dict"),
        ({"scenario": {"include": ["preset:train_3u", "preset:camera_mock"]}}, "dict"),
        (
            {
                "scenario": {
                    "include": ["preset:randomized", "preset:cubesat_3u", "preset:sensors_generic"]
                }
            },
            "no actuators",
        ),
    ],
)
def test_impossible_settings_are_refused(settings, message):
    with pytest.raises(ValueError, match=message):
        CubeSatVectorEnv(**settings)
