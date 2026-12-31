"""Gymnasium environments. Importing this package registers them.

``gymnasium.make("SatGym/Detumble-v0")`` gives one spacecraft and ``gymnasium.make_vec(...,
num_envs=256)`` many, stepped together.
"""

import gymnasium

from satgym.envs.env import CubeSatEnv, CubeSatVectorEnv
from satgym.envs.tasks import Detumble, Pointing, Task

__all__ = ["CubeSatEnv", "CubeSatVectorEnv", "Detumble", "Pointing", "Task"]

IDS = {
    "SatGym/Detumble-v0": {"scenario": "preset:train_demo", "task": "detumble"},
    "SatGym/SunPointing-v0": {"scenario": "preset:train_3u", "task": "sun"},
    "SatGym/NadirPointing-v0": {"scenario": "preset:train_3u", "task": "nadir"},
    "SatGym/InertialPointing-v0": {"scenario": "preset:train_3u", "task": "inertial"},
}
for name, settings in IDS.items():
    if name not in gymnasium.registry:
        gymnasium.register(
            name,
            entry_point="satgym.envs.env:CubeSatEnv",
            vector_entry_point="satgym.envs.env:CubeSatVectorEnv",
            kwargs=settings,
        )
