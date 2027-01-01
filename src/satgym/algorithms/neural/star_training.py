"""Train the spiking star picker and the spiking star namer, and load them."""

from __future__ import annotations

import math
import time
from collections.abc import Callable
from pathlib import Path

import numpy as np
import torch
from torch import Tensor, nn

from satgym.algorithms.determination.star_tracker import Fallback, calibration
from satgym.algorithms.neural.spiking_tracker import IFLayer, _whole
from satgym.algorithms.neural.star_coder import StarCoder
from satgym.algorithms.neural.star_namer import (
    NamingTracker,
    StarNamer,
    StarSpots,
    star_table,
)
from satgym.algorithms.neural.star_picker import PickedSpots, StarPicker, picker_loss
from satgym.algorithms.neural.training import _writer, default_device, save_model, worn_cameras
from satgym.optics.catalog import StarCatalog
from satgym.optics.geometry import Lens

PICKER, NAMER = "star_picker.pt", "star_namer.pt"
# Namers for AKD1500 chips. The first leaves room for a small estimator on the same chip.
SMALL = {"one_chip": {"names": 2048, "width": 1550}, "two_chips": {"names": 3072, "width": 3090}}


def pack(net: StarNamer) -> dict[str, Tensor]:
    """The weights as the 8-bit whole numbers that the network computes with, which makes the
    file four times smaller and changes no spike."""
    state = {k: v.cpu() for k, v in net.state_dict().items()}
    for name, layer in net.named_modules():
        if isinstance(layer, IFLayer):
            for w in ("weight", "send"):
                if hasattr(layer, w):
                    whole = _whole(getattr(layer, w).detach(), 127)[0]
                    state[f"{name}.{w}"] = whole.to(torch.int8).cpu()
    row = net.name.weight.detach().abs().amax(1, keepdim=True) / 127
    state["name.weight"] = (net.name.weight.detach() / row).round().to(torch.int8).cpu()
    state["name.unit"] = row.cpu()
    return state


def save_namer(path: str | Path, net: StarNamer | StarCoder, **about) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    state = net.state_dict() if isinstance(net, StarCoder) else pack(net)
    torch.save({"settings": net.settings, "state": state, "about": about}, path)


USUAL_FINDER_TOO = "usual_finder_too"


def use_usual_finder_too(path: str | Path) -> None:
    """Mark the namer in ``path``: where the picker's spots give no answer, its tracker also tries
    the spots of the usual star finder."""
    saved = torch.load(path, map_location="cpu", weights_only=True)
    saved["about"] = saved.get("about", {}) | {USUAL_FINDER_TOO: True}
    torch.save(saved, path)


def load_namer(path: str | Path, device="cpu") -> StarNamer | StarCoder:
    saved = torch.load(path, map_location="cpu", weights_only=True)
    if saved["settings"].get("net") == "coder":
        net = StarCoder(**{k: v for k, v in saved["settings"].items() if k != "net"})
        net.load_state_dict(saved["state"])
    else:
        state = {k: v.float() for k, v in saved["state"].items()}
        if "name.unit" in state:
            state["name.weight"] = state["name.weight"] * state.pop("name.unit")
        net = StarNamer(**saved["settings"])
        net.load_state_dict(state)
    net.usual_finder_too = saved.get("about", {}).get(USUAL_FINDER_TOO, False)
    return net.to(device).eval()


def load_picker(path: str | Path, device="cpu") -> StarPicker:
    saved = torch.load(path, map_location="cpu", weights_only=True)
    net = StarPicker(**saved["settings"])
    net.load_state_dict(saved["state"])
    return net.to(device).eval()


def spiking_star_tracker(folder: str | Path, cameras, device="cpu") -> NamingTracker | Fallback:
    """Both networks from ``folder``, ready to turn images into attitudes."""
    folder = Path(folder)
    finder = PickedSpots(load_picker(folder / PICKER), cameras[0], device=device)
    namer = load_namer(folder / NAMER)
    tracker = NamingTracker(namer, cameras, device, finder=finder)
    if not namer.usual_finder_too:
        return tracker
    return Fallback(tracker, NamingTracker(namer, cameras, device))  # which finds spots as usual


