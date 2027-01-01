"""Train the whole spiking estimator in one go: star picker, star namer, faulty flights, estimator.

Each stage leaves a file in the output folder and is skipped if that file is there, so an interrupted
run goes on where it stopped. Every stage has a time limit, which makes the end predictable.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import time
from collections.abc import Callable, Sequence
from pathlib import Path

CELLS = ("if", "gru", "spiking", "mlp")  # the last three are for comparison


def train_everything(
    out: Path,
    data: Path = Path("runs/training"),
    logs: Path = Path("runs/tensorboard"),
    begin: Path | None = None,  # a folder with star networks to go on from
    picker: float = 40,
    namer: float = 70,
    shards: int = 6,
    recording: float = 35,
    estimator: float = 75,
    cells: Sequence[str] = CELLS,
    say: Callable[[str], None] = print,
) -> None:
    """Times are in minutes. The estimators train side by side, all under the same conditions."""
    from satgym.algorithms.neural.star_training import NAMER, PICKER, make_namer, make_picker

    out, data, logs = Path(out), Path(data), Path(logs)
    out.mkdir(parents=True, exist_ok=True)
    clock = lambda text: say(f"[{time.strftime('%H:%M')}] {text}")
    old = {k: Path(begin) / k if begin else None for k in (PICKER, NAMER)}
    if not (out / PICKER).exists():
        clock(f"star picker, {picker:g} min")
        make_picker(picker, data, out, logs, say=say, begin=old[PICKER])
    if not (out / NAMER).exists():
        clock(f"star namer, {namer:g} min")
        polish = 1.0 if begin else 0.4
        make_namer(namer, data, out, logs, say=say, begin=old[NAMER], polish=polish)
    clock(f"faulty flights, at most {recording:g} min")
    # In a process of its own, which gives all of the GPU's memory back.
    code = (
        "import sys; from pathlib import Path; from satgym.algorithms.neural.robust_training "
        "import record_faulty_flights as f; "
        "f(int(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), limit=float(sys.argv[4]))"
    )
    args = [str(x) for x in (shards, data, out, recording)]
    subprocess.run([sys.executable, "-W", "ignore", "-c", code, *args], check=True)
    todo = [c for c in cells if not (out / f"estimator_{c}.pt").exists()]
    clock(f"estimators {', '.join(todo)} side by side, {estimator:g} min")
    jobs = []
    for cell in todo:
        log = (out / f"estimator_{cell}.log").open("w", encoding="utf-8")
        command = [sys.executable, "-W", "ignore", "-m", "satgym.cli", "train", "estimator"]
        command += ["--cell", cell, "--minutes", str(estimator), "--width", "256"]
        command += ["--data", str(data), "--out", str(out), "--logs", str(logs), "--memory", "0.22"]
        jobs.append((cell, log, subprocess.Popen(command, stdout=log, stderr=log)))
    failed = []
    for cell, log, job in jobs:
        if job.wait():
            failed.append(cell)
        log.close()
    if failed:
        raise RuntimeError(f"training failed for {failed}, see the logs in {out}")
    for f in out.glob("*.unfinished.pt"):
        f.unlink()
    clock(f"done, {shutil.disk_usage(out).free / 1e9:.0f} GB of disk left")


def train_chips(
    out: Path,
    data: Path = Path("runs/training"),
    logs: Path = Path("runs/tensorboard"),
    namer: float = 34,
    estimator: float = 40,
    say: Callable[[str], None] = print,
    moving: bool = False,
    picker: float = 30,
    stars_only: bool = False,
    usual_finder: bool = False,
) -> None:
    """Both systems for AKD1500 chips, see ``SYSTEMS`` in :mod:`~satgym.algorithms.library`.

    The star picker already fits a chip, so it is copied from ``out`` or from the package. Times are
    in minutes, for each network. What is in ``out`` already is skipped. With ``moving`` the star
    networks learn from fast-turning craft, so a new picker is trained first. The star networks of
    both systems come before the estimators, and with ``stars_only`` it stops there, so that they
    can be checked first. With ``usual_finder`` each star tracker also tries the usual star finder
    where its picker's spots give no answer, in the flights as in use."""
    from satgym.algorithms.library import ESTIMATOR, SYSTEMS, models_dir
    from satgym.algorithms.neural.robust_training import make_estimator
    from satgym.algorithms.neural.star_training import (
        NAMER,
        PICKER,
        SMALL,
        make_namer,
        make_picker,
        use_usual_finder_too,
    )

    out = Path(out)
    cameras = "moving" if moving else "defective"
    if moving and not (out / PICKER).exists():
        out.mkdir(parents=True, exist_ok=True)
        say(f"star picker, {picker:g} min")
        make_picker(picker, data, out, logs, say=say, cameras=cameras)
    for system, title in SYSTEMS.items():
        folder = out / system
        folder.mkdir(parents=True, exist_ok=True)
        if not (folder / PICKER).exists():
            own = out / PICKER
            shutil.copy(own if own.exists() else models_dir() / PICKER, folder)
        if not (folder / NAMER).exists():
            say(f"{title}: star namer, {namer:g} min")
            place = Path(logs) / system
            make_namer(
                namer,
                data,
                folder,
                place,
                say=say,
                polish=0.6,
                small=SMALL[system],
                cameras=cameras,
            )
        if usual_finder:
            use_usual_finder_too(folder / NAMER)
    for system, title in {} if stars_only else SYSTEMS.items():
        if not (out / system / ESTIMATOR).exists():
            say(f"{title}: estimator, {estimator:g} min")
            make_estimator(system, estimator, 6, data, out, logs, say)
