"""Hipparcos stars: download once, then positions for any date.

Positions and motions are from the 2007 re-reduction (van Leeuwen, VizieR I/311) and V
magnitudes from the original catalogue (ESA SP-1200, VizieR I/239).
"""

from __future__ import annotations

import hashlib
import io
import os
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path

import numpy as np
import torch
from torch import Tensor

# VizieR and its copies in other countries. A checksum makes sure that all give the same stars.
MIRRORS = (
    "https://vizier.cfa.harvard.edu",
    "https://vizier.cds.unistra.fr",
    "https://vizier.idia.ac.za",
    "https://vizier.china-vo.org",
)
TABLES = {
    "I/311/hip2": ("HIP", "RArad", "DErad", "pmRA", "pmDE", "B-V"),
    "I/239/hip_main": ("HIP", "Vmag"),
}
PAUSES_S = (0, 10, 30)  # before each round of trying every mirror, which can fail for a moment
SHA256 = "273d40f55bba6324b0ac616085f07b0d1f1dbfe1df5eec874e7da8b6f9fa03ad"
EPOCH = datetime(1991, 4, 2, 13, 30, tzinfo=UTC)  # J1991.25
YEAR = 365.25 * 86400
MAS = np.pi / 180 / 3600e3
FIELDS = ("hip", "ra_deg", "dec_deg", "pm_ra_mas", "pm_dec_mas", "color", "magnitude")


def cache_dir() -> Path:
    import pooch

    return Path(os.environ.get("CUBESAT_ADCS_DATA") or pooch.os_cache("cubesat_adcs"))


def _download(host: str, table: str) -> np.ndarray:
    """One VizieR table as rows sorted by star number, with NaN where a value is missing."""
    columns = TABLES[table]
    query = {"-source": table, "-out.max": "unlimited", "-out": ",".join(columns)}
    url = f"{host}/viz-bin/asu-tsv?{urllib.parse.urlencode(query)}"
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=60) as reply:
        text = reply.read().decode("ascii", "replace")
    lines = [x for x in text.splitlines() if x and not x.startswith("#")]
    start = next((i + 1 for i, x in enumerate(lines) if x.startswith("---")), None)
    if start is None:
        raise ValueError(f"{host} sent no table")
    rows = np.genfromtxt(io.StringIO("\n".join(lines[start:])), delimiter="\t", comments=None)
    if rows.ndim != 2 or rows.shape[1] != len(columns):
        raise ValueError(f"{host} sent a table of the wrong shape")
    return rows[np.argsort(rows[:, 0])]


def digest(rows: np.ndarray) -> str:
    """Checksum of the values, so page headers and row order do not matter."""
    whole = np.where(np.isnan(rows), -(2**60), np.round(rows * 1e8)).astype("<i8")
    return hashlib.sha256(whole.tobytes()).hexdigest()


def fetch_catalog(force: bool = False) -> Path:
    """Download the catalogue if needed and return its path."""
    path = cache_dir() / "hipparcos.npy"
    if path.exists() and not force and digest(np.load(path)) == SHA256:
        return path
    errors = []
    for pause, host in ((p if i == 0 else 0, h) for p in PAUSES_S for i, h in enumerate(MIRRORS)):
        time.sleep(pause)
        try:
            new, old = (_download(host, table) for table in TABLES)
            magnitude = np.full(len(new), np.nan)
            at = np.searchsorted(old[:, 0], new[:, 0]).clip(max=len(old) - 1)
            found = old[at, 0] == new[:, 0]
            magnitude[found] = old[at[found], 1]
            rows = np.column_stack([new, magnitude])
            if digest(rows) != SHA256:
                raise ValueError(f"checksum mismatch ({digest(rows)})")
        except (OSError, ValueError) as e:
            errors.append(f"{host}: {e}")
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(f".{os.getpid()}.npy")
        np.save(temporary, rows)
        temporary.replace(path)
        return path
    raise RuntimeError("could not download the star catalogue:\n" + "\n".join(errors))


@dataclass(frozen=True)
class StarCatalog:
    """Stars sorted from bright to faint. Directions are ICRF, which matches J2000 to 0.02 arcsec."""

    hip: Tensor
    direction: Tensor  # [S, 3] at J1991.25
    motion: Tensor  # [S, 3], rad per year, perpendicular to direction
    magnitude: Tensor  # V
    color: Tensor  # B-V

    @classmethod
    def load(cls, faintest: float = 9.0, device="cpu") -> StarCatalog:
        return _load(faintest, str(device))

    @classmethod
    def _read(cls, faintest: float, device: str) -> StarCatalog:
        columns = dict(zip(FIELDS, np.load(fetch_catalog()).T, strict=True))
        keep = columns["magnitude"] <= faintest
        order = np.flatnonzero(keep)[np.argsort(columns["magnitude"][keep], kind="stable")]
        c = {k: v[order] for k, v in columns.items()}
        ra, dec = np.radians(c["ra_deg"]), np.radians(c["dec_deg"])
        zero = np.zeros_like(ra)
        u = np.stack([np.cos(dec) * np.cos(ra), np.cos(dec) * np.sin(ra), np.sin(dec)], -1)
        east = np.stack([-np.sin(ra), np.cos(ra), zero], -1)
        north = np.cross(u, east)
        motion = MAS * (c["pm_ra_mas"][:, None] * east + c["pm_dec_mas"][:, None] * north)

        def tensor(x):
            return torch.as_tensor(np.ascontiguousarray(x), device=device)

        return cls(
            hip=tensor(c["hip"].astype(np.int64)),
            direction=tensor(u),
            motion=tensor(motion),
            magnitude=tensor(c["magnitude"]),
            color=tensor(np.nan_to_num(c["color"], nan=0.65)),
        )

    def __len__(self) -> int:
        return len(self.hip)

    def at(self, years: Tensor, stars: Tensor | slice = slice(None)) -> Tensor:
        """Unit vectors ``years`` after J1991.25. Parallax, at most 0.8 arcsec, is left out."""
        moved = self.direction[stars] + years[..., None] * self.motion[stars]
        return moved / moved.norm(dim=-1, keepdim=True)


def years_since_catalog(epoch: datetime) -> float:
    return (epoch - EPOCH).total_seconds() / YEAR


@lru_cache(maxsize=8)
def _load(faintest: float, device: str) -> StarCatalog:
    return StarCatalog._read(faintest, device)