def _rate(optimizer, top: float, step: int, done: float) -> None:
    for group in optimizer.param_groups:
        group["lr"] = top * min(1, (step + 1) / 500) * (0.5 + 0.5 * math.cos(math.pi * done) + 0.01)


class _Pictures:
    """Rendered images of worn cameras without end, each with what looks like a star in it."""

    def __init__(self, store, split: str, batch: int, seed: int = 0):
        from satgym.data import FrameDataset

        self.data = FrameDataset(store, split, reorient=True, seed=seed, spots=True)
        self.batch, self.epoch, self.rest = batch, 0, iter(())
        cameras, d = self.data.model.configs, self.data.device
        self.gain = torch.tensor([c.gain for c in cameras], device=d)
        self.blur = torch.tensor([math.hypot(c.blur_px, 0.29) for c in cameras], device=d)
        self.trajectory = torch.tensor(np.asarray(self.data.trajectories), device=d)

    def next(self) -> tuple[Tensor, tuple, Tensor, dict]:
        """Raw images, their spots, the number of each camera, and all targets."""
        item = next(self.rest, None)
        if item is None or len(item["inputs"]["image"]) < self.batch:
            self.data.set_epoch(self.epoch)
            self.rest = iter(self.data.loader(self.batch, seed=self.epoch))
            self.epoch += 1
            item = next(self.rest)
        targets = item["targets"]
        camera = torch.searchsorted(self.trajectory, targets["trajectory"])
        return item["inputs"]["image"], targets["spots"], camera, targets


def train_picker(
    store,
    minutes: float,
    batch: int = 24,
    rate: float = 2e-3,
    logs=None,
    keep=None,
    seed: int = 0,
    quiet: float = 0.5,
    begin: StarPicker | None = None,
    say: Callable[[str], None] = print,
    **settings,
) -> StarPicker:
    """Learn from rendered images of worn cameras. The last fifth uses the chip's thresholds.

    ``quiet`` is the price of a spike. Fewer spikes take less energy on the chip.
    """
    torch.manual_seed(seed)
    seen, held = _Pictures(store, "train", batch, seed), _Pictures(store, "validation", batch, 9)
    device, black = seen.data.device, float(seen.data.model.configs[0].black_level_dn)
    tests = [held.next() for _ in range(8)]
    net = (begin or StarPicker(black, **settings)).to(device).train()
    optimizer = torch.optim.AdamW(net.parameters(), rate, weight_decay=0.01, fused=True)
    writer, start, step, shown = _writer(logs), time.perf_counter(), 0, 0.0
    net.history = []

    def loss_of(pictures: _Pictures, image, spots, camera) -> Tensor:
        with torch.no_grad():
            tiles, _, noise = net.prepare(image)
        with torch.autocast(device.type, torch.bfloat16, enabled=net.training):
            score = net.join(net.solve(tiles), *image.shape[1:])
        return picker_loss(score, noise, spots, pictures.gain[camera], pictures.blur[camera])

    while (done := (time.perf_counter() - start) / 60 / minutes) < 1:
        if done > 0.8:
            net.fix_thresholds()
        _rate(optimizer, rate, step, done)
        loss = loss_of(seen, *seen.next()[:3])
        optimizer.zero_grad()
        (loss + quiet * net.activity).backward()
        torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0)
        optimizer.step()
        step += 1
        if done * minutes >= shown:
            shown += max(0.5, minutes / 60)
            net.eval()
            with torch.no_grad():
                test = sum(loss_of(held, *t[:3]).item() for t in tests) / len(tests)
            net.train()
            net.history.append((done * minutes, test))
            if writer:
                writer.add_scalar("check/loss", test, step)
            if keep:
                save_model(keep, net)
            say(f"{done * minutes:5.1f} min  {step * batch:,} images  "
                f"train {loss.item():.3f}  held out {test:.3f}  "
                f"spikes per neuron {float(net.activity):.2f}")  # fmt: skip
    if writer:
        writer.close()
    return net.eval()


