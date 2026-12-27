from pathlib import Path

import numpy as np
import pytest
from pydantic import ValidationError

from cubesat_adcs.config import ScenarioTemplate, load_scenario
from cubesat_adcs.config.distributions import DistributionError, resolve
from cubesat_adcs.config.loader import presets
from cubesat_adcs.config.schema import Mounting, Scenario, Spacecraft

SCENARIOS = sorted((Path(__file__).parents[1] / "configs/scenarios").glob("*.yaml"))
BASE = {
    "include": "preset:cubesat_3u",
    "epoch": "2026-01-01T00:00:00Z",
    "orbit": {"altitude_km": 500, "inclination_deg": 51.6, "type": "keplerian"},
}


@pytest.mark.parametrize("path", SCENARIOS, ids=lambda p: p.stem)
def test_shipped_scenarios_load_for_many_seeds(path):
    for seed in range(50):
        load_scenario(path, seed)


@pytest.mark.parametrize("name", [p for p in presets() if p.startswith(("cubesat", "lg"))])
def test_presets_are_complete_spacecraft(name):
    s = ScenarioTemplate({**BASE, "include": f"preset:{name}"}).sample()
    assert s.spacecraft.name == name


def test_box_inertia_of_a_3u():
    s = ScenarioTemplate(BASE).sample().spacecraft
    assert np.allclose(np.diag(s.inertia()), [0.0420, 0.0420, 0.00667], rtol=5e-3)
    assert sum(f.area_m2 for f in s.facets()) == pytest.approx(2 * (0.01 + 2 * 0.03405))


def test_lg_profile_matches_the_firmware():
    s = load_scenario(Path(__file__).parents[1] / "configs/scenarios/lg_detumble.yaml")
    mtb = s.spacecraft.actuators.magnetorquers
    assert (mtb.max_dipole, mtb.drive, s.timing.control_hz) == (0.2, "on_off", 20)
    assert s.spacecraft.actuators.counts() == (3, 0, 0)
    assert s.attitude.omega_rad_s == [0.08, -0.06, 0.045]
    assert "mass_kg" in s.spacecraft.provisional


def test_same_seed_same_scenario():
    t = ScenarioTemplate.load(SCENARIOS[0])
    assert t.sample(3) == t.sample(3)
    assert t.sample(3) != t.sample(4)


def test_adding_a_random_value_leaves_the_others_alone():
    a = {"x": {"dist": "normal", "std": 1}, "y": 1}
    b = {"x": {"dist": "normal", "std": 1}, "y": {"dist": "normal", "std": 1}}
    assert resolve(a, 5)["x"] == resolve(b, 5)["x"]


def test_distributions_have_the_right_statistics():
    tree = {
        "u": {"dist": "uniform", "low": 2, "high": 4, "size": 20000},
        "n": {"dist": "normal", "mean": 1, "std": 2, "low": -1, "high": 3, "size": 20000},
        "l": {"dist": "loguniform", "low": 0.1, "high": 10, "size": 20000},
    }
    r = {k: np.array(v) for k, v in resolve(tree, 0).items()}
    assert r["u"].mean() == pytest.approx(3, abs=0.02)
    assert r["n"].min() >= -1 and r["n"].max() <= 3
    assert r["n"].std() == pytest.approx(2 * 0.5396, rel=0.02)  # normal cut at one sigma
    assert np.median(r["l"]) == pytest.approx(1, rel=0.05)


def test_random_attitudes_are_uniform():
    q = np.array([resolve({"q": {"dist": "attitude"}}, s)["q"] for s in range(4000)])
    assert np.allclose(np.linalg.norm(q, axis=1), 1)
    assert np.allclose((q[:, :, None] * q[:, None, :]).mean(0), np.eye(4) / 4, atol=0.02)


def test_correlated_group():
    tree = {
        "a": {"m": 0.0},
        "b": [0.0, 0.0],
        "correlated": [
            {
                "paths": ["a.m", "b.1"],
                "mean": [4, 2],
                "std": [0.2, 0.1],
                "corr": [[1, 0.8], [0.8, 1]],
            }
        ],
    }
    x = np.array([[r["a"]["m"], r["b"][1]] for r in (resolve(tree, s) for s in range(4000))])
    assert np.allclose(x.mean(0), [4, 2], atol=0.02)
    assert np.allclose(x.std(0), [0.2, 0.1], rtol=0.05)
    assert np.corrcoef(x.T)[0, 1] == pytest.approx(0.8, abs=0.02)
    tree["correlated"][0]["paths"][0] = "a.typo"
    with pytest.raises(DistributionError, match="typo"):
        resolve(tree, 0)


@pytest.mark.parametrize(
    "change, message",
    [
        ({"orbit": {"altitude_km": 100}}, "supported range"),
        ({"orbit": {"eccentricity": 0.1}}, "supported range"),
        ({"epoch": "2031-01-01T00:00:00Z"}, "WMM2025"),
        ({"spacecraft": {"mass_kgs": 4}}, "Extra inputs"),
        ({"spacecraft": {"inertia_kg_m2": [1.0, 0.1, 0.1]}}, "triangle"),
        ({"spacecraft": {"center_of_mass_m": [0.2, 0, 0]}}, "outside the box"),
        ({"timing": {"control_hz": 30}}, "whole multiple"),
        ({"attitude": {"q_BN": [1, 1, 0, 0]}}, "unit quaternion"),
        ({"spacecraft": {"sensors": {"g": {"type": "gyroscope", "rate_hz": 200}}}}, "faster than"),
    ],
)
def test_bad_values_are_rejected(change, message):
    with pytest.raises(ValidationError, match=message):
        ScenarioTemplate(BASE).override(change).sample()


def test_unknown_distribution_options_are_rejected():
    with pytest.raises(DistributionError, match="hgih"):
        resolve({"x": {"dist": "uniform", "low": 0, "high": 1, "hgih": 2}}, 0)


def test_mounting_boresight_and_misalignment():
    m = Mounting(boresight=[1, 0, 0], misalignment_deg=[0, 1, 0])
    nominal, true = m.nominal_dcm(), m.true_dcm()
    assert np.allclose(nominal @ [1, 0, 0], [0, 0, 1])
    assert np.allclose(nominal @ nominal.T, np.eye(3)) and np.linalg.det(nominal) > 0
    angle = np.degrees(np.arccos((np.trace(true @ nominal.T) - 1) / 2))
    assert angle == pytest.approx(1)


def test_null_removes_a_sensor():
    t = ScenarioTemplate({**BASE, "include": "preset:lg_3u"})
    assert (
        "sun"
        not in t.override({"spacecraft": {"sensors": {"sun": None}}}).sample().spacecraft.sensors
    )


def test_worker_side_modules_do_not_need_torch():
    import subprocess
    import sys

    code = "import sys, cubesat_adcs.config; sys.exit('torch' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0
    assert Spacecraft.__module__ == "cubesat_adcs.config.schema"


@pytest.mark.parametrize("preset", ["train_lg", "train_3u"])
def test_a_saved_scenario_reads_back_exactly(preset):
    """To the last bit, or a replay would drift from the original."""
    template = ScenarioTemplate({"include": f"preset:{preset}"})
    for seed in range(100):
        s = template.sample(seed)
        assert Scenario.model_validate_json(s.model_dump_json()) == s
