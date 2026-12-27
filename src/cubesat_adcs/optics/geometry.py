"""Pinhole camera with lens distortion.

The sensor frame has +z out of the lens, +x towards higher columns and +y towards higher rows.
The centre of the first pixel is at (0, 0).
"""

from __future__ import annotations

from collections.abc import Sequence

import torch
from torch import Tensor

from cubesat_adcs.config.schema import StarCamera


class Lens:
    """Projection for a batch of cameras that share a resolution."""

    def __init__(self, configs: Sequence[StarCamera], device="cpu"):
        sizes = {tuple(c.resolution) for c in configs}
        if len(sizes) > 1:
            raise ValueError("cameras in a batch must share a resolution")
        self.width, self.height = sizes.pop()
        self.n = len(configs)

        def stack(values) -> Tensor:
            return torch.tensor(values, dtype=torch.float64, device=device)

        self.focal = stack([c.focal_px for c in configs])  # [N], in pixels
        middle = stack([(self.width - 1) / 2, (self.height - 1) / 2])
        self.center = middle + stack([c.principal_offset_px for c in configs])  # [N, 2]
        self.distortion = stack([c.distortion for c in configs])  # [N, 4]
        self.reach = torch.deg2rad(stack([c.half_diagonal_deg for c in configs]))
        self.identical = all(c.lens_key == configs[0].lens_key for c in configs)

    def _distort(self, p: Tensor, k: Tensor) -> Tensor:
        x, y = p.unbind(-1)
        k1, k2, p1, p2 = k.unbind(-1)
        r2 = x * x + y * y
        radial = 1 + r2 * (k1 + r2 * k2)
        return torch.stack(
            [
                x * radial + 2 * p1 * x * y + p2 * (r2 + 2 * x * x),
                y * radial + p1 * (r2 + 2 * y * y) + 2 * p2 * x * y,
            ],
            -1,
        )

    def project(self, direction_S: Tensor, camera: Tensor) -> Tensor:
        """Pixel (column, row) of directions [..., 3] seen by cameras [...]."""
        flat = direction_S[..., :2] / direction_S[..., 2:].clamp_min(1e-6)
        return (
            self.focal[camera, None] * self._distort(flat, self.distortion[camera])
            + (self.center[camera])
        )

    def unproject(self, pixel: Tensor, camera: Tensor) -> Tensor:
        """Unit vectors in the sensor frame for pixels [..., 2]."""
        goal = (pixel - self.center[camera]) / self.focal[camera, None]
        flat, k = goal, self.distortion[camera]
        if self.distortion.any():
            for _ in range(12):
                flat = flat + goal - self._distort(flat, k)
        v = torch.cat([flat, torch.ones_like(flat[..., :1])], -1)
        return v / v.norm(dim=-1, keepdim=True)

    def rays(self, camera: Tensor, rows: Tensor | None = None, columns: Tensor | None = None):
        """Unit vectors [B, rows, columns, 3] (float32) through a grid of pixels, all by default."""
        device = self.focal.device
        if rows is None:
            rows = torch.arange(self.height, dtype=torch.float64, device=device)
        if columns is None:
            columns = torch.arange(self.width, dtype=torch.float64, device=device)
        grid = torch.stack(torch.meshgrid(columns, rows, indexing="xy"), -1)
        if self.identical:
            first = torch.zeros(grid.shape[:-1], dtype=torch.long, device=device)
            one = self.unproject(grid, first).float()
            return one.expand(len(camera), *one.shape)
        many = grid.expand(len(camera), *grid.shape)
        return self.unproject(many, camera[:, None, None].expand(many.shape[:-1])).float()
