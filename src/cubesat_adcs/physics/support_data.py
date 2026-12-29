"""Ephemeris, gravity and magnetic field files that Basilisk downloads on first use."""

from __future__ import annotations

from pathlib import Path


def prefetch() -> dict[str, Path]:
    """Download every support file the simulator needs, one at a time.

    Call this in the parent process before starting workers. Basilisk's fetcher creates
    its cache directories without tolerating a concurrent creator, so parallel first
    use raises FileExistsError.
    """
    from Basilisk.utilities.supportDataTools.dataFetcher import DataFile, get_path

    eph, grav = DataFile.EphemerisData, DataFile.LocalGravData
    files = (
        eph.de430,
        eph.naif0012,
        eph.pck00010,
        eph.de_403_masses,
        grav.GGM03S,
        grav.GGM03S_J2_only,
        DataFile.MagneticFieldData.WMM,
    )
    return {f.name: Path(get_path(f)) for f in files}
