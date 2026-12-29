"""Compare the spiking star tracker with the other star trackers on new images, and draw it.

``python -m cubesat_adcs.evaluation.star_snn docs/benchmarks/star_snn``

The images are fully rendered, from spacecraft that training never saw, facing anywhere in the sky.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import torch
from torch import Tensor

from cubesat_adcs import frames as F
from cubesat_adcs.algorithms.library import TITLES, models_dir
from cubesat_adcs.algorithms.neural.training import load_tracker, lost_share
from cubesat_adcs.evaluation.bench import CAMERA, sky_images, star_trackers

INK, MUTED = "#191919", "#666666"
SHOWN = {"star_snn": "#257de0", "cnn": "#00b894", "catalog": "#f47230"}


def test_images(count: int, level: str = "nominal", device: str = "cpu") -> tuple[Tensor, Tensor]:
    """New raw images and their true attitudes."""
    images = sky_images(level, count, device)
    next(images)
    pairs = [(image, scene.middle) for image, scene in images]
    return tuple(torch.cat(x)[:count] for x in zip(*pairs, strict=True))


# How much of the view the Earth, Moon and Sun hide or outshine.
BLOCKED = {"clear": (0, 0.01), "partly": (0.01, 0.2), "largely": (0.2, 0.6), "mostly": (0.6, 1.01)}


def compare(level: str, count: int, device: str) -> tuple[dict, dict, Tensor]:
    """Errors in degrees [method][image], images without an answer, and the part of each view
    that the Earth, Moon or Sun hides or outshines."""
    images = sky_images(level, count, device)
    model = next(images)
    cameras = model.configs
    trackers = star_trackers(cameras, device)
    black = float(cameras[0].black_level_dn)
    error, silent, lost = {k: [] for k in trackers}, {k: [] for k in trackers}, []
    for image, scene in images:
        lost.append(lost_share(image, black, model.renderer.hidden_share(scene)).cpu())
        for k, f in trackers.items():
            fix = f(image, scene.years, scene.velocity, scene.camera)
            error[k].append(torch.rad2deg(F.error_angle(fix.q_SN, scene.middle)).cpu())
            silent[k].append(~fix.valid.cpu())
    join = lambda d: {k: torch.cat(v) for k, v in d.items()}
    return join(error), join(silent), torch.cat(lost)


def summary(name: str, level: str, error: Tensor, silent: Tensor) -> dict:
    """Of images that show stars. Networks always answer; ``answers`` counts those they trust."""
    if name == "catalog":
        error = torch.where(silent, 180.0, error)  # it has no answer at all then
    good = error[~silent]
    return {
        "method": name,
        "level": level,
        "images": len(error),
        "median_deg": error.median().item(),
        "p95_deg": error.quantile(0.95).item(),
        **{f"within_{k}_deg": (error < k).double().mean().item() for k in (5, 10, 20)},
        "answers": (~silent).double().mean().item(),
        "trusted_median_deg": good.median().item() if len(good) else None,
        "trusted_p95_deg": good.quantile(0.95).item() if len(good) else None,
    }


def by_view(error: dict, silent: dict, lost: Tensor) -> list[dict]:
    """The same images, split by how much of the view is blocked."""
    rows = []
    for view, (low, high) in BLOCKED.items():
        here = (lost >= low) & (lost < high)
        for k in error:
            e, sure = error[k][here], ~silent[k][here]
            wrong = 1.0 if k == "catalog" else 20.0  # degrees; the networks are far coarser
            rows.append(
                {
                    "view": view,
                    "method": k,
                    "images": len(e),
                    "median_deg": torch.where(sure, e, 180.0).median().item()
                    if k == "catalog"
                    else e.median().item(),
                    "within_20_deg": (e < 20).double().mean().item(),
                    "answers": sure.double().mean().item(),
                    "wrong_answers": (sure & (e > wrong)).double().mean().item(),
                }
            )
    return rows


def draw(errors: dict, history: list, net, image: Tensor, path: Path) -> None:
    from matplotlib.figure import Figure
    from matplotlib.ticker import FixedLocator, FuncFormatter, NullFormatter

    fig = Figure(figsize=(12, 7), dpi=130, layout="constrained", facecolor="white")
    top, bottom = fig.subfigures(2, 1, height_ratios=(1, 0.62))
    learn, share = top.subplots(1, 2)
    plain = FuncFormatter(lambda x, _: f"{x:g}")

    learn.set_title("Learning: error on images kept out of training")
    if history:
        minutes, median, p95 = zip(*history, strict=True)
        for y, label, style in ((p95, "95% of images below", ":"), (median, "Median", "-")):
            learn.plot(minutes, y, style, color=SHOWN["star_snn"], lw=2, label=label)
        learn.legend(frameon=False, labelcolor=INK, loc=(0.02, 0.05))
    learn.set_yscale("log")
    learn.yaxis.set_major_locator(FixedLocator((2, 5, 10, 20, 50, 100, 180)))
    learn.yaxis.set_major_formatter(plain)
    learn.yaxis.set_minor_formatter(NullFormatter())
    learn.set(xlabel="Minutes of training", ylabel="Attitude error (deg)")

    share.set_title("Share of new images with an error below a limit")
    limits = torch.logspace(-3, math.log10(180), 300)
    for name, color in SHOWN.items():
        if name in errors:
            e = errors[name].float().sort().values
            below = torch.searchsorted(e, limits, right=True) / len(e)
            share.plot(limits, 100 * below, color=color, lw=2, label=TITLES[name])
    share.set_xscale("log")
    share.xaxis.set_major_locator(FixedLocator((0.001, 0.01, 0.1, 1, 10, 100)))
    share.xaxis.set_major_formatter(plain)
    share.set(xlabel="Limit (deg)", ylabel="Images (%)", ylim=(0, 100))
    share.legend(frameon=False, labelcolor=INK, loc=(0.27, 0.35))
    for ax in (learn, share):
        ax.spines[["top", "right"]].set_visible(False)
        ax.spines[["left", "bottom"]].set_color("#cfcfcf")
        ax.tick_params(colors=MUTED, which="both", length=0)
        ax.xaxis.label.set_color(MUTED)
        ax.yaxis.label.set_color(MUTED)
        ax.grid(color="#ebebeb", lw=0.8)
        ax.title.set(color=INK, fontsize=11, fontweight="bold")

    with torch.no_grad():
        x = net.prepare(image[None])
        net.solve(x)
    maps = [f[0] for f in net.fired if f.shape[-1] > 1]
    bottom.suptitle(
        "One image on its way through the network: spikes, summed over the neurons at each place",
        color=INK, fontsize=11, fontweight="bold",
    )  # fmt: skip
    axes = bottom.subplots(1, len(maps) + 1)
    axes[0].imshow(x[0, 0].cpu(), cmap="gray", vmin=0, vmax=160)
    axes[0].set_xlabel("8-bit image", color=MUTED)
    for k, (ax, spikes) in enumerate(zip(axes[1:], maps, strict=True)):
        ax.imshow(spikes.sum(0).cpu(), cmap="Blues", vmin=0)
        ax.set_xlabel(f"Layer {k + 1}\n{len(spikes)} x {spikes.shape[-1]}²", color=MUTED)
    for ax in axes:
        ax.set(xticks=[], yticks=[])
        ax.spines[:].set_color("#cfcfcf")
    fig.savefig(path)


def run(out: str | Path, count: int = 2048, device: str | None = None, say=print) -> dict:
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    rows, views, clear, share = [], [], {}, None
    for level in CAMERA:
        error, silent, lost = compare(level, count if level == "nominal" else count // 4, device)
        flooded = lost > 0.2
        if level == "nominal":
            views = by_view(error, silent, lost)
            share = flooded.double().mean().item()
        seen = {k: e[~flooded] for k, e in error.items()}
        rows += [summary(k, level, e, silent[k][~flooded]) for k, e in seen.items()]
        if level == "nominal":
            clear = seen
            clear["catalog"] = torch.where(silent["catalog"][~flooded], 180.0, seen["catalog"])
    path = models_dir() / "star_snn.pt"
    net = load_tracker(path, device)
    about = torch.load(path, map_location="cpu", weights_only=True)["about"]
    image = test_images(64, device=device)[0]
    stars = net.prepare(image).flatten(1).gt(0).sum(1)
    image = image.int()[stars.argsort()[-32:]]  # a good share of the rest shows no sky
    with torch.no_grad():
        net(image)
    report = {
        "images": count,
        "flooded": share,
        "trained_minutes": about.get("minutes"),
        "weights": sum(p.numel() for n, p in net.named_parameters() if n.endswith("weight")),
        "neurons": sum(f[0].numel() for f in net.fired),
        "firing": sum((f > 0).sum().item() for f in net.fired) / sum(f.numel() for f in net.fired),
        "results": rows,
        "blocked": views,
    }
    text = json.dumps(report, indent=1) + "\n"
    (out / "star_snn.json").write_text(text, encoding="utf-8", newline="\n")
    lit = (net.fired[0] > 0).flatten(1).float().mean(1)
    calm = lit.argsort()[len(lit) // 4]
    draw(clear, about.get("history", []), net, image[calm], out / "star_snn.png")
    for r in rows + views:
        say("  ".join(f"{k} {v:.3g}" if isinstance(v, float) else f"{v}" for k, v in r.items()))
    return report


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else "runs/star_snn")
