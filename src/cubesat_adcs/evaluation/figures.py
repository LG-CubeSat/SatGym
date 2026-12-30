"""Figures of the defect and fault tests, from the files that those tests wrote.

``python -m cubesat_adcs.evaluation.figures docs/benchmarks``
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import torch

INK, MUTED, LINE, GRID = "#191919", "#666666", "#c2c2c2", "#e7e7e7"
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
FLIGHTS = {
    "if": ("Learned, integrate-and-fire", BLUE),
    "mekf": ("Kalman filter, same star tracker", ORANGE),
    "fixed": ("Same physics, no network", AQUA),
}
CHIPS = {
    "two_chips": ("Spiking, two AKD1500s (< 3.0M weights)", BLUE),
    "free_catalog": ("Fair Kalman filter, star catalogue", ORANGE),
    "one_chip": ("Spiking, one AKD1500 (< 1.5M weights)", AQUA),
}
STARS = {
    "after": ("Spiking, trained with these defects", BLUE),
    "catalog": ("Star catalogue", ORANGE),
    "before": ("Spiking, trained without them", AQUA),
}
# Strong enough to see in a small picture. Haze, smear, afterimages and a rolling shutter change an
# image too little for the eye.
LOOKS = {
    "Comet-shaped corners": {"corner_blur_px": 8},
    "Dust": {"dust": 9, "stray_light": {"at_30_deg": 1e-5}},
    "Streaks of sunlight": {"sun_streaks": 3, "stray_light": {"at_30_deg": 2e-6}},
    "Blooming": {"blooming": 1, "faintest_magnitude": 8.5, "full_well_e": 3000},
    "Charge trails": {"charge_trail": 0.5},
    "Bad columns": {"bad_columns": 12},
    "Electrical bands": {"band_noise_e": 40},
    "Readout glow": {"corner_glow_e_s": 8000},
    "Satellite trails": {"satellite_trails": 5},
    "Flakes near the lens": {"flakes": 4},
}
STRONGEST = ("Dust", "Streaks of sunlight", "Flakes near the lens")  # not in every image
CLOSE = ("Normal camera, close up", "Comet-shaped corners", "Blooming", "Charge trails")


def _bare(ax) -> None:
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color(LINE)
    ax.tick_params(colors=MUTED, length=0, which="both", labelsize=9)
    ax.set_axisbelow(True)


def gallery(path: Path, device: str) -> None:
    """One picture for each defect. What happens to single stars is shown close up."""
    from matplotlib.figure import Figure

    from cubesat_adcs.evaluation.bench import sky_images

    def one(camera: dict):
        stream = sky_images(camera, 32, device, first=5_000_000)
        next(stream)
        return next(stream)[0].float().cpu()

    def spots(images):  # a star covers several pixels, a hot pixel only one
        most = torch.nn.functional.max_pool2d
        soft = most(-most(-images[:, None], 3, 1, 1), 3, 1, 1)
        return (soft - pool(images[:, None], 31, 1, 15))[:, 0]

    pool = torch.nn.functional.avg_pool2d
    plain = one({})
    blocks = pool(plain[:, None], 64).flatten(1)
    dark = blocks.amax(1) - blocks.amin(1) < 40  # no glow in view
    inner = spots(plain)[:, 60:-60, 60:-60] * dark[:, None, None]
    star = int(inner.flatten(1).amax(1).argmax())
    row, column = (int(x) + 60 for x in divmod(int(inner[star].argmax()), inner.shape[2]))
    outer = spots(plain)[star]
    outer[100:-100] = outer[:, 100:-100] = 0
    outer[:30] = outer[-30:] = outer[:, :30] = outer[:, -30:] = 0
    corner = divmod(int(outer.argmax()), outer.shape[1])
    fig = Figure(figsize=(10, 8.1), layout="constrained")
    shown = {"Normal camera": {}, "Normal camera, close up": {}} | LOOKS
    for ax, (name, camera) in zip(fig.subplots(3, 4).flat, shown.items(), strict=True):
        images = one(camera)
        image = images[star]
        if name in STRONGEST:
            usable = images.flatten(1).median(1).values < 2500
            without = {k: v for k, v in camera.items() if k == "stray_light"}
            extra = (images - one(without)).flatten(1).clamp(0, 500)
            if name == "Streaks of sunlight":
                extra = extra / images.flatten(1).std(1, keepdim=True)
            image = images[int((extra.mean(1) * usable).argmax())]
        low, high, bend = image.quantile(0.02), image.quantile(0.997) + 30, 0.6
        if name in CLOSE:
            y, x = corner if name == "Comet-shaped corners" else (row, column)
            image, bend = image[y - 30 : y + 30, x - 30 : x + 30], 0.4
            high = image.max()
        ax.imshow(((image - low) / (high - low)).clamp(0, 1).pow(bend), cmap="gray")
        ax.set_title(name, loc="left", fontsize=10, color=INK)
        ax.set_axis_off()
    fig.savefig(path, dpi=160)


def outages(parts: Path, path: Path) -> None:
    """Error of the median spacecraft while sensors fail from 20 to 40 s and then return."""
    from matplotlib.figure import Figure
    from matplotlib.ticker import FixedLocator, FuncFormatter, NullFormatter

    from cubesat_adcs.evaluation.robust import PASSING

    fig = Figure(figsize=(12, 5.6), layout="constrained")
    axes = fig.subplots(2, 4, sharex=True, sharey=True)
    for ax, case in zip(axes.flat, PASSING, strict=True):
        file = parts / f"{case.replace(' ', '_').replace(',', '')}.pt"
        about, data, names = torch.load(file, weights_only=True)
        time = torch.arange(1, data.shape[1] + 1) * about["dt"]
        ax.axvspan(20, 40, color="#f1f1f1", lw=0)
        for name, (title, color) in FLIGHTS.items():
            if name not in names:
                continue
            error, _, valid = data[names.index(name)].unbind(-1)
            error = torch.where(valid > 0, error, 180.0).clamp_min(1e-3)  # no answer: no idea
            # Between two images the error grows a little, so show the mean of half a second.
            error = error.unfold(0, round(0.5 / about["dt"]), 1).mean(-1)
            middle = error.median(1).values
            later = time[len(time) - len(middle) :]
            ax.plot(later, middle, color=color, lw=2, label=title, solid_capstyle="round")
        _bare(ax)
        ax.set_yscale("log")
        ax.set_ylim(0.02, 60)
        ax.set_xlim(0, 60)
        ax.yaxis.set_major_locator(FixedLocator([0.1, 1, 10]))
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}°"))
        ax.yaxis.set_minor_formatter(NullFormatter())
        ax.grid(axis="y", color=GRID, lw=0.8)
        ax.set_title(case[0].upper() + case[1:], loc="left", fontsize=10.5, color=INK)
    for ax in axes[1]:
        ax.set_xlabel("Seconds", color=MUTED, fontsize=9)
    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="outside upper left", ncols=3, frameon=False, labelcolor=INK)
    fig.savefig(path, dpi=160)


def chips(source: Path, path: Path) -> None:
    """The systems for one and two chips beside the fair Kalman filter, in every case."""
    from matplotlib.figure import Figure
    from matplotlib.ticker import FuncFormatter, NullFormatter, PercentFormatter

    from cubesat_adcs.evaluation.robust import CASES, PASSING

    rows = json.loads(source.read_text("utf-8"))["rows"]
    of = {(r["case"], r["method"]): r for r in rows if r["span"] != "after"
          and (r["span"] == "trouble") == (r["case"] in PASSING)}  # fmt: skip
    cases = list(CASES)
    fig = Figure(figsize=(11, 8), layout="constrained")
    left, right = fig.subplots(1, 2, sharey=True)
    for i, (method, (title, color)) in reversed(list(enumerate(CHIPS.items()))):
        y = [k + 0.17 * (i - 1) for k in range(len(cases))]  # apart, so that none hides another
        for ax, key in ((left, "within_1"), (right, "p95_deg")):
            x = [of[c, method][key] for c in cases]
            ax.plot(x, y, "o", ms=9, mew=1.5, mec="white", color=color, label=title, clip_on=False)
    for ax in (left, right):
        _bare(ax)
        ax.spines["left"].set_visible(False)
        ax.grid(axis="y", color=GRID, lw=0.8)
        for edge in (len(cases) - len(PASSING) - 1.5, len(cases) - 1.5):
            ax.axhline(edge, color=LINE, lw=0.8)
    left.set_yticks(range(len(cases)), [c[0].upper() + c[1:] for c in cases])
    left.tick_params(axis="y", labelcolor=INK)
    left.set_ylim(len(cases) - 0.4, -0.6)
    left.set_xlim(0, 1)
    left.xaxis.set_major_formatter(PercentFormatter(1, 0))
    left.set_xlabel("Time with an answer within 1° (more is better)", color=MUTED, fontsize=9)
    right.set_xscale("log")
    right.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}°"))
    right.xaxis.set_minor_formatter(NullFormatter())
    right.set_xlabel(
        "95% of answers are closer than this (less is better)", color=MUTED, fontsize=9
    )
    handles, labels = left.get_legend_handles_labels()
    fig.legend(
        handles[::-1], labels[::-1], loc="outside upper left", ncols=3, frameon=False,
        labelcolor=INK,
    )  # fmt: skip
    fig.savefig(path, dpi=160)


def defects(source: Path, path: Path) -> None:
    """The share of images solved, for each defect and star tracker."""
    from matplotlib.figure import Figure
    from matplotlib.ticker import PercentFormatter

    rows = json.loads(source.read_text("utf-8"))["rows"]
    right = {(r["defect"], r["method"]): r["right"] for r in rows}
    names = list(dict.fromkeys(r["defect"] for r in rows))
    names = names[:1] + sorted(names[1:], key=lambda n: -right[n, "catalog"])
    fig = Figure(figsize=(9, 7.4), layout="constrained")
    ax = fig.subplots()
    y = range(len(names))
    for method, (title, color) in reversed(STARS.items()):
        x = [right[n, method] for n in names]
        ax.plot(x, y, "o", ms=9, mew=1.5, mec="white", color=color, label=title, clip_on=False)
    _bare(ax)
    ax.spines["left"].set_visible(False)
    ax.set_yticks(y, [n[0].upper() + n[1:] if n != "none" else "Normal camera" for n in names])
    ax.tick_params(axis="y", labelcolor=INK)
    ax.set_ylim(len(names) - 0.4, -0.6)
    ax.set_xlim(0, 1)
    ax.xaxis.set_major_formatter(PercentFormatter(1, 0))
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.set_xlabel("Images solved to better than 1°", color=MUTED, fontsize=9)
    handles, labels = ax.get_legend_handles_labels()
    fig.legend(
        handles[::-1], labels[::-1], loc="outside upper left", ncols=3, frameon=False,
        labelcolor=INK,
    )  # fmt: skip
    fig.savefig(path, dpi=160)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("folder", type=Path, help="Holds robust/ and defects/.")
    parser.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    a = parser.parse_args()
    if (a.folder / "robust" / "parts").exists():
        outages(a.folder / "robust" / "parts", a.folder / "robust" / "outages.png")
    results = a.folder / "robust" / "robust.json"
    if results.exists() and '"two_chips"' in results.read_text("utf-8"):
        chips(results, a.folder / "robust" / "chips.png")
    if (a.folder / "defects" / "defects.json").exists():
        defects(a.folder / "defects" / "defects.json", a.folder / "defects" / "defects.png")
        gallery(a.folder / "defects" / "gallery.png", a.device)


if __name__ == "__main__":
    main()
