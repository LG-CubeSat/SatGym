"""Load scenario YAML files, following ``include`` references.

A top-level ``cubesat`` names the spacecraft (see :mod:`cubesat_adcs.config.cubesats`), or gives its
parameters. The rest of the scenario is laid over it, so ``spacecraft`` holds only what differs.
"""

from __future__ import annotations

from importlib.resources import files
from pathlib import Path
from typing import Any

import yaml

from cubesat_adcs.config import cubesats
from cubesat_adcs.config.distributions import resolve
from cubesat_adcs.config.schema import Scenario


def merge(base: Any, over: Any) -> Any:
    """Deep-merge mappings. Lists and values are replaced, and ``null`` removes a key."""
    if not (isinstance(base, dict) and isinstance(over, dict)):
        return over
    if "dist" in base or "dist" in over:
        return over
    out = dict(base)
    for key, value in over.items():
        if value is None:
            out.pop(key, None)
        else:
            out[key] = merge(out[key], value) if key in out else value
    return out


def presets() -> list[str]:
    root = files("cubesat_adcs") / "presets"
    return sorted(p.name.removesuffix(".yaml") for p in root.iterdir() if p.name.endswith(".yaml"))


def _read(ref: str, base_dir: Path | None, seen: tuple[str, ...]) -> dict:
    if ref.startswith("preset:"):
        name = ref.removeprefix("preset:")
        if name not in presets():
            raise FileNotFoundError(f"no preset '{name}'; available: {', '.join(presets())}")
        key, folder = ref, None
        text = (files("cubesat_adcs") / "presets" / f"{name}.yaml").read_text(encoding="utf-8")
    else:
        path = Path(ref) if base_dir is None else base_dir / ref
        key, folder = str(path.resolve()), path.parent
        text = path.read_text(encoding="utf-8")
    if key in seen:
        raise ValueError(f"include loop: {' -> '.join((*seen, key))}")
    return expand(yaml.safe_load(text) or {}, folder, (*seen, key))


def expand(tree: dict, base_dir: Path | None = None, seen: tuple[str, ...] = ()) -> dict:
    """Merge a mapping over everything it includes, in order."""
    tree = dict(tree)
    refs = tree.pop("include", [])
    out: dict = {}
    for ref in [refs] if isinstance(refs, str) else refs:
        out = merge(out, _read(ref, base_dir, seen))
    return merge(out, tree)


def _fit(tree: dict) -> tuple[dict, list[str]]:
    """Drop what refers to sensors and actuators that the spacecraft lacks."""
    tree, craft, left_out = dict(tree), dict(tree["spacecraft"]), []
    sensors = {k: v for k, v in (craft.get("sensors") or {}).items() if "type" in v}
    left_out += [f"settings for {k}" for k in craft.get("sensors") or {} if k not in sensors]
    actuators = {k: v for k, v in (craft.get("actuators") or {}).items() if "axes" in v}
    left_out += [f"settings for {k}" for k in craft.get("actuators") or {} if k not in actuators]
    units = {f"{k}.{i}" for k, v in actuators.items() for i in range(len(v["axes"]))}
    parts = {*sensors, *(s["type"] for s in sensors.values()), *actuators, *units}
    parts |= ({"sensors"} if sensors else set()) | ({"actuators"} if actuators else set())
    groups = {}
    for name, members in (craft.get("groups") or {}).items():
        if kept := [m for m in members if m in parts or m in craft["groups"]]:
            groups[name] = kept
    parts |= set(groups)

    def fault(entry: dict) -> dict | None:
        if "values" in entry:
            weights = entry.get("weights") or [1] * len(entry["values"])
            kept = [
                (f, w) for v, w in zip(entry["values"], weights, strict=True) if (f := fault(v))
            ]
            if not kept:
                return None
            out = entry | {"values": [f for f, _ in kept]}
            return out | {"weights": [w / sum(x for _, x in kept) for _, w in kept]}
        targets = [t for t in entry.get("targets", []) if t in parts]
        gone = [t for t in entry.get("targets", []) if t not in parts]
        left_out.extend(f"{entry.get('type', 'a')} fault on {t}" for t in gone)
        return entry | {"targets": targets} if targets else None

    craft |= {"sensors": sensors, "actuators": actuators, "groups": groups}
    tree["spacecraft"] = craft
    if tree.get("faults"):
        tree["faults"] = [f for x in tree["faults"] if (f := fault(x))]
    if tree.get("within_episode"):
        kept = []
        for x in tree["within_episode"]:
            where = x["path"].split(".")
            if where[:2] == ["spacecraft", "sensors"] and where[2] not in sensors:
                left_out.append(f"changes to {where[2]}")
            else:
                kept.append(x)
        tree["within_episode"] = kept
    return tree, list(dict.fromkeys(left_out))


class ScenarioTemplate:
    """A scenario that may still contain distributions. ``sample(seed)`` makes one concrete."""

    def __init__(self, tree: dict, base_dir: Path | None = None):
        self.source = expand(tree, base_dir)  # with the CubeSat still a name
        self.tree, ref = dict(self.source), self.source.get("cubesat")
        self.tree.pop("cubesat", None)
        self.left_out: list[str] = []  # parts of the scenario that a new CubeSat cannot have
        self.craft = cubesats.load(ref) if ref else None
        if self.craft:
            self.tree = merge(self.craft.tree, self.tree)

    @classmethod
    def load(cls, path: str | Path) -> ScenarioTemplate:
        path = Path(path)
        return cls(yaml.safe_load(path.read_text(encoding="utf-8")) or {}, path.parent)

    def override(self, changes: dict) -> ScenarioTemplate:
        return ScenarioTemplate(merge(self.source, changes))

    def with_cubesat(self, ref: str | dict) -> ScenarioTemplate:
        """The same scenario flown by another CubeSat.

        Faults and settings for parts it does not carry are dropped, and listed in ``left_out``.
        """
        source = {k: v for k, v in self.source.items() if k != "cubesat"}
        if not self.craft:  # the scenario describes a whole spacecraft of its own
            source.pop("spacecraft", None)
            timing = source.get("timing") or {}
            source["timing"] = {k: v for k, v in timing.items() if k != "control_hz"}
        new = ScenarioTemplate(source | {"cubesat": ref})
        new.tree, new.left_out = _fit(new.tree)
        return new

    def sample(self, seed: int = 0) -> Scenario:
        return Scenario.model_validate({**resolve(self.tree, seed), "seed": seed})


def load_scenario(path: str | Path, seed: int = 0) -> Scenario:
    return ScenarioTemplate.load(path).sample(seed)
