"""Learn to detumble with everything on the GPU: physics, sensors, policy and learning.

Thousands of different CubeSats fly at once. An episode that ends begins again as a new tumble of
the same craft, which needs no work outside the GPU.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable
from pathlib import Path

import torch
from torch import Tensor, nn

from cubesat_adcs import frames as F
from cubesat_adcs.rl.detumble import HOLD_S, REST_S, features, save_policy, training_scenario
from cubesat_adcs.simulation import Simulation

FLOOR = math.radians(0.05)  # rad/s, below which slowing down further earns little
SLOWEST, FASTEST = 0.006, 0.2  # rad/s at the start of an episode


def mlp(outputs: int, width: int, last: float) -> nn.Sequential:
    layers = [nn.Linear(10, width), nn.Tanh(), nn.Linear(width, width), nn.Tanh()]
    layers.append(nn.Linear(width, outputs))
    for x in layers[::2]:
        nn.init.orthogonal_(x.weight, last if x is layers[-1] else math.sqrt(2))
        nn.init.zeros_(x.bias)
    return nn.Sequential(*layers)


class Tumbles:
    """A batch of tumbling CubeSats that takes one decision for each at a time."""

    def __init__(self, cubesat: str, n: int, device, episode_s: float, effort: float, seed: int):
        template = training_scenario(cubesat).override({"environment": {"drag": False}})
        self.sim = Simulation(
            [template.sample(seed * 1_000_003 + i) for i in range(n)], device=device, physics="gpu"
        )
        craft = [s.spacecraft for s in self.sim.scenarios]
        self.n, self.device, self.effort = n, device, effort
        self.length = round(episode_s / HOLD_S)
        self.active = round((HOLD_S - REST_S) / self.sim.dt - 1e-6)
        self.rest = max(1, round(HOLD_S / self.sim.dt) - self.active)
        self.C_BG, self.C_BM = (
            torch.tensor(
                [c.sensors[k].mounting.nominal_dcm().T.tolist() for c in craft],
                dtype=torch.float64,
                device=device,
            )
            for k in ("gyro", "mag")
        )
        self.limit = torch.tensor(
            [[c.actuators.magnetorquers.max_dipole] for c in craft],
            dtype=torch.float64,
            device=device,
        )
        # Episodes begin at different times, so that every batch holds all their stages.
        self.age = torch.randint(0, self.length, (n,), device=device)
        self._tumble(torch.arange(n, device=device))
        self.sim.step(None)

    def _tumble(self, index: Tensor) -> None:
        m = len(index)
        low, high = math.log(SLOWEST), math.log(FASTEST)
        size = torch.exp(low + (high - low) * torch.rand(m, 1, device=self.device).double())
        spin = F.normalize(torch.randn(m, 3, device=self.device).double()) * size
        q = F.normalize(torch.randn(m, 4, device=self.device).double())
        self.sim.pool.restart(index, q, spin)

    def look(self) -> Tensor:
        gyro, mag = self.sim.observation["gyro"], self.sim.observation["mag"]
        return features(F.matvec(self.C_BG, gyro.value), F.matvec(self.C_BM, mag.value))

    def _rate(self) -> Tensor:
        return self.sim.truth.omega_B[-1].norm(dim=-1)

    def step(self, action: Tensor) -> tuple[Tensor, Tensor, Tensor, Tensor]:
        """The next view, reward, which episodes ended, and what those would have seen next."""
        before = self._rate()
        action = action.double().clamp(-1, 1)
        command = action * self.limit
        for _ in range(self.active):
            self.sim.step(command)
        after = self._rate()
        # Every halving of the rate earns the same, from a fast tumble to a slow one.
        # Large enough numbers for the critic to learn from: one decision removes about 0.3%.
        reward = 100 * torch.log((before + FLOOR) / (after + FLOOR))
        reward = reward - self.effort * action.abs().mean(-1)
        self.age += 1
        done = self.age >= self.length
        now = self.sim.truth[-1]
        last = features(now.omega_B, now.field_B)
        if done.any():
            index = done.nonzero()[:, 0]
            self._tumble(index)
            self.age[index] = 0
        for _ in range(self.rest):  # coils off, which also takes the readings for the next view
            self.sim.step(None)
        return self.look(), reward.float(), done, last


def train(
    out: str | Path,
    cubesat: str = "demo",
    minutes: float = 10,
    num_envs: int = 8192,
    seed: int = 0,
    episode_s: float = 1800,
    effort: float = 0.3,  # cost of a decision at full coil power
    gamma: float = 0.99,  # looks about 300 s ahead
    horizon: int = 32,
    batch: int = 8192,
    device: str = "cuda",
    logs: str | Path | None = None,
    say: Callable[[str], None] = print,
    decisions: int | None = None,
) -> Path:
    """Train a policy and save its weights. ``decisions`` replaces ``minutes`` as the limit."""
    torch.manual_seed(seed)
    env = Tumbles(cubesat, num_envs, device, episode_s, effort, seed)
    actor, critic = mlp(3, 64, 0.01).to(device), mlp(1, 128, 1.0).to(device)
    spread = nn.Parameter(torch.full((3,), -0.7, device=device))
    parameters = [*actor.parameters(), *critic.parameters(), spread]
    optimizer = torch.optim.Adam(parameters, 3e-4, eps=1e-5)
    writer = None
    if logs is not None:
        from torch.utils.tensorboard import SummaryWriter

        writer = SummaryWriter(str(logs))

    shape = horizon, num_envs
    views = torch.zeros(*shape, 10, device=device)
    actions = torch.zeros(*shape, 3, device=device)
    chances, rewards, values, nexts = (torch.zeros(shape, device=device) for _ in range(4))
    ends = torch.zeros(shape, dtype=torch.bool, device=device)
    view, began, count, rounds = env.look(), time.monotonic(), 0, 0

    def progress() -> float:
        if decisions:
            return count / decisions
        return (time.monotonic() - began) / 60 / minutes

    while (done_share := progress()) < 1:
        for group in optimizer.param_groups:
            group["lr"] = 3e-4 * (1 - done_share) + 1e-5
        with torch.no_grad():
            for t in range(horizon):
                policy = torch.distributions.Normal(actor(view), spread.exp())
                action = policy.sample()
                views[t], actions[t] = view, action
                chances[t] = policy.log_prob(action).sum(-1)
                values[t] = critic(view)[:, 0]
                view, rewards[t], ends[t], last = env.step(action)
                ahead = critic(view)[:, 0]
                # Time running out is not a failure, so count what would have come.
                nexts[t] = torch.where(ends[t], critic(last)[:, 0], ahead)
            gain, gains = torch.zeros(num_envs, device=device), torch.zeros_like(rewards)
            for t in reversed(range(horizon)):
                error = rewards[t] + gamma * nexts[t] - values[t]
                gain = error + gamma * 0.95 * gain * ~ends[t]
                gains[t] = gain
        flat = [x.flatten(0, 1) for x in (views, actions, chances, gains, gains + values)]
        total = num_envs * horizon
        for _ in range(5):
            for part in torch.randperm(total, device=device).split(batch):
                see, act, old, gain, goal = (x[part] for x in flat)
                gain = (gain - gain.mean()) / (gain.std() + 1e-8)
                policy = torch.distributions.Normal(actor(see), spread.exp())
                ratio = (policy.log_prob(act).sum(-1) - old).exp()
                better = torch.minimum(ratio * gain, ratio.clamp(0.8, 1.2) * gain)
                loss = (critic(see)[:, 0] - goal).square().mean() - better.mean()
                optimizer.zero_grad()
                loss.backward()
                nn.utils.clip_grad_norm_(parameters, 0.5)
                optimizer.step()
        count, rounds = count + total, rounds + 1
        if rounds % 20 == 0:
            gone, earned = (time.monotonic() - began) / 60, float(rewards.mean())
            say(
                f"{gone:5.1f} min  {count / 1e6:7.1f} million decisions  "
                f"{1e3 * earned:7.3f} earned per 1000  spread {float(spread.detach().exp().mean()):.2f}"
            )
            if writer:
                writer.add_scalar("train/reward", earned, count)
    if writer:
        writer.close()
    env.sim.close()
    about = {"cubesat": cubesat, "decisions": count, "seed": seed, "episode_s": episode_s}
    return save_policy(out, actor, about | {"effort": effort})
