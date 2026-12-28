"""Random numbers for sensors, made on the GPU. See :class:`~cubesat_adcs.sensors.base.NoiseTape`."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import warp as wp

from cubesat_adcs.sensors.base import NoiseTape

wp.set_module_options({"enable_backward": False})
GOLDEN = wp.constant(wp.uint64(0x9E3779B97F4A7C15))
M1 = wp.constant(wp.uint64(0xBF58476D1CE4E5B9))
M2 = wp.constant(wp.uint64(0x94D049BB133111EB))
TURN = wp.constant(wp.float64(6.283185307179586))
UNIT = wp.constant(wp.float64(2.0**-53))


@wp.func
def mix(x: wp.uint64) -> wp.uint64:
    """SplitMix64: neighbouring inputs give unrelated outputs."""
    z = x + GOLDEN
    z = (z ^ (z >> wp.uint64(30))) * M1
    z = (z ^ (z >> wp.uint64(27))) * M2
    return z ^ (z >> wp.uint64(31))


@wp.func
def uniform(x: wp.uint64) -> wp.float64:
    return wp.float64(x >> wp.uint64(11)) * UNIT


@wp.kernel(enable_backward=False)
def fill(
    which: wp.array(dtype=wp.int32),
    first: wp.array(dtype=wp.int64),  # number of the block's first sample
    seeds: wp.array(dtype=wp.uint64),
    stream: wp.uint64,
    normals: wp.int32,
    tape: wp.array3d(dtype=wp.float64),
):
    """Every value depends only on the seed, the stream, the sample number and the column."""
    k, j, column = wp.tid()
    i = which[k]
    key = mix(mix(seeds[i]) ^ stream)
    x = mix(mix(key ^ wp.uint64(first[k] + wp.int64(j))) ^ wp.uint64(column))
    if column < normals:
        size = wp.sqrt(wp.float64(-2.0) * wp.log(wp.float64(1.0) - uniform(x)))
        tape[i, j, column] = size * wp.cos(TURN * uniform(mix(x)))
    else:
        tape[i, j, column] = uniform(x)


class FastTape(NoiseTape):
    """The same promises as :class:`NoiseTape`, with other numbers: they depend only on a
    spacecraft's seed, the stream and the sample number."""

    def __init__(self, stream: str, seeds: Sequence[int], normals: int, uniforms: int, device):
        super().__init__(stream, seeds, normals, uniforms, device)
        self._where = wp.device_from_torch(self.tape.device)
        self._refresh()

    def _refresh(self) -> None:
        self._seeds = wp.array(np.array(self.seeds, np.uint64), dtype=wp.uint64, device=self._where)

    def _fill(self, which: np.ndarray, blocks: np.ndarray) -> None:
        at = wp.array(which.astype(np.int32), dtype=wp.int32, device=self._where)
        first = wp.array(
            (blocks * self.LENGTH).astype(np.int64), dtype=wp.int64, device=self._where
        )
        inputs = [
            at,
            first,
            self._seeds,
            wp.uint64(self.stream),
            self.normals,
            wp.from_torch(self.tape),
        ]
        size = len(which), *self.tape.shape[1:]
        if self._where.is_cuda:
            with wp.ScopedStream(wp.stream_from_torch(self.tape.device)):
                wp.launch(fill, size, inputs, device=self._where)
        else:
            wp.launch(fill, size, inputs, device=self._where)
        self.block[which] = blocks

    def restart(self, index: np.ndarray, seeds: Sequence[int]) -> None:
        super().restart(index, seeds)
        self._refresh()
