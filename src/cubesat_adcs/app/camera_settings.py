"""The star camera settings that can be changed in the browser."""

from __future__ import annotations

from typing import Any

from cubesat_adcs.config.schema import Scenario, StarCamera

# Path inside StarCamera, label, unit. A number at the end of a path is a position in a list.
SETTINGS: dict[str, list[tuple[str, str, str]]] = {
    "Lens": [
        ("resolution.0", "Image width", "px"),
        ("resolution.1", "Image height", "px"),
        ("focal_length_mm", "Focal length", "mm"),
        ("pixel_pitch_um", "Pixel size", "µm"),
        ("aperture_mm", "Aperture", "mm"),
        ("psf_sigma_px", "Star blur (sigma)", "px"),
        ("defocus_px", "Defocus radius", "px"),
        ("vignetting", "Corner darkening", "0 to 1"),
        ("distortion.0", "Distortion k1", ""),
        ("distortion.1", "Distortion k2", ""),
        ("stray_light.at_30_deg", "Glare 30° from the Sun", "ratio"),
    ],
    "Detector": [
        ("exposure_s", "Exposure", "s"),
        ("rate_hz", "Frame rate", "Hz"),
        ("latency_s", "Delay after exposure", "s"),
        ("bit_depth", "Bit depth", "bits"),
        ("quantum_efficiency", "Quantum efficiency", "0 to 1"),
        ("full_well_e", "Full well", "e-"),
        ("read_noise_e", "Read noise", "e-"),
        ("column_noise_e", "Column pattern", "e-"),
        ("row_noise_e", "Row noise", "e-"),
        ("blinking_pixel_fraction", "Blinking pixels", "fraction"),
        ("dark_current_e_s", "Dark current at 20 °C", "e-/s"),
        ("temperature_c", "Temperature", "°C"),
        ("hot_pixel_fraction", "Hot pixels", "fraction"),
        ("dead_pixel_fraction", "Dead pixels", "fraction"),
        ("radiation_hits_cm2_s", "Radiation hits", "/cm²/s"),
        ("shot_noise", "Shot noise", ""),
    ],
    "Scene": [
        ("faintest_magnitude", "Faintest star", "mag"),
        ("missing_star_fraction", "Missing stars", "fraction"),
        ("false_stars", "False stars", "in view"),
        ("dropout_probability", "Lost frames", "fraction"),
        ("stars", "Stars", ""),
        ("bodies", "Earth, Moon and Sun", ""),
        ("aberration", "Aberration", ""),
    ],
    "Defects": [
        ("calibration_error_px", "Lens moved", "px"),
        ("corner_blur_px", "Comet-shaped corners", "px"),
        ("halo_fraction", "Haze", "fraction"),
        ("dust", "Specks of dust", "on the lens"),
        ("sun_streaks", "Streaks of sunlight", "times glare"),
        ("readout_s", "Rolling shutter", "s"),
        ("blooming", "Blooming", "0 to 1"),
        ("smear", "Smear", "fraction"),
        ("charge_trail", "Charge trails", "fraction"),
        ("afterimage", "Afterimage", "fraction"),
        ("bad_columns", "Bad columns", "in view"),
        ("band_noise_e", "Electrical bands", "e-"),
        ("corner_glow_e_s", "Readout glow", "e-/s"),
        ("satellite_trails", "Satellite trails", "in view"),
        ("flakes", "Flakes near the lens", "in view"),
    ],
}
PATHS = {path for rows in SETTINGS.values() for path, _, _ in rows}


def _parent(node: Any, path: str) -> tuple[Any, str | int]:
    *parents, last = path.split(".")
    for key in parents:
        node = node[key]
    return node, int(last) if isinstance(node, list) else last


def describe(camera: StarCamera) -> list[dict]:
    """Groups of settings with their current values, for the browser to draw."""
    values = camera.model_dump()
    groups = []
    for title, rows in SETTINGS.items():
        fields = []
        for path, label, unit in rows:
            node, key = _parent(values, path)
            fields.append({"path": path, "label": label, "unit": unit, "value": node[key]})
        groups.append({"title": title, "fields": fields})
    return groups


def apply(scenario: Scenario, name: str, changes: dict[str, Any]) -> Scenario:
    """The scenario with settings of camera ``name`` replaced, checked again as a whole."""
    unknown = set(changes) - PATHS
    if unknown:
        raise ValueError(f"unknown camera settings {sorted(unknown)}")
    tree = scenario.model_dump()
    for path, value in changes.items():
        node, key = _parent(tree["spacecraft"]["sensors"][name], path)
        node[key] = value
    return Scenario.model_validate(tree)
