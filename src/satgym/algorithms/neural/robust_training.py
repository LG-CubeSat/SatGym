"""Record flights full of sensor faults and train :class:`EstimatorNet` on them.

The faults come from two places. The simulator breaks real sensors, star camera included, and the
spiking star tracker turns those images into attitudes. Then every training batch breaks more: it
removes sensors, interrupts them and makes them lie, differently each time.
"""

from __future__ import annotations

import hashlib
import math
import time
from collections.abc import Callable
from dataclasses import replace
from functools import partial
from pathlib import Path

import torch
from torch import Tensor, nn

from satgym import frames as F
from satgym.algorithms.design import Design, Mission
from satgym.algorithms.neural.estimator import FIELD, EstimatorNet, Hub, Readings
from satgym.algorithms.neural.training import _writer, default_device, fusion_loss, save_model
from satgym.algorithms.neural.trust import TrustNet
from satgym.config import ScenarioTemplate
from satgym.simulation import Simulation

FLIGHTS = {"include": ["preset:train_robust"]}
SHARD, FIRST = 1024, 10_000_000  # flights at a time, and the first seed


def fly(
    template: ScenarioTemplate, seeds, seconds: float, folder: Path, law=None, device=None
) -> tuple[Readings, Tensor, Tensor]:
    """Readings [craft, decision, ...], and the true attitude and rate at each decision. The star
    attitudes come from the spiking networks in ``folder``."""
    from satgym.algorithms.neural.star_training import spiking_star_tracker

    device = device or default_device()
    crew = [template.sample(s) for s in seeds]
    mission = Mission.from_scenarios(crew, device=device)
    trackers = {k: spiking_star_tracker(folder, c, device) for k, c in mission.cameras.items()}
    hub = Hub(Design.from_template(template), mission, device, trackers)
    rows, attitude, rate, command = [], [], [], None
    physics = "basilisk" if device == "cpu" else "gpu"
    with Simulation(crew, device=device, physics=physics) as sim:
        control = law(crew, device=device) if law else None
        for _ in range(round(seconds / sim.dt)):
            e = hub(sim.observation, command)
            if e is not None:
                rows.append(e.map(lambda t: t.float() if t.is_floating_point() else t))
                attitude.append(sim.truth.q_BN[-1].float())
                rate.append(sim.truth.omega_B[-1].float())
            command = control(sim.observation) if control else None
            sim.step(command)
    keys = Readings.__dataclass_fields__
    e = Readings(**{k: torch.stack([getattr(r, k) for r in rows], 1) for k in keys})
    return e, torch.stack(attitude, 1), torch.stack(rate, 1)


def flights_folder(data: Path, models: Path) -> Path:
    """Where the flights are that the star networks in ``models`` took part in. Flights hold the
    star tracker's answers, so each tracker has flights of its own."""
    from satgym.algorithms.neural.star_training import NAMER, PICKER

    mark = hashlib.sha256()
    for name in (PICKER, NAMER):
        mark.update((Path(models) / name).read_bytes())
    return Path(data) / f"robust_{mark.hexdigest()[:12]}"


def record_faulty_flights(
    shards: int,
    data: Path,
    models: Path,
    say=print,
    device=None,
    size=SHARD,
    seconds=60,
    limit=math.inf,
) -> tuple[Readings, Tensor, Tensor]:
    """Flights for training, saved in parts so that an interrupted run goes on where it stopped. On
    every fourth part the coils are at work. No new part begins if it would end after ``limit``
    minutes."""
    from satgym.algorithms.control import BDot

    template, folder, parts = ScenarioTemplate(FLIGHTS), flights_folder(data, models), []
    folder.mkdir(parents=True, exist_ok=True)
    start, longest = time.perf_counter(), 0.0
    for k in range(shards):
        path = folder / f"flights_{k}.pt"
        if not path.exists():
            if parts and (time.perf_counter() - start) / 60 + longest > limit:
                break
            began, first = time.perf_counter(), FIRST + size * k
            law = partial(BDot, magnetometer="mag_a") if k % 4 == 3 else None
            e, q, w = fly(template, range(first, first + size), seconds, models, law, device)
            half = path.with_suffix(".part")
            torch.save([vars(e.map(lambda t: t.cpu())), q.cpu(), w.cpu()], half)
            half.replace(path)
            solved = e.star_ok.float().sum(1).mean().item()
            took = (time.perf_counter() - began) / 60
            longest = max(longest, took)
            say(f"flights {k + 1}/{shards}: {size} in {took:.1f} min, "
                f"{solved:.0f} star attitudes each")  # fmt: skip
        parts.append(torch.load(path, weights_only=True))
    e = {k: torch.cat([p[0][k] for p in parts]) for k in Readings.__dataclass_fields__}
    return Readings(**e), torch.cat([p[1] for p in parts]), torch.cat([p[2] for p in parts])


