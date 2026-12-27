"""Command line entry point."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

app = typer.Typer(no_args_is_help=True, add_completion=False)


@app.callback()
def main() -> None:
    """CubeSat ADCS simulation and learning environment."""


@app.command()
def fetch() -> None:
    """Download the Basilisk support data (about 120 MB, once)."""
    from cubesat_adcs.physics.support_data import prefetch

    for name, path in prefetch().items():
        typer.echo(f"{name:15s} {path}")


@app.command()
def benchmark(
    out: Annotated[Path | None, typer.Option(help="Write results as JSON.")] = None,
    window: Annotated[float, typer.Option(help="Seconds per measurement.")] = 2.0,
    max_procs: Annotated[int | None, typer.Option(help="Worker processes.")] = None,
) -> None:
    """Measure Basilisk throughput on this machine (about a minute)."""
    from cubesat_adcs.evaluation.throughput import run

    run(window=window, max_procs=max_procs, out=out)
