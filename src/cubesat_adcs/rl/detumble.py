"""Learn to stop a tumble with coils, by proximal policy optimization (PPO)."""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from pathlib import Path

import numpy as np
import torch
from torch import Tensor, nn

from cubesat_adcs import frames as F
from cubesat_adcs.config import ScenarioTemplate
from cubesat_adcs.config.schema import Scenario
from cubesat_adcs.envs.tasks import Detumble
from cubesat_adcs.sensors.bank import Observation

HOLD_S, REST_S = 3.0, 0.2  # each decision lasts HOLD_S, and the coils are off for its last REST_S
SHIPPED = Path(__file__).parents[1] / "models" / "ppo_detumble.pt"


def features(rate: Tensor, field: Tensor) -> Tensor:
    """What the policy sees, from body rate (rad/s) and field (T) in body axes."""
    size = rate.norm(dim=-1, keepdim=True)
    return torch.cat(
        [
            rate / 0.1,
            rate / (size + 0.005),  # the direction, which still shows when the rate is small
            field / 3.5e-5,
            torch.log10(size / 0.01 + 0.1),
        ],
        -1,
    ).float()


def _from_flat(obs: np.ndarray) -> np.ndarray:
    """The same from the environment's observation of gyro and magnetometer."""
    x = torch.from_numpy(obs).double()
    return features(x[:, :3] * 0.1, x[:, 5:8] * 5e-5).numpy()


class Slowdown(Detumble):
    """Detumble, but paid for each bit of rate removed instead of for a low rate.

    Up to discounting this ranks policies the same way. It tells the agent at once whether an
    action helped, which a rate that changes by 1% a minute hardly does.
    """

    def __init__(self, effort: float = 0.0):
        super().__init__(target_deg_s=0.1, hold_s=30.0, bonus=0.0, effort=effort)

    def start(self, n, device):
        super().start(n, device)
        self.before = torch.full((n,), torch.nan, dtype=torch.float64, device=device)

    def reset(self, index, scenarios):
        super().reset(index, scenarios)
        self.before[index] = torch.nan

    def judge(self, truth, action, dt):
        out = super().judge(truth, action, dt)
        rate = truth.omega_B[-1].norm(dim=-1)
        slowed = (self.before - rate).nan_to_num(0.0)
        self.before = rate.clone()
        cost = self.effort * action.square().mean(-1) * dt
        return out._replace(reward=1e3 * slowed - cost)


def training_scenario(cubesat: str = "demo", seconds: float = 300) -> ScenarioTemplate:
    """The CubeSat with only what the policy uses, and a coarser clock: 10 Hz physics gives the same
    motion at these rates, much sooner. Episodes are short so that the agent sees many tumbles."""
    from cubesat_adcs.config.cubesats import read

    given = read(cubesat)
    fitted = given.get("sensors") or {}
    given["sensors"] = dict.fromkeys(
        ("accel", "css", "fss", "horizon", "star_tracker", "gnss"), False
    )
    for name in ("gyro", "mag"):
        known = fitted.get(name)
        given["sensors"][name] = (known if isinstance(known, dict) else {}) | {"rate_hz": 10}
    given["wheels"] = False
    given.pop("control_hz", None)
    base = ScenarioTemplate({"include": "preset:train_demo"}).with_cubesat(given)
    return base.override(
        {
            "duration_s": seconds,
            "faults": [],
            "timing": {"dynamics_hz": 10, "environment_hz": 1, "control_hz": 2},
            "attitude": {
                "omega_rad_s": {
                    "dist": "direction",
                    "magnitude": {"dist": "loguniform", "low": 0.006, "high": 0.2},
                }
            },
        }
    )


def make_env(cubesat: str, num_envs: int, workers: int | None, seed: int, **settings):
    from cubesat_adcs.envs import CubeSatVectorEnv
    from cubesat_adcs.rl.adapter import SB3VecEnv

    env = CubeSatVectorEnv(
        training_scenario(cubesat, **settings),
        num_envs,
        Slowdown(),
        sensors=["gyro", "mag"],
        workers=workers,
    )
    hold, rest = round(HOLD_S / env.dt), max(1, round(REST_S / env.dt))
    return SB3VecEnv(env, hold, rest, _from_flat, seed)


