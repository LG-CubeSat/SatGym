"""The spiking star tracker (star picker and star namer) beside the star catalogue.

``python -m cubesat_adcs.evaluation.star_spiking docs/benchmarks/star_spiking``

Every sky, camera and lens error is new: neither training nor tuning saw these seeds. ``--part`` runs
one of the parts, so that several can run at the same time, and ``--join`` writes the report.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import math
from pathlib import Path

import torch
from torch import Tensor

from cubesat_adcs import frames as F
from cubesat_adcs.algorithms.design import Design, Mission
from cubesat_adcs.algorithms.determination import MEKF
from cubesat_adcs.algorithms.determination.star_tracker import CatalogTracker
from cubesat_adcs.algorithms.library import SYSTEMS, models_dir
from cubesat_adcs.algorithms.neural.star_training import NAMER, spiking_star_tracker
from cubesat_adcs.algorithms.neural.training import lost_share
from cubesat_adcs.config import ScenarioTemplate
from cubesat_adcs.evaluation.bench import CAMERA, sky_images
from cubesat_adcs.evaluation.star_snn import BLOCKED
from cubesat_adcs.simulation import Simulation

FIRST = 2_000_000  # seeds far from those of training, tuning and the other benchmarks
BLOCK = 16  # cameras
TITLES = {
    "catalog": "Star catalogue",
    "catalog_loose": "Star catalogue, limits doubled",
    "picker+catalog": "Spiking picker + star catalogue",
    "finder+namer": "Usual star finder + spiking namer",
    "spiking": "Spiking picker + spiking namer",
    "two_chips": "Spiking, a chip of its own",
    "one_chip": "Spiking, shares a chip with the estimator",
}


def _chips(cameras, device) -> dict:
    """The star trackers that fit an AKD1500."""
    ready = [k for k in SYSTEMS if (models_dir() / k / NAMER).exists()]
    return {k: spiking_star_tracker(models_dir() / k, cameras, device) for k in ready}


def trackers(cameras, device) -> dict:
    catalog = CatalogTracker(cameras, device)
    spiking = spiking_star_tracker(models_dir(), cameras, device)
    picked = CatalogTracker(cameras, device)
    picked.finder = spiking.finder
    plain = spiking_star_tracker(models_dir(), cameras, device)
    plain.finder = type(catalog.finder)(cameras[0], 48, device=device)
    return {
        "catalog": catalog,
        "catalog_loose": CatalogTracker(cameras, device, tolerance=2),
        "picker+catalog": picked,
        "finder+namer": plain,
        "spiking": spiking,
    } | _chips(cameras, device)


def skies(level: str, blocks: int, device: str, images: int = 64, first: int = FIRST) -> list[dict]:
    """Every method on the same images of ``blocks`` times 16 cameras."""
    out: dict[str, list[Tensor]] = {}
    lost = []
    for b in range(blocks):
        stream = sky_images(level, images, device, first + 1000 * b)
        model = next(stream)
        every = trackers(model.configs, device)
        black = float(model.configs[0].black_level_dn)
        for image, scene in stream:
            lost.append(lost_share(image, black, model.renderer.hidden_share(scene)).cpu())
            for name, track in every.items():
                fix = track(image, scene.years, scene.velocity, scene.camera)
                miss = F.to_rotvec(F.mul(fix.q_SN, F.conj(scene.middle)))
                error = torch.rad2deg(miss.norm(dim=-1))
                inside = (miss.abs() < 3 * fix.sigma).all(-1)
                row = torch.stack([error, fix.valid.double(), inside.double()], -1)
                out.setdefault(name, []).append(row.cpu())
    share, rows = torch.cat(lost), []
    views = {"stars in view": (0.0, 0.2)} | {k: v for k, v in BLOCKED.items() if level == "nominal"}
    for view, (low, high) in views.items():
        here = (share >= low) & ((share < high) | (view == "stars in view") & (share <= high))
        for name, parts in out.items():
            error, sure, inside = torch.cat(parts)[here].unbind(-1)
            sure = sure > 0
            good = error[sure & (error < 1)]
            rows.append(
                {
                    "level": level,
                    "view": view,
                    "method": name,
                    "images": len(error),
                    "right": (sure & (error < 1)).double().mean().item(),
                    "wrong": (sure & (error >= 1)).double().mean().item(),
                    "median_arcsec": 3600 * good.median().item() if len(good) else None,
                    "p95_arcsec": 3600 * good.quantile(0.95).item() if len(good) else None,
                    "in_3_sigma": inside[sure].mean().item() if sure.any() else None,
                }
            )
    return rows


def flight(level: str, craft: int, seconds: float, device: str) -> list[dict]:
    """The whole estimator with nothing but a gyro and the star camera, turning slowly.

    The Kalman filter gets its attitudes from the star catalogue or from the spiking networks.
    """
    template = ScenarioTemplate(
        {
            "include": ["preset:train_3u", "preset:camera_mock"],
            "faults": [],
            "spacecraft": {"sensors": {"camera": CAMERA[level]}},
        }
    )
    crew = [template.sample(FIRST + 50_000 + i) for i in range(craft)]
    design, mission = Design.from_template(template), Mission.from_scenarios(crew, device=device)
    keep = ("gyroscope", "star_camera", "gnss")
    sensors = {k: s for k, s in design.sensors.items() if s.type in keep}
    design = dataclasses.replace(design, sensors=sensors)
    ((name, cameras),) = mission.cameras.items()
    ways = {
        "catalog": CatalogTracker(cameras, device),
        "catalog_loose": CatalogTracker(cameras, device, tolerance=2),
        "spiking": spiking_star_tracker(models_dir(), cameras, device),
    } | _chips(cameras, device)
    filters = {k: MEKF(design, mission, device, {name: t}) for k, t in ways.items()}
    log: dict[str, list[Tensor]] = {k: [] for k in filters}
    with Simulation(crew, workers=8, device=device) as sim:
        for _ in range(round(seconds / sim.dt)):
            obs = sim.step()
            truth = sim.truth.q_BN[-1].to(device)
            for k, f in filters.items():
                e = f(obs)
                error = torch.rad2deg(F.error_angle(e.q_BN, truth))
                spread = e.covariance.diagonal(dim1=-2, dim2=-1).sum(-1).sqrt()
                false = (error > 1) & (error > 3 * torch.rad2deg(spread))
                log[k].append(torch.stack([error, e.valid.double(), false.double()], -1).cpu())
        dt = sim.dt
    rows = []
    for k, parts in log.items():
        error, valid, false = torch.stack(parts).unbind(-1)  # [step, craft]
        valid = valid > 0
        first = torch.where(valid.any(0), valid.double().argmax(0) * dt, math.inf)
        e = error[valid]
        rows.append(
            {
                "level": level,
                "method": k,
                "craft": craft,
                "seconds": seconds,
                "started": valid.any(0).double().mean().item(),
                "median_start_s": first.median().item() if first.isfinite().any() else None,
                "available": valid.double().mean().item(),
                "median_deg": e.median().item() if len(e) else None,
                "p95_deg": e[:: max(1, len(e) // 100_000)].quantile(0.95).item()
                if len(e)
                else None,
                "wrong": (valid & (false > 0)).double().mean().item(),  # by its own account too
            }
        )
    return rows


def table(rows: list[dict]) -> str:
    names = {"nominal": "Normal", "degraded": "Noisier", "severe": "Much noisier"}
    names["held_out"] = "Other defects"
    lines = ["| Method | " + " | ".join(names.values()) + " |", "|---" * 5 + "|"]
    of = {(r["level"], r["method"]): r for r in rows if r["view"] == "stars in view"}
    for m, title in TITLES.items():
        if ("nominal", m) not in of:
            continue
        cells = [title]
        for level in names:
            r = of[level, m]
            arc = "" if r["median_arcsec"] is None else f", {r['median_arcsec']:.0f} arcsec"
            wrong = f", **{r['wrong']:.1%} wrong**" if r["wrong"] else ""
            cells.append(f"{r['right']:.1%}{arc}{wrong}")
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("out", type=Path)
    parser.add_argument("--part", choices=[*CAMERA, *(f"flight-{k}" for k in CAMERA)])
    parser.add_argument("--blocks", type=int, default=8, help="Of 16 cameras, 64 images each.")
    parser.add_argument("--craft", type=int, default=32)
    parser.add_argument("--seconds", type=float, default=60)
    parser.add_argument("--first", type=int, default=FIRST, help="First seed of the images.")
    parser.add_argument("--join", action="store_true")
    a = parser.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    parts = [*CAMERA, *(f"flight-{k}" for k in CAMERA)]
    for part in [] if a.join else [a.part] if a.part else parts:
        level = part.removeprefix("flight-")
        if part.startswith("flight-"):
            rows = flight(level, a.craft, a.seconds, device)
        else:
            rows = skies(level, a.blocks, device, first=a.first)
        (a.out / f"part_{part}.json").write_text(json.dumps(rows), encoding="utf-8")
        for r in rows:
            print("  ".join(f"{v:.4g}" if isinstance(v, float) else str(v) for v in r.values()))
    if a.part:
        return
    read = lambda part: json.loads((a.out / f"part_{part}.json").read_text("utf-8"))
    data = {
        "cameras": a.blocks * BLOCK,
        "skies": [r for k in CAMERA for r in read(k)],
        "flights": [r for k in CAMERA for r in read(f"flight-{k}")],
    }
    text = json.dumps(data, indent=1) + "\n"
    (a.out / "star_spiking.json").write_text(text, encoding="utf-8", newline="\n")
    (a.out / "table.md").write_text(table(data["skies"]), encoding="utf-8", newline="\n")
    for part in parts:
        (a.out / f"part_{part}.json").unlink()


if __name__ == "__main__":
    main()
