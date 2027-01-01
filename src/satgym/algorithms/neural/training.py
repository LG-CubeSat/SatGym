"""Train the learned filter and the learned star tracker, with TensorBoard logs."""

from __future__ import annotations

import math
import time
from collections.abc import Callable
from pathlib import Path

import torch
from torch import Tensor

from satgym import frames as F
from satgym.algorithms.design import Design, Mission
from satgym.algorithms.neural.fusion import Evidence, FrontEnd, FusionNet
from satgym.algorithms.neural.spiking_tracker import SpikingStarNet, StarImages
from satgym.algorithms.neural.tracker import StarNet, StarPatterns, nearest_rotation
from satgym.config import ScenarioTemplate
from satgym.simulation import Simulation


def default_device() -> str:
    return "cuda" if torch.cuda.is_available() else "cpu"


def save_model(path: str | Path, model: torch.nn.Module, half: bool = False, **about) -> None:
    """Save weights and settings. ``half`` stores 16-bit weights, which load as 32-bit ones."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    state = {k: v.cpu() for k, v in model.state_dict().items()}
    if half:
        state = {k: v.half() if v.is_floating_point() else v for k, v in state.items()}
    torch.save({"settings": model.settings, "state": state, "about": about}, path)


def load_fusion(path: str | Path, device="cpu") -> FusionNet:
    saved = torch.load(path, map_location=device, weights_only=True)
    net = FusionNet(**saved["settings"]).to(device)
    net.load_state_dict(saved["state"])
    return net.eval()


def collect(
    template: ScenarioTemplate,
    seeds,
    seconds: float,
    controller: Callable | None = None,
    workers: int | None = None,
    device: str = "cpu",
) -> tuple[Evidence, Tensor]:
    """Fly spacecraft and keep the evidence [craft, step, ...] with the true attitude.

    On ``device="cuda"`` the physics runs there too, which suits hundreds of flights at a time.
    """
    crew = [template.sample(s) for s in seeds]
    rows, truth, command = [], [], None
    physics = "basilisk" if device == "cpu" else "gpu"
    with Simulation(crew, workers, device, physics=physics) as sim:
        mission = Mission.from_scenarios(crew)
        front = FrontEnd(Design.from_template(template), mission, device)
        law = controller(crew, device=device) if controller else None
        for _ in range(round(seconds / sim.dt)):
            obs = sim.observation
            e = front(obs, command)
            rows.append(e.map(lambda t: t.float() if t.is_floating_point() else t))
            truth.append(sim.truth.q_BN[-1].float())
            command = law(obs) if law else None
            sim.step(command)
    keys = Evidence.__dataclass_fields__
    return (
        Evidence(**{k: torch.stack([getattr(r, k) for r in rows], 1) for k in keys}),
        torch.stack(truth, 1),
    )


def blank_evidence(n: int, directions: int, device="cpu") -> Evidence:
    """Evidence of the right shape, for timing and export."""
    k, yes = directions, torch.ones(n, dtype=torch.bool, device=device)
    unit = torch.zeros(n, k, 3, device=device)
    unit[..., 2] = 1
    q = torch.zeros(n, 4, device=device)
    q[:, 0] = 1
    many = yes[:, None].expand(n, k).clone()
    same = torch.zeros(n, k + 2, dtype=torch.bool, device=device)
    e = Evidence(unit[:, 0] * 0.01, yes, unit, unit, many, q, yes, q, yes, same)
    return e.map(torch.clone)  # an ONNX export would merge inputs that share a tensor


def fusion_loss(q: Tensor, log_sigma: Tensor, started: Tensor, truth: Tensor) -> tuple:
    """Log of the error, and how well sigma describes it."""
    error = F.to_rotvec(F.mul(F.conj(q), truth))
    angle = error.square().sum(-1).add(1e-12).sqrt()
    # The logarithm rewards precision, and the second term keeps large errors from being ignored.
    fit = torch.log(angle + 1e-4) + 10 * angle
    # Tails are heavier than a normal distribution when sensors fail, so use Student's t.
    z = error.detach() / log_sigma.exp()
    honest = (log_sigma + 2.5 * torch.log1p(z.square() / 4)).sum(-1)
    w = started.to(q.dtype)
    return ((fit + 0.3 * honest) * w).sum() / w.sum().clamp_min(1), angle


def run_fusion(net: FusionNet, e: Evidence, state, steps: slice):
    out = []
    for t in range(steps.start, steps.stop):
        q, _, log_sigma, started, state = net(e.map(lambda x, t=t: x[:, t]), state)
        out.append((q, log_sigma, started))
    q, log_sigma, started = (torch.stack(x, 1) for x in zip(*out, strict=True))
    return q, log_sigma, started, state


def train_fusion(
    data: tuple[Evidence, Tensor],
    check: tuple[Evidence, Tensor],
    dt: float,
    cell: str = "gru",
    width: int = 96,
    minutes: float = 5,
    batch: int = 1024,
    window: int = 50,
    flight: int = 400,
    rate: float = 2e-3,
    logs: str | Path | None = None,
    device: str | None = None,
    seed: int = 0,
    say: Callable[[str], None] = print,
    steps: int | None = None,
) -> FusionNet:
    """Train on stretches of ``flight`` steps, cutting gradients every ``window`` steps.

    Each stretch begins at a random moment with an empty state, so the network learns to start
    under any conditions. A GPU takes as long for 100 spacecraft as for 1000: use many.

    ``steps`` replaces ``minutes`` by a number of updates, the same on a fast and a slow computer.
    The result has ``history``: minutes, median and 95% error in degrees of every check.
    """
    device = device or default_device()
    torch.manual_seed(seed)
    evidence, truth = data[0].map(lambda t: t.to(device)), data[1].to(device)
    held = check[0].map(lambda t: t.to(device)), check[1].to(device)
    net = FusionNet(evidence.body.shape[2], dt, cell, width).to(device)
    optimizer = torch.optim.AdamW(net.parameters(), rate, weight_decay=1e-4)
    writer, net.history = _writer(logs), []
    n, length = truth.shape[:2]
    start, step, best, best_state = time.perf_counter(), 0, float("inf"), None
    flight, passes = min(flight, length), 0

    def progress() -> float:
        return step / steps if steps else (time.perf_counter() - start) / 60 / minutes

    while progress() < 1:
        order = torch.randperm(n, device=device)
        for who in order.split(batch):
            state = net.start(len(who), device)
            first = torch.randint(0, length - flight + 1, (len(who), 1), device=device)
            at = first + torch.arange(flight, device=device)
            part = evidence.map(lambda t, w=who[:, None], at=at: t[w, at])
            goal = truth[who[:, None], at]
            for t in range(0, flight - window + 1, window):
                done = min(1.0, progress())
                for group in optimizer.param_groups:
                    group["lr"] = rate * min(1, step / 100) * (1 - 0.98 * done)
                q, log_sigma, started, state = run_fusion(net, part, state, slice(t, t + window))
                loss, _ = fusion_loss(q, log_sigma, started, goal[:, t : t + window])
                if hasattr(net.cell, "habit"):
                    loss = loss + net.cell.habit()
                optimizer.zero_grad()
                loss.backward()
                norm = torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0)
                if torch.isfinite(norm):
                    optimizer.step()
                state = tuple(x.detach() for x in state)
                step += 1
                if writer and step % 10 == 0:
                    writer.add_scalar("train/loss", loss.item(), step)
        passes += 1
        if passes % 5 and best < float("inf"):
            continue
        result = check_fusion(net, held)
        score = result["log_error"]
        if score < best:
            best, best_state = score, {k: v.clone() for k, v in net.state_dict().items()}
        if writer:
            for k, v in result.items():
                writer.add_scalar(f"check/{k}", v, step)
        gone = (time.perf_counter() - start) / 60
        net.history.append([round(gone, 3), result["median"], result["p95"]])
        say(f"{cell} {gone:4.1f} min  " + "  ".join(f"{k} {v:.3f}" for k, v in result.items()))
    if check_fusion(net, held)["log_error"] > best:
        net.load_state_dict(best_state)
    if writer:
        writer.close()
    return net.eval()


@torch.no_grad()
def check_fusion(net: FusionNet, data: tuple[Evidence, Tensor]) -> dict[str, float]:
    """Errors in degrees over the second half of flights kept out of training."""
    evidence, truth = data
    n, length = truth.shape[:2]
    state = net.start(n, truth.device)
    q, log_sigma, started, _ = run_fusion(net, evidence, state, slice(0, length))
    late = slice(length // 2, length)
    error = F.to_rotvec(F.mul(F.conj(q), truth))[:, late]
    ok = started[:, late]
    angle = torch.rad2deg(error.norm(dim=-1))[ok]
    inside = ((error / log_sigma.exp()[:, late]).abs() < 3)[ok].float().mean()
    return {
        "log_error": torch.log(angle + 1e-3).mean().item(),
        "median": angle.median().item(),
        "p95": torch.quantile(angle[:: max(1, len(angle) // 10**6)], 0.95).item(),
        "in_3_sigma": inside.item(),
    }


def _writer(logs):
    if logs is None:
        return None
    from torch.utils.tensorboard import SummaryWriter

    return SummaryWriter(str(logs))


def load_tracker(path: str | Path, device="cpu") -> StarNet | SpikingStarNet:
    saved = torch.load(path, map_location=device, weights_only=True)
    kind = SpikingStarNet if "most" in saved["settings"] else StarNet
    net = kind(**saved["settings"]).to(device)
    net.load_state_dict(saved["state"])
    return net.eval()


def lost_share(image: Tensor, black: float, hidden: Tensor) -> Tensor:
    """The part of each raw image [B, H, W] that the Earth, Moon or Sun hides or outshines, from
    0 to 1. ``hidden`` is the part they hide, see :meth:`Renderer.hidden_share`.

    For the light, it compares the median of 16 x 16 tiles with the black level, which noise does
    not change.
    """
    tiles = image.float().unfold(1, 16, 16).unfold(2, 16, 16).flatten(3)
    bright = (tiles.median(-1).values > black + 100).flatten(1).float().mean(-1)
    return torch.maximum(bright, hidden.float())


def is_flooded(image: Tensor, black: float, hidden: Tensor) -> Tensor:
    """Whether more than a fifth of each raw image is lost, see :func:`lost_share`."""
    return lost_share(image, black, hidden) > 0.2


def tracker_loss(m: Tensor, log_sigma: Tensor, q: Tensor) -> tuple[Tensor, Tensor]:
    C = F.to_dcm(q.float())
    error = F.to_rotvec(F.mul(F.conj(F.from_dcm(nearest_rotation(m))), q.float()))
    z = error.detach() / log_sigma.float().exp()
    honest = (log_sigma.float() + 2.5 * torch.log1p(z.square() / 4)).sum(-1).mean()
    # The matrix itself is compared, which gives useful slopes even when far off.
    distance = (m.float() - C).square().sum((-1, -2))
    return (distance + 1e-6).sqrt().mean() + 0.05 * honest, error.norm(dim=-1)


def guess_loss(net: SpikingStarNet, log_sigma: Tensor, m: Tensor, q: Tensor) -> tuple:
    """Like :func:`tracker_loss`, for several guesses: the closest one learns to be closer, and
    the scores learn which one it was."""
    whole, error = tracker_loss(m, log_sigma, q)
    if net.guesses == 1:
        return whole, error
    away = net.every.float() - F.to_dcm(q.float())[:, None]
    away = (away.square().sum((-1, -2)) + 1e-6).sqrt()
    single = (m.float() - F.to_dcm(q.float())).square().sum((-1, -2)).add(1e-6).sqrt().mean()
    likely = torch.log_softmax(net.score.float(), -1) - away / 0.3
    return whole - single - 0.3 * torch.logsumexp(likely, -1).mean(), error


def train_tracker(
    frames,
    held,
    minutes: float = 20,
    polish: float = 0.3,
    batch: int = 768,
    size: int = 96,
    rate: float = 6e-4,
    logs: str | Path | None = None,
    seed: int = 0,
    say: Callable[[str], None] = print,
    begin: StarNet | SpikingStarNet | None = None,
    spiking: bool = False,
    guesses: int = 8,
    keep: str | Path | None = None,
) -> StarNet | SpikingStarNet:
    """Learn the sky from made-up star patterns, then polish on rendered images.

    ``frames`` and ``held`` are :class:`FrameDataset`, best with ``reorient=True`` so that a few
    recordings cover the whole sky. ``polish`` is the share of time spent on rendered images.

    Shown the whole sky at once, the network learns nothing. It starts with a small range of
    attitudes, and the range grows whenever it does well. ``begin`` continues with a trained one.
    ``keep`` is a file for a copy of the network every few minutes.
    ``spiking`` trains the small network of integrate-and-fire neurons instead.
    """
    device = frames.device
    torch.manual_seed(seed)
    camera = frames.model.configs[0]
    noise = (camera.read_noise_e**2 + 10 * camera.gain) ** 0.5 / camera.gain + 0.3
    width, height = camera.resolution
    black = float(camera.black_level_dn)
    if begin is None:
        begin = (
            SpikingStarNet(black, guesses=guesses)
            if spiking
            else StarNet(black, noise, height, width, size)
        )
        within = 0.1  # rad
    else:
        spiking, within = isinstance(begin, SpikingStarNet), math.pi
    net = begin.to(device).train()
    if spiking:
        patterns = StarImages(frames.model.configs, device, net.side)
    else:
        patterns = StarPatterns(frames.model.configs, device)
    net.history = []  # minutes, median and 95% error in degrees
    optimizer = torch.optim.AdamW(net.parameters(), rate, weight_decay=0.01, fused=True)
    writer, start, step, seen, epoch = _writer(logs), time.perf_counter(), 0, 0, 0
    recent: list[Tensor] = []
    whole = 0.0 if within == math.pi else None  # when it had learned the whole clean sky
    rendered = iter(())
    while (done := (time.perf_counter() - start) / 60 / minutes) < 1:
        first = 1 - polish
        polishing = done >= first
        if polishing:
            now, top = (done - first) / polish, 0.3 * rate
            if spiking:
                net.fix_thresholds()
            item = next(rendered, None)
            if item is None:
                frames.set_epoch(epoch)
                rendered = iter(frames.loader(batch // 6, seed=seed + epoch))
                epoch += 1
                item = next(rendered)
            with torch.no_grad():
                x, q = net.prepare(item["inputs"]["image"]), item["targets"]["q_SN"]
            # Mixed with made-up ones, which keep the whole sky in memory.
            more, extra = patterns.batch(batch - len(q))
            x, q = torch.cat([x, more]), torch.cat([q.float(), extra])
        else:
            now, top = done / first, rate
            how = {}
            if spiking:
                # First the clean sky. Then the cameras get worse, up to a third of the way.
                how["wear"] = 0.0 if whole is None else min(1.0, (done - whole) / 0.33)
            x, q = patterns.batch(batch, within=within, **how)
        for group in optimizer.param_groups:
            group["lr"] = top * min(1, (step + 1) / 500) * (1 - 0.97 * now)
        with torch.autocast(device.type, torch.bfloat16):
            m, log_sigma = net.solve(x)
        if spiking:
            loss, error = guess_loss(net, log_sigma, m, q)
        else:
            loss, error = tracker_loss(m, log_sigma, q)
        optimizer.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0)
        optimizer.step()
        recent.append(error.detach())
        step, seen = step + 1, seen + len(q)
        growing = step % 20 == 0 and within < math.pi and not polishing
        # Guessing the middle would give an error near 0.8 of the range.
        good = 0.35 if spiking else 0.25
        if growing and torch.cat(recent[-5:]).median().item() < good * min(within, 0.6):
            within = min(within * 1.05, math.pi)
            if within == math.pi:
                whole = done
        if step % 500 == 0:
            angle = torch.rad2deg(torch.cat(recent[-20:])).median().item()
            recent.clear()
            test = check_tracker(net, held, 512)
            net.history.append((done * minutes, test["median"], test["p95"]))
            if writer:
                writer.add_scalar("train/loss", loss.item(), step)
                writer.add_scalar("train/median_deg", angle, step)
                for k, v in test.items():
                    writer.add_scalar(f"check/{k}", v, step)
            if keep and step % 5000 == 0:
                save_model(keep, net, half=False)
            text = "  ".join(f"{k} {v:.3f}" for k, v in test.items())
            reach = f"range {math.degrees(within):.0f}"
            if spiking and not polishing:
                reach += f"  wear {how['wear']:.2f}"
            say(f"{done * minutes:5.1f} min  {seen:,} skies  {reach}  train {angle:.3f}  {text}")
    if writer:
        writer.close()
    return net.eval()


@torch.no_grad()
def check_tracker(net, held, count: int = 1024, batch: int = 256) -> dict[str, float]:
    """Errors in degrees on spacecraft and cameras kept out of training.

    Frames flooded by the Earth or the Sun show too few stars for any method, so they are only
    counted. ``flooded`` is their share.
    """
    net.eval()
    errors, floods, camera = [], [], held.model.configs[0]
    black = float(camera.black_level_dn)
    pick = torch.linspace(0, len(held) - 1, count).long().numpy()
    for k in range(0, count, batch):
        item = held.batch(pick[k : k + batch])
        image = item["inputs"]["image"]
        # Spikes are counted as on the chip, where every number is exact.
        half = held.device.type == "cuda" and isinstance(net, StarNet)
        with torch.autocast(held.device.type, torch.bfloat16, enabled=half):
            m, s = net.solve(net.prepare(image))
        floods.append(is_flooded(image, black, item["targets"]["hidden_share"]))
        errors.append(tracker_loss(m, s, item["targets"]["q_SN"])[1])
    net.train()
    flooded = torch.cat(floods)
    angle = torch.rad2deg(torch.cat(errors))[~flooded]
    return {
        "flooded": flooded.float().mean().item(),
        "median": angle.median().item(),
        "p95": angle.quantile(0.95).item(),
        "under_1_deg": (angle < 1).float().mean().item(),
    }


# ------------------------------------------------------------------ from nothing to weights

SHARD, GPU_SHARD = 256, 2048  # flights recorded at a time


FLIGHTS = {"include": "preset:train_fusion"}


def record_flights(
    count: int, folder: Path, workers: int, say=print, device: str = "cpu", only: int | None = None
) -> tuple[Evidence, Tensor]:
    """Fly the ``train_fusion`` preset, half of the time with B-dot running, or load from disk.

    With ``device="cuda"`` the GPU flies 2048 at a time. ``only`` makes one part, so that several
    processes can share the work.
    """
    from satgym.algorithms.control import BDot

    template = ScenarioTemplate(FLIGHTS)
    folder.mkdir(parents=True, exist_ok=True)
    name, size, seed = ("flights", SHARD, 100_000)
    if device != "cpu":
        name, size, seed = ("gpu_flights", GPU_SHARD, 200_000)
    parts = []
    for k in range(max(1, count // size)) if only is None else [only]:
        path = folder / f"{name}_{k}.pt"
        if not path.exists():
            first = seed + size * k
            law = BDot if k % 2 else None
            e, q = collect(template, range(first, first + size), 60, law, workers, device)
            torch.save([vars(e.map(lambda t: t.cpu())), q.cpu()], path)
            say(f"recorded part {k + 1}: {size} flights")
        parts.append(torch.load(path, weights_only=True))
    keys = Evidence.__dataclass_fields__
    e = Evidence(**{k: torch.cat([p[0][k] for p in parts]) for k in keys})
    return e, torch.cat([p[1] for p in parts])


def make_filter(
    cell, minutes, flights, data, out, logs, workers=8, say=print, device="cpu", width=96
) -> Path:
    """``device`` is where the flights are recorded. Training uses a GPU if there is one."""
    e, q = record_flights(flights, Path(data), workers, say, device)
    held = torch.arange(len(q)) % (12 if len(q) < 10_000 else 32) == 0
    net = train_fusion(
        (e.map(lambda t: t[~held]), q[~held]),
        (e.map(lambda t: t[held]), q[held]),
        1 / ScenarioTemplate(FLIGHTS).sample(0).timing.control_hz,
        cell,
        width,
        minutes=minutes,
        batch=max(1024, min(4096, len(q) // 4)),
        logs=Path(logs) / f"fusion_{cell}",
        say=say,
    )
    path = Path(out) / f"fusion_{cell}.pt"
    save_model(path, net, minutes=minutes, flights=len(q), history=net.history)
    return path


def _between(low: float, high: float) -> dict:
    return {"dist": "loguniform" if low else "uniform", "low": low, "high": high}


# Cameras from new to badly worn, a different one on every spacecraft.
WORN = {
    "read_noise_e": _between(6, 45),
    "read_noise_spread": _between(0, 0.5),
    "column_noise_e": _between(0, 35),
    "row_noise_e": _between(0, 6),
    "blinking_pixel_fraction": _between(1e-4, 1.5e-2),
    "hot_pixel_fraction": _between(1e-4, 3e-2),
    "radiation_hits_cm2_s": _between(1, 300),
    "defocus_px": _between(0, 2.5),
    "quantum_efficiency": _between(0.15, 0.4),
    "temperature_c": _between(0, 40),
    "vignetting": _between(0, 0.4),
    "false_stars": _between(0, 10),
    "missing_star_fraction": _between(0, 0.15),
}


def _sometimes(low: float, high: float, share: int = 3) -> dict:
    """Nothing on two cameras of three, and otherwise anything from ``low`` to ``high``."""
    return {"dist": "choice", "values": [0] * (share - 1) + [_between(low, high)]}


# The same wear and every other defect that star cameras are known for, see optics/defects.py.
DEFECTIVE = WORN | {
    "vignetting": _between(0, 0.7),
    "prnu": _between(0.003, 0.06),
    "missing_star_fraction": _between(0, 0.3),
    "radiation_hits_cm2_s": _between(1, 2000),
    "dead_pixel_fraction": _between(1e-5, 3e-3),
    "calibration_error_px": _between(0.05, 1.5),
    "stray_light": {
        "at_30_deg": _between(1e-8, 1e-5),
        "decades_per_10_deg": _between(0.6, 1.2),
        "floor": _between(1e-11, 1e-9),
    },
    "ghosts": [
        {"scale": {"dist": "uniform", "low": -1, "high": -0.3}, "radius_px": _between(5, 30), "fraction": _between(1e-6, 1e-4)},
        {"scale": _between(0.2, 0.8), "radius_px": _between(5, 50), "fraction": _between(1e-6, 1e-4)},
    ],
    "limb_glow": _between(0.5, 3),
    "corner_blur_px": _sometimes(0.5, 5),
    "halo_fraction": _sometimes(0.03, 0.5),
    "halo_px": _between(8, 25),
    "dust": _sometimes(0.5, 8),
    "sun_streaks": _sometimes(0.1, 4),
    "readout_s": _sometimes(0.005, 0.1),
    "blooming": _sometimes(0.1, 1),
    "smear": _sometimes(3e-4, 2e-2),
    "charge_trail": _sometimes(0.02, 0.4),
    "afterimage": _sometimes(0.005, 0.2),
    "bad_columns": _sometimes(0.5, 10),
    "band_noise_e": _sometimes(3, 60),
    "corner_glow_e_s": _sometimes(200, 8000),
    "satellite_trails": _sometimes(0.1, 3),
    "flakes": _sometimes(0.1, 3),
}  # fmt: skip


# Turn rates (rad/s) of craft whose stars are streaks: as many above 4 deg/s as below it. Half of
# them follow each law.
SLOW_TURNS = {"dist": "loguniform", "low": 0.001, "high": 0.07}
FAST_TURNS = {"dist": "uniform", "low": 0.07, "high": 0.2}


def worn_cameras(data, workers: int = 8, say=print, kind: str = "worn"):
    """Recorded flights with a different camera on each, made if they are missing. ``kind`` is new,
    worn, defective, or moving: defective cameras on craft that turn up to 11 deg/s, not 1.7."""
    from satgym.data import TrajectoryStore, record

    settings, count, seed, name = {
        "new": ({}, 192, 50_000, "camera"),
        "worn": (WORN, 192, 50_000, "worn_camera"),
        "defective": (DEFECTIVE, 512, 60_000, "defective_camera"),
        "moving": (DEFECTIVE, 512, 60_000, "moving_camera"),
    }[kind]
    folder = Path(data) / name
    if not folder.exists():
        tree = {"include": ["preset:train_3u", "preset:camera_mock"], "faults": []}
        tree["spacecraft"] = {"sensors": {"camera": settings}}
        if kind == "moving":
            turns = [{"dist": "direction", "magnitude": x} for x in (SLOW_TURNS, FAST_TURNS)]
            tree["attitude"] = {"omega_rad_s": {"dist": "choice", "values": turns}}
        record(ScenarioTemplate(tree | {"duration_s": 30}), folder, count, seed, workers=workers)
    return TrajectoryStore(folder)


def make_tracker(minutes, data, out, logs, workers=8, say=print, spiking=False) -> Path:
    from satgym.data import FrameDataset

    store = worn_cameras(data, workers, say, "worn" if spiking else "new")
    frames = FrameDataset(store, "train", reorient=True)
    held = FrameDataset(store, "validation", reorient=True, seed=9)
    name = "star_snn" if spiking else "star_cnn"
    # Its steps are quick on a GPU, so a larger batch costs almost no time.
    how = {"spiking": True, "rate": 3e-3, "batch": 2048, "polish": 0.25} if spiking else {}
    path = Path(out) / f"{name}.pt"
    path.parent.mkdir(parents=True, exist_ok=True)
    how["keep"] = path.with_suffix(".unfinished.pt")
    net = train_tracker(frames, held, minutes, logs=Path(logs) / name, say=say, **how)
    # Half precision would move the thresholds of the spiking one.
    save_model(path, net, half=not spiking, minutes=minutes, history=net.history)
    how["keep"].unlink(missing_ok=True)
    return path