def train_detumble(
    out: str | Path,
    cubesat: str = "demo",
    minutes: float = 10,
    num_envs: int = 512,
    workers: int | None = None,
    seed: int = 0,
    logs: str | Path | None = None,
    say: Callable[[str], None] = print,
) -> Path:
    """Train a policy and save its weights."""
    from stable_baselines3 import PPO
    from stable_baselines3.common.callbacks import BaseCallback

    began = time.monotonic()

    class Progress(BaseCallback):
        rounds = 0

        def _on_step(self) -> bool:
            return time.monotonic() - began < 60 * minutes

        def _on_rollout_end(self) -> None:
            self.rounds += 1
            left = max(0.0, 1 - (time.monotonic() - began) / (60 * minutes))
            for group in self.model.policy.optimizer.param_groups:
                group["lr"] = 3e-4 * left + 1e-5
            self.model.lr_schedule = lambda _: 3e-4 * left + 1e-5
            if self.rounds % 10 == 0:
                gained = float(self.model.rollout_buffer.rewards.mean())
                say(
                    f"{(time.monotonic() - began) / 60:5.1f} min  "
                    f"{self.num_timesteps:9,d} decisions  {gained:.4f} mrad/s removed by each"
                )

    env = make_env(cubesat, num_envs, workers, seed)
    model = PPO(
        "MlpPolicy",
        env,
        learning_rate=3e-4,
        n_steps=32,
        batch_size=1024,
        n_epochs=10,
        gamma=0.98,  # looks about 150 s ahead
        gae_lambda=0.95,
        policy_kwargs={"net_arch": [64, 64], "log_std_init": -0.7},
        seed=seed,
        device="cpu",
        tensorboard_log=None if logs is None else str(logs),
    )
    try:
        model.learn(10**9, Progress())
    finally:
        env.close()
    policy = model.policy
    net = nn.Sequential(*policy.mlp_extractor.policy_net, policy.action_net)
    about = {"cubesat": cubesat, "decisions": model.num_timesteps, "seed": seed}
    return save_policy(out, net, about)


def save_policy(out: str | Path, net: nn.Sequential, about: dict) -> Path:
    """Write the weights in the form that :class:`LearnedDetumble` reads."""
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    weights = {k: v.detach().cpu().clone() for k, v in net.state_dict().items()}
    torch.save({"about": about, "weights": weights}, out)
    return out


def _network(weights: dict[str, Tensor]) -> nn.Sequential:
    sizes = [w for k, w in weights.items() if k.endswith("weight")]
    layers: list[nn.Module] = []
    for i, w in enumerate(sizes):
        layers += [nn.Linear(w.shape[1], w.shape[0])] + ([nn.Tanh()] if i < len(sizes) - 1 else [])
    net = nn.Sequential(*layers)
    net.load_state_dict(weights)
    return net.requires_grad_(False)


class LearnedDetumble:
    """Fly a trained policy at any control rate. Used like :class:`~cubesat_adcs.algorithms.BDot`."""

    def __init__(self, scenarios: Sequence[Scenario], weights: str | Path = SHIPPED, device="cpu"):
        craft = [s.spacecraft for s in scenarios]
        kinds = {c.type: name for name, c in craft[0].sensors.items()}
        coils = [c.actuators.magnetorquers for c in craft]
        if any(c is None for c in coils) or not {"gyroscope", "magnetometer"} <= set(kinds):
            raise ValueError("this policy needs coils, a gyro and a magnetometer")
        self.gyro, self.mag = kinds["gyroscope"], kinds["magnetometer"]
        saved = torch.load(weights, map_location=device, weights_only=True)
        self.about, self.net = saved["about"], _network(saved["weights"]).to(device)

        def stack(rows) -> Tensor:
            return torch.as_tensor(np.stack(rows), dtype=torch.float64, device=device)

        self.C_BG = stack([c.sensors[self.gyro].mounting.nominal_dcm().T for c in craft])
        self.C_BM = stack([c.sensors[self.mag].mounting.nominal_dcm().T for c in craft])
        self.limit = stack([c.max_dipole for c in coils])[:, None]
        self.width = sum(craft[0].actuators.counts())
        hz = scenarios[0].timing.control_hz
        self.hold = max(2, round(HOLD_S * hz))
        # The rest must be long enough for one magnetometer sample.
        slowest = min(c.sensors[self.mag].rate_hz for c in craft)
        self.rest = max(1, int(np.ceil(max(REST_S, 1 / slowest) * hz - 1e-6)))
        self.reset()

    def reset(self) -> None:
        self.count, self.action = 0, None

    def __call__(self, obs: Observation) -> Tensor:
        phase = self.count % self.hold
        self.count += 1
        gyro, mag = obs[self.gyro], obs[self.mag]
        command = mag.value.new_zeros(len(mag.value), self.width).double()
        if phase == 0:
            rate = F.matvec(self.C_BG, gyro.value.double())
            field = F.matvec(self.C_BM, mag.value.double())
            action = self.net(features(rate, field)).double().clamp(-1, 1)
            ok = gyro.valid & mag.valid & (mag.age < REST_S)
            self.action = torch.where(ok[:, None], action, 0.0) * self.limit
        if phase < self.hold - self.rest:
            command[:, : self.action.shape[1]] = self.action
        return command