class PictureSpots:
    """Spots that a picker finds in rendered images, with their names, for :class:`StarNamer`.

    The lens errors are new for every image. Some spots are left out and some false ones are added.
    """

    LENSES = 24  # wrong beliefs about each camera

    def __init__(self, pictures: _Pictures, picker: StarPicker, names: int, spots: int = 48):
        self.pictures, self.names = pictures, names
        cameras, device = pictures.data.model.configs, pictures.data.device
        self.device, renderer = device, pictures.data.model.renderer
        self.finder = PickedSpots(picker, cameras[0], spots, device=device)
        g = np.random.default_rng(3)
        beliefs = [
            calibration(
                c.model_copy(update={"calibration_error_px": 2.5 * g.random() ** 1.5}),
                g.normal(size=4),
            )
            for c in cameras
            for _ in range(self.LENSES)
        ]
        self.belief = Lens(beliefs, device)
        order, _ = star_table(cameras[0].band_nm)
        rank = torch.full((len(StarCatalog.load(9.0).hip) + 1,), names, device=device)
        rank[order[:names].to(device)] = torch.arange(names, device=device)
        self.rank = rank  # the last entry is for false stars, whose row is -1
        assert torch.equal(
            renderer.catalog.hip.cpu(), StarCatalog.load(9.0).hip[: len(renderer.catalog.hip)]
        )

    @torch.no_grad()
    def batch(self) -> tuple[Tensor, ...]:
        """Like :meth:`StarSpots.batch`, and the targets of the images."""
        d = self.device
        image, (frame, pixel, light, star), camera, targets = self.pictures.next()
        spots = self.finder(image)
        n, k = spots.found.shape
        # Everything that looks like a star, side by side for each image.
        order = frame.argsort(stable=True)
        frame, pixel, light, star = (x[order] for x in (frame, pixel, light, star))
        count = torch.bincount(frame, minlength=n)
        place = torch.arange(len(frame), device=d) - (count.cumsum(0) - count)[frame]
        shape = (n, max(1, int(count.max())))
        every = torch.full((*shape, 2), -99.0, dtype=torch.float64, device=d)
        bright, row = torch.zeros(shape, device=d), torch.full(shape, -1, device=d)
        every[frame, place], bright[frame, place], row[frame, place] = pixel, light.float(), star
        # Of two stars that blend, the brighter one gives the name.
        near = torch.cdist(spots.pixel, every) < 1.5
        value, which = torch.where(near, bright[:, None], 0.0).max(-1)
        name = torch.where(value > 0, self.rank[row.gather(1, which)], self.names)
        found = spots.found & (torch.rand(n, k, device=d) > 0.35 * torch.rand(n, 1, device=d))
        place, snr = spots.pixel, spots.snr
        false = torch.rand(n, k, device=d) < 0.25 * torch.rand(n, 1, device=d) ** 2
        false &= spots.found
        place = torch.where(
            false[..., None], 4 + 503 * torch.rand(n, k, 2, device=d, dtype=torch.float64), place
        )
        name = torch.where(false, self.names, name)
        belief = camera * self.LENSES + torch.randint(0, self.LENSES, (n,), device=d)
        seen = self.belief.unproject(place, belief[:, None].expand(n, k))
        return seen, snr, found, name, targets["q_SN"], targets


