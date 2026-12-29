"""Real flight software in the loop."""

from cubesat_adcs.flight_software.build import FIXES, build
from cubesat_adcs.flight_software.link import (
    InProcess,
    OverSocket,
    at_sensor_rate,
    attitude_error_deg,
)
from cubesat_adcs.flight_software.run import fly

__all__ = [
    "FIXES",
    "InProcess",
    "OverSocket",
    "at_sensor_rate",
    "attitude_error_deg",
    "build",
    "fly",
]
