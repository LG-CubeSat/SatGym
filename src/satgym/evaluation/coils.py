"""Attitude while the magnetorquers run: how much does their field spoil the estimate?

``python -m satgym.evaluation.coils docs/benchmarks/coils``

The same spacecraft fly three times: with the coils off, as in the other results; with B-dot
running ideal coils; and with B-dot running coils that have the errors of ``preset:coil_errors``
and magnetometers that take time to read. No estimator was trained with those errors.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import torch

from satgym.algorithms.library import models_dir
from satgym.evaluation.robust import COILS, TITLES, _file, methods, record, replay, summary

FIRST = 20_000_000  # development seeds: nothing here is a final test
CASES = ["everything", "no star tracker"]
METHODS = ["fair_catalog", "one_chip", "two_chips"]
NAMES = {"off": "Coils off", "ideal": "Coils on, ideal", "real": "Coils on, with errors"}


def report(rows: list[dict], craft: int) -> str:
    about = (
        f"Share of the time within 1° (median error), from 10 s on, over {craft} spacecraft. "
        "B-dot drives the coils and rests them for one part in five."
    )
    text = [about]
    ways = [m for m in METHODS if any(r["method"] == m for r in rows)]
    for case in CASES:
        lines = ["| Coils | " + " | ".join(TITLES[m] for m in ways) + " |"]
        lines.append("|---" * (len(ways) + 1) + "|")
        for coils in COILS:
            of = {
                r["method"]: r
                for r in rows
                if (r["case"], r["coils"], r["span"]) == (case, coils, "flight")
            }
            cells = [f"{of[m]['within_1']:.0%} ({of[m]['median_deg']:.2f}°)" for m in ways]
            lines.append(f"| {NAMES[coils]} | " + " | ".join(cells) + " |")
        text += [f"## {case.capitalize()}", "\n".join(lines)]
    return "\n\n".join(text) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("out", type=Path)
    parser.add_argument("--models", type=Path, default=None)
    parser.add_argument("--flights", type=Path, default=Path("runs/coil_flights"))
    parser.add_argument("--craft", type=int, default=48)
    parser.add_argument("--seconds", type=float, default=60)
    parser.add_argument("--first", type=int, default=FIRST, help="the first seed")
    parser.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    a = parser.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    a.flights.mkdir(parents=True, exist_ok=True)
    models = a.models or models_dir()
    ways = {k: v for k, v in methods(models).items() if k in METHODS}
    rows = []
    for case in CASES:
        for coils in COILS:
            saved = a.flights / f"{_file(case)}_{coils}_{a.first}_{a.craft}.pt"
            if not saved.exists():
                flight = record(case, a.craft, a.seconds, models, a.device, a.first, coils)
                torch.save(flight, saved)
                print(f"flown: {case}, coils {coils}", flush=True)
            about, data, names = replay(torch.load(saved, weights_only=True), ways)
            rows += [r | {"coils": coils} for r in summary(case, about, data, names)]
            print(f"estimated: {case}, coils {coils}", flush=True)
    (a.out / "coils.json").write_text(json.dumps(rows, indent=1) + "\n", encoding="utf-8")
    table = report(rows, a.craft)
    (a.out / "table.md").write_text(table, encoding="utf-8")
    print(table)


if __name__ == "__main__":
    main()
