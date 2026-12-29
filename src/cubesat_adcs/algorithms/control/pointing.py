"""Quaternion feedback, and sharing its torque among wheels and magnetorquers.

The controller sees an attitude estimate, never the truth. It asks for a body torque from the
error in attitude and rate (Wie, 1989). Wheels give that torque, and magnetorquers push on the
Earth's field to stop the wheels from filling up.

Coils alone cannot turn a craft about the field, and plain feedback through them never settles.
Without wheels a craft therefore points at the Sun by spinning slowly about the axis that should
face it. The coils only steer the angular momentum, which can wait for the field to change.
"""

from __future__ import annotations

import math

import numpy as np
import torch
from torch import Tensor

from cubesat_adcs import frames as F
from cubesat_adcs.algorithms.base import Estimate
from cubesat_adcs.algorithms.control.bdot import quiet_steps
from cubesat_adcs.algorithms.design import Design
from cubesat_adcs.algorithms.onboard import References


class Target:
    """Wanted attitude and rate over time. ``what`` is sun, nadir or inertial.

    Sun and nadir turn body axis ``axis`` to the target and leave the angle about it free, which
    needs less turning than a full attitude. ``wanted`` [N, 4] is used by inertial only.
    """

    def __init__(self, what: str = "sun", axis=(0.0, 0.0, 1.0), wanted: Tensor | None = None):
        if what not in ("sun", "nadir", "inertial"):
            raise ValueError("a target is sun, nadir or inertial")
        self.what, self.axis, self.wanted = what, axis, wanted

    def error(self, e: Estimate, ref: References) -> tuple[Tensor, Tensor]:
        """Rotation still to make (rotation vector, body axes) and the wanted body rate."""
        if self.what == "inertial":
            turn = F.to_rotvec(F.mul(F.conj(e.q_BN), self.wanted.to(e.q_BN)))
            return turn, torch.zeros_like(turn)
        towards = ref.sun if self.what == "sun" else ref.nadir
        goal = F.rotate(e.q_BN, towards)
        axis = torch.as_tensor(self.axis, dtype=goal.dtype, device=goal.device).expand_as(goal)
        across = F.cross(axis, goal)
        size = across.norm(dim=-1, keepdim=True)
        angle = torch.atan2(size, F.dot(axis, goal)[..., None])
        # Pointing exactly away, any way round will do.
        spare = F.cross(axis, axis.roll(1, -1))
        way = torch.where(size > 1e-6, across / size.clamp_min(1e-12), F.normalize(spare))
        if self.what == "sun":
            return angle * way, torch.zeros_like(way)
        orbit = F.cross(ref.position, ref.velocity) / F.dot(ref.position, ref.position)[..., None]
        turning = F.rotate(e.q_BN, orbit)
        return angle * way, turning - F.dot(turning, goal)[..., None] * goal


