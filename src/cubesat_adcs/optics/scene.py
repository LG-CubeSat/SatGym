"""What a batch of exposures looks at. All positions are inertial (J2000)."""

from __future__ import annotations

from dataclasses import dataclass, fields
from functools import cached_property

import torch
from torch import Tensor

from cubesat_adcs import frames as F


@dataclass(frozen=True)
class Scene:
    """B exposures. ``s`` runs from 0 at shutter open to 1 at shutter close."""

    camera: Tensor  # [B], which camera took each frame
    q_SN: Tensor  # [B, T, 4], attitude at T evenly spaced times ending at shutter close
    span: Tensor  # [B], exposure length in units of the spacing of q_SN
    years: Tensor  # [B], since the star catalogue's epoch
    position: Tensor  # [B, 3], m from the centre of the Earth
    velocity: Tensor  # [B, 3], m/s relative to the solar system, for aberration
    sun: Tensor  # [B, 3], m from the centre of the Earth
    moon: Tensor
    pole: Tensor  # [B, 3], the Earth's rotation axis
    illumination: Tensor  # [B], fraction of the Sun not hidden by the Earth

    def __len__(self) -> int:
        return len(self.camera)

    def __getitem__(self, index) -> Scene:
        return Scene(**{f.name: getattr(self, f.name)[index] for f in fields(self)})

    def attitude(self, frame: Tensor, s: Tensor) -> Tensor:
        """Attitude of the given frames at a point in their exposures."""
        last = self.q_SN.shape[1] - 1
        if last == 0:
            return self.q_SN[frame, 0]
        at = (last - self.span[frame] * (1 - s)).clamp(0, last)
        low = at.floor().clamp(max=last - 1).long()
        a, b = self.q_SN[frame, low], self.q_SN[frame, low + 1]
        b = torch.where(F.dot(a, b)[..., None] < 0, -b, b)
        # The nodes are a few hundredths of a degree apart, where this equals a slerp.
        return F.normalize(torch.lerp(a, b, (at - low)[..., None]))

    @cached_property
    def middle(self) -> Tensor:
        """Attitude half way through each exposure."""
        frames = torch.arange(len(self), device=self.q_SN.device)
        return self.attitude(frames, torch.full_like(self.span, 0.5))

    @cached_property
    def turn(self) -> Tensor:
        """Angle turned during each exposure (rad)."""
        if self.q_SN.shape[1] == 1:
            return torch.zeros_like(self.span)
        steps = F.error_angle(self.q_SN[:, :-1], self.q_SN[:, 1:])
        # Rows can reach back further than this exposure, if another camera's is longer.
        ago = torch.arange(steps.shape[1] - 1, -1, -1, device=self.span.device)
        return (steps * (self.span[:, None] - ago).clamp(0, 1)).sum(1)
