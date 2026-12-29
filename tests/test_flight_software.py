"""The link to real flight software. LG's own code is only tested where LG_FLIGHT_SOFTWARE points
to a copy of its repository."""

import ctypes
import itertools
import os
import socket
import threading
from pathlib import Path

import pytest
import torch

from cubesat_adcs import frames as F
from cubesat_adcs.config import ScenarioTemplate
from cubesat_adcs.flight_software import FIXES, InProcess, OverSocket, at_sensor_rate, build, fly
from cubesat_adcs.flight_software.link import COMMAND_MAGIC, Command, Sensors, Translator
from cubesat_adcs.simulation import Simulation

DEMO = Path(__file__).parents[1] / "configs/scenarios/demo_detumble.yaml"
LG = ScenarioTemplate.load(DEMO).with_cubesat("lg_3u")
SOURCE = os.environ.get("LG_FLIGHT_SOFTWARE")
needs_lg = pytest.mark.skipif(not SOURCE, reason="LG_FLIGHT_SOFTWARE is not set")


def test_messages_have_the_size_that_c_expects():
    assert ctypes.sizeof(Sensors) == 24 + 19 * 4
    assert ctypes.sizeof(Command) == 9 * 4 + 7 * 4


def test_sensors_reach_the_flight_software_in_body_axes():
    t = at_sensor_rate(LG)
    crew = [t.sample(i) for i in range(3)]
    with Simulation(crew, workers=0) as sim:
        for _ in range(30):
            obs = sim.step()
        rows, truth = Translator(t, crew).sensors(obs), sim.truth[-1]
    for i, row in enumerate(rows):
        assert row.valid & 1 and row.valid & 4 and row.valid & 16
        rate = torch.tensor(list(row.rate)).double()
        assert (rate - truth.omega_B[i]).norm() < 0.03
        position = torch.tensor(list(row.position)).double()
        assert (position - truth.position_N[i]).norm() < 1e4
        assert row.time_us > 1_000_000 and row.unix_time_us > 1.7e15
        if row.valid & 8:
            sun = F.normalize(F.rotate(truth.q_BN[i], truth.sun_offset_N[i]))
            assert F.dot(sun, torch.tensor(list(row.sun)).double()) > 0.8


def test_needs_the_sample_rate_and_coils():
    with pytest.raises(ValueError, match="at_sensor_rate"):
        Translator(LG, [LG.sample(0)])


def test_a_program_on_a_socket_can_fly():
    """The other end here is a few lines of Python that hold a constant command."""
    door = socket.create_server(("127.0.0.1", 0))
    seen = []

    def program():
        peer, _ = door.accept()
        with peer:
            for _ in range(6):
                c = Command(COMMAND_MAGIC, 1, 0.01)
                c.dipole[:], c.mode, c.quaternion[:] = (0.1, 0.0, -5.0), 2, (0, 0, 0, 1)
                peer.sendall(bytes(c))
                data = peer.recv(ctypes.sizeof(Sensors), socket.MSG_WAITALL)
                if len(data) < ctypes.sizeof(Sensors):
                    return
                seen.append(Sensors.from_buffer_copy(data).time_us)

    thread = threading.Thread(target=program)
    thread.start()
    t = at_sensor_rate(LG)
    crew = [t.sample(0)]
    with (
        OverSocket(f"127.0.0.1:{door.getsockname()[1]}", t, crew) as link,
        Simulation(crew, workers=0) as sim,
    ):
        for _ in range(4):
            command = link(sim.observation)
            sim.step(command)
        assert link.modes == ["detumble"]
    thread.join(5)
    door.close()
    assert command[0].tolist() == pytest.approx([0.1, 0, -0.2])  # within what the coils can do
    assert [b - a for a, b in itertools.pairwise(seen)] == [10_000] * (len(seen) - 1)


def test_refuses_a_folder_that_is_not_flight_software(tmp_path):
    with pytest.raises(FileNotFoundError):
        build(tmp_path)


@needs_lg
def test_lg_code_slows_the_tumble_and_its_field_model_is_backwards(tmp_path):
    t = at_sensor_rate(LG)
    crew = [t.sample(i) for i in (1, 2)]
    error = {}
    for name in ("as written", *FIXES):
        library = build(SOURCE, tmp_path, [name] if name in FIXES else [])
        log = fly(LG, library, count=2, seed=1, seconds=20, workers=0)
        assert log["mode"][-1] == ["detumble"] * 2 and log["resets"] == [0, 0]
        assert max(log["rate_deg_s"][-1]) < min(log["rate_deg_s"][0])
        error[name] = min(e for row in log["attitude_error_deg"][5:] for e in row if e is not None)
    assert error["as written"] > 90 and error["field-sign"] < 20
    with InProcess(library, t, crew) as link, Simulation(crew, workers=0) as sim:
        link(sim.observation)
        link.request("safe")
        for _ in range(12):
            command = link(sim.step())
        assert link.modes == ["safe"] * 2 and not command.any()
