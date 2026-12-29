"""The interface that every attitude estimator follows, classical or learned.

An estimator is stateful and handles N spacecraft at once. It is called once per control step
with the observation and the command sent the step before, and returns an :class:`Estimate`.
``reset`` starts some spacecraft again and leaves the others alone.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import NamedTuple, Protocol, runtime_checkable

import torch
from torch import Tensor

from cubesat_adcs.algorithms.design import Mission
from cubesat_adcs.sensors.bank import Observation


class Estimate(NamedTuple):
    """Attitude at the time of the observation."""

    q_BN: Tensor  # [N, 4]
    omega_B: Tensor  # [N, 3], rad/s
    valid: Tensor  # [N], the estimator's own opinion of whether to trust it
    covariance: Tensor | None = None  # [N, 3, 3], rad^2, of the error angles in body axes


@runtime_checkable
class Estimator(Protocol):
    def reset(self, index: Tensor, mission: Mission) -> None: ...

    def __call__(self, obs: Observation, command: Tensor | None = None) -> Estimate: ...


def everyone(n: int, device="cpu") -> Tensor:
    return torch.arange(n, device=device)


def restart(estimator: Estimator, scenarios: Sequence, which: Sequence[int], device="cpu") -> None:
    """Reset an estimator for new episodes of the given spacecraft."""
    index = torch.tensor(list(which), device=device)
    estimator.reset(index, Mission.from_scenarios(scenarios, device=device))
