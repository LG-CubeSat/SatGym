"""Where the star trackers fail as the spacecraft turns faster: finding the stars or naming them.

``python -m satgym.evaluation.turns docs/benchmarks/turns``

A star tracker first finds spots in the image and then works out which stars they are. Both steps of
the chip trackers are swapped here, one at a time, with those of the catalogue tracker. Two ways of
having both finders are tried too: "both finders" gives the namer the spots of the two together, and
"usual finder if no fix" runs the usual one only when the chip tracker's own spots give no answer.
The catalogue tracker gets a second try of the same kind, with looser limits. Cameras are the normal one and the very noisy
one of the benchmark. Run it again with ``--models`` on newly trained networks before spending time
on the estimator.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import torch
from torch import Tensor

from satgym import frames as F
from satgym.algorithms.determination.star_tracker import (
    CatalogTracker,
    Fallback,
    SpotFinder,
    Spots,
)
from satgym.algorithms.library import SYSTEMS, models_dir
from satgym.algorithms.neural.star_namer import NamingTracker, star_table
from satgym.algorithms.neural.star_picker import PickedSpots
from satgym.algorithms.neural.star_training import NAMER, PICKER, load_namer, load_picker
from satgym.evaluation.bench import CAMERA, sky_images

FIRST = 20_000_000  # a development seed: results here may guide training
RATES = (0.5, 1.7, 4.0, 8.0, 11.0)  # deg/s
BRIGHTEST = 10  # stars of each image that a finder is asked for
NEAR = 2.5  # pixels from a star's streak
CAMERAS = {"nominal": "Normal camera", "severe": "Very noisy camera"}


def trails(renderer, scene) -> tuple[Tensor, Tensor, Tensor, Tensor]:
    """Every star in view: image, row in the catalogue, and the pixel where its streak begins and
    ends."""
    frame, star, u = renderer.visible_stars(scene)
    camera = scene.camera[frame]
    ends = []
    for s in (0.0, 1.0):
        at = torch.full((len(frame),), s, dtype=torch.float64, device=renderer.device)
        ends.append(renderer.lens.project(F.rotate(scene.attitude(frame, at), u), camera))
    middle = (ends[0] + ends[1]) / 2
    inside = ((middle > 4) & (middle < renderer.width - 5)).all(-1)
    return frame[inside], star[inside], ends[0][inside], ends[1][inside]


def from_trail(point: Tensor, start: Tensor, end: Tensor) -> Tensor:
    """Distance [P, S] of points [P, 2] from the segments [S, 2] to [S, 2]."""
    along = end - start
    t = ((point[:, None] - start) * along).sum(-1) / along.square().sum(-1).clamp_min(1e-9)
    return (point[:, None] - start - t.clamp(0, 1)[..., None] * along).norm(dim=-1)


class BothFinders:
    """The spots of two finders together. One that both see is kept once, from the first."""

    def __init__(self, first, second, keep: int = 48, near: float = 3.0):
        self.first, self.second, self.keep, self.near = first, second, keep, near

    def __call__(self, image: Tensor) -> Spots:
        a, b = self.first(image), self.second(image)
        twice = (torch.cdist(b.pixel.float(), a.pixel.float()) < self.near) & a.found[:, None]
        pixel = torch.cat([a.pixel, b.pixel], 1)
        found = torch.cat([a.found, b.found & ~twice.any(-1)], 1)
        light = torch.where(found, torch.cat([a.snr, b.snr], 1), -torch.inf)
        best = light.topk(self.keep, dim=-1)
        pixel = pixel.gather(1, best.indices[..., None].expand(-1, -1, 2))
        found = best.values.isfinite()
        return Spots(pixel, torch.where(found, best.values, 0.0), found)


class Way:
    """One tracker, and what it got right over all images."""

    def __init__(self, tracker, names: int = 0, rank: Tensor | None = None):
        self.tracker, self.names, self.rank = tracker, names, rank
        self.images = self.solved = self.wrong = 0
        self.asked = self.found = self.false = self.named = self.nameable = 0

    def see(self, image: Tensor, scene, renderer, clear: Tensor) -> None:
        if isinstance(self.tracker, NamingTracker | Fallback):
            fix = self.tracker(image, scene.years, scene.velocity, scene.camera, chunk=len(image))
            if isinstance(self.tracker, NamingTracker):
                spots, scores = self.tracker.spots, self.tracker.scores  # a row for each spot found
                before = spots.found.sum(1).cumsum(0) - spots.found.sum(1)
        else:
            fix = self.tracker(image, scene.years, scene.velocity, scene.camera)
            spots, scores = self.tracker.finder(image), None
        error = torch.rad2deg(F.error_angle(fix.q_SN, scene.middle))
        self.images += int(clear.sum())
        self.solved += int((fix.valid & (error < 1) & clear).sum())
        self.wrong += int((fix.valid & (error >= 1) & clear).sum())
        if isinstance(self.tracker, Fallback):
            return  # its spots are those of its two parts

        frame, star, start, end = trails(renderer, scene)
        for k in clear.nonzero()[:, 0].tolist():
            here = frame == k
            which = spots.found[k].nonzero()[:, 0]
            if not here.any():
                self.false += len(which)
                continue
            away = from_trail(spots.pixel[k][which], start[here], end[here])
            stars = star[here]
            bright = renderer.star_flux[stars].topk(min(BRIGHTEST, len(stars))).indices
            self.asked += len(bright)
            if not len(which):
                continue
            self.found += int((away[:, bright].amin(0) < NEAR).sum())
            nearest, index = away.min(1)
            self.false += int((nearest >= NEAR).sum())
            if scores is None:
                continue
            true = self.rank[stars[index]]
            known = (nearest < NEAR) & (true < self.names)
            said = scores[before[k] : before[k] + len(which), : self.names].argmax(-1)
            self.nameable += int(known.sum())
            self.named += int((said[known] == true[known]).sum())

    def result(self) -> dict:
        share = lambda a, b: a / b if b else None
        return {
            "images": self.images,
            "solved": share(self.solved, self.images),
            "wrong": share(self.wrong, self.images),
            "bright_stars_found": share(self.found, self.asked),
            "false_spots_per_image": share(self.false, self.images) if self.asked else None,
            "stars_named": share(self.named, self.nameable),
        }


def ways(cameras, renderer, models: Path, device: str) -> dict[str, Way]:
    """The catalogue tracker, and the chip trackers with and without each of its two steps."""
    out = {"catalogue": Way(CatalogTracker(cameras, device))}
    out["catalogue, limits tripled"] = Way(CatalogTracker(cameras, device, tolerance=3))
    again = Fallback(out["catalogue"].tracker, out["catalogue, limits tripled"].tracker)
    out["catalogue, limits tripled if no fix"] = Way(again)
    usual = lambda: SpotFinder(cameras[0], keep=48, device=device)
    for system in SYSTEMS:
        folder = models / system
        picker = lambda folder=folder: PickedSpots(
            load_picker(folder / PICKER), cameras[0], device=device
        )
        namer = load_namer(folder / NAMER, device)
        order, _ = star_table(cameras[0].band_nm)
        rank = torch.full((len(renderer.catalog.hip) + 1,), namer.names, device=device)
        few = order[: namer.names].to(device)
        rank[few] = torch.arange(len(few), device=device)
        finders = {
            system: picker(),
            f"{system}, usual finder": usual(),
            f"{system}, both finders": BothFinders(picker(), usual()),
        }
        for name, finder in finders.items():
            tracker = NamingTracker(namer, cameras, device, finder=finder)
            out[name] = Way(tracker, namer.names, rank)
        fallback = Fallback(out[system].tracker, out[f"{system}, usual finder"].tracker)
        out[f"{system}, usual finder if no fix"] = Way(fallback)
        if system == next(iter(SYSTEMS)):
            matched = CatalogTracker(cameras, device)
            matched.finder = picker()
            out["chip finder, catalogue matching"] = Way(matched)
    return out


def measure(level: str, rate: float, images: int, models: Path, device: str) -> list[dict]:
    stream = sky_images(CAMERA[level] | {"rate_deg_s": rate}, images, device, FIRST)
    model = next(stream)
    all_ways = ways(model.configs, model.renderer, models, device)
    for image, scene in stream:
        clear = model.renderer.hidden_share(scene) < 0.2
        for way in all_ways.values():
            way.see(image, scene, model.renderer, clear)
    here = {"camera": level, "rate_deg_s": rate}
    return [here | {"method": k} | w.result() for k, w in all_ways.items()]


def table(rows: list[dict]) -> str:
    rates = sorted({r["rate_deg_s"] for r in rows})
    methods = list(dict.fromkeys(r["method"] for r in rows))
    of = {(r["camera"], r["method"], r["rate_deg_s"]): r for r in rows}
    out = []
    for level, camera in CAMERAS.items():
        if not any(r["camera"] == level for r in rows):
            continue
        out += [f"## {camera}", ""]
        for key, title, form in (
            ("solved", "Images solved to within 1 degree", "{:.0%}"),
            ("wrong", "Images solved wrongly", "{:.1%}"),
            ("bright_stars_found", f"Of the {BRIGHTEST} brightest stars, found", "{:.0%}"),
            ("false_spots_per_image", "Spots that are no star, per image", "{:.1f}"),
            ("stars_named", "Found stars that were named correctly", "{:.0%}"),
        ):
            out += [f"### {title}", ""]
            out.append("| Tracker | " + " | ".join(f"{r:g}°/s" for r in rates) + " |")
            out.append("|---" * (len(rates) + 1) + "|")
            for m in methods:
                cells = [of[level, m, r][key] for r in rates]
                if any(c is not None for c in cells):
                    text = ("" if c is None else form.format(c) for c in cells)
                    out.append(f"| {m} | " + " | ".join(text) + " |")
            out.append("")
    return "\n".join(out)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("out", type=Path)
    parser.add_argument("--models", type=Path, default=models_dir())
    parser.add_argument("--images", type=int, default=256, help="At each turn rate.")
    parser.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    a = parser.parse_args()
    rows = []
    for level in CAMERAS:
        for rate in RATES:
            new = measure(level, rate, a.images, a.models, a.device)
            for r in new:
                print("  ".join(f"{v:.3f}" if isinstance(v, float) else str(v) for v in r.values()))
            print(flush=True)
            rows += new
    a.out.mkdir(parents=True, exist_ok=True)
    text = json.dumps({"images": a.images, "first_seed": FIRST, "rows": rows}, indent=1) + "\n"
    (a.out / "turns.json").write_text(text, encoding="utf-8", newline="\n")
    (a.out / "table.md").write_text(table(rows), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
