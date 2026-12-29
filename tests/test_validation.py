"""Every check the ``validate`` command makes, so a regression fails the test suite too."""

import json
import math
from pathlib import Path

import numpy as np
import pytest
import torch
from typer.testing import CliRunner

from cubesat_adcs.cli import app
from cubesat_adcs.evaluation import validation
from cubesat_adcs.truth import load_truth

SCENARIOS = Path(__file__).parents[1] / "configs/scenarios"
SLOW = {"detumble", "nodal_regression", "torque_free", "gyro_noise"}


@pytest.mark.parametrize(
    "name",
    [pytest.param(n, marks=pytest.mark.slow if n in SLOW else ()) for n in validation.CHECKS],
)
def test_check(name):
    if name == "camera_speed" and not torch.cuda.is_available():
        pytest.skip("compares the CPU with a GPU")
    checks = validation.CHECKS[name]()
    assert checks and not [c for c in checks if not c.passed]


def test_a_crash_or_nan_is_a_failure(monkeypatch):
    monkeypatch.setitem(validation.CHECKS, "broken", lambda plots: 1 / 0)
    _, (check,), _ = validation._call("broken", None)
    assert not check.passed and "ZeroDivisionError" in check.name
    assert not validation.Check("x", math.nan, 1, "", "").passed


def test_simulate_command(tmp_path):
    path = str(SCENARIOS / "demo_detumble.yaml")
    args = ["simulate", path, "--count", "2", "--duration", "20", "--controller", "bdot"]
    r = CliRunner().invoke(app, [*args, "--out", str(tmp_path)])
    assert r.exit_code == 0, r.output
    truth, scenarios = load_truth(tmp_path / "truth.npz")
    assert truth.shape == (201, 2) and [s.seed for s in scenarios] == [0, 1]
    assert truth.dipole.abs().max() == pytest.approx(0.2)
    with np.load(tmp_path / "observations.npz") as obs:
        assert obs["gyro.value"].shape == (1000, 2, 3)
        # Nothing saved for algorithms may hold truth or configured errors.
        kinds = {k.split(".")[-1] for k in obs.files}
        assert kinds == {"time", "value", "timestamp", "valid"}


def test_simulate_can_record_for_vizard(tmp_path):
    path = str(SCENARIOS / "demo_detumble.yaml")
    r = CliRunner().invoke(
        app, ["simulate", path, "--duration", "2", "--vizard", "--out", str(tmp_path)]
    )
    assert r.exit_code == 0, r.output
    files = [p for p in tmp_path.rglob("*") if p.is_file() and p.suffix != ".npz"]
    assert files and sum(p.stat().st_size for p in files) > 1000


def test_simulate_saves_the_faults_that_happened(tmp_path):
    """The demo scenario, to the point where its sunlight and drift faults have begun."""
    demo = str(SCENARIOS / "demo_faults.yaml")
    r = CliRunner().invoke(app, ["simulate", demo, "--duration", "70", "--out", str(tmp_path)])
    assert r.exit_code == 0 and "2 fault events" in r.output, r.output
    events = json.loads((tmp_path / "faults.json").read_text())
    assert {(e["target"], e["type"]) for e in events} == {("fss", "noise"), ("gyro", "bias")}