# What does not leak needs smaller steps to stay stable, and a few constants can take larger ones.
RATES = {"if": 7e-4, "fixed": 1e-2, "one_chip": 4e-4, "two_chips": 1e-4}
POLISH = 0.4, 5e-5  # share of the time, and rate, at the end of the estimator for one chip
# Estimators for AKD1500 chips, as settings of :class:`TrustNet`: one that shares its chip with the
# star tracker, and one with a chip of its own.
CHIPS = {
    "one_chip": {"hidden": 1200},
    "two_chips": {"hidden": 1340, "grains": (5.0, 20.0)},
}
for _shape in CHIPS.values():
    _shape |= {"means": (0.0, 1.0, 8.0), "gate": 16.0, "calm": 0.3}
COLLAPSED = 0.3  # in the mean log error


def _spans(shape, steps: int, chance: float, short: float, long: float, device) -> Tensor:
    """Random stretches of time [*shape, steps] that are on with ``chance``, from ``short`` to
    ``long`` steps."""
    u = torch.rand(3, *shape, 1, device=device)
    length = torch.exp(math.log(short) + (math.log(long) - math.log(short)) * u[0])
    begin = u[1] * (steps + length) - length
    at = torch.arange(steps, device=device)
    return (u[2] < chance) & (at >= begin) & (at < begin + length)


def _sizes(shape, low: float, high: float, device) -> Tensor:
    u = torch.rand(shape, device=device)
    return torch.exp(math.log(low) + (math.log(high) - math.log(low)) * u)