def train_namer(
    minutes: float,
    camera,
    pictures: PictureSpots | None = None,
    held: PictureSpots | None = None,
    batch: int = 384,
    rate: float = 1.5e-3,
    polish: float = 0.4,
    begin: StarNamer | StarCoder | None = None,
    logs=None,
    keep=None,
    seed: int = 0,
    device=None,
    say: Callable[[str], None] = print,
    moving: bool = False,
    **settings,
) -> StarNamer | StarCoder:
    """Learn the names of stars from made-up spots, then also from ``pictures`` for the last
    ``polish`` of the time. With ``width`` and no ``lanes``, trains one for the chip."""
    torch.manual_seed(seed)
    device = device or default_device()
    small = "width" in settings and "lanes" not in settings
    net = (begin or (StarCoder if small else StarNamer)(**settings)).to(device).train()
    small = isinstance(net, StarCoder)
    made_up = StarSpots(camera, net.names, device=device, moving=moving)
    optimizer = torch.optim.AdamW(net.parameters(), rate, weight_decay=0.02, fused=True)
    writer, start, step, shown = _writer(logs), time.perf_counter(), 0, 0.0
    net.history = []
    tests = [held.batch() for _ in range(8)] if held else []
    while (done := (time.perf_counter() - start) / 60 / minutes) < 1:
        hard = 1.0 if begin else min(1.0, 0.2 + 5 * done)
        parts = [made_up.batch(batch, hard)[:4]]
        if pictures and done > 1 - polish:
            parts.append(pictures.batch()[:4])
        seen, light, found, name = (torch.cat(x) for x in zip(*parts, strict=True))
        _rate(optimizer, rate, step, done)
        if small and done > 0.8:
            net.fix_thresholds()
        with torch.autocast(torch.device(device).type, torch.bfloat16):
            scores, name = net(seen, light, found), name[found]
        if small:  # it has no word for "no star"
            scores = torch.where((name < net.names)[:, None], scores, 0.0)
        loss = nn.functional.cross_entropy(scores.float(), name)
        optimizer.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0)
        optimizer.step()
        step += 1
        if done * minutes >= shown:
            shown += max(0.5, minutes / 60)
            text, right = "", []
            net.eval()
            with torch.no_grad():
                for t in tests:
                    s, true = net(*t[:3]), t[3][t[2]]
                    star = true < net.names
                    right.append((s.argmax(-1) == true)[star])
            net.train()
            if right:
                share = torch.cat(right).float().mean().item()
                net.history.append((done * minutes, share))
                text = f"  held-out stars named {share:.3f}"
                if writer:
                    writer.add_scalar("check/named", share, step)
            if writer:
                writer.add_scalar("train/loss", loss.item(), step)
            if keep:
                save_namer(keep, net)
            say(f"{done * minutes:5.1f} min  {step * batch:,} skies  loss {loss.item():.3f}{text}")
    if writer:
        writer.close()
    return net.eval()


def make_picker(
    minutes, data, out, logs, workers=8, say=print, cameras="defective", begin=None
) -> Path:
    store, path = worn_cameras(data, workers, say, cameras), Path(out) / PICKER
    keep = path.with_suffix(".unfinished.pt")
    old = load_picker(begin) if begin else None
    logs = Path(logs) / "star_picker"
    net = train_picker(store, minutes, logs=logs, keep=keep, begin=old, say=say)
    save_model(path, net, minutes=minutes, history=net.history)
    keep.unlink(missing_ok=True)
    return path


def make_namer(
    minutes,
    data,
    out,
    logs,
    workers=8,
    say=print,
    begin=None,
    polish=0.4,
    cameras="defective",
    small: dict | None = None,
) -> Path:
    """Needs a trained picker in ``out``, or takes the one that ships with the package. ``small``,
    one of ``SMALL``, trains a network for a chip instead of the large one."""
    from satgym.algorithms.library import models_dir

    store, path = worn_cameras(data, workers, say, cameras), Path(out) / NAMER
    first = path.with_name(PICKER)
    picker = load_picker(first if first.exists() else models_dir() / PICKER, default_device())
    old = load_namer(begin) if begin else None
    names = old.names if old else (small or {}).get("names", 8192)
    pictures = PictureSpots(_Pictures(store, "train", 96), picker, names)
    held = PictureSpots(_Pictures(store, "validation", 96, seed=9), picker, names)
    net = train_namer(
        minutes,
        pictures.pictures.data.model.configs[0],
        pictures,
        held,
        begin=old,
        polish=polish,
        rate=4e-3 if small else 1.5e-3,
        logs=Path(logs) / "star_namer",
        keep=path.with_suffix(".unfinished.pt"),
        say=say,
        moving=cameras == "moving",
        **(small or {}),
    )
    save_namer(path, net, minutes=minutes, history=net.history)
    path.with_suffix(".unfinished.pt").unlink(missing_ok=True)
    return path