class Pointing:
    """Point at a :class:`Target` with wheels, or with coils alone.

    ``bandwidth`` is in rad/s. Large turns are limited to ``slew`` rad/s, so that the wheels do
    not run out of speed on the way. ``spin`` is the rate in rad/s about the pointed axis for
    craft without wheels. Nadir and inertial targets need wheels to be held well.
    """

    def __init__(
        self,
        design: Design,
        target: Target,
        bandwidth: float | None = None,
        damping: float = 0.9,
        slew: float | None = None,
        spin: float = math.radians(6),
        device="cpu",
    ):
        self.design, self.target = design, target

        def tensor(x) -> Tensor:
            return torch.as_tensor(np.asarray(x), dtype=torch.float64, device=device)

        self.inertia = tensor(design.inertia)
        self.coils, self.wheels = len(design.coil_axes), len(design.wheel_axes)
        if not self.coils and not self.wheels:
            raise ValueError("pointing needs wheels or magnetorquers")
        # Coils have a hundredth of the wheels' torque, so they need a slower loop.
        w = bandwidth or (0.12 if self.wheels else 0.006)
        self.pull = 0.25 * w  # how fast the integral term acts, 1/s
        self.stiffness, self.drag = w * w * self.inertia, 2 * damping * w * self.inertia
        if self.wheels:
            self.wheel_axes = tensor(design.wheel_axes)
            self.to_wheels = torch.linalg.pinv(self.wheel_axes.mT)
            store = design.wheel_inertia * design.wheel_speed
            room = 0.4 * store * np.linalg.norm(design.wheel_axes, axis=0).min()
            slew = slew or room / float(np.diag(design.inertia).max())
        self.slew = slew or math.radians(0.3)
        self.spin = spin if not self.wheels and target.what == "sun" else 0.0
        if self.coils:
            self.to_coils = torch.linalg.pinv(tensor(design.coil_axes).mT)
        self.momentum: Tensor | None = None
        self.owed: Tensor | None = None
        self.sum: Tensor | None = None  # integral of small errors, rad s
        self.steps = 0
        self.resting = False  # keep the coils off, so that the magnetometer can be read

    def reset(self, index: Tensor) -> None:
        """Forget the momentum built up by spacecraft that start again."""
        if self.momentum is not None:
            self.momentum[index], self.owed[index], self.sum[index] = 0.0, 0.0, 0.0

    def _spin_torque(self, e: Estimate, ref: References) -> Tensor:
        """Bring the angular momentum to the Sun line, and the spin to the pointed axis.

        The first term alone would be as content with the craft backwards and spinning the other
        way. The second makes that state unstable, and it damps nutation.
        """
        stored = F.matvec(self.inertia, e.omega_B)
        axis = torch.as_tensor(self.target.axis, dtype=stored.dtype, device=stored.device)
        size = self.spin * (axis @ self.inertia @ axis)
        sun = F.rotate(e.q_BN, ref.sun)
        return 4e-3 * (size * sun - stored) + 6e-3 * (size * axis - stored)

    def torque(self, e: Estimate, ref: References) -> Tensor:
        if self.spin:
            return self._spin_torque(e, ref)
        turn, wanted = self.target.error(e, ref)
        # As the error grows, ask for a steady turn instead of an ever larger torque.
        # The integral removes the offset that wheel friction and drag would leave.
        small = (turn.norm(dim=-1, keepdim=True) < math.radians(3)) & e.valid[:, None]
        self.sum = torch.where(small, self.sum + turn / self.design.control_hz, 0.0)
        total = turn + self.pull * self.sum
        w_turn = F.matvec(torch.linalg.solve(self.drag, self.stiffness), total)
        fast = w_turn.norm(dim=-1, keepdim=True)
        rate = wanted + w_turn * (self.slew / fast.clamp_min(self.slew))
        stored = F.matvec(self.inertia, e.omega_B)
        if self.wheels:
            stored = stored + self.momentum @ self.wheel_axes
        gyric = F.cross(e.omega_B, stored)
        return F.matvec(self.drag, rate - e.omega_B) + gyric

    def _search(self, e: Estimate) -> Tensor:
        """With the attitude unknown, turn slowly until some sensor finds the Sun, Earth or stars.

        The axis itself wanders, so that the sensors do not keep sweeping the same circle.
        """
        self.steps += 1
        if not self.wheels:
            return torch.zeros_like(e.omega_B)
        angle = 0.01 * self.steps / self.design.control_hz
        way = e.omega_B.new_tensor([math.cos(angle), math.sin(angle), 0.5])
        return F.matvec(self.drag, self.slew * F.normalize(way) - e.omega_B)

    def __call__(self, e: Estimate, ref: References) -> Tensor:
        n = len(e.q_BN)
        out = e.q_BN.new_zeros(n, self.design.command_width)
        if self.momentum is None:
            self.momentum = out.new_zeros(n, self.wheels)
            self.owed, self.sum = out.new_zeros(n, self.coils), out.new_zeros(n, 3)
        torque = torch.where(e.valid[:, None], self.torque(e, ref), self._search(e))
        field = F.rotate(e.q_BN, ref.field)
        if self.wheels:
            limit = self.design.wheel_torque
            wheel = -torque @ self.to_wheels.mT  # the body feels the reaction
            wheel = wheel * (limit / wheel.abs().amax(-1, keepdim=True).clamp_min(limit))
            out[:, self.coils : self.coils + self.wheels] = wheel
            # Follow the momentum from the commands. A tachometer would do this better.
            full = self.design.wheel_inertia * self.design.wheel_speed
            self.momentum = (self.momentum + wheel / self.design.control_hz).clamp(-full, full)
            torque = -1e-2 * (self.momentum @ self.wheel_axes)
        if self.coils:
            dipole = F.cross(field, torque) / F.dot(field, field)[..., None].clamp_min(1e-12)
            dipole = torch.where(e.valid[:, None], dipole, 0.0)
            out[:, : self.coils] = self._drive(dipole @ self.to_coils.mT)
        return out

    def _drive(self, wanted: Tensor) -> Tensor:
        limit = self.design.coil_limit
        wanted = wanted * (limit / wanted.abs().amax(-1, keepdim=True).clamp_min(limit))
        if self.design.coil_drive != "on_off":
            return torch.zeros_like(wanted) if self.resting else wanted
        # Coils that are only on or off give a smaller dipole by being on part of the time.
        self.owed = (self.owed + wanted).clamp(-2 * limit, 2 * limit)
        if self.resting:
            return torch.zeros_like(wanted)
        on = torch.where(self.owed.abs() > limit / 2, self.owed.sign() * limit, 0.0)
        self.owed = self.owed - on
        return on


