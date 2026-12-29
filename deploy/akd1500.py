"""The spiking star tracker on a BrainChip AKD1500. Needs only ``pip install akida pillow``.

Keep PyTorch out of this file: on Windows it cannot share a process with Akida.

    cubesat-adcs akida runs/akida                                 # writes star_snn.npz, then runs build
    python deploy/akd1500.py build runs/akida/star_snn.npz        # makes star_snn.fbz, no chip needed
    python deploy/akd1500.py run runs/akida/star_snn.npz sky.png  # on a computer with the chip
    python deploy/akd1500.py run runs/akida/star_snn.npz sky.png --simulate
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import akida
import numpy as np

BITS = {1: 1, 3: 2, 15: 4}  # spikes of a neuron for one image, and the size of the event


def build(net) -> akida.Model:
    """The network from whole numbers. Nothing is converted or rounded again."""
    bits, model, last = BITS[int(net["most"])], akida.Model(), int(net["layers"]) - 1
    for k in range(last + 1):
        weights = net[f"weights_{k}"].astype(np.int8)
        units, kernel = len(weights), int(net[f"kernel_{k}"])
        fires = {"act_bits": bits} if k < last else {"activation": False}
        if kernel:
            step = int(net[f"stride_{k}"])
            shape = {"kernel_size": (kernel, kernel), "kernel_stride": (step, step)}
            if net[f"pool_{k}"]:
                shape |= {"pool_size": (2, 2), "pool_stride": (2, 2)}
                shape["pool_type"] = akida.PoolType.Max
        if k == 0:
            size = (int(net["side"]), int(net["side"]), 1)
            layer = akida.InputConvolutional(
                input_shape=size, filters=units, weights_bits=8, **shape, **fires
            )
            weights = weights.transpose(2, 3, 1, 0)
        elif kernel:
            layer = akida.Convolutional(filters=units, weights_bits=4, **shape, **fires)
            # This layer convolves, while PyTorch and the input layer correlate.
            weights = weights.transpose(2, 3, 1, 0)[::-1, ::-1]
        else:
            rows, columns, channels = model.layers[-1].output_dims
            layer = akida.FullyConnected(units=units, weights_bits=4, **fires)
            # The chip reads its inputs by channel, then column, then row.
            weights = weights.reshape(units, channels, rows, columns).transpose(1, 3, 2, 0)
        model.add(layer)
        wanted = layer.get_variable("weights").shape
        layer.set_variable("weights", np.ascontiguousarray(weights).reshape(wanted))
        if k < last:
            layer.set_variable("threshold", net[f"threshold_{k}"].astype(np.int32))
            layer.set_variable("act_step", net[f"act_step_{k}"].astype(np.float32))
    return model


def check(net) -> int:
    """Compare the spikes of every layer with PyTorch, and return how many numbers were equal.

    The layers are added one at a time, because a model only shows its last output.
    """
    images, compared = net["images"], 0
    whole = build(net)
    for k in range(int(net["layers"])):
        part = akida.Model(layers=whole.layers[: k + 1])
        got, want = part.forward(images), net[f"spikes_{k}"]
        if not np.array_equal(got, want):
            share = (got != want).mean()
            raise SystemExit(f"layer {k}: {share:.2%} of the numbers differ from PyTorch")
        compared += got.size
    return compared


def place(model, device) -> dict:
    """Put the model on the chip in a single pass, or raise an error."""
    model.map(device, hw_only=True)
    (sequence,) = model.sequences
    return {
        "akida": akida.__version__,
        "passes": len(sequence.passes),
        "cores": sum(len(layer.mapping.nps) for layer in model.layers[1:]),
        "cores_on_chip": len(device.mesh.nps),
        "program_kb": len(sequence.program) / 1e3,
    }


def prepare(image: np.ndarray, net) -> np.ndarray:
    """Raw square image to the 8-bit input. The same steps as ``starlight`` and ``to_bytes`` in
    ``spiking_tracker.py``, which explains them."""
    size, side, tile = len(image), int(net["side"]), 16
    x = image.astype(np.float32) - np.float32(net["black"])
    tiles = x.reshape(size // tile, tile, size // tile, tile).transpose(0, 2, 1, 3)
    ordered = np.sort(tiles.reshape(*tiles.shape[:2], -1), -1)
    middle = ordered[..., tile**2 // 2]
    at = np.clip((np.arange(size) + 0.5) / tile - 0.5, 0, size // tile - 1)
    blend = np.maximum(1 - abs(at[:, None] - np.arange(size // tile)), 0).astype(np.float32)
    x = x - blend @ middle @ blend.T
    x = x - np.sort(x, 0)[size // 2]
    x = x - np.sort(x, 1)[:, size // 2, None]
    noise = np.maximum(middle - ordered[..., tile**2 * 16 // 100], 2.5)
    noise = noise.repeat(tile, 0).repeat(tile, 1)

    def around(a: np.ndarray, join) -> np.ndarray:
        """Every number joined with its eight neighbours."""
        b, (h, w) = np.pad(a, 1), a.shape
        return join.reduce([b[i : i + h, j : j + w] for i in range(3) for j in range(3)])

    top = [np.full_like(x, -np.inf) for _ in range(4)]  # the four largest of nine
    padded = np.pad(x, 1)
    for i, j in np.ndindex(3, 3):
        new = padded[i : i + size, j : j + size]
        for k in range(4):
            top[k], new = np.maximum(top[k], new), np.minimum(top[k], new)
    x = np.minimum(x, 2 * top[3])
    lit = around(around(x, np.add) / 9 > 1.5 * noise, np.logical_or)
    lit &= ~around(middle > 300, np.logical_or).repeat(tile, 0).repeat(tile, 1)
    n = size // side
    total = (np.maximum(x, 0) * lit).reshape(side, n, side, n).sum((1, 3))
    return np.clip(np.round(30 * np.arcsinh(total / 12)), 0, 255).astype(np.uint8)


def attitude(potential: np.ndarray, net) -> tuple[np.ndarray, np.ndarray]:
    """Rotation matrix from the stars to the camera, and one sigma about each axis in degrees."""
    y, k = potential.reshape(-1) * net["scale"] + net["offset"], int(net["guesses"])
    best = y[9 * k : -3].argmax()
    u, _, vt = np.linalg.svd(y[9 * best : 9 * best + 9].reshape(3, 3).astype(float))
    turn = u @ np.diag([1, 1, np.linalg.det(u @ vt)]) @ vt
    return turn, np.degrees(np.exp(np.clip(y[-3:], -9, 1.5)))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("do", choices=["build", "run"])
    parser.add_argument("net", type=Path, help="The .npz written by cubesat-adcs akida.")
    parser.add_argument("images", type=Path, nargs="*", help="Raw 16-bit PNG files, for run.")
    parser.add_argument("--simulate", action="store_true", help="Run without a chip.")
    a = parser.parse_args()
    net = np.load(a.net)
    if a.do == "build":
        compared = check(net)
        model = build(net)
        report = {"numbers_equal": compared} | place(model, akida.AKD1500())
        model.save(str(a.net.with_suffix(".fbz")))
        print(json.dumps(report))
        return
    from PIL import Image

    model = build(net)
    if not a.simulate:
        found = [d for d in akida.devices() if d.version == akida.AKD1500().version]
        if not found:
            raise SystemExit("No AKD1500 found. Add --simulate to run without one.")
        place(model, found[0])
        if found[0].soc:
            found[0].soc.power_measurement_enabled = True
    for path in a.images:
        x = prepare(np.asarray(Image.open(path)), net)[None, ..., None]
        start = time.perf_counter()
        potential = model.forward(x)
        ms = 1e3 * (time.perf_counter() - start)
        turn, sigma = attitude(potential, net)
        where = np.degrees([np.arctan2(turn[2, 1], turn[2, 0]), np.arcsin(turn[2, 2])])
        print(f"{path.name}: right ascension {where[0] % 360:.1f}, declination {where[1]:.1f}")
        print(f"  one sigma {np.round(sigma, 1)} deg, {ms:.1f} ms\n{np.round(turn, 4)}")
    if not a.simulate:
        print(model.statistics)


if __name__ == "__main__":
    main()
