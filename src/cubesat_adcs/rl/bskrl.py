"""The same CubeSat in BSK-RL, which is about planning a mission rather than controlling attitude.

BSK-RL and this package both run on Basilisk. BSK-RL pins an old pytest, so give it an environment
of its own: ``pip install ".[bskrl]"``. See ``examples/bskrl_tasking.py``.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from cubesat_adcs.config.schema import Scenario
from cubesat_adcs.physics.spacecraft_sim import initial_state

MU = 3.986004415e14
DEFAULT_INERTIA = 330 / 12 * (1.04**2 + 1.58**2)  # kg m^2, the largest of its default satellite


def sat_args(scenario: Scenario) -> dict[str, Any]:
    """Arguments for a BSK-RL satellite with this scenario's body, orbit and tumble.

    BSK-RL takes the inertia of a uniform box about its centre. Coils, sensor errors and faults
    have no counterpart there.
    """
    craft = scenario.spacecraft
    x, y, z = (float(v) for v in craft.size_m)
    r, v = initial_state(scenario, MU)
    q = np.asarray(scenario.attitude.q_BN, float)
    q = q / np.linalg.norm(q) * (1 if q[0] >= 0 else -1)
    # Its pointing gains suit its default satellite. Scale them by the smallest inertia, because it
    # steers once a second, and more would shake the light axis apart.
    moments = np.linalg.eigvalsh(craft.inertia())
    lighter = float(moments[0]) / DEFAULT_INERTIA
    args: dict[str, Any] = {
        "K": 7.0 * lighter,
        "P": 35.0 * lighter,
        "mass": float(craft.mass_kg),
        # Its inertia formula has height along x, width along y and depth along z.
        "height": x,
        "width": y,
        "depth": z,
        "rN": r,
        "vN": v,
        "oe": None,
        "mu": MU,
        "sigma_init": q[1:] / (1 + q[0]),
        "omega_init": np.asarray(scenario.attitude.omega_rad_s, float),
    }
    wheels = craft.actuators.wheels
    if wheels is not None:
        top = wheels.max_speed_rpm
        args |= {
            "u_max": wheels.max_torque_nm,
            "maxWheelSpeed": top,
            "wheelSpeeds": np.zeros(wheels.count),
        }
        # Its longest turn then runs at half the rate that fills the wheels, which ends an episode.
        share = float(np.abs(wheels.nominal_axes()).sum(0).min())
        momentum = wheels.inertia_kg_m2 * top * 2 * math.pi / 60 * share
        args["K"] = min(args["K"], args["P"] * momentum / float(moments[-1]) / 2)
    return args


def dynamics(scenario: Scenario, base: type | None = None) -> type:
    """A BSK-RL dynamics model with this CubeSat's wheels.

    Its own model always has three wheels that each hold more spinning mass than a CubeSat has in
    all. ``base`` is the model to change, by default ``BasicDynamicsModel``.
    """
    from Basilisk.simulation import reactionWheelStateEffector
    from Basilisk.utilities import simIncludeRW
    from bsk_rl.sim import dyn
    from bsk_rl.utils.functional import default_args

    wheels = scenario.spacecraft.actuators.wheels
    if wheels is None:
        raise ValueError("BSK-RL points with wheels, and this CubeSat has none")
    axes, inertia = wheels.nominal_axes(), wheels.inertia_kg_m2

    class CubeSatDynamics(base or dyn.BasicDynamicsModel):
        @property
        def wheel_speeds(self):
            """Speed of every wheel (rad/s). The original reads three."""
            speeds = self.rwStateEffector.rwSpeedOutMsg.read().wheelSpeeds
            return np.array(speeds)[: len(axes)]

        @default_args(
            wheelSpeeds=lambda: np.zeros(len(axes)),
            maxWheelSpeed=wheels.max_speed_rpm,
            u_max=wheels.max_torque_nm,
        )
        def setup_reaction_wheel_dyn_effector(
            self, wheelSpeeds, maxWheelSpeed, u_max, priority=997, **kwargs
        ) -> None:
            self.maxWheelSpeed = maxWheelSpeed
            self.rwFactory = simIncludeRW.rwFactory()
            self.rwStateEffector = reactionWheelStateEffector.ReactionWheelStateEffector()
            for axis, speed in zip(axes, wheelSpeeds, strict=True):
                self.rwFactory.create(
                    "custom",
                    list(axis),
                    Js=inertia,
                    Omega=speed,
                    Omega_max=maxWheelSpeed,
                    u_max=u_max,
                )
            self.rwFactory.addToSpacecraft("ReactionWheels", self.rwStateEffector, self.scObject)
            self.simulator.AddModelToTask(
                self.task_name, self.rwStateEffector, ModelPriority=priority
            )

    return CubeSatDynamics
