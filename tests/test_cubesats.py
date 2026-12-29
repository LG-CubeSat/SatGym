"""CubeSats from a few parameters: what is estimated, and swapping one for another."""

import numpy as np
import pytest
import yaml
from starlette.testclient import TestClient
from typer.testing import CliRunner

from cubesat_adcs.cli import app
from cubesat_adcs.config import ScenarioTemplate, cubesats
from cubesat_adcs.config.cubesats import NotEnough, complete

FLIGHT = {
    "epoch": "2026-03-20T12:00:00Z",
    "duration_s": 5,
    "orbit": {"type": "keplerian", "altitude_km": 500, "inclination_deg": 51.6},
    "attitude": {"omega_rad_s": [0.05, 0.0, 0.0]},
}


@pytest.fixture(autouse=True)
def folder(tmp_path, monkeypatch):
    monkeypatch.setenv("CUBESAT_ADCS_CUBESATS", str(tmp_path / "mine"))
    return tmp_path / "mine"


@pytest.mark.parametrize("name", cubesats.cubesats())
def test_shipped_cubesats_are_complete(name):
    craft = cubesats.load(name)
    cubesats.check(craft)
    assert craft.about and not craft.warnings
    # Every value is either given in the file or explained.
    assert set(craft.values) == set(craft.why) | set(cubesats.flatten(cubesats.read(name))) - {
        "about"
    }


def test_one_fact_about_the_body_is_enough():
    usual = complete({"form": "3U"}).values
    assert usual["mass_kg"] == 4.0
    assert np.allclose(usual["inertia_kg_m2"], [0.042, 0.042, 0.00667], rtol=1e-3)
    for given in ({"mass_kg": 4.0}, {"size_mm": [100, 100, 340.5]}, {"inertia_kg_m2": [0.042, 0.042, 0.0067]}):  # fmt: skip
        found = complete(given).values
        assert found["form"] == "3U" and found["mass_kg"] == pytest.approx(4.0, rel=0.02)


@pytest.mark.parametrize("given", [{}, {"wheels": True}, {"coils": {"max_dipole_a_m2": 0.2}}])
def test_too_little_is_refused(given):
    with pytest.raises(NotEnough, match="Give at least one"):
        complete(given)


def test_size_follows_from_mass_and_inertia():
    size = np.array([0.12, 0.2, 0.3])
    inertia = cubesats.box_inertia(size, 6.0).tolist()
    craft = complete({"mass_kg": 6.0, "inertia_kg_m2": inertia})
    assert np.allclose(craft.values["size_mm"], 1e3 * size, rtol=5e-3)
    with pytest.raises(ValueError, match="no box"):
        complete({"mass_kg": 4.0, "inertia_kg_m2": [0.01, 0.01, 0.05]})


def test_given_values_are_never_changed():
    given = {"form": "6U", "mass_kg": 9.1, "coils.max_dipole_a_m2": 0.33, "wheels.count": 3}
    craft = complete(cubesats.unflatten(given))
    assert {k: craft.values[k] for k in given} == given and not set(given) & set(craft.why)
    assert len(craft.tree["spacecraft"]["actuators"]["wheels"]["axes"]) == 3


def test_estimates_use_the_other_values():
    light, heavy = complete({"form": "3U"}), complete({"form": "3U", "mass_kg": 6.0})
    assert heavy.values["coils.max_dipole_a_m2"] > light.values["coils.max_dipole_a_m2"]
    wheels = complete({"form": "3U", "wheels": {"torque_mnm": 0.5}})
    assert wheels.values["wheels.momentum_mnms"] == 4.0
    # A gyro with three times the usual noise gets three times the other errors too.
    poor = 3 * cubesats._KNOBS["gyro"]["noise_deg_s_rthz"][0]
    typical, noisy = (
        complete({"form": "3U", "sensors": {"gyro": g}}) for g in (True, {"noise_deg_s_rthz": poor})
    )
    a, b = (c.tree["spacecraft"]["sensors"]["gyro"]["errors"] for c in (typical, noisy))
    assert b["bias"]["std"] == pytest.approx(3 * a["bias"]["std"], rel=5e-3)
    assert b["bias_walk"] == pytest.approx(3 * a["bias_walk"], rel=5e-3)


def test_unlikely_values_are_pointed_out():
    small = complete({"form": "3U", "inertia_kg_m2": [0.0050, 0.0060, 0.0045]})
    assert "inertia" in small.warnings[0] and small.values["mass_kg"] == 4.0
    assert "a lot" in complete({"form": "1U", "mass_kg": 5}).warnings[0]
    assert "steer" in complete({"form": "1U", "coils": False}).warnings[0]


def test_flat_and_nested_parameters_agree():
    for name in cubesats.cubesats():
        given = cubesats.read(name)
        assert (
            complete(cubesats.unflatten(cubesats.flatten(given))).values == complete(given).values
        )
    assert cubesats.unflatten({"form": "1U", "wheels": False, "wheels.count": 3}) == {
        "form": "1U",
        "wheels": False,
    }
    with pytest.raises(ValueError, match="unknown"):
        cubesats.unflatten({"wings": 2})


