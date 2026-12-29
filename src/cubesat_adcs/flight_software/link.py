"""Fly this simulator's spacecraft with real flight software.

:class:`InProcess` calls a library made by :func:`~cubesat_adcs.flight_software.build.build`, one
copy per spacecraft. :class:`OverSocket` talks to a program that has ``c/simulator.c`` and
``c/socket.c`` in place of its own simulator, or to anything else that speaks ``c/link.h``, such
as a bridge to a flight computer. Both are controllers: call them with an observation.
"""

from __future__ import annotations

import ctypes
import math
import os
import shutil
import socket
import tempfile
import time
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import torch
from torch import Tensor

from cubesat_adcs import frames as F
from cubesat_adcs.algorithms.base import Estimate
from cubesat_adcs.algorithms.design import Design, Mission
from cubesat_adcs.algorithms.determination.single_frame import Directions
from cubesat_adcs.algorithms.onboard import Navigator
from cubesat_adcs.config import ScenarioTemplate
from cubesat_adcs.sensors.bank import Observation

MODES = (
    "boot",
    "safe",
    "detumble",
    "sun_acquisition",
    "sun_pointing",
    "earth_pointing",
    "slewing",
    "target_pointing",
    "science",
)
SAMPLE_HZ = 100  # the flight software reads its sensors this often
SUNLIGHT = 1361.0  # W/m^2
BOOT_S = 1.0  # time since power-on at the start of an episode. It treats zero as "no data"
STALE_S = 0.25


class Sensors(ctypes.LittleEndianStructure):
    _pack_ = 1
    _layout_ = "ms"
    _fields_ = [
        ("magic", ctypes.c_uint32),
        ("valid", ctypes.c_uint32),
        ("time_us", ctypes.c_uint64),
        ("unix_time_us", ctypes.c_uint64),
        ("rate", ctypes.c_float * 3),
        ("acceleration", ctypes.c_float * 3),
        ("field", ctypes.c_float * 3),
        ("sun", ctypes.c_float * 3),
        ("irradiance", ctypes.c_float),
        ("position", ctypes.c_float * 3),
        ("velocity", ctypes.c_float * 3),
    ]


class Command(ctypes.LittleEndianStructure):
    _pack_ = 1
    _layout_ = "ms"
    _fields_ = [
        ("magic", ctypes.c_uint32),
        ("enabled", ctypes.c_uint32),
        ("dt", ctypes.c_float),
        ("dipole", ctypes.c_float * 3),
        ("mode", ctypes.c_uint32),
        ("faults", ctypes.c_uint32),
        ("attitude_valid", ctypes.c_uint32),
        ("quaternion", ctypes.c_float * 4),
        ("rate", ctypes.c_float * 3),
    ]


SENSORS_MAGIC, COMMAND_MAGIC = 0x31535343, 0x31435343


def at_sensor_rate(template: ScenarioTemplate) -> ScenarioTemplate:
    """The scenario with one simulation step for each sensor sample of the flight software."""
    return template.override({"timing": {"control_hz": SAMPLE_HZ}})


