"""Which camera artefacts break which star tracker? Each one alone, from mild to extreme.

``python -m cubesat_adcs.evaluation.artefacts docs/benchmarks/artefacts``

Every row uses the same skies. ``--part 0/3`` runs a third of the rows, to share the work.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import torch

from cubesat_adcs import frames as F
from cubesat_adcs.algorithms.library import TITLES
from cubesat_adcs.algorithms.neural.training import is_flooded
from cubesat_adcs.evaluation.bench import sky_images, star_trackers

# The camera before 29 December 2026, whose artefacts were milder and partly did not last.
OLD = {
    "read_noise_spread": 0, "column_noise_e": 0, "row_noise_e": 0, "blinking_pixel_fraction": 0,
    "hot_pixel_fraction": 1e-4, "false_stars": 0, "calibration_error_px": 0,
}  # fmt: skip
SWEEPS = {
    "Read noise, e-": ("read_noise_e", (20, 40, 80)),
    "Column stripes, e-": ("column_noise_e", (10, 30, 60)),
    "Hot pixels, %": ("hot_pixel_fraction", (0.01, 0.03, 0.1)),
    "Blinking pixels, %": ("blinking_pixel_fraction", (0.01, 0.1)),
    "False stars in view": ("false_stars", (3, 10, 30)),
    "Missing stars, %": ("missing_star_fraction", (0.15, 0.3, 0.5)),
    "Radiation, hits/cm²/s": ("radiation_hits_cm2_s", (60, 500, 2000)),
    "Defocus, px": ("defocus_px", (1.2, 3, 5)),
    "Calibration off by, px": ("calibration_error_px", (0.3, 1, 2)),
    "Light that is left, %": ("quantum_efficiency", (0.5, 0.2)),
    "Detector temperature, °C": ("temperature_c", (40, 60)),
    "Turning, deg/s": ("rate_deg_s", (3, 6, 12)),
}


def cases() -> list[tuple[str, dict]]:
    out: list[tuple[str, dict]] = [("Normal camera", {}), ("Camera before this check", OLD)]
    for title, (key, values) in SWEEPS.items():
        for v in values:
            shown = f"{100 * v:g}" if "%" in title else f"{v:g}"
            # Relative to the 0.4 of the normal camera.
            out.append((f"{title}: {shown}", {key: 0.4 * v if key == "quantum_efficiency" else v}))
    return out


def measure(name: str, change: dict, count: int, device: str) -> list[dict]:
    images = sky_images(dict(change), count, device)
    model = next(images)
    cameras = model.configs
    trackers = star_trackers(cameras, device)
    black = float(cameras[0].black_level_dn)
    error, sure = {k: [] for k in trackers}, {k: [] for k in trackers}
    for image, scene in images:
        clear = ~is_flooded(image, black, model.renderer.hidden_share(scene))
        for k, f in trackers.items():
            fix = f(image, scene.years, scene.velocity, scene.camera)
            error[k].append(torch.rad2deg(F.error_angle(fix.q_SN, scene.middle))[clear].cpu())
            sure[k].append(fix.valid[clear].cpu())
    rows = []
    for k in trackers:
        e, ok = torch.cat(error[k]), torch.cat(sure[k])
        right = 1.0 if k == "catalog" else 20.0  # degrees; the networks are far coarser
        rows.append(
            {
                "artefact": name,
                "method": k,
                "images": len(e),
                "answers": ok.double().mean().item(),
                "wrong": (ok & (e > right)).double().mean().item(),
                "answer_median_deg": e[ok].median().item() if ok.any() else None,
                "median_deg": e.median().item(),
                "within_20_deg": (e < 20).double().mean().item(),
            }
        )
    return rows


def table(rows: list[dict]) -> str:
    names = list(dict.fromkeys(r["artefact"] for r in rows))
    of = {(r["artefact"], r["method"]): r for r in rows}
    lines = [
        "| Artefact | Catalogue solves | Its error | Its wrong answers "
        + "| CNN, median | Spiking, median | Spiking within 20° |",
        "|---|---|---|---|---|---|---|",
    ]
    for n in names:
        c = of[n, "catalog"]
        middle = c["answer_median_deg"]
        cells = [
            n,
            f"{c['answers']:.0%}",
            "none" if middle is None else f"{3600 * middle:.0f} arcsec",
        ]
        cells.append(f"{c['wrong']:.1%}")
        for k in ("cnn", "star_snn"):
            cells.append(f"{of[n, k]['median_deg']:.2g}°" if (n, k) in of else "")
        cells.append(f"{of[n, 'star_snn']['within_20_deg']:.0%}" if (n, "star_snn") in of else "")
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("out", type=Path)
    parser.add_argument("--images", type=int, default=512)
    parser.add_argument("--part", default="0/1", help="Which share of the rows, such as 0/3.")
    parser.add_argument("--join", action="store_true", help="Only write the table from all parts.")
    a = parser.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    every = cases()
    if not a.join:
        device = "cuda" if torch.cuda.is_available() else "cpu"
        part, parts = map(int, a.part.split("/"))
        rows = [r for n, c in every[part::parts] for r in measure(n, c, a.images, device)]
        text = json.dumps(rows, indent=1) + "\n"
        (a.out / f"part_{part}.json").write_text(text, encoding="utf-8", newline="\n")
        if parts > 1:
            return
    files = sorted(a.out.glob("part_*.json"))
    order = [n for n, _ in every]
    rows = [r for f in files for r in json.loads(f.read_text("utf-8"))]
    rows.sort(key=lambda r: order.index(r["artefact"]))
    text = json.dumps(rows, indent=1) + "\n"
    (a.out / "artefacts.json").write_text(text, encoding="utf-8", newline="\n")
    (a.out / "table.md").write_text(table(rows), encoding="utf-8", newline="\n")
    for f in files:
        f.unlink()
    print(
        f"{len(rows)} rows, methods: " + ", ".join(TITLES[k] for k in {r["method"] for r in rows})
    )


if __name__ == "__main__":
    main()
