"""Star trackers against one camera defect at a time, and against all of them together.

``python -m cubesat_adcs.evaluation.defects docs/benchmarks/defects --before FOLDER --after FOLDER``

``before`` holds star networks that never saw these defects and ``after`` those that trained with them.
Skies, cameras and seeds are new to both. ``--part K/N`` does every N-th defect, so that several can
run at the same time, and ``--join`` writes the report.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import torch

from cubesat_adcs import frames as F
from cubesat_adcs.algorithms.determination.star_tracker import CatalogTracker
from cubesat_adcs.algorithms.library import models_dir
from cubesat_adcs.algorithms.neural.star_training import spiking_star_tracker
from cubesat_adcs.algorithms.neural.training import DEFECTIVE
from cubesat_adcs.evaluation.bench import sky_images

FIRST = 40_000_000
# Near the worst that training contains, on an otherwise normal camera.
ONE = {
    "none": {},
    "noise and stripes": {"read_noise_e": 40, "column_noise_e": 30, "row_noise_e": 5},
    "hot, dead and blinking pixels": {
        "hot_pixel_fraction": 0.03,
        "blinking_pixel_fraction": 0.015,
        "dead_pixel_fraction": 3e-3,
    },
    "radiation storm": {"radiation_hits_cm2_s": 2000},
    "out of focus": {"defocus_px": 2.5},
    "lens moved": {"calibration_error_px": 1.5},
    "false and missing stars": {"false_stars": 10, "missing_star_fraction": 0.3},
    "strong glare": {
        "stray_light": {"at_30_deg": 1e-5, "decades_per_10_deg": 0.7, "floor": 1e-9},
        "limb_glow": 3,
    },
    "streaks of sunlight": {
        "sun_streaks": 4,
        "stray_light": {"at_30_deg": 2e-6, "decades_per_10_deg": 0.8, "floor": 1e-9},
    },
    "comet-shaped corners": {"corner_blur_px": 5},
    "haze": {"halo_fraction": 0.5, "halo_px": 20},
    "dust": {"dust": 8},
    "rolling shutter, 2 deg/s": {"readout_s": 0.1, "rate_deg_s": 2},
    "blooming and smear": {"blooming": 1, "smear": 0.02},
    "charge trails": {"charge_trail": 0.4},
    "afterimages, 1 deg/s": {"afterimage": 0.2, "rate_deg_s": 1},
    "bad columns": {"bad_columns": 10},
    "electrical bands": {"band_noise_e": 60},
    "readout glow": {"corner_glow_e_s": 8000},
    "satellite trails": {"satellite_trails": 3},
    "flakes near the lens": {"flakes": 3},
    "random mix of all": DEFECTIVE,
}
TITLES = {
    "catalog": "Star catalogue",
    "catalog_loose": "Star catalogue, limits doubled",
    "before": "Spiking, trained without these defects",
    "after": "Spiking, trained with them",
}


def test(name: str, blocks: int, images: int, folders: dict[str, Path], device: str) -> list[dict]:
    log: dict[str, list] = {}
    clear = []
    for b in range(blocks):
        stream = sky_images(ONE[name], images, device, FIRST + 1000 * b)
        model = next(stream)
        c = model.configs
        ways = {"catalog": CatalogTracker(c, device)}
        ways["catalog_loose"] = CatalogTracker(c, device, tolerance=2)
        ways |= {k: spiking_star_tracker(f, c, device) for k, f in folders.items()}
        for image, scene in stream:
            clear.append((model.renderer.hidden_share(scene) < 0.2).cpu())
            for k, track in ways.items():
                fix = track(image, scene.years, scene.velocity, scene.camera)
                error = torch.rad2deg(F.error_angle(fix.q_SN, scene.middle))
                log.setdefault(k, []).append(torch.stack([error, fix.valid.double()], -1).cpu())
    here, rows = torch.cat(clear), []
    for k, parts in log.items():
        error, sure = torch.cat(parts)[here].unbind(-1)
        good = error[(sure > 0) & (error < 1)]
        rows.append(
            {
                "defect": name,
                "method": k,
                "images": len(error),
                "right": len(good) / len(error),
                "wrong": ((sure > 0) & (error >= 1)).double().mean().item(),
                "median_arcsec": 3600 * good.median().item() if len(good) else None,
            }
        )
    return rows


def table(rows: list[dict]) -> str:
    of = {(r["defect"], r["method"]): r for r in rows}
    lines = ["| Defect | " + " | ".join(TITLES.values()) + " |", "|---" * 5 + "|"]
    for name in ONE:
        cells = [name]
        for m in TITLES:
            r = of[name, m]
            wrong = f", **{r['wrong']:.1%} wrong**" if r["wrong"] else ""
            cells.append(f"{r['right']:.1%}{wrong}")
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("out", type=Path)
    parser.add_argument("--before", type=Path, required=True)
    parser.add_argument("--after", type=Path, default=None)
    parser.add_argument("--part", default="0/1")
    parser.add_argument("--blocks", type=int, default=12, help="Of 16 cameras.")
    parser.add_argument("--images", type=int, default=32, help="In each block.")
    parser.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    parser.add_argument("--join", action="store_true")
    a = parser.parse_args()
    (a.out / "parts").mkdir(parents=True, exist_ok=True)
    file = lambda k: a.out / "parts" / f"{k}.json"
    first, step = (int(x) for x in a.part.split("/"))
    folders = {"before": a.before, "after": a.after or models_dir()}
    for k in [] if a.join else range(first, len(ONE), step):
        rows = test(list(ONE)[k], a.blocks, a.images, folders, a.device)
        file(k).write_text(json.dumps(rows), encoding="utf-8")
        for r in rows:
            print("  ".join(f"{v:.3g}" if isinstance(v, float) else str(v) for v in r.values()))
    if not a.join and step > 1:
        return
    rows = [r for k in range(len(ONE)) for r in json.loads(file(k).read_text("utf-8"))]
    text = json.dumps({"cameras": 16 * a.blocks, "rows": rows}, indent=1) + "\n"
    (a.out / "defects.json").write_text(text, encoding="utf-8", newline="\n")
    (a.out / "table.md").write_text(table(rows), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
