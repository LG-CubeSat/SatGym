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
    from cubesat_adcs.algorithms.neural.star_training import NAMER, PICKER, make_namer, make_picker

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
        "import sys; from pathlib import Path; from cubesat_adcs.algorithms.neural.robust_training "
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
        command = [sys.executable, "-W", "ignore", "-m", "cubesat_adcs.cli", "train", "estimator"]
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
