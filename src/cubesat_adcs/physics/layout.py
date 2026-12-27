"""Column layout of the truth array that simulations write and everything else reads."""

from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property


@dataclass(frozen=True)
class TruthLayout:
    """Names for the columns of a flat truth row. All values are SI.

    ``field_N`` is the geomagnetic field, ``sun_N`` and ``moon_N`` are positions and
    ``sun_velocity_N`` a velocity relative to the centre of the Earth, and ``accel_B`` is the non-gravitational acceleration of the body
    origin. ``position_N`` and ``velocity_N`` are those of the centre of mass.
    """

    n_torquers: int = 0
    n_wheels: int = 0
    n_thrusters: int = 0

    @cached_property
    def slices(self) -> dict[str, slice]:
        sizes = {
            "time": 1,
            "position_N": 3,
            "velocity_N": 3,
            "q_BN": 4,
            "omega_B": 3,
            "omega_dot_B": 3,
            "accel_B": 3,
            "field_N": 3,
            "sun_N": 3,
            "sun_velocity_N": 3,
            "moon_N": 3,
            "dcm_PN": 9,
            "illumination": 1,
            "density": 1,
            "power": 1,
            "actuator_torque_B": 3,
            "dipole": self.n_torquers,
            "wheel_speed": self.n_wheels,
            "wheel_torque": self.n_wheels,
            "thrust": self.n_thrusters,
        }
        out, start = {}, 0
        for name, n in sizes.items():
            out[name] = slice(start, start + n)
            start += n
        return out

    @property
    def width(self) -> int:
        return self.slices["thrust"].stop

    @property
    def command_width(self) -> int:
        return self.n_torquers + self.n_wheels + self.n_thrusters
