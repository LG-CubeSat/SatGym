"""Clean gyro readings before they are integrated."""

from __future__ import annotations

import torch
from torch import Tensor

JUMP = 0.15  # rad/s in one control step, far more than any wheel or coil can do
PATIENCE = 3  # after this many steps a jump is taken to be real


class GyroGuard:
    """Refuse single wild samples, and measure how noisy the gyro really is.

    One corrupted sample, integrated, would turn the estimate by many degrees. Noise shows in
    how much the change between samples itself changes, which steady turning leaves at zero.
    """

    def __init__(self, n: int, noise: float, device="cpu"):
        double = {"dtype": torch.float64, "device": device}
        self.design = noise
        self.last, self.before = torch.zeros(n, 3, **double), torch.zeros(n, 3, **double)
        self.count = torch.zeros(n, dtype=torch.long, device=device)
        self.refused = torch.zeros(n, dtype=torch.long, device=device)
        self.variance = torch.full((n,), noise**2, **double)

    def reset(self, index: Tensor) -> None:
        self.count[index], self.refused[index] = 0, 0
        self.last[index], self.before[index] = 0.0, 0.0
        self.variance[index] = self.design**2

    def __call__(self, value: Tensor, usable: Tensor) -> tuple[Tensor, Tensor]:
        """Whether each reading can be used, and its noise (one sigma, rad/s)."""
        wild = (value - self.last).norm(dim=-1) > JUMP
        wild &= (self.count > 0) & (self.refused < PATIENCE)
        good = usable & ~wild & (value.norm(dim=-1) < 20)
        self.refused = torch.where(good, 0, self.refused + (usable & wild).long())
        # Second differences of white noise have six times its variance.
        bend = (value - 2 * self.last + self.before).square().mean(-1) / 6
        ready = good & (self.count >= 2)
        self.variance = torch.where(
            ready, self.variance + 0.05 * (bend - self.variance), self.variance
        )
        self.before = torch.where(good[:, None], self.last, self.before)
        self.last = torch.where(good[:, None], value, self.last)
        self.count = self.count + good
        return good, self.variance.sqrt().clamp_min(self.design)
