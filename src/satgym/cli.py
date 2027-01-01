"""Command line entry point."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Annotated

import typer

app = typer.Typer(no_args_is_help=True, add_completion=False)
crafts = typer.Typer(no_args_is_help=True, help="List, inspect and create CubeSats.")
app.add_typer(crafts, name="cubesat")

CubeSatOption = Annotated[
    str | None, typer.Option("--cubesat", help="Fly this CubeSat instead of the scenario's.")
]


def _template(scenario: Path, cubesat: str | None):
    from satgym.config import ScenarioTemplate

    template = ScenarioTemplate.load(scenario)
    if cubesat:
        try:
            template = template.with_cubesat(cubesat)
        except (FileNotFoundError, ValueError) as e:
            raise typer.BadParameter(str(e)) from None
        for part in template.left_out:
            typer.echo(f"left out: {part}")
    return template


def _version(wanted: bool) -> None:
    if wanted:
        from satgym import __version__

        typer.echo(f"satgym {__version__}")
        raise typer.Exit


@app.callback()
def main(
    version: Annotated[
        bool, typer.Option("--version", callback=_version, is_eager=True, help="Show the version.")
    ] = False,
) -> None:
    """SatGym: a CubeSat attitude simulator and learning environment."""


@app.command()
def fetch() -> None:
    """Download the Basilisk support data and the star catalogue (about 130 MB, once)."""
    from satgym.optics.catalog import fetch_catalog
    from satgym.physics.support_data import prefetch

    for name, path in prefetch().items():
        typer.echo(f"{name:15s} {path}")
    typer.echo(f"{'stars':15s} {fetch_catalog()}")


@app.command()
def benchmark(
    out: Annotated[Path | None, typer.Option(help="Write results as JSON.")] = None,
    window: Annotated[float, typer.Option(help="Seconds per measurement.")] = 2.0,
    max_procs: Annotated[int | None, typer.Option(help="Worker processes.")] = None,
) -> None:
    """Measure Basilisk throughput on this machine (about a minute)."""
    from satgym.evaluation.throughput import run

    run(window=window, max_procs=max_procs, out=out)


@app.command()
def scaling(
    out: Annotated[Path, typer.Option(help="Folder for results and plots.")] = Path("runs/scaling"),
    window: Annotated[float, typer.Option(help="Seconds per measurement.")] = 1.0,
    gpu: Annotated[bool, typer.Option(help="Compare physics on the GPU with Basilisk.")] = False,
) -> None:
    """Measure training environments and datasets against batch size (about a minute)."""
    from satgym.evaluation import scaling as s

    (s.compare_physics if gpu else s.run)(out, window)


@app.command()
def validate(
    out: Annotated[Path, typer.Option(help="Folder for the report and plots.")] = Path(
        "runs/validation"
    ),
    only: Annotated[list[str] | None, typer.Option(help="Run just this check. Repeatable.")] = None,
    jobs: Annotated[int, typer.Option(help="Checks to run at the same time.")] = 6,
) -> None:
    """Check the physics and sensors against independent references (one to two minutes)."""
    from satgym.evaluation import validation

    unknown = set(only or []) - set(validation.CHECKS)
    if unknown:
        raise typer.BadParameter(
            f"unknown {sorted(unknown)}; choose from {list(validation.CHECKS)}"
        )
    checks = validation.run(out, only, jobs)
    failed = sum(not c.passed for c in checks)
    typer.echo(f"{len(checks) - failed} of {len(checks)} passed. Report: {out / 'report.md'}")
    raise typer.Exit(1 if failed else 0)


@app.command()
def simulate(
    scenario: Annotated[Path, typer.Argument(help="Scenario YAML file.", exists=True)],
    seed: Annotated[int, typer.Option(help="First seed. Each spacecraft adds one.")] = 0,
    count: Annotated[int, typer.Option(help="Number of spacecraft.", min=1)] = 1,
    controller: Annotated[
        str, typer.Option(help="none, bdot, ppo, or point at the sun or nadir.")
    ] = "none",
    estimator: Annotated[str, typer.Option(help="Attitude filter for sun and nadir.")] = "mekf",
    duration: Annotated[
        float | None, typer.Option(help="Seconds. Default: the scenario's.")
    ] = None,
    cubesat: CubeSatOption = None,
    log_hz: Annotated[float, typer.Option(help="Rate of the saved truth.")] = 10.0,
    workers: Annotated[int | None, typer.Option(help="Physics processes. 0: none.")] = None,
    device: Annotated[str, typer.Option(help="Where sensors run: cpu or cuda.")] = "cpu",
    physics: Annotated[
        str, typer.Option(help="basilisk, or gpu for large batches with --device cuda.")
    ] = "basilisk",
    out: Annotated[Path | None, typer.Option(help="Output folder.")] = None,
    frames: Annotated[bool, typer.Option(help="Save camera images as 16-bit PNG files.")] = False,
    vizard: Annotated[bool, typer.Option(help="Also save a Vizard file (one craft).")] = False,
) -> None:
    """Run a scenario and save truth and observations in separate files."""
    import json
    import time

    import numpy as np
    import torch

    from satgym.algorithms.control import BDot
    from satgym.simulation import ObservationLog, Simulation
    from satgym.truth import save_truth

    if controller not in ("none", "bdot", "ppo", "sun", "nadir"):
        raise typer.BadParameter("controller must be none, bdot, ppo, sun or nadir")
    if physics not in ("basilisk", "gpu"):
        raise typer.BadParameter("physics must be basilisk or gpu")
    if vizard and physics == "gpu":
        raise typer.BadParameter("--vizard needs --physics basilisk")
    if vizard and count > 1:
        raise typer.BadParameter("--vizard needs --count 1")
    template = _template(scenario, cubesat)
    if duration is not None:
        template = template.override({"duration_s": duration})
    scenarios = [template.sample(seed + i) for i in range(count)]
    out = out or Path("runs") / f"{scenarios[0].name}-{seed}"
    out.mkdir(parents=True, exist_ok=True)

    torch.set_num_threads(1)  # idle torch threads would compete with the physics processes
    law = BDot(scenarios, device=device) if controller == "bdot" else None
    if controller == "ppo":
        from satgym.algorithms.library import models_dir
        from satgym.rl.detumble import SHIPPED, LearnedDetumble

        try:
            law = LearnedDetumble(scenarios, models_dir() / SHIPPED.name, device)
        except (FileNotFoundError, ValueError) as e:
            raise typer.BadParameter(str(e)) from None
    if controller in ("sun", "nadir"):
        from satgym.algorithms.control import Autopilot, Pointing, Target
        from satgym.algorithms.design import Design, Mission
        from satgym.algorithms.library import estimators

        if device != "cpu":
            raise typer.BadParameter("sun and nadir need --device cpu")
        design = Design.from_template(template)
        known = estimators(design)
        if estimator not in known:
            raise typer.BadParameter(f"choose an estimator from {', '.join(known)}")
        watch = known[estimator](design, Mission.from_scenarios(scenarios))
        law = Autopilot(watch, Pointing(design, Target(controller)))
    log = ObservationLog(law, out / "frames" if frames else None)
    start = time.perf_counter()
    viz_file = str(out / "vizard.bin") if vizard else None
    with Simulation(scenarios, workers, device, viz_file, physics=physics) as sim:
        truth, faults = sim.run(log, log_hz=log_hz), sim.fault_log
    took = time.perf_counter() - start
    save_truth(out / "truth.npz", truth, scenarios)
    log.save(out / "observations.npz")
    (out / "faults.json").write_text(json.dumps(faults, indent=1) + "\n", encoding="utf-8")

    rate = torch.rad2deg(truth.omega_B.norm(dim=-1)).cpu().numpy()
    seconds = float(truth.time[-1, 0])
    typer.echo(f"{count} spacecraft for {seconds:g} s in {took:.1f} s")
    typer.echo(f"body rate  start {_spread(rate[0])} deg/s, end {_spread(rate[-1])} deg/s")
    typer.echo(f"mean power {_spread(np.asarray(truth.power.mean(0).cpu()))} W")
    if faults:
        typer.echo(f"{len(faults)} fault events, listed in faults.json")
    typer.echo(f"saved to {out}")


def _spread(x) -> str:
    return f"{x[0]:.3g}" if len(x) == 1 else f"{x.min():.3g} to {x.max():.3g}"


@app.command()
def record(
    scenario: Annotated[Path, typer.Argument(help="Scenario YAML file.", exists=True)],
    out: Annotated[Path, typer.Option(help="New folder for the recording.")],
    count: Annotated[int, typer.Option(help="Number of trajectories.", min=1)] = 100,
    seed: Annotated[int, typer.Option(help="First seed. Each trajectory adds one.")] = 0,
    duration: Annotated[float | None, typer.Option(help="Seconds per trajectory.")] = None,
    controller: Annotated[str, typer.Option(help="none or bdot.")] = "none",
    cubesat: CubeSatOption = None,
    workers: Annotated[int | None, typer.Option(help="Physics processes. 0: none.")] = None,
) -> None:
    """Record trajectories and sensor data for training, split by trajectory."""
    import torch

    from satgym.algorithms.control import BDot
    from satgym.data import record as run

    if controller not in ("none", "bdot"):
        raise typer.BadParameter("controller must be none or bdot")
    torch.set_num_threads(1)
    template, law = _template(scenario, cubesat), BDot if controller == "bdot" else None
    try:
        store = run(
            template,
            out,
            count,
            seed,
            duration,
            law,
            workers=workers,
            progress=lambda done: typer.echo(f"{done} of {count} trajectories"),
        )
    except (ValueError, FileExistsError) as e:
        raise typer.BadParameter(str(e)) from None
    size = sum(p.stat().st_size for p in out.rglob("*") if p.is_file()) / 1e6
    parts = ", ".join(f"{k} {len(v)}" for k, v in store.about["splits"].items())
    typer.echo(f"saved to {out} ({size:,.0f} MB): {parts}; {len(store.faults)} fault events")


@app.command()
def export(
    recording: Annotated[Path, typer.Argument(help="Folder made by record.", exists=True)],
    out: Annotated[Path, typer.Option(help="New folder for the images.")],
    split: Annotated[str, typer.Option(help="train, validation, test or all.")] = "test",
    count: Annotated[int | None, typer.Option(help="How many images. Default: every one.")] = None,
    device: Annotated[str | None, typer.Option(help="cpu or cuda. Default: cuda if any.")] = None,
) -> None:
    """Render the star camera images of a recording as 16-bit PNG files with labels."""
    from satgym.data import FrameDataset, TrajectoryStore, export_frames

    try:
        frames = FrameDataset(TrajectoryStore(recording), split, device=device)
        n = export_frames(frames, out, count)
    except (ValueError, FileExistsError) as e:
        raise typer.BadParameter(str(e)) from None
    typer.echo(f"{n} images and labels.csv saved to {out}")


@app.command()
def train(
    what: Annotated[
        str,
        typer.Argument(
            help="filter, tracker, picker, namer, estimator, everything, chips or detumble."
        ),
    ],
    cell: Annotated[
        str,
        typer.Option(help="Memory of the filter or estimator: mlp, gru, transformer, spiking, if."),
    ] = "gru",
    minutes: Annotated[float, typer.Option(help="Training time.")] = 10,
    flights: Annotated[int, typer.Option(help="Flights to record for training.")] = 2048,
    data: Annotated[Path, typer.Option(help="Recorded flights, reused if present.")] = Path(
        "runs/training"
    ),
    out: Annotated[Path, typer.Option(help="Folder for the weights.")] = Path("runs/models"),
    logs: Annotated[Path, typer.Option(help="Folder for TensorBoard.")] = Path("runs/tensorboard"),
    memory: Annotated[float, typer.Option(help="Share of the GPU's memory to use at most.")] = 0.4,
    workers: Annotated[int, typer.Option(help="Physics processes while recording.")] = 8,
    gpu: Annotated[
        bool | None,
        typer.Option(
            help="Fly on the GPU. Default: detumble if there is one, filter from 4096 flights."
        ),
    ] = None,
    width: Annotated[int, typer.Option(help="filter: neurons in each layer.")] = 96,
    spiking: Annotated[
        bool, typer.Option("--spiking", help="tracker: the small spiking one for an AKD1500.")
    ] = False,
    seed: Annotated[int, typer.Option(help="detumble on the GPU: random seed.")] = 0,
    moving: Annotated[
        bool,
        typer.Option(
            "--moving", help="picker, namer, chips: stars drawn out by turns of 11 deg/s."
        ),
    ] = False,
    stars_only: Annotated[
        bool,
        typer.Option("--stars-only", help="chips: stop before the estimators."),
    ] = False,
    usual_finder: Annotated[
        bool,
        typer.Option(
            "--usual-finder",
            help="chips: try the usual star finder where the picker's spots give no answer.",
        ),
    ] = False,
    begin: Annotated[
        Path | None, typer.Option(help="everything: folder of star networks to go on from.")
    ] = None,
) -> None:
    """Train an attitude filter, a star tracker, or a detumble policy with PPO.

    The best star tracker has two spiking networks: picker finds the stars in the image, and namer
    recognises them. Train the picker first.

    "estimator" is the full spiking estimator that survives failing sensors, on flights recorded
    with the star networks in --out. "everything" trains all three, one after the other, in about
    four hours. It goes on where it stopped. "chips" trains the small star namers and estimators
    for one or two BrainChip AKD1500s, each estimator on flights with its own star tracker.

    Set SATGYM_MODELS to the --out folder to try the result.
    """
    import torch

    known = ("filter", "tracker", "picker", "namer", "estimator", "everything", "chips", "detumble")
    if what not in known:
        raise typer.BadParameter(f"train one of {', '.join(known)}")
    if what == "everything":
        from satgym.algorithms.neural.pipeline import train_everything

        train_everything(out, data, logs, begin, say=typer.echo)
        return
    if what == "chips":
        from satgym.algorithms.neural.pipeline import train_chips

        if torch.cuda.is_available():
            torch.cuda.set_per_process_memory_fraction(max(memory, 0.6))
        train_chips(
            out,
            data,
            logs,
            say=typer.echo,
            moving=moving,
            stars_only=stars_only,
            usual_finder=usual_finder,
        )
        return
    if what == "detumble":
        if gpu if gpu is not None else torch.cuda.is_available():
            from satgym.rl import gpu_ppo

            path = out / "ppo_detumble.pt"
            gpu_ppo.train(path, minutes=minutes, seed=seed, logs=logs, say=typer.echo)
            typer.echo(f"saved {path}")
            return
        from satgym.rl import train_detumble

        torch.set_num_threads(4)
        path = train_detumble(
            out / "ppo_detumble.pt", minutes=minutes, workers=workers, logs=logs, say=typer.echo
        )
        typer.echo(f"saved {path}")
        return

    from satgym.algorithms.neural import training

    if torch.cuda.is_available():
        torch.cuda.set_per_process_memory_fraction(memory)
    if what == "filter":
        many = flights >= 2 * training.GPU_SHARD and torch.cuda.is_available()
        fly = "cuda" if (many if gpu is None else gpu) else "cpu"
        path = training.make_filter(
            cell, minutes, flights, data, out, logs, workers, typer.echo, fly, width
        )
    elif what in ("picker", "namer"):
        from satgym.algorithms.neural import star_training

        make = star_training.make_picker if what == "picker" else star_training.make_namer
        cameras = "moving" if moving else "defective"
        path = make(minutes, data, out, logs, workers, typer.echo, cameras=cameras)
    elif what == "estimator":
        from satgym.algorithms.neural.robust_training import make_estimator

        path = make_estimator(cell, minutes, 6, data, out, logs, typer.echo, width)
    else:
        path = training.make_tracker(minutes, data, out, logs, workers, typer.echo, spiking)
    typer.echo(f"saved {path}")


@app.command()
def bench(
    out: Annotated[Path, typer.Option(help="Folder for the tables.")] = Path("runs/bench"),
    task: Annotated[list[str] | None, typer.Option(help="Only this task. Repeatable.")] = None,
    level: Annotated[list[str] | None, typer.Option(help="Only this level. Repeatable.")] = None,
    spacecraft: Annotated[int, typer.Option(help="Spacecraft per estimator case.")] = 32,
    images: Annotated[int, typer.Option(help="Images per star tracker case.")] = 256,
    jobs: Annotated[int, typer.Option(help="Cases to run at the same time.")] = 8,
    cost: Annotated[bool, typer.Option(help="Also measure speed, size and energy.")] = True,
) -> None:
    """Run every task, level and method, and write the benchmark tables."""
    from satgym.evaluation import bench as b

    for given, known in ((task, b.TASKS), (level, b.LEVELS)):
        if unknown := set(given or []) - set(known):
            raise typer.BadParameter(f"unknown {sorted(unknown)}; choose from {list(known)}")
    data = b.run(out, task, level, spacecraft, images, jobs, cost, typer.echo)
    typer.echo(f"tables: {out / 'report.md'}")
    if data["crashed"]:
        raise typer.Exit(1)


@app.command()
def detumble(
    out: Annotated[Path, typer.Option(help="Folder for the results.")] = Path("runs/detumble"),
    cubesat: Annotated[list[str] | None, typer.Option(help="CubeSat. Repeatable.")] = None,
    count: Annotated[int, typer.Option(help="Flights per case.")] = 32,
    seconds: Annotated[float, typer.Option(help="Longest flight.")] = 5000,
    weights: Annotated[Path | None, typer.Option(help="A policy made by train detumble.")] = None,
    device: Annotated[
        str, typer.Option(help="cpu: Basilisk. cuda: all on the GPU, for many flights.")
    ] = "cpu",
) -> None:
    """Compare the learned detumble policy with B-dot on the same flights."""
    from satgym.rl import compare
    from satgym.rl.detumble import SHIPPED

    craft = tuple(cubesat or ["demo"])
    compare.run(
        out,
        craft,
        seconds=seconds,
        count=count,
        weights=weights or SHIPPED,
        say=typer.echo,
        device=device,
    )
    typer.echo(f"saved {out / 'detumble.json'}")


@app.command()
def onnx(
    weights: Annotated[Path, typer.Argument(help="A .pt file made by train.", exists=True)],
    out: Annotated[Path | None, typer.Option(help="Default: next to the weights.")] = None,
) -> None:
    """Convert trained weights to ONNX."""
    from satgym.algorithms.neural.export import export

    typer.echo(f"saved {export(weights, out or weights.with_suffix('.onnx'))}")


def _show(craft) -> None:
    typer.echo(f"{craft.name}: {craft.about}" if craft.about else craft.name)
    for path, value in craft.values.items():
        if isinstance(value, bool):
            value = "yes" if value else "no"
        elif isinstance(value, list):
            value = ", ".join(f"{x:g}" for x in value)
        why = f"  estimated: {craft.why[path]}" if path in craft.why else ""
        typer.echo(f"  {path:36s} {value!s:20s}{why}")
    for text in craft.warnings:
        typer.echo(f"warning: {text}")


@crafts.command("list")
def cubesat_list() -> None:
    """Every CubeSat that can be flown."""
    from satgym.config import cubesats

    for name in cubesats.cubesats():
        typer.echo(f"{name:20s} {cubesats.read(name).get('about', '')}")


@crafts.command("show")
def cubesat_show(name: str) -> None:
    """All values of a CubeSat, and the reason for each one that is estimated."""
    from satgym.config import cubesats

    try:
        _show(cubesats.load(name))
    except (FileNotFoundError, ValueError) as e:
        raise typer.BadParameter(cubesats.explain(e)) from None


@crafts.command("new")
def cubesat_new(
    name: str,
    set_: Annotated[
        list[str] | None, typer.Option("--set", help="Such as form=6U or coils.power_w=0.5.")
    ] = None,
    replace: Annotated[bool, typer.Option(help="Overwrite one of the same name.")] = False,
) -> None:
    """Create a CubeSat from what is known. The rest is estimated."""
    import yaml

    from satgym.config import cubesats

    try:
        given = {}
        for item in set_ or []:
            path, equals, value = item.partition("=")
            if not equals:
                raise ValueError(f"write {item!r} as name=value")
            given[path] = yaml.safe_load(value)
        path = cubesats.save(name, cubesats.unflatten(given), replace)
        _show(cubesats.load(name))
    except (FileExistsError, ValueError) as e:
        raise typer.BadParameter(cubesats.explain(e)) from None
    typer.echo(f"saved {path}")


def _chip_systems(out: Path) -> list[Path]:
    """Save the star namer and the estimator of each system for AKD1500 chips, with some inputs."""
    import torch

    from satgym.algorithms.library import ESTIMATOR, SYSTEMS, models_dir
    from satgym.algorithms.neural.robust_training import load_estimator
    from satgym.algorithms.neural.star_namer import StarSpots
    from satgym.algorithms.neural.star_training import NAMER, load_namer
    from satgym.config import ScenarioTemplate

    torch.manual_seed(0)
    crew = ScenarioTemplate({"include": ["preset:train_3u", "preset:camera_mock"]}).sample(0)
    made = []
    for system in SYSTEMS:
        folder = models_dir() / system
        if not (folder / ESTIMATOR).exists():
            continue
        namer, estimator = load_namer(folder / NAMER), load_estimator(folder / ESTIMATOR)
        skies = StarSpots(crew.spacecraft.sensors["camera"], namer.names, lenses=16, device="cpu")
        made += [out / f"{system}_star_namer.npz", out / f"{system}_estimator.npz"]
        namer.save_for_chip(made[-2], namer.events(*skies.batch(12)[:3])[:400])
        seen = len(estimator.gain) // len(estimator.grains)
        estimator.save_for_chip(made[-1], torch.randn(400, seen))
    return made


@app.command("akida")
def akida_command(
    out: Annotated[Path, typer.Argument(help="Folder for the files.")] = Path("runs/akida"),
    weights: Annotated[
        Path | None, typer.Option(help="Made by train picker, or train tracker --spiking.")
    ] = None,
) -> None:
    """Prepare the spiking star networks for a BrainChip AKD1500 and compare every spike.

    Needs pip install -e .[akida], but no chip.
    """
    import torch

    from satgym.algorithms.library import models_dir
    from satgym.algorithms.neural.star_training import load_picker
    from satgym.algorithms.neural.training import load_tracker
    from satgym.evaluation.star_snn import test_images

    out.mkdir(parents=True, exist_ok=True)
    image = test_images(32)[0]
    files = [weights] if weights else [models_dir() / f for f in ("star_picker.pt", "star_snn.pt")]
    made = []
    for file in files:
        picker = "guesses" not in torch.load(file, weights_only=True)["settings"]
        net = load_picker(file) if picker else load_tracker(file)
        made.append(out / ("star_picker.npz" if picker else "star_snn.npz"))
        with torch.no_grad():
            x = net.prepare(image[::4])[0] if picker else net.prepare(image)
            net.save_for_chip(made[-1], x)
    if not weights:
        made += _chip_systems(out)
    # Its own process, because Akida and PyTorch cannot share one on Windows.
    script = Path(__file__).parents[2] / "deploy" / "akd1500.py"
    if not script.exists():
        raise typer.BadParameter("deploy/akd1500.py is missing; run this from a copy of the repo")
    for path in made:
        typer.echo(path.stem)
        done = subprocess.run([sys.executable, script, "build", path], check=False)
        if done.returncode:
            raise typer.Exit(done.returncode)


@app.command("flight-software")
def flight_software(
    scenario: Annotated[Path, typer.Argument(help="Scenario YAML file.", exists=True)],
    source: Annotated[
        Path | None, typer.Option(help="Root of LG's flight software, to compile and call.")
    ] = None,
    connect: Annotated[
        str | None, typer.Option(help="Or host:port of flight software that is running.")
    ] = None,
    cubesat: Annotated[str, typer.Option(help="The CubeSat to fly.")] = "lg_3u",
    fix: Annotated[
        list[str] | None, typer.Option(help="Try a fix on a copy: field-sign. Repeatable.")
    ] = None,
    count: Annotated[int, typer.Option(help="Number of spacecraft.", min=1)] = 1,
    seed: Annotated[int, typer.Option(help="First seed. Each spacecraft adds one.")] = 0,
    duration: Annotated[float | None, typer.Option(help="Seconds.")] = None,
    workers: Annotated[int | None, typer.Option(help="Physics processes. 0: none.")] = None,
    out: Annotated[Path, typer.Option(help="Log file.")] = Path("runs/flight_software/log.json"),
) -> None:
    """Let LG's real flight software fly the simulated spacecraft."""
    import numpy as np
    import torch

    from satgym.flight_software import FIXES, build, fly

    if (source is None) == (connect is None):
        raise typer.BadParameter("give either --source or --connect")
    if unknown := set(fix or []) - set(FIXES):
        raise typer.BadParameter(f"unknown fix {sorted(unknown)}; choose from {list(FIXES)}")
    torch.set_num_threads(1)
    try:
        library = build(source, fixes=fix or []) if source else None
        log = fly(
            _template(scenario, cubesat),
            library,
            connect,
            count,
            seed,
            duration,
            workers=workers,
            out=out,
            progress=typer.echo,
        )
    except (FileNotFoundError, RuntimeError, ValueError, ConnectionError) as e:
        raise typer.BadParameter(str(e)) from None
    typer.echo(f"body rate at the end {_spread(np.asarray(log['rate_deg_s'][-1]))} deg/s")
    typer.echo(f"modes at the end: {', '.join(log['mode'][-1])}")
    typer.echo(f"saved {out}")


@app.command("app")
def app_(
    port: Annotated[int, typer.Option(help="Port on this computer.")] = 8050,
    browser: Annotated[bool, typer.Option(help="Open a browser window.")] = True,
) -> None:
    """Open the app: fly scenarios live in the browser and see the results."""
    from satgym.app.server import serve

    serve(port, browser)


if __name__ == "__main__":
    app()
