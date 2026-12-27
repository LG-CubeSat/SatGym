"""Ground truth as named, batched tensors. For supervision and evaluation only."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import torch
from torch import Tensor

from cubesat_adcs import frames as F
from cubesat_adcs.config.schema import Scenario
from cubesat_adcs.physics.layout import TruthLayout

_SCALARS = {"time", "illumination", "density", "power"}


class Truth:
    """A view over truth rows ``[..., width]``. Read columns by name, e.g. ``truth.q_BN``.

    Names and units are in :class:`TruthLayout`. The usual shape is [time, spacecraft, width].
    """

    def __init__(self, data: Tensor, layout: TruthLayout):
        if data.shape[-1] != layout.width:
            raise ValueError(f"expected {layout.width} columns, got {data.shape[-1]}")
        self.data, self.layout = data, layout

    @classmethod
    def from_numpy(cls, rows: np.ndarray, layout: TruthLayout, device="cpu") -> Truth:
        return cls(torch.as_tensor(rows, dtype=torch.float64).to(device), layout)

    def __getattr__(self, name: str) -> Tensor:
        if name.startswith("_") or name in ("data", "layout"):
            raise AttributeError(name)
        try:
            column = self.data[..., self.layout.slices[name]]
        except KeyError:
            raise AttributeError(f"no truth column '{name}'") from None
        if name in _SCALARS:
            return column[..., 0]
        return column.unflatten(-1, (3, 3)) if name == "dcm_PN" else column

    def __getitem__(self, index) -> Truth:
        return Truth(self.data[index], self.layout)

    @property
    def shape(self) -> torch.Size:
        return self.data.shape[:-1]

    @property
    def sun_offset_N(self) -> Tensor:
        """Vector from the spacecraft to the Sun."""
        return self.sun_N - self.position_N

    @property
    def moon_offset_N(self) -> Tensor:
        return self.moon_N - self.position_N

    @property
    def field_B(self) -> Tensor:
        return F.rotate(self.q_BN, self.field_N)


def save_truth(path: str | Path, truth: Truth, scenarios: list[Scenario]) -> None:
    """Write [time, spacecraft, width] truth with the scenarios that produced it."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    layout = truth.layout
    np.savez_compressed(
        path,
        rows=truth.data.cpu().numpy(),
        actuators=np.array([layout.n_torquers, layout.n_wheels, layout.n_thrusters]),
        scenarios=np.array([s.model_dump_json() for s in scenarios]),
    )


def load_truth(path: str | Path, device="cpu") -> tuple[Truth, list[Scenario]]:
    with np.load(path) as f:
        layout = TruthLayout(*(int(n) for n in f["actuators"]))
        scenarios = [Scenario.model_validate_json(str(s)) for s in f["scenarios"]]
        return Truth.from_numpy(f["rows"], layout, device), scenarios
