"""Reading and replacing some spacecraft of a batch."""

from __future__ import annotations

import numpy as np
import torch
from torch import Tensor


def _plain(x: Tensor) -> Tensor:
    """PyTorch cannot index 16-bit unsigned images, but it can index the same bits as signed."""
    return x.view(torch.int16) if x.dtype == torch.uint16 else x


def take(x: Tensor, index) -> Tensor:
    """``x[index]`` for any type of number."""
    return _plain(x)[index].view(x.dtype)


def put(x: Tensor, index, values: Tensor | int) -> Tensor:
    """``x[index] = values`` in place, for any type of number."""
    _plain(x)[index] = _plain(values) if isinstance(values, Tensor) else values
    return x


def splice(target, index: np.ndarray, source) -> None:
    """Copy rows of every per-spacecraft tensor of ``source`` into ``target``.

    A tensor has one row per spacecraft exactly when its length is the batch size in both
    objects. Anything else, such as a table of stars, has the same length in both, and the batch
    sizes differ because ``source`` always holds fewer spacecraft.
    """
    n, m = target.n, source.n
    if m >= n:
        raise ValueError("splice needs a smaller batch")
    at = None
    for name, mine in vars(target).items():
        new = getattr(source, name, None)
        if not isinstance(mine, Tensor) or not isinstance(new, Tensor) or not mine.ndim:
            continue
        if mine.shape[0] == n and new.ndim and new.shape[0] == m:
            if mine.shape[1:] != new.shape[1:]:
                raise ValueError(f"'{name}' has a different shape in the new scenario")
            at = torch.from_numpy(index).to(mine.device) if at is None else at
            mine = mine.clone()  # it may share memory with another tensor
            mine[at] = new
            setattr(target, name, mine)
