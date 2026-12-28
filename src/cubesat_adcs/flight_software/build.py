"""Compile a flight software source tree into a library that Python can call."""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path

HERE = Path(__file__).parent / "c"
ADCS = "apps/adcs/Application"
# Everything in the ADCS program except its main, its bus tasks and its own simulator.
PARTS = ("control", "estimation", "guidance", "drivers", "manager")
TASKS = ("control_task", "estimation_task", "housekeeping_task", "sensor_task")


def compiler() -> list[str]:
    """``$CC``, a system compiler, or the one in the ``ziglang`` package."""
    if cc := os.environ.get("CC"):
        return [cc]
    if sys.platform != "win32" and (cc := shutil.which("cc")):
        return [cc]
    try:
        import ziglang  # noqa: F401
    except ImportError:
        raise RuntimeError("no C compiler. Run: pip install ziglang") from None
    return [sys.executable, "-m", "ziglang", "cc"]


# Fixes to try on a copy, before anyone changes the flight software: file, old text, new text.
FIXES = {
    # The Earth's magnetic dipole points south. As written, the reference field is backwards.
    "field-sign": (
        "src/estimation/reference_vectors.c",
        "scale = ADCS_EARTH_DIPOLE_FIELD_FACTOR",
        "scale = -ADCS_EARTH_DIPOLE_FIELD_FACTOR",
    ),
}


def build(
    source: str | Path, out: str | Path = "runs/flight_software", fixes: Sequence[str] = ()
) -> Path:
    """Build LG's ADCS code from the root of its repository. Reads it and changes nothing.

    ``fixes`` names entries of :data:`FIXES`, which are applied to a temporary copy.
    """
    source = Path(source).resolve()
    adcs = source / ADCS
    if not (adcs / "src/tasks/control_task.c").is_file():
        raise FileNotFoundError(f"no {ADCS}/src/tasks/control_task.c in {source}")
    files = [p for part in PARTS for p in sorted((adcs / "src" / part).glob("*.c"))]
    files += [adcs / "src/tasks" / f"{name}.c" for name in TASKS]
    files += [HERE / "simulator.c", HERE / "library.c"]
    shared = [source / "shared/interfaces", source / "shared/csp"]
    includes = [HERE / "shim", HERE, adcs / "include", *shared]

    changed = {}
    for name in fixes:
        path, old, new = FIXES[name]
        text = changed.get(adcs / path) or (adcs / path).read_text(encoding="utf-8")
        if text.count(old) != 1:
            raise ValueError(f"the fix {name!r} does not fit this version of {path}")
        changed[adcs / path] = text.replace(old, new)

    digest = hashlib.sha256()
    for text in changed.values():
        digest.update(text.encode())
    headers = [p for i in includes for p in sorted(i.rglob("*.h"))]
    for p in [*files, *headers]:
        digest.update(p.read_bytes())
    out = Path(out).resolve()
    suffix = {"win32": ".dll", "darwin": ".dylib"}.get(sys.platform, ".so")
    library = out / f"adcs-{digest.hexdigest()[:12]}{suffix}"
    if library.is_file():
        return library
    out.mkdir(parents=True, exist_ok=True)
    command = [*compiler(), "-shared", "-O2", "-std=gnu11", "-w", "-fno-sanitize=undefined"]
    if sys.platform != "win32":
        command += ["-fPIC", "-fvisibility=hidden", "-Wl,-Bsymbolic"]
    command += [f"-I{i}" for i in includes]
    with tempfile.TemporaryDirectory() as folder:
        for i, (path, text) in enumerate(changed.items()):
            copy = Path(folder) / f"{i}_{path.name}"
            copy.write_text(text, encoding="utf-8")
            files[files.index(path)] = copy
        command += [str(p) for p in files]
        command += ["-o", str(library), *([] if sys.platform == "win32" else ["-lm"])]
        done = subprocess.run(command, check=False, capture_output=True, text=True)
    if done.returncode:
        raise RuntimeError(f"the flight software did not compile:\n{done.stderr[-4000:]}")
    return library
