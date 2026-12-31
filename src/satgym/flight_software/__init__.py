"""Real flight software in the loop."""

from satgym.flight_software.build import FIXES, build
from satgym.flight_software.link import (
    InProcess,
    OverSocket,
    at_sensor_rate,
    attitude_error_deg,
)
from satgym.flight_software.run import fly

__all__ = [
    "FIXES",
    "InProcess",
    "OverSocket",
    "at_sensor_rate",
    "attitude_error_deg",
    "build",
    "fly",
]
