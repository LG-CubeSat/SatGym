"""The simulator as reinforcement learning environments.

An agent sees what flight software would: sensor readings, their age and validity flag, its own
last command and its goal. Nothing in an observation or in ``info`` reveals a fault or a sensor
error. ``info`` does hold the task's metrics, which are for evaluation.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

import gymnasium
import numpy as np
import torch
from gymnasium.spaces import Box, Dict
from gymnasium.vector import AutoresetMode, VectorEnv
from gymnasium.vector.utils import batch_space
from torch import Tensor

from cubesat_adcs import frames as F
from cubesat_adcs.config import ScenarioTemplate
from cubesat_adcs.config.schema import Scenario
from cubesat_adcs.envs.tasks import TASKS, Task
from cubesat_adcs.sensors.bank import Observation
from cubesat_adcs.simulation import Simulation

# Readings are divided by these, so that typical values are near 1.
SCALES: dict[str, float | list[float]] = {
    "gyroscope": 0.1,  # rad/s
    "accelerometer": 1.0,  # m/s^2
    "magnetometer": 5e-5,  # T
    "coarse_sun_sensors": 1.0,
    "fine_sun_sensor": 1.0,
    "horizon_sensor": 1.0,
    "gnss": [7e6] * 3 + [7.5e3] * 3 + [6e3],  # m, m/s, s
    "star_tracker": 1.0,
}
IN_BODY_AXES = (
    "gyroscope",
    "accelerometer",
    "magnetometer",
    "fine_sun_sensor",
    "horizon_sensor",
)
LIMIT = 10.0  # scaled readings are cut off here


def load(scenario) -> ScenarioTemplate:
    """A template from a template, a mapping, a file, or ``preset:name``."""
    if isinstance(scenario, ScenarioTemplate):
        return scenario
    if isinstance(scenario, dict):
        return ScenarioTemplate(scenario)
    if str(scenario).startswith("preset:"):
        return ScenarioTemplate({"include": str(scenario)})
    return ScenarioTemplate.load(Path(scenario))


class CubeSatVectorEnv(VectorEnv):
    """``num_envs`` spacecraft, each with its own scenario drawn from a template.

    Actions are in [-1, 1], one per actuator, scaled by that actuator's limit. ``reset(seed=s)``
    gives spacecraft i the scenario seed s + i, and later episodes seeds derived from it.
    An episode's readings depend only on its own seed and actions, except for pixel noise.

    Finished spacecraft restart within the same step, and ``info["final_obs"]`` holds their last
    observation. With ``autoreset=False`` restart them with
    ``reset(options={"reset_mask": mask})``.
    """

    def __init__(
        self,
        scenario="preset:train_demo",
        num_envs: int = 1,
        task: str | Task = "detumble",
        sensors: Sequence[str] | None = None,  # which readings the agent gets; all by default
        observation: str = "flat",  # or "dict", needed for cameras
        output: str = "numpy",  # or "torch", which stays on ``device``
        device="cpu",
        workers: int | None = None,
        autoreset: bool = True,
        render_mode: None = None,
        cubesat: str | dict | None = None,  # fly this one instead of the scenario's
        physics: str = "basilisk",  # or "gpu", which runs on ``device`` and suits large batches
    ):
        if observation not in ("flat", "dict") or output not in ("numpy", "torch"):
            raise ValueError("observation is flat or dict, and output is numpy or torch")
        self.template, self.num_envs = load(scenario), num_envs
        if cubesat:
            self.template = self.template.with_cubesat(cubesat)
        self.task = TASKS[task]() if isinstance(task, str) else task
        self.flat, self.numpy, self.device = observation == "flat", output == "numpy", device
        self.workers, self.sim, self.physics = workers, None, physics
        mode = AutoresetMode.SAME_STEP if autoreset else AutoresetMode.DISABLED
        self.metadata = {"autoreset_mode": mode, "render_modes": []}
        self.autoreset, self.render_mode = autoreset, None

        example = self.template.sample(0)
        carried = example.spacecraft.sensors
        self.sensors = list(carried) if sensors is None else list(sensors)
        if unknown := set(self.sensors) - set(carried):
            raise ValueError(f"the spacecraft has no sensors called {sorted(unknown)}")
        self.kinds = {name: carried[name].type for name in self.sensors}
        cameras = [n for n, kind in self.kinds.items() if kind == "star_camera"]
        if self.flat and cameras:
            raise ValueError('camera images need observation="dict"')
        self.draw = bool(cameras)  # do not render images that nobody sees
        self.dt = 1 / example.timing.control_hz
        self.command_width = sum(example.spacecraft.actuators.counts())
        if not self.command_width:
            raise ValueError("the spacecraft has no actuators")
        self._bases = np.zeros(num_envs, np.int64)
        self._episode = np.full(num_envs, -1)
        self._seeded = False
        self._over = np.zeros(num_envs, bool)
        self.task.start(num_envs, device)

        spaces = {}
        for name in self.sensors:
            cfg = carried[name]
            if name in cameras:
                width, height = cfg.resolution
                spaces[name] = Box(0, 2**cfg.bit_depth - 1, (height, width), np.uint16)
                spaces[f"{name}_status"] = Box(0, 1, (2,), np.float32)
            else:
                size = self._reading_size(cfg) + 2
                spaces[name] = Box(-LIMIT, LIMIT, (size,), np.float32)
        spaces["command"] = Box(-1, 1, (self.command_width,), np.float32)
        if self.task.goal_size:
            spaces["goal"] = Box(-LIMIT, LIMIT, (self.task.goal_size,), np.float32)
        if self.flat:
            total = sum(s.shape[0] for s in spaces.values())
            self.single_observation_space = Box(-LIMIT, LIMIT, (total,), np.float32)
        else:
            self.single_observation_space = Dict(spaces)
        self.single_action_space = Box(-1, 1, (self.command_width,), np.float32)
        self.observation_space = batch_space(self.single_observation_space, num_envs)
        self.action_space = batch_space(self.single_action_space, num_envs)

    @staticmethod
    def _reading_size(cfg) -> int:
        if cfg.type == "coarse_sun_sensors":
            return len(cfg.normals)
        return {"gnss": 7, "star_tracker": 4}.get(cfg.type, 3)

    # ------------------------------------------------------------ episodes

    def _next_scenario(self, i: int) -> Scenario:
        self._episode[i] += 1
        base, episode = int(self._bases[i]), int(self._episode[i])
        seed = base
        if episode:
            seed = int(np.random.SeedSequence([base, episode]).generate_state(1)[0] >> 1)
        return self.template.sample(seed)

    def reset(self, *, seed: int | Sequence[int] | None = None, options: dict | None = None):
        mask = np.ones(self.num_envs, bool)
        if options and "reset_mask" in options:
            mask = np.asarray(options["reset_mask"], bool)
        if self.sim is None:
            mask[:] = True
        if seed is not None or not self._seeded:
            if seed is None or isinstance(seed, (int, np.integer)):
                super().reset(seed=None if seed is None else int(seed))
                first = int(self.np_random.integers(2**31)) if seed is None else int(seed)
                seeds = first + np.arange(self.num_envs)
            else:
                seeds = np.asarray(seed)
                if len(seeds) != self.num_envs:
                    raise ValueError(f"expected {self.num_envs} seeds")
            self._bases[mask], self._episode[mask] = seeds[mask], -1
            self._seeded = True
        chosen = {int(i): self._next_scenario(i) for i in np.flatnonzero(mask)}
        if self.sim is None:
            self.sim = Simulation(
                [chosen[i] for i in range(self.num_envs)],
                self.workers,
                self.device,
                draw=self.draw,
                physics=self.physics,
            )
            self._remember(chosen)
            self._limits, self._ends = self._constants(range(self.num_envs))
            self._mounts = self._mountings(range(self.num_envs))
        else:
            self._restart(chosen)
        self._over[mask] = False
        self._command[torch.from_numpy(mask).to(self.device)] = 0
        return self._look(self.sim.observation), {}

    def _remember(self, chosen: dict[int, Scenario]) -> None:
        if not hasattr(self, "_command"):
            self._command = torch.zeros(self.num_envs, self.command_width, device=self.device)
        index = torch.tensor(list(chosen), device=self.device)
        self.task.reset(index, list(chosen.values()))

    def _restart(self, chosen: dict[int, Scenario]) -> None:
        self.sim.reset(chosen)
        self._remember(chosen)
        index = list(chosen)
        limits, self._ends[index] = self._constants(index)
        at = torch.tensor(index, device=self.device)
        self._limits[at] = limits
        for name, dcm in self._mountings(index).items():
            self._mounts[name][at] = dcm

    def _constants(self, which) -> tuple[Tensor, np.ndarray]:
        """Largest command of each actuator, and episode lengths."""
        limits, ends = [], []
        for i in which:
            s = self.sim.scenarios[i]
            a = s.spacecraft.actuators
            row = []
            if a.magnetorquers:
                row += [a.magnetorquers.max_dipole] * a.magnetorquers.count
            if a.wheels:
                row += [a.wheels.max_torque_nm] * a.wheels.count
            if a.thrusters:
                row += [self.dt] * a.thrusters.count  # open for the whole step
            limits.append(row)
            ends.append(s.duration_s)
        return torch.tensor(limits, dtype=torch.float64, device=self.device), np.array(ends)

    def _mountings(self, which) -> dict[str, Tensor]:
        """Mountings as flight software believes them to be."""
        out = {}
        for name, kind in self.kinds.items():
            if kind in IN_BODY_AXES or kind == "star_tracker":
                cfg = [self.sim.scenarios[i].spacecraft.sensors[name].mounting for i in which]
                dcm = torch.from_numpy(np.stack([c.nominal_dcm() for c in cfg])).to(self.device)
                out[name] = dcm.mT.contiguous() if kind in IN_BODY_AXES else F.from_dcm(dcm)
        return out

    # ------------------------------------------------------------ observations

    def _look(self, obs: Observation) -> Any:
        parts: dict[str, Tensor] = {}
        for name, kind in self.kinds.items():
            r = obs[name]
            rate = self.sim.sensors.sensors[name].rate
            # Age counts missed samples: 0 is fresh, and 1 means ten or more were missed.
            age = (r.age * rate / 10).clamp(0, 1)
            status = torch.stack([r.valid.double(), age], -1)
            if kind == "star_camera":
                parts[name], parts[f"{name}_status"] = r.value, status.float()
                continue
            value = r.value
            if kind in IN_BODY_AXES:
                value = F.matvec(self._mounts[name], value)
            elif kind == "star_tracker":
                value = F.canonical(F.mul(value, F.conj(self._mounts[name])))
            value = value / torch.as_tensor(SCALES[kind], dtype=value.dtype, device=value.device)
            parts[name] = torch.cat([value.clamp(-LIMIT, LIMIT), status], -1).float()
        parts["command"] = self._command.float()
        if self.task.goal_size:
            parts["goal"] = self.task.goal().float()
        if self.flat:
            whole = torch.cat(list(parts.values()), -1)
            return whole.cpu().numpy() if self.numpy else whole
        return {k: v.cpu().numpy() for k, v in parts.items()} if self.numpy else parts

    # ------------------------------------------------------------ stepping

    def step(self, actions):
        if self.sim is None:
            raise RuntimeError("call reset() first")
        if self._over.any():
            raise RuntimeError("some episodes are over; reset them first")
        action = torch.as_tensor(actions, device=self.device)
        action = action.double().reshape(self.num_envs, self.command_width).clamp(-1, 1)
        if not action.isfinite().all():
            raise ValueError("actions must be finite")
        self._command = action.float()
        obs = self.sim.step(action * self._limits)
        reward, terminated, metrics = self.task.judge(self.sim.truth, action, self.dt)
        truncated = self.sim.sensors.time >= self._ends - 1e-9
        over = terminated.cpu().numpy() | truncated
        view, info = self._look(obs), {k: v.cpu().numpy() for k, v in metrics.items()}
        ended = np.flatnonzero(over)
        if len(ended) and self.autoreset:
            info = self._finish(view, info, over)
            self._restart({int(i): self._next_scenario(i) for i in ended})
            self._command[torch.from_numpy(ended).to(self.device)] = 0
            view = self._look(self.sim.observation)
        elif len(ended):
            self._over |= over
        if self.numpy:
            reward, terminated = reward.cpu().numpy(), terminated.cpu().numpy()
        else:
            truncated = torch.from_numpy(truncated).to(self.device)
        return view, reward, terminated, truncated, info

    def _finish(self, view, info: dict, over: np.ndarray) -> dict:
        """Add the last observation and metrics of finished episodes, in Gymnasium's layout."""
        final = np.full(self.num_envs, None, object)
        for i in np.flatnonzero(over):
            final[i] = view[i] if self.flat else {k: v[i] for k, v in view.items()}
        last = {k: v.copy() for k, v in info.items()}
        last |= {f"_{k}": over.copy() for k in info}
        return info | {
            "final_obs": final,
            "_final_obs": over.copy(),
            "final_info": last,
            "_final_info": over.copy(),
        }

    def close_extras(self, **kwargs) -> None:
        if self.sim is not None:
            self.sim.close()
            self.sim = None


class CubeSatEnv(gymnasium.Env):
    """One spacecraft. Takes the same settings as :class:`CubeSatVectorEnv`."""

    metadata = {"render_modes": []}  # noqa: RUF012  the name and type Gymnasium expects

    def __init__(self, render_mode: None = None, **settings):
        settings = {"workers": 0} | settings | {"num_envs": 1, "autoreset": False}
        self.many, self.render_mode = CubeSatVectorEnv(**settings), None
        self.observation_space = self.many.single_observation_space
        self.action_space = self.many.single_action_space

    def _one(self, obs):
        return obs[0] if self.many.flat else {k: v[0] for k, v in obs.items()}

    def reset(self, *, seed: int | None = None, options: dict | None = None):
        super().reset(seed=seed)
        obs, _ = self.many.reset(seed=seed)
        return self._one(obs), {}

    def step(self, action):
        obs, reward, terminated, truncated, info = self.many.step(action[None])
        info = {k: v[0] for k, v in info.items()}
        return self._one(obs), float(reward[0]), bool(terminated[0]), bool(truncated[0]), info

    @property
    def sim(self) -> Simulation | None:
        """The simulation behind this environment, with its ground truth."""
        return self.many.sim

    def close(self) -> None:
        self.many.close()
