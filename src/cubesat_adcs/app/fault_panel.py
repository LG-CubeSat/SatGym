"""Which faults the app offers for a spacecraft, in words a person can read."""

from __future__ import annotations

from cubesat_adcs.config.faults import FAULT_TYPES, SIZES, supports, units
from cubesat_adcs.config.schema import Spacecraft

TITLES = {
    "noise": "Extra noise",
    "bias": "Offset",
    "quantization": "Coarse steps",
    "scale": "Scale error",
    "misalignment": "Knocked out of line",
    "sensitivity": "Weakened",
    "interference": "Coil interference",
    "dropout": "Lost samples",
    "corruption": "Garbage samples",
    "frozen": "Frozen",
    "failure": "Dead",
    "hot_pixels": "Hot pixels",
}
# Unit of a reading, and the factor from the simulator's unit to it.
UNITS = {
    "gyroscope": ("deg/s", 57.29578),
    "accelerometer": ("m/s²", 1),
    "magnetometer": ("µT", 1e6),
    "coarse_sun_sensors": ("of full sunlight", 1),
    "fine_sun_sensor": ("deg", 1),
    "horizon_sensor": ("deg", 1),
    "gnss": ("m", 1),
    "star_tracker": ("deg", 1),
    "star_camera": ("counts", 1),
}


def _full_effect(fault: str, kind: str) -> str:
    """What severity 1 means."""
    size = SIZES[fault][kind]
    if fault == "dropout":
        return "every sample is lost"
    if fault == "corruption":
        return "every sample is garbage"
    if fault == "frozen":
        if kind == "actuator":
            return "repeats its last command, at any severity"
        return "repeats its last reading, at any severity"
    if fault == "failure":
        return "stops working, at any severity"
    if fault == "sensitivity":
        return "no output" if kind == "actuator" else "no light gets through"
    if fault == "misalignment":
        return f"turned by {size:g} deg"
    if fault == "scale":
        return f"{100 * size:g}% wrong on each axis"
    if fault == "hot_pixels":
        return f"{100 * size:g}% of the pixels turn hot"
    if fault == "interference":
        return f"{size:g} times the normal coil field"
    unit, factor = UNITS[kind]
    amount = f"{size * factor:.3g} {unit}"
    return {"noise": f"{amount} (1 sigma)", "bias": f"{amount} off"}.get(fault, f"{amount} steps")


def options(craft: Spacecraft) -> list[dict]:
    """For every sensor and actuator: its faults, and what each does at full severity."""
    out = []
    for target in [*craft.sensors, *units(craft)]:
        kind = craft.sensors[target].type if target in craft.sensors else "actuator"
        faults = [
            {"type": f, "title": TITLES[f], "full": _full_effect(f, kind)}
            for f in FAULT_TYPES
            if supports(f, target, craft)
        ]
        out.append({"target": target, "faults": faults})
    return out