class Translator:
    """Observations to the flight software's units and axes, and its commands to coil currents."""

    def __init__(self, template: ScenarioTemplate, scenarios: Sequence):
        self.design = Design.from_template(template)
        if round(self.design.control_hz) != SAMPLE_HZ:
            raise ValueError("wrap the scenario in at_sensor_rate() first")
        if not len(self.design.coil_axes):
            raise ValueError("this flight software needs coils")
        self.navigate = Navigator(self.design, Mission.from_scenarios(scenarios))
        self.epochs = [round(s.epoch.timestamp() * 1e6) for s in scenarios]
        self.look = Directions(self.design)
        self.names = {
            kind: self.design.named(kind)
            for kind in ("gyroscope", "accelerometer", "magnetometer", "fine_sun_sensor")
        }
        self.coarse = self.design.named("coarse_sun_sensors")
        self.allocate = np.linalg.pinv(self.design.coil_axes.T)

    def _body(self, obs: Observation, kind: str) -> tuple[Tensor, Tensor]:
        n, name = len(obs.time), self.names[kind]
        if name is None:
            return torch.zeros(n, 3, dtype=torch.float64), torch.zeros(n, dtype=torch.bool)
        r = obs[name]
        C_BS = torch.as_tensor(self.design.sensors[name].C_SB.T, dtype=torch.float64)
        value = F.matvec(C_BS, r.value.double())
        return value.nan_to_num(), r.valid & (r.age < STALE_S) & r.value.isfinite().all(-1)

    def sensors(self, obs: Observation) -> list[Sensors]:
        ref = self.navigate(obs)
        rate, ok1 = self._body(obs, "gyroscope")
        pull, ok2 = self._body(obs, "accelerometer")
        field, ok4 = self._body(obs, "magnetometer")
        sun, ok8 = self._body(obs, "fine_sun_sensor")
        light = ok8.double()
        if self.coarse:
            r = obs[self.coarse]
            b = self.look.coarse(r.value.double()).nan_to_num()
            size = b.norm(dim=-1)
            use = r.valid & (r.age < STALE_S) & ~ok8 & (size > 0.4)
            sun = torch.where(use[:, None], b / size.clamp_min(1e-9)[:, None], sun)
            light = torch.where(use, size, light)
            ok8 = ok8 | use
        valid = ok1.int() + 2 * ok2.int() + 4 * ok4.int() + 8 * ok8.int() + 16
        out = []
        for i, epoch in enumerate(self.epochs):
            t = float(obs.time[i])
            row = Sensors(SENSORS_MAGIC, int(valid[i]))
            row.time_us, row.unix_time_us = round((t + BOOT_S) * 1e6), epoch + round(t * 1e6)
            row.irradiance = float(light[i]) * SUNLIGHT
            for name, x in (
                ("rate", rate),
                ("acceleration", pull),
                ("field", field),
                ("sun", sun),
                ("position", ref.position),
                ("velocity", ref.velocity),
            ):
                getattr(row, name)[:] = x[i].tolist()
            out.append(row)
        return out

    def commands(self, rows: Sequence[Command]) -> Tensor:
        out = np.zeros((len(rows), self.design.command_width))
        for i, c in enumerate(rows):
            if c.enabled:
                out[i, : len(self.allocate)] = self.allocate @ np.array(c.dipole)
        limit = self.design.coil_limit
        out[:, : len(self.allocate)] = out[:, : len(self.allocate)].clip(-limit, limit)
        return torch.from_numpy(out)


class _Link:
    """What the flight software last said: ``modes``, ``faults`` and its own ``estimate``."""

    def __init__(self, template: ScenarioTemplate, scenarios: Sequence):
        self.translate = Translator(template, scenarios)
        self.last = [Command() for _ in scenarios]

    def __call__(self, obs: Observation) -> Tensor:
        self.last = self.exchange(self.translate.sensors(obs))
        return self.translate.commands(self.last)

    def exchange(self, rows: list[Sensors]) -> list[Command]:
        raise NotImplementedError

    @property
    def modes(self) -> list[str]:
        return [MODES[c.mode] for c in self.last]

    @property
    def faults(self) -> list[int]:
        return [c.faults for c in self.last]

    @property
    def estimate(self) -> Estimate:
        # It turns vectors into the body as q v q*, and q_BN here as q* v q. So take the inverse.
        x = torch.tensor([list(c.quaternion) for c in self.last]).double()
        q = torch.cat([x[:, 3:], -x[:, :3]], -1)
        rate = torch.tensor([list(c.rate) for c in self.last]).double()
        valid = torch.tensor([bool(c.attitude_valid) for c in self.last])
        q[q.norm(dim=-1) < 0.5] = q.new_tensor([1.0, 0, 0, 0])
        return Estimate(q, rate, valid)

    def close(self) -> None: ...

    def __enter__(self):
        return self

    def __exit__(self, *_) -> None:
        self.close()


