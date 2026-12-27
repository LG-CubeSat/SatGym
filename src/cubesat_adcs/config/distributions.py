"""Random values inside configuration trees.

Any value in a scenario may be replaced by a mapping with a ``dist`` key::

    mass_kg: {dist: uniform, low: 3.5, high: 4.5}
    bias:    {dist: normal, mean: 0.0, std: 1.0e-3, size: 3}

Values that must vary together go in a top-level ``correlated`` list::

    correlated:
      - paths: [spacecraft.mass_kg, spacecraft.drag_coefficient]
        mean: [4.0, 2.2]
        std: [0.2, 0.1]
        corr: [[1.0, 0.5], [0.5, 1.0]]     # or give ``cov`` instead of std and corr

A ``choice`` may pick whole mappings, which can hold further random values. Two lists are special:

- Each entry of ``faults`` may have a ``probability``. The fault is left out if it does not occur.
- ``within_episode`` changes a value during the episode. It needs a field marked as varying::

    within_episode:
      - {path: spacecraft.sensors.gyro.temperature_c, every_s: 60, value: {dist: uniform, ...}}

Each value draws from its own stream, keyed by the seed and its path. Adding or removing one
random value therefore leaves all the others unchanged.
"""

from __future__ import annotations

import zlib
from datetime import UTC, datetime, timedelta
from typing import Any

import numpy as np


class DistributionError(ValueError):
    pass


def _rng(seed: int, path: str) -> np.random.Generator:
    return np.random.default_rng([seed, zlib.crc32(path.encode())])


def _as_time(value: Any) -> datetime:
    t = value if isinstance(value, datetime) else datetime.fromisoformat(str(value))
    return t if t.tzinfo else t.replace(tzinfo=UTC)


def _draw(spec: dict, rng: np.random.Generator, path: str) -> Any:
    spec = dict(spec)
    kind, size = spec.pop("dist"), spec.pop("size", None)
    try:
        if kind == "uniform":
            out = rng.uniform(spec.pop("low"), spec.pop("high"), size)
        elif kind == "loguniform":
            out = np.exp(rng.uniform(np.log(spec.pop("low")), np.log(spec.pop("high")), size))
        elif kind == "normal":
            mean, std = np.asarray(spec.pop("mean", 0.0)), np.asarray(spec.pop("std"))
            low, high = spec.pop("low", -np.inf), spec.pop("high", np.inf)
            shape = size if size is not None else (np.broadcast(mean, std).shape or None)
            out = rng.normal(mean, std, shape)
            for _ in range(1000):  # truncate by redrawing, not by piling up at the limits
                outside = (out < low) | (out > high)
                if not np.any(outside):
                    break
                out = np.where(outside, rng.normal(mean, std, shape), out)
            else:
                raise DistributionError(f"{path}: limits exclude almost all of the distribution")
        elif kind == "choice":
            values, weights = spec.pop("values"), spec.pop("weights", None)
            if spec:
                raise DistributionError(f"{path}: 'choice' does not take {sorted(spec)}")
            return values[int(rng.choice(len(values), p=weights))]
        elif kind == "attitude":  # uniform over all rotations, scalar first
            q = rng.normal(size=4)
            out = q / np.linalg.norm(q) * (1 if q[0] >= 0 else -1)
        elif kind == "direction":  # uniform over the sphere
            v = rng.normal(size=3)
            length = spec.pop("magnitude", 1.0)
            if isinstance(length, dict):
                length = _draw(length, rng, path + ".magnitude")
            out = length * v / np.linalg.norm(v)
        elif kind == "time":
            low, high = _as_time(spec.pop("low")), _as_time(spec.pop("high"))
            return low + timedelta(seconds=float(rng.uniform(0, (high - low).total_seconds())))
        else:
            raise DistributionError(f"{path}: unknown distribution '{kind}'")
    except KeyError as e:
        raise DistributionError(f"{path}: '{kind}' needs {e}") from None
    if spec:
        raise DistributionError(f"{path}: '{kind}' does not take {sorted(spec)}")
    return out.tolist() if isinstance(out, np.ndarray) else float(out)


def _set(tree: dict, path: str, value: float) -> None:
    *parents, last = path.split(".")
    node: Any = tree
    try:
        for key in parents:
            node = node[int(key)] if isinstance(node, list) else node[key]
        key = int(last) if isinstance(node, list) else last
        node[key]  # must already exist, so a typo cannot add a new field silently
    except (KeyError, IndexError, ValueError, TypeError):
        raise DistributionError(f"correlated path '{path}' is not in the scenario") from None
    node[key] = value


def resolve(tree: dict, seed: int) -> dict:
    """Return a copy of ``tree`` with every distribution replaced by a drawn value."""

    def walk(node: Any, path: str) -> Any:
        if isinstance(node, dict):
            if "dist" in node:
                value = _draw(node, _rng(seed, path), path)
                return walk(value, f"{path}.chosen") if node["dist"] == "choice" else value
            return {k: walk(v, f"{path}.{k}" if path else str(k)) for k, v in node.items()}
        if isinstance(node, list):
            return [walk(v, f"{path}.{i}") for i, v in enumerate(node)]
        return node

    groups, varying = tree.get("correlated") or [], tree.get("within_episode") or []
    tree = {k: v for k, v in tree.items() if k not in ("correlated", "within_episode")}
    faults = tree.get("faults") or []
    if faults:  # a fault may itself be a random choice, so take its probability out first
        tree["faults"] = [{k: v for k, v in f.items() if k != "probability"} for f in faults]
    out = walk(tree, "")
    for g in groups:
        paths, mean = g["paths"], np.asarray(g["mean"], float)
        if "cov" in g:
            cov = np.asarray(g["cov"], float)
        else:
            std = np.asarray(g["std"], float)
            cov = np.asarray(g["corr"], float) * np.outer(std, std)
        if mean.shape != (len(paths),) or cov.shape != (len(paths), len(paths)):
            raise DistributionError(f"correlated group {paths}: sizes do not match")
        if not np.allclose(cov, cov.T) or np.linalg.eigvalsh(cov).min() < -1e-12 * np.trace(cov):
            raise DistributionError(f"correlated group {paths}: covariance is not valid")
        draw = _rng(seed, "|".join(paths)).multivariate_normal(mean, cov, method="eigh")
        for path, value in zip(paths, draw, strict=True):
            _set(out, path, float(value))
    if faults:
        chance = [
            walk(f.get("probability", 1.0), f"faults.{i}.chance") for i, f in enumerate(faults)
        ]
        happens = [_rng(seed, f"faults.{i}.happens").random() < p for i, p in enumerate(chance)]
        out["faults"] = [f for f, yes in zip(out["faults"], happens, strict=True) if yes]
    for i, entry in enumerate(varying):
        unknown = set(entry) ^ {"path", "every_s", "value"}
        if unknown:
            raise DistributionError("within_episode entries need path, every_s and value only")
        times = np.arange(1, 1 + int(out.get("duration_s", 60.0) / entry["every_s"]))
        out.setdefault("changes", []).extend(
            {
                "time_s": float(k * entry["every_s"]),
                "path": entry["path"],
                "value": walk(entry["value"], f"within_episode.{i}.{k}"),
            }
            for k in times
        )
    return out