def break_more(e: Readings, kinds: Tensor) -> Readings:
    """New faults on readings [B, T, ...] that were already recorded: sensors that are missing,
    come and go, or lie."""
    b, t, k = e.fresh.shape
    d = e.fresh.device
    # Every flight has its own amount of trouble, and some have none.
    trouble = 1.6 * torch.rand(b, 1, 1, device=d) * (torch.rand(b, 1, 1, device=d) > 0.15)
    gone = torch.rand(b, k + 2, 1, device=d) < 0.15 * trouble
    kind = (kinds == FIELD).to(d)  # now and then all of one kind are missing
    gone[:, :k] |= (torch.rand(b, 1, 1, device=d) < 0.08 * trouble) & kind[:, None]
    gone[:, :k] |= (torch.rand(b, 1, 1, device=d) < 0.08 * trouble) & ~kind[:, None]
    for chance in (0.25, 0.25, 0.15):
        gone = gone | (_spans((b, k + 2), t, 1.0, 3, 300, d) & (
            torch.rand(b, k + 2, 1, device=d) < chance * trouble))  # fmt: skip
    flicker = torch.rand(b, k + 2, t, device=d) < 0.9 * torch.rand(b, k + 2, 1, device=d)
    gone = gone | (flicker & (torch.rand(b, k + 2, 1, device=d) < 0.1 * trouble))

    def lies(count: int, chance: float) -> Tensor:
        some = torch.rand(b, count, 1, device=d) < chance * trouble
        return (some & _spans((b, count), t, 1.0, 5, 400, d)).mT  # [B, T, count]

    def turned(size: Tensor) -> Tensor:
        return F.from_rotvec(F.normalize(torch.randn(*size.shape, 3, device=d)) * size[..., None])

    # Direction sensors that point elsewhere, or shake.
    wrong = turned(_sizes((b, 1, k), 0.01, 1.5, d) * lies(k, 0.15))
    shake = turned(_sizes((b, 1, k), 0.003, 0.5, d) * lies(k, 0.12)
                   * torch.randn(b, t, k, device=d).abs())  # fmt: skip
    body = F.rotate(shake, F.rotate(wrong, e.body))
    stronger = torch.randn(b, 1, k, device=d) * 0.3 * lies(k, 0.1)
    ratio = torch.where((kinds == FIELD).to(d), e.ratio + stronger, e.ratio)
    # Star attitudes that are wrong for a while, or once.
    off = lies(1, 0.12)[..., 0] | (torch.rand(b, t, device=d) < 0.01 * trouble[..., 0])
    star = F.mul(e.star, turned(_sizes((b, 1), 1e-3, 3.0, d) * off))
    # A gyro with a new bias, more noise or another scale.
    bias = F.normalize(torch.randn(b, 1, 3, device=d)) * _sizes((b, 1, 1), 5e-4, 0.1, d)
    noise = _sizes((b, 1), 1e-4, 0.05, d) * lies(1, 0.12)[..., 0]
    scale = 1 + 0.3 * torch.randn(b, 1, 3, device=d) * lies(1, 0.08)
    rate = e.rate * scale + bias * lies(1, 0.2)
    rate = rate + torch.randn_like(rate) * noise[..., None] / math.sqrt(5)
    # Sensors that repeat an old reading.
    stuck, same = lies(k, 0.05), e.repeats.clone()
    first = stuck & ~torch.nn.functional.pad(stuck, (0, 0, 1, 0))[:, :-1]
    at = torch.arange(t, device=d)[None, :, None].expand(b, t, k)
    at = torch.where(stuck, torch.where(first, at, 0).cummax(1).values, at)
    body = body.gather(1, at[..., None].expand(-1, -1, -1, 3))
    same[..., :k] |= stuck & ~first
    # The star tracker is so exact that a network soon believes nothing else. So on many flights it
    # is missing, or out of line: from the start or from some moment on, for a while or for good.
    fate = torch.rand(b, 1, device=d)
    gone[:, k + 1] |= fate < 0.2
    moment = torch.arange(t, device=d) >= t * (1.4 * torch.rand(b, 1, device=d) - 0.4)
    knocked = (fate > 0.65) & torch.where(
        torch.rand(b, 1, device=d) < 0.5, moment, _spans((b,), t, 1.0, 20, 400, d)
    )
    star = F.mul(star, turned(_sizes((b, 1), 5e-3, 0.5, d) * knocked))
    heard = ~gone.mT  # [B, T, K + 2]
    return Readings(
        rate=rate * heard[..., k, None],
        rate_ok=e.rate_ok & heard[..., k],
        jitter=torch.hypot(e.jitter, noise),
        body=body,
        inertial=e.inertial,
        fresh=e.fresh & heard[..., :k],
        age=e.age,
        ratio=ratio,
        star=star,
        star_ok=e.star_ok & heard[..., k + 1],
        star_age=e.star_age,
        star_sigma=e.star_sigma,
        repeats=same & heard,
    )


def run(net: EstimatorNet, e: Readings, state, steps: slice):
    out = []
    for t in range(steps.start, steps.stop):
        *now, state = net(e.map(lambda x, t=t: x[:, t]), state)
        out.append(now)
    q, rate, log_sigma, started = (torch.stack(x, 1) for x in zip(*out, strict=True))
    return q, rate, log_sigma, started, state


def loss_of(q, rate, log_sigma, started, true_q, true_rate) -> Tensor:
    loss, _ = fusion_loss(q, log_sigma, started, true_q)
    miss = (rate - true_rate).square().sum(-1).add(1e-12).sqrt()
    on = started.to(q.dtype)
    return loss + 0.2 * (torch.log(miss + 1e-4) * on).sum() / on.sum().clamp_min(1)