class InProcess(_Link):
    """The compiled flight software, called directly. Its state is global, so each spacecraft
    loads a copy of the library of its own."""

    def __init__(self, library: str | Path, template: ScenarioTemplate, scenarios: Sequence):
        super().__init__(template, scenarios)
        self.folder = Path(tempfile.mkdtemp(prefix="cubesat_adcs_"))
        self.craft: list[ctypes.CDLL] = []
        for i in range(len(scenarios)):
            copy = self.folder / f"{i}{Path(library).suffix}"
            shutil.copyfile(library, copy)
            lib = ctypes.CDLL(str(copy))
            lib.cs_start.argtypes = [ctypes.POINTER(Sensors)]
            lib.cs_tick.argtypes = [ctypes.POINTER(Sensors), ctypes.POINTER(Command)]
            self.craft.append(lib)
        self.started = False

    def exchange(self, rows: list[Sensors]) -> list[Command]:
        out = []
        for lib, row in zip(self.craft, rows, strict=True):
            command = Command()
            if not self.started and lib.cs_start(row):
                raise RuntimeError("the flight software did not start")
            if lib.cs_tick(row, command):
                raise RuntimeError("the flight software stopped")
            out.append(command)
        self.started = True
        return out

    def request(self, mode: str) -> None:
        """Ask for a mode, as a ground command would."""
        for lib in self.craft:
            lib.cs_request_mode(MODES.index(mode))

    @property
    def resets(self) -> list[int]:
        """How often the flight software restarted itself."""
        return [lib.cs_resets() for lib in self.craft]

    def close(self) -> None:
        for lib in self.craft:  # Windows will not delete a library that is loaded
            free = ctypes.windll.kernel32.FreeLibrary if os.name == "nt" else None
            if free:
                free.argtypes = [ctypes.c_void_p]
                free(lib._handle)
        self.craft = []
        shutil.rmtree(self.folder, ignore_errors=True)


class OverSocket(_Link):
    """One spacecraft flown by a program that listens on ``host:port``."""

    def __init__(
        self,
        address: str,
        template: ScenarioTemplate,
        scenarios: Sequence,
        patience_s: float = 20.0,
    ):
        super().__init__(template, scenarios)
        if len(scenarios) != 1:
            raise ValueError("one socket flies one spacecraft")
        host, _, port = address.rpartition(":")
        deadline = time.monotonic() + patience_s
        while True:
            try:
                self.socket = socket.create_connection((host or "127.0.0.1", int(port)), 5.0)
                # Port forwarding, as from Windows to WSL, accepts before anything listens.
                self.socket.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                self._read()  # it speaks first, with the command from before the start
                break
            except (ConnectionError, TimeoutError):
                if time.monotonic() > deadline:
                    raise ConnectionError(f"no flight software answers at {address}") from None
                time.sleep(0.3)

    def _read(self) -> Command:
        data = bytearray()
        while len(data) < ctypes.sizeof(Command):
            part = self.socket.recv(ctypes.sizeof(Command) - len(data))
            if not part:
                raise ConnectionResetError("the flight software closed the link")
            data += part
        command = Command.from_buffer(data)
        if command.magic != COMMAND_MAGIC:
            raise ValueError("the other end does not speak this protocol")
        return command

    def exchange(self, rows: list[Sensors]) -> list[Command]:
        self.socket.sendall(bytes(rows[0]))
        return [self._read()]

    def close(self) -> None:
        self.socket.close()


def attitude_error_deg(link: _Link, truth) -> Tensor:
    """How wrong the flight software's attitude is, NaN where it has none."""
    e = link.estimate
    error = F.error_angle(e.q_BN, truth.q_BN[-1]) * 180 / math.pi
    return torch.where(e.valid, error, torch.nan)
