"""Load scenario YAML files, following ``include`` references."""

from __future__ import annotations

from importlib.resources import files
from pathlib import Path
from typing import Any

import yaml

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


class ScenarioTemplate:
    """A scenario that may still contain distributions. ``sample(seed)`` makes one concrete."""

    def __init__(self, tree: dict, base_dir: Path | None = None):
        self.tree = expand(tree, base_dir)

    @classmethod
    def load(cls, path: str | Path) -> ScenarioTemplate:
        path = Path(path)
        return cls(yaml.safe_load(path.read_text(encoding="utf-8")) or {}, path.parent)

    def override(self, changes: dict) -> ScenarioTemplate:
        return ScenarioTemplate(merge(self.tree, changes))

    def sample(self, seed: int = 0) -> Scenario:
        return Scenario.model_validate({**resolve(self.tree, seed), "seed": seed})


def load_scenario(path: str | Path, seed: int = 0) -> Scenario:
    return ScenarioTemplate.load(path).sample(seed)