class Window(nn.Module):
    """The loss of a stretch of ``steps`` decisions, and the state after it, from tensors only."""

    def __init__(self, net, steps: int):
        super().__init__()
        self.net, self.steps, self.names = net, steps, list(Readings.__dataclass_fields__)

    def forward(self, goal: Tensor, turn: Tensor, *x: Tensor):
        k = len(self.names)
        e = Readings(**dict(zip(self.names, x[:k], strict=True)))
        *out, state = run(self.net, e, x[k:], slice(0, self.steps))
        loss = loss_of(*out, goal, turn)
        if hasattr(self.net.cell, "habit"):
            loss = loss + self.net.cell.habit()
        return (loss, *(y.detach() for y in state))

    def recorded(self, goal: Tensor, turn: Tensor, e: Readings, state) -> Callable:
        """The same as one program for the graphics card, forwards and backwards. Otherwise most of
        the time goes into launching thousands of small steps. The sizes are fixed from then on."""
        given = tuple(x.detach().clone() for x in (goal, turn, *vars(e).values(), *state))
        return torch.cuda.make_graphed_callables(self, given, allow_unused_input=True)


def star_troubles(e: Readings) -> dict[str, Readings]:
    """Recorded flights whose star tracker is missing, or knocked by 1 to 15 degrees for the middle
    third. The same ones each time."""
    b, t = e.star_ok.shape
    g = torch.Generator().manual_seed(0)
    size = math.radians(1) * 15 ** torch.rand(b, 1, generator=g)
    turn = F.from_rotvec(F.normalize(torch.randn(b, 3, generator=g)) * size).to(e.star)
    during = torch.zeros(t, dtype=torch.bool, device=e.star.device)
    during[t // 3 : 2 * t // 3] = True
    star = torch.where(during[None, :, None], F.mul(e.star, turn[:, None]), e.star)
    none = torch.zeros_like(e.star_ok)
    repeats = e.repeats.clone()
    repeats[..., -1] = False
    return {
        "knocked": replace(e, star=star),
        "no star tracker": replace(e, star_ok=none, repeats=repeats),
    }


@torch.no_grad()
def check(net: EstimatorNet, held) -> dict[str, float]:
    return checks(net, {"": held[0]}, held[1])[""]


@torch.no_grad()
def checks(net, exams: dict[str, Readings], true_q: Tensor) -> dict[str, dict[str, float]]:
    """The same flights in several versions, all in one go."""
    n, length = true_q.shape[:2]
    fields = Readings.__dataclass_fields__
    e = Readings(**{k: torch.cat([getattr(x, k) for x in exams.values()]) for k in fields})
    state = net.start(n * len(exams), true_q.device)
    q, _, log_sigma, started, _ = run(net, e, state, slice(0, length))
    late = slice(length // 3, length)
    parts = zip(exams, *(x[:, late].split(n) for x in (q, log_sigma.exp(), started)), strict=True)
    marks = {}
    for name, estimate, sigma, ok in parts:
        error = F.to_rotvec(F.mul(F.conj(estimate), true_q[:, late]))
        angle = torch.rad2deg(error.norm(dim=-1))[ok]
        some = angle[:: max(1, len(angle) // 10**6)]
        marks[name] = {
            "log_error": torch.log(angle + 1e-3).mean().item(),
            "median": angle.median().item(),
            "within_1": (angle < 1).float().mean().item(),
            "p95": torch.quantile(some, 0.95).item(),
            "in_3_sigma": ((error / sigma).abs() < 3)[ok].float().mean().item(),
        }
    return marks


def train_estimator(
    data,
    held,
    kinds,
    dt: float,
    inertia,
    cell: str = "if",
    width: int = 256,
    minutes: float = 30,
    batch: int = 1024,
    window: int = 50,
    flight: int = 400,
    rate: float | None = None,
    logs=None,
    keep=None,
    device: str | None = None,
    seed: int = 0,
    say: Callable[[str], None] = print,
    begin: EstimatorNet | TrustNet | None = None,
    compare: bool = False,
    net: nn.Module | None = None,
    average: float = 0.0,
) -> EstimatorNet:
    """Learn on stretches of ``flight`` decisions that begin anywhere, with new faults each time.
    ``begin`` is a trained network to go on from, and ``compare`` is for :class:`EstimatorNet`.
    ``net`` is a network to train instead, such as a :class:`TrustNet`. With an ``average`` near one,
    what is tested and kept is the running mean of the weights, which hover around the best ones.

    If the score falls far behind the best one, training goes back to the best weights with half
    the step size. A network of neurons that do not leak does not recover on its own."""
    torch.manual_seed(seed)
    device = device or default_device()
    rate = rate or RATES.get(cell, 2e-3)
    move = lambda x: x.map(lambda t: t.to(device)) if isinstance(x, Readings) else x.to(device)
    e, true_q, true_w = (move(x) for x in data)
    held = [move(x) for x in held]
    kind = torch.tensor(kinds, device=device)
    # The held-out flights get the extra faults too, always the same ones.
    exams = {"recorded": held[0], "broken more": break_more(held[0], kind)}
    exams |= star_troubles(held[0])
    net = net or EstimatorNet(kinds, dt, inertia, cell, width, compare)
    net = net.to(device).train()
    if begin is not None:
        net.go_on_from(begin)
    optimizer = torch.optim.AdamW(net.parameters(), rate, weight_decay=1e-4)
    window_loss = None
    latest, mean = list(net.parameters()), [p.detach().clone() for p in net.parameters()]
    writer, start, step, passes = _writer(logs), time.perf_counter(), 0, 0
    best, best_state, net.history, shown = math.inf, None, [], 0.0
    n, length = true_q.shape[:2]
    flight = min(flight, length)
    done = lambda: min(1.0, (time.perf_counter() - start) / 60 / minutes)
    while done() < 1:
        who = torch.randint(0, n, (min(batch, n),), device=device)[:, None]
        first = torch.randint(0, length - flight + 1, (len(who), 1), device=device)
        at = first + torch.arange(flight, device=device)
        with torch.no_grad():
            part = break_more(e.map(lambda t, w=who, a=at: t[w, a]), kind)
        goal, turn = true_q[who, at], true_w[who, at]
        state = net.start(len(who), device)
        for t in range(0, flight - window + 1, window):
            for group in optimizer.param_groups:
                ease = 0.5 + 0.5 * math.cos(math.pi * done())
                group["lr"] = rate * min(1, (step + 1) / 200) * (ease + 0.01)
            span = slice(t, t + window)
            now = part.map(lambda x, s=span: x[:, s])
            if window_loss is None:
                window_loss = Window(net, window)
                if isinstance(net, TrustNet) and device == "cuda":
                    window_loss = window_loss.recorded(goal[:, span], turn[:, span], now, state)
            loss, *state = window_loss(goal[:, span], turn[:, span], *vars(now).values(), *state)
            optimizer.zero_grad()
            loss.backward()
            norm = torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0)
            if torch.isfinite(norm):
                optimizer.step()
            with torch.no_grad():
                torch._foreach_lerp_(mean, latest, 1 - min(average, step / (step + 10)))
            state = tuple(x.detach().clone() for x in state)
            step += 1
        passes += 1
        if done() * minutes < shown and done() < 1:
            continue
        shown += max(0.5, minutes / 40)
        net.eval()
        with torch.no_grad():
            now = [p.clone() for p in latest]
            torch._foreach_copy_(latest, mean)
        marks = checks(net, exams, held[1])
        net.train()
        score = sum(r["log_error"] for r in marks.values()) / len(marks)
        if score < best:
            best, best_state = score, {k: v.clone() for k, v in net.state_dict().items()}
            if keep:
                save_model(keep, net)
        elif score > best + COLLAPSED or not math.isfinite(score):
            net.load_state_dict(best_state)
            now = [p.detach().clone() for p in latest]
            torch._foreach_copy_(mean, now)
            optimizer.state.clear()
            rate /= 2
            say(f"{cell} {done() * minutes:5.1f} min  back to the best, steps of {rate:.1e}")
        with torch.no_grad():
            torch._foreach_copy_(latest, now)
        if writer:
            for name, r in marks.items():
                for k, v in r.items():
                    writer.add_scalar(f"{name}/{k}", v, step)
        net.history.append([round(done() * minutes, 2), *(r["median"] for r in marks.values())])
        text = "   ".join(
            f"{name}: {r['median']:.3f} p95 {r['p95']:.1f} within 1 {r['within_1']:.0%}"
            f" in 3 sigma {r['in_3_sigma']:.2f}"
            for name, r in marks.items()
        )
        busy = getattr(net.cell, "activity", None)
        text += "" if busy is None else f"   spikes per neuron {float(busy):.2f}"
        say(f"{cell} {done() * minutes:5.1f} min  {passes * len(who):,} flights   {text}")
    net.load_state_dict(best_state)
    if writer:
        writer.close()
    return net.eval()


def load_estimator(path: str | Path, device="cpu") -> EstimatorNet | TrustNet:
    saved = torch.load(path, map_location=device, weights_only=True)
    settings = dict(saved["settings"])
    make = TrustNet if settings.pop("net", "") == "trust" else EstimatorNet
    net = make(**settings).to(device)
    net.load_state_dict(saved["state"])
    return net.eval()


def make_estimator(cell, minutes, shards, data, out, logs, say=print, width=256) -> Path:
    """Train on flights with the star networks in ``out``, or with those that ship with the package.
    ``cell`` can also be one of ``CHIPS``, whose networks are in a folder of its own, and which
    learns from flights with its own star tracker.

    Flights that are in ``data`` for these star networks are used again. If there are none,
    ``shards`` parts are made, and for a chip there are never fewer than that."""
    from satgym.algorithms.library import ESTIMATOR, models_dir
    from satgym.algorithms.neural.star_training import NAMER, PICKER

    out = Path(out)
    stars, shipped = (out / cell, models_dir() / cell) if cell in CHIPS else (out, models_dir())
    if not ((stars / PICKER).exists() and (stars / NAMER).exists()):
        stars = shipped
    ready = len(list(flights_folder(data, stars).glob("flights_*.pt")))
    shards = max(ready, shards) if cell in CHIPS else ready or shards
    every = record_faulty_flights(shards, data, stars, say)
    n = len(every[1])
    keep = torch.arange(n) % 16 == 0
    pick = lambda x, m: x.map(lambda t: t[m]) if isinstance(x, Readings) else x[m]
    design = Design.from_template(ScenarioTemplate(FLIGHTS))
    names = Hub(design, Mission.from_scenarios([ScenarioTemplate(FLIGHTS).sample(0)]), "cpu", {})
    path, more = out / f"estimator_{cell}.pt", {}
    if cell in CHIPS:
        path = out / cell / ESTIMATOR
        torch.manual_seed(0)
        net = TrustNet(names.kinds, names.dt, design.inertia.tolist(), **CHIPS[cell])
        smaller = out / "one_chip" / ESTIMATOR
        if cell != "one_chip" and smaller.exists():  # grow out of it, which is more stable
            net.go_on_from(load_estimator(smaller))
        more = {"net": net, "flight": 500, "average": 0.99}
    path.parent.mkdir(parents=True, exist_ok=True)
    stages = [(minutes, None)]
    if cell == "one_chip":  # large steps find the way, and small ones keep the spikes in check
        stages = [((1 - POLISH[0]) * minutes, None), (POLISH[0] * minutes, POLISH[1])]
    history = []
    for part, rate in stages:
        net = train_estimator(
            [pick(x, ~keep) for x in every],
            [pick(x, keep) for x in every],
            names.kinds,
            names.dt,
            design.inertia.tolist(),
            cell,
            width,
            part,
            rate=rate,
            logs=Path(logs) / f"estimator_{cell}",
            keep=path.with_suffix(".unfinished.pt"),
            say=say,
            **more,
        )
        history += net.history
        more |= {"net": net} if more else {}
    net.history = history
    save_model(path, net, minutes=minutes, flights=n, history=net.history)
    path.with_suffix(".unfinished.pt").unlink(missing_ok=True)
    return path
