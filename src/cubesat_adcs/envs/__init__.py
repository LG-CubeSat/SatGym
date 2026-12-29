"""Gymnasium environments. Importing this package registers them.

``gymnasium.make("CubeSat/Detumble-v0")`` gives one spacecraft and ``gymnasium.make_vec(...,
num_envs=256)`` many, stepped together.
"""

import gymnasium

from cubesat_adcs.envs.env import CubeSatEnv, CubeSatVectorEnv
from cubesat_adcs.envs.tasks import Detumble, Pointing, Task

__all__ = ["CubeSatEnv", "CubeSatVectorEnv", "Detumble", "Pointing", "Task"]

IDS = {
    "CubeSat/Detumble-v0": {"scenario": "preset:train_demo", "task": "detumble"},
    "CubeSat/SunPointing-v0": {"scenario": "preset:train_3u", "task": "sun"},
    "CubeSat/NadirPointing-v0": {"scenario": "preset:train_3u", "task": "nadir"},
    "CubeSat/InertialPointing-v0": {"scenario": "preset:train_3u", "task": "inertial"},
}
for name, settings in IDS.items():
    if name not in gymnasium.registry:
        gymnasium.register(
            name,
            entry_point="cubesat_adcs.envs.env:CubeSatEnv",
            vector_entry_point="cubesat_adcs.envs.env:CubeSatVectorEnv",
            kwargs=settings,
        )
