"""A thin layer that lets Stable-Baselines3 train on :class:`~cubesat_adcs.envs.CubeSatVectorEnv`."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np
from gymnasium.spaces import Box
from stable_baselines3.common.vec_env import VecEnv

from cubesat_adcs.envs import CubeSatVectorEnv


class SB3VecEnv(VecEnv):
    """Every task, sensor set and CubeSat works, with ``observation="flat"``.

    ``hold`` repeats each action for that many control steps, and the last ``rest`` of them switch
    the actuators off, so that coils do not disturb the magnetometer reading that the agent sees
    next. ``features`` turns a batch of observations into what the network gets.
    """

    def __init__(
        self,
        env: CubeSatVectorEnv,
        hold: int = 1,
        rest: int = 0,
        features: Callable[[np.ndarray], np.ndarray] | None = None,
        seed: int = 0,
    ):
        if not env.flat or not env.numpy or not env.autoreset:
            raise ValueError("needs a flat numpy environment that restarts episodes by itself")
        if not 0 <= rest < hold:
            raise ValueError("rest must be shorter than hold")
        self.env, self.hold, self.rest, self.start = env, hold, rest, seed
        self.features = features or (lambda x: x)
        size = self.features(np.zeros((1, *env.single_observation_space.shape), np.float32))
        space = Box(-np.inf, np.inf, size.shape[1:], np.float32)
        super().__init__(env.num_envs, space, env.single_action_space)
        self._total, self._steps = np.zeros(env.num_envs), np.zeros(env.num_envs, int)

    def reset(self) -> np.ndarray:
        obs, _ = self.env.reset(seed=self.start)
        self.start = None  # later resets go on with new episodes
        self._total[:], self._steps[:] = 0, 0
        return self.features(obs)

    def step_async(self, actions: np.ndarray) -> None:
        self.actions = np.asarray(actions)

    def step_wait(self):
        n = self.num_envs
        reward, done = np.zeros(n, np.float32), np.zeros(n, bool)
        infos: list[dict[str, Any]] = [{} for _ in range(n)]
        for k in range(self.hold):
            action = self.actions if k < self.hold - self.rest else np.zeros_like(self.actions)
            # An episode that ended early waits for the next decision with everything off.
            obs, r, over, late, info = self.env.step(np.where(done[:, None], 0, action))
            r = np.where(done, 0, r)
            reward += r
            self._total += r
            self._steps += ~done
            for i in np.flatnonzero((over | late) & ~done):
                infos[i]["terminal_observation"] = self.features(info["final_obs"][i][None])[0]
                infos[i]["TimeLimit.truncated"] = bool(late[i] and not over[i])
                infos[i]["episode"] = {"r": float(self._total[i]), "l": int(self._steps[i])}
                self._total[i], self._steps[i] = 0, 0
            done |= over | late
        return self.features(obs), reward, done, infos

    def close(self) -> None:
        self.env.close()

    def get_attr(self, name: str, indices=None) -> list:
        return [getattr(self.env, name)] * len(self._get_indices(indices))

    def set_attr(self, name: str, value, indices=None) -> None:
        setattr(self.env, name, value)

    def env_method(self, name: str, *args, indices=None, **kwargs) -> list:
        return [getattr(self.env, name)(*args, **kwargs)] * len(self._get_indices(indices))

    def env_is_wrapped(self, wrapper, indices=None) -> list[bool]:
        return [False] * len(self._get_indices(indices))