class Autopilot:
    """An estimator and a pointing controller as one flight program.

    While the craft tumbles too fast for the wheels to stop it, or the attitude is unknown, it
    damps the rotation with the coils and the gyro.

    The coils rest for one of every ``cycle`` parts, each long enough for one magnetometer sample.
    Their field can be as strong as the Earth's there, so only samples from a rest are used.
    """

    def __init__(
        self, estimator, controller: Pointing, tumbling_rad_s: float | None = None, cycle: int = 5
    ):
        if cycle < 2:
            raise ValueError("a cycle needs at least one active and one quiet part")
        design = controller.design
        name = design.named("magnetometer")
        hz = design.sensors[name].rate_hz if name else design.control_hz
        self.quiet = quiet_steps(design.control_hz, hz)
        self.cycle, self.count = cycle * self.quiet, 0
        self.field: Tensor | None = None  # last quiet magnetometer reading, body axes
        self.estimate, self.control = estimator, controller
        self.limit = tumbling_rad_s or 2.5 * max(controller.slew, controller.spin)
        self.last: Estimate | None = None
        self.command: Tensor | None = None

    def reset(self, index: Tensor, mission) -> None:
        self.estimate.reset(index, mission)
        self.control.reset(index)
        if self.command is not None:
            self.command[index] = 0.0

    def __call__(self, obs) -> Tensor:
        e = self.last = self.estimate(obs, self.command)
        self.control.resting = self.count % self.cycle >= self.cycle - self.quiet
        self.count += 1
        command = self.control(e, self.estimate.navigate.at(obs.time))
        if self.control.coils:
            tumbling = e.omega_B.norm(dim=-1) > self.limit
            # With wheels or a slow spin the turning goes on, which helps to find the attitude.
            if not self.control.spin and not self.control.wheels:
                tumbling = tumbling | ~e.valid
            if tumbling.any():
                command = torch.where(tumbling[:, None], self._damp(obs, e, command), command)
        self.command = command
        return command

    def _damp(self, obs, e: Estimate, like: Tensor) -> Tensor:
        """Push against the rotation across the measured field: m = -k B x (omega x B)."""
        out, coils = torch.zeros_like(like), self.control.coils
        name = self.control.design.named("magnetometer")
        if name is None:
            return out
        look = self.estimate.coarse.look if hasattr(self.estimate, "coarse") else self.estimate.look
        field = F.matvec(look.C_BS[name], obs[name].value)
        if self.command is not None and self.field is not None:
            added = self.command[:, :coils] @ look.coil.mT
            old = obs.time - obs[name].timestamp > 1 / self.control.design.control_hz - 1e-6
            loud = (added.norm(dim=-1) > look.LOUD) | old
            loud = loud[:, None]
            field = torch.where(loud, self.field, field - added)
        self.field = field
        size = F.dot(field, field)[..., None].clamp_min(1e-12)
        dipole = 5e-3 * F.cross(e.omega_B, field) / size
        limit = self.control.design.coil_limit
        out[:, :coils] = self.control._drive(
            (dipole @ self.control.to_coils.mT).clamp(-limit, limit)
        )
        return out
