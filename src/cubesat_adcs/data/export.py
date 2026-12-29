"""Write rendered frames as ordinary files, for tools that cannot use the datasets."""

from __future__ import annotations

import csv
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

from cubesat_adcs.data.datasets import FrameDataset


def export_frames(
    dataset: FrameDataset,
    out: str | Path,
    count: int | None = None,
    batch: int = 256,
    progress: Callable[[int], None] = lambda done: None,
) -> int:
    """Save 16-bit PNG images and ``labels.csv``. A ``count`` below the total is spread evenly.

    Returns the number of images.
    """
    out = Path(out)
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(f"{out} is not empty")
    out.mkdir(parents=True, exist_ok=True)
    total = len(dataset)
    index = np.arange(total)
    if count is not None and count < total:
        index = np.linspace(0, total - 1, count).round().astype(int)
    with (
        open(out / "labels.csv", "w", newline="", encoding="utf-8") as f,
        ThreadPoolExecutor(8) as pool,
    ):
        table = csv.writer(f)
        for first in range(0, len(index), batch):
            item = dataset[index[first : first + batch]]
            targets = {k: v.cpu().numpy() for k, v in item["targets"].items()}
            names = [f"{first + j:07d}.png" for j in range(len(targets["time"]))]
            if first == 0:
                table.writerow(["file", *(c for k, v in targets.items() for c in _columns(k, v))])
            values = [v.reshape(len(names), -1) for v in targets.values()]
            for j, name in enumerate(names):
                table.writerow([name, *(x for v in values for x in v[j].tolist())])
            images = item["inputs"]["image"].cpu().numpy()
            list(pool.map(_save, images, [out / name for name in names]))
            progress(first + len(names))
    return len(index)


def _save(image: np.ndarray, path: Path) -> None:
    Image.fromarray(image).save(path)


def _columns(name: str, values: np.ndarray) -> list[str]:
    width = values[0].size
    return [name] if width == 1 else [f"{name}.{i}" for i in range(width)]
