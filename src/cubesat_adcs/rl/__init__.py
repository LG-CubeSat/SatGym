"""Reinforcement learning with Stable-Baselines3."""

from cubesat_adcs.rl.detumble import LearnedDetumble, train_detumble

__all__ = ["LearnedDetumble", "SB3VecEnv", "train_detumble"]


def __getattr__(name: str):
    if name == "SB3VecEnv":  # needs stable_baselines3, which flying a trained policy does not
        from cubesat_adcs.rl.adapter import SB3VecEnv

        return SB3VecEnv
    raise AttributeError(name)