def test_swapping_keeps_the_flight_and_drops_what_does_not_fit():
    faults = [
        {"type": "noise", "targets": ["star_tracker", "gyro"], "severity": 0.1},
        {"type": "failure", "targets": ["wheels.1"]},
        {"type": "bias", "targets": ["sensors"], "severity": 0.1},
    ]
    t = ScenarioTemplate(FLIGHT | {"cubesat": "demo", "faults": faults})
    small = t.with_cubesat("small_1u")
    a, b = t.sample(4), small.sample(4)
    assert a.orbit == b.orbit and a.attitude == b.attitude and b.spacecraft.name == "small_1u"
    assert [f.targets for f in b.faults] == [["gyro"], ["sensors"]]
    assert small.left_out == ["noise fault on star_tracker", "failure fault on wheels.1"]
    assert small.with_cubesat("demo").sample(4).faults == a.faults  # nothing was lost for good


def test_swapping_out_a_spacecraft_that_a_scenario_spells_out():
    t = ScenarioTemplate(FLIGHT | {"include": "preset:lg_3u"})
    new = t.with_cubesat({"form": "6U"}).sample()
    assert new.spacecraft.size_m[0] == 0.2263 and "sun" not in new.spacecraft.sensors
    assert new.timing.control_hz == 50


@pytest.mark.parametrize("name", cubesats.cubesats())
def test_every_cubesat_flies_with_each_controller_it_offers(name):
    from cubesat_adcs.app.session import Session, controllers_for

    messages = []
    s = Session(messages.append)
    try:
        scenario = yaml.safe_dump(FLIGHT)
        for controller in controllers_for(ScenarioTemplate(FLIGHT | {"cubesat": name}).sample()):
            s._load({"yaml": scenario, "folder": ".", "cubesat": name, "controller": controller})
            assert s.controller_name == controller
            for _ in range(10):
                s._step()
    finally:
        s.close()
    meta = [m for m in messages if m["type"] == "meta"]
    assert meta and all(m["cubesat"] == name for m in meta)


def test_learned_filters_are_only_offered_at_their_control_rate():
    from cubesat_adcs.algorithms.design import Design
    from cubesat_adcs.algorithms.library import estimators

    t = ScenarioTemplate(FLIGHT | {"cubesat": "demo"})
    slow = t.override({"timing": {"control_hz": 20}})
    assert "fusion_gru" in estimators(Design.from_template(t))
    assert "fusion_gru" not in estimators(Design.from_template(slow))


def test_create_and_show_from_the_command_line(folder):
    run = CliRunner().invoke
    r = run(app, ["cubesat", "new", "ours", "--set", "form=6U", "--set", "wheels=true"])
    assert r.exit_code == 0, r.output
    assert yaml.safe_load((folder / "ours.yaml").read_text()) == {"form": "6U", "wheels": True}
    assert "ours" in run(app, ["cubesat", "list"]).output
    assert "estimated: " in run(app, ["cubesat", "show", "ours"]).output
    assert run(app, ["cubesat", "new", "ours", "--set", "form=1U"]).exit_code != 0
    assert run(app, ["cubesat", "new", "../bad", "--set", "form=1U"]).exit_code != 0
    assert run(app, ["cubesat", "new", "demo", "--set", "form=1U", "--replace"]).exit_code != 0


def test_create_in_the_browser(folder):
    from cubesat_adcs.app.server import create_app

    page = create_app()
    with TestClient(page) as c:
        paths = {f["path"] for g in c.get("/api/cubesats").json()["form"] for f in g["fields"]}
        assert paths == cubesats.PATHS
        m = c.post("/api/cubesats/estimate", json={"given": {"mass_kg": 8}}).json()
        assert m["values"]["form"] == "6U" and "8 kg" in m["why"]["form"]
        r = c.post("/api/cubesats/estimate", json={"given": {"form": "3U", "mass_kg": "heavy"}})
        assert r.status_code == 422 and r.json()["error"].startswith("Body, mass")
        body = {"name": "ours", "given": {"form": "1U"}}
        elsewhere = {"origin": "http://evil.example"}
        assert c.post("/api/cubesats", json=body, headers=elsewhere).status_code == 403
        assert c.post("/api/cubesats", json=body).json()["name"] == "ours"
        assert c.post("/api/cubesats", json=body).status_code == 409
        assert c.post("/api/cubesats", json=body | {"replace": True}).status_code == 200
        assert "ours" in {x["name"] for x in c.get("/api/cubesats").json()["cubesats"]}
        assert '<base href="/at/' in c.get("/").text and c.get("/at/x/app.js").status_code == 200
    page.state.session.close()


def test_bdot_gain_follows_the_inertia():
    from cubesat_adcs.algorithms.control import BDot

    def gain(craft):
        t = ScenarioTemplate({"include": "preset:train_demo"}).with_cubesat(craft)
        return float(BDot([t.sample(0)]).gain)

    assert 5e3 < gain("small_1u") < 1.2e4
    assert 6e5 < gain("large_12u") < 1.1e6
    assert gain("lg_3u") == 3e4  # what its flight software uses with coils that are on or off
