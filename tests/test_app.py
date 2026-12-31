import base64
import io
import re
from html import unescape
from pathlib import Path
from urllib.parse import parse_qsl

import pytest
from PIL import Image
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from cubesat_adcs.app.server import create_app
from cubesat_adcs.app.session import controllers_for
from cubesat_adcs.config import ScenarioTemplate

ROOT = Path(__file__).parents[1]


@pytest.fixture
def client(monkeypatch):
    monkeypatch.chdir(ROOT)
    app = create_app()
    with TestClient(app) as c:
        yield c
    app.state.session.close()


def until(ws, kind, limit=400):
    for _ in range(limit):
        m = ws.receive_json()
        if m["type"] == kind:
            return m
        assert m["type"] != "error", m["text"]
    raise AssertionError(f"no {kind} message")


def text(name):
    return (ROOT / f"configs/scenarios/{name}.yaml").read_text(encoding="utf-8")


def test_pages_and_listings(client):
    assert "CubeSat simulator" in client.get("/").text
    for path in ("app.js", "views.js", "charts.js", "style.css", "vendor/three.module.js"):
        assert client.get(f"/{path}").status_code == 200
    names = {s["name"] for s in client.get("/api/scenarios").json()["scenarios"]}
    assert {"demo_detumble", "leo_all_sensors"} <= names
    progress = client.get("/api/progress").json()
    assert {p["status"] for p in progress["phases"]} <= {"done", "active", "next"}
    assert all(c["passed"] for c in progress["validation"]["checks"])
    assert {r["method"] for r in progress["spiking"]["results"]} >= {"Learned, spiking", "TRIAD"}
    assert {"nominal", "degraded", "severe", "held_out"} < set(progress["star_tracker"][0])
    assert any(r["case"] == "gyro silent" for r in progress["fault_tolerance"])
    for plot in ("spiking", "defects", "outages"):
        assert client.get(f"/api/plots/{plot}.png").status_code == 200
    assert client.get("/api/plots/..%2f..%2fpyproject.toml").status_code == 404


def test_the_guide_matches_the_app(client):
    page = client.get("/guide/index.html").text
    assert 'href="/guide/index.html"' in client.get("/").text
    for picture in re.findall(r'src="([^"]+)"', page):
        assert client.get(f"/guide/{picture}").status_code == 200, picture
    parts = set(re.findall(r'<section id="([^"]+)"', page))
    assert parts == set(re.findall(r'<a href="#([^"]+)"', page))
    known = {s["name"] for s in client.get("/api/scenarios").json()["scenarios"]}
    runs = [dict(parse_qsl(unescape(r))) for r in re.findall(r'class="run" href="#([^"]+)"', page)]
    assert len(runs) == 5
    for run in runs:
        scenario = ScenarioTemplate.load(f"configs/scenarios/{run['scenario']}.yaml").sample(0)
        assert run["scenario"] in known
        assert run["controller"] in controllers_for(scenario)
        assert run["estimator"] in ("none", "mekf", "one_chip")


def test_run_a_scenario_live(client):
    with client.websocket_connect("/api/live") as ws:
        ws.send_json({"cmd": "load", "yaml": text("leo_all_sensors"), "seed": 3})
        meta = until(ws, "meta")
        assert (meta["seed"], meta["wheels"], len(meta["sensors"])) == (3, 4, 8)
        ws.send_json({"cmd": "speed", "value": 100})
        ws.send_json({"cmd": "play"})
        sample = until(ws, "sample")
        while sample["t"] < 5:
            sample = until(ws, "sample")
        errors = {k: s["error"] for k, s in sample["sensors"].items() if s["valid"]}
        # Close to the truth, so readings are matched to the moment they were taken.
        assert errors["gyro"] < 1 and errors["mag"] < 3 and errors["gnss"] < 40
        ws.send_json({"cmd": "play", "on": False})
        while until(ws, "state")["playing"]:
            pass
    with client.websocket_connect("/api/live") as ws:  # a second tab catches up
        assert until(ws, "meta")["seed"] == 3
        assert len(until(ws, "history")["samples"]) > 5


def test_mistakes_are_reported_and_keep_the_old_run(client):
    with client.websocket_connect("/api/live") as ws:
        ws.send_json({"cmd": "load", "yaml": text("demo_detumble"), "controller": "bdot"})
        assert until(ws, "meta")["controller"] == "bdot"
        for bad in ("orbit: [", "just text", text("demo_detumble").replace("500", "50")):
            ws.send_json({"cmd": "load", "yaml": bad})
            error = until(ws, "error")["text"]
            assert error
        assert error.startswith("orbit.") and "supported range" in error
        ws.send_json({"cmd": "step"})
        assert until(ws, "sample")["t"] == pytest.approx(0.02)


def test_other_websites_cannot_connect(client):
    assert client.get("/", headers={"host": "evil.example"}).status_code == 400
    assert (
        client.post("/api/validate", headers={"origin": "http://evil.example"}).status_code == 403
    )
    evil = {"origin": "http://evil.example"}
    with (
        pytest.raises(WebSocketDisconnect),
        client.websocket_connect("/api/live", headers=evil) as ws,
    ):
        ws.receive_json()


def test_star_camera_images_reach_the_browser(client):
    with client.websocket_connect("/api/live") as ws:
        ws.send_json({"cmd": "load", "yaml": text("star_camera"), "seed": 4})
        assert until(ws, "meta")["camera"] == "camera"
        ws.send_json({"cmd": "play"})
        first, second = until(ws, "frame"), until(ws, "frame")
        assert second["t"] > first["t"] >= 0.15
        image = Image.open(io.BytesIO(base64.b64decode(second["png"])))
        assert image.size == (512, 512) and image.mode == "L"
        assert all(-0.5 <= x <= 511.5 and -0.5 <= y <= 511.5 for x, y, _ in second["stars"])
        ws.send_json({"cmd": "load", "yaml": text("demo_detumble")})
        assert until(ws, "meta")["camera"] is None


def test_camera_settings_can_be_changed(client):
    with client.websocket_connect("/api/live") as ws:

        def load(camera):
            command = {"cmd": "load", "yaml": text("star_camera"), "seed": 4, "camera": camera}
            ws.send_json(command)

        load({"resolution.0": 128, "resolution.1": 96, "focal_length_mm": 32, "bodies": False})
        meta = until(ws, "meta")
        shown = {f["path"]: f["value"] for g in meta["camera_settings"] for f in g["fields"]}
        assert (shown["resolution.0"], shown["focal_length_mm"], shown["bodies"]) == (
            128,
            32,
            False,
        )
        assert meta["camera_view_deg"][0] == pytest.approx(2.52, abs=0.01)
        ws.send_json({"cmd": "play"})
        frame = until(ws, "frame")
        assert (frame["width"], frame["height"]) == (128, 96)
        for bad, word in (({"exposure_s": 2}, "exposure"), ({"nonsense": 1}, "unknown")):
            load(bad)
            assert word in until(ws, "error")["text"]


def test_the_mock_camera_file_lists_every_setting():
    import yaml

    from cubesat_adcs.app.camera_settings import describe
    from cubesat_adcs.config.schema import StarCamera

    preset = yaml.safe_load((ROOT / "src/cubesat_adcs/presets/camera_mock.yaml").read_text("utf-8"))
    listed = preset["spacecraft"]["sensors"]["camera"]
    assert set(listed) == set(StarCamera.model_fields)
    assert describe(StarCamera(type="star_camera"))


def test_inject_and_clear_faults_live(client):
    with client.websocket_connect("/api/live") as ws:
        ws.send_json({"cmd": "load", "yaml": text("demo_detumble")})
        offered = {
            p["target"]: {f["type"] for f in p["faults"]} for p in until(ws, "meta")["faults"]
        }
        assert "sensitivity" in offered["magnetorquers.2"] and "bias" in offered["gyro"]
        assert "sensitivity" not in offered["gyro"]
        fault = {"type": "bias", "targets": ["gyro"], "severity": 1, "duration_s": None}
        ws.send_json({"cmd": "step"})
        assert until(ws, "sample")["faults"] == []
        ws.send_json({"cmd": "inject", "fault": fault})
        for _ in range(3):
            ws.send_json({"cmd": "step"})
            sample = until(ws, "sample")
            if sample["faults"]:
                break
        assert sample["faults"] == [{"target": "gyro", "type": "bias", "severity": 1.0}]
        ws.send_json({"cmd": "step"})
        assert until(ws, "sample")["sensors"]["gyro"]["error"] > 1
        ws.send_json({"cmd": "clear_faults"})
        for _ in range(3):
            ws.send_json({"cmd": "step"})
            sample = until(ws, "sample")
        assert sample["faults"] == [] and sample["sensors"]["gyro"]["error"] < 1
        ws.send_json({"cmd": "inject", "fault": fault | {"targets": ["nope"]}})
        while (m := ws.receive_json())["type"] != "error":
            pass
        assert "nope" in m["text"]


def test_the_app_notices_that_it_is_outdated(client, monkeypatch):
    from cubesat_adcs.app import server

    assert client.get("/api/version").json()["outdated"] is False
    monkeypatch.setattr(server, "code_version", lambda: "newer")
    assert client.get("/api/version").json()["outdated"] is True
    assert client.get("/app.js").headers["cache-control"] == "no-cache"


@pytest.mark.parametrize("reply", [None, b'{"outdated": true}', b'{"outdated": false}'])
def test_starting_twice_never_opens_an_outdated_app(reply, monkeypatch):
    """``None`` stands for a server from before the version check, which answers 404."""
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    from cubesat_adcs.app import server

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(404 if reply is None else 200)
            self.end_headers()
            self.wfile.write(reply or b"")

        def log_message(self, *_): ...

    opened = []
    monkeypatch.setattr(server.webbrowser, "open", opened.append)
    with HTTPServer(("127.0.0.1", 0), Handler) as old:
        threading.Thread(target=old.handle_request, daemon=True).start()
        if reply and b"false" in reply:
            server.serve(old.server_port)
            assert len(opened) == 1
        else:
            with pytest.raises(SystemExit, match="older version"):
                server.serve(old.server_port)
            assert not opened


def test_a_filter_limits_the_speed_until_it_is_switched_off(client):
    with client.websocket_connect("/api/live") as ws:

        def ask(**command):
            ws.send_json(command)
            m = until(ws, "state")  # one for each command
            return m["speed"], m["limit"]

        until(ws, "state")
        ask(cmd="load", yaml=text("leo_all_sensors"), estimator="mekf")
        assert ask(cmd="speed", value=30) == (3, 3)
        assert ask(cmd="estimator", name="fusion_spiking") == (3, 3)
        assert ask(cmd="speed", value=1) == (1, 3)
        assert ask(cmd="speed", value=30) == (3, 3)
        assert ask(cmd="estimator", name="triad") == (30, None)


def test_the_spiking_filter_shows_its_neurons(client):
    with client.websocket_connect("/api/live") as ws:
        ws.send_json({"cmd": "load", "yaml": text("leo_all_sensors"), "estimator": "mekf"})
        ws.send_json({"cmd": "step"})
        until(ws, "meta")
        while (sample := until(ws, "sample"))["t"] == 0:
            pass
        assert "spikes" not in sample
        ws.send_json({"cmd": "estimator", "name": "fusion_spiking"})
        fired = 0
        for _ in range(20):
            ws.send_json({"cmd": "step"})
            sample = until(ws, "sample")
            assert len(sample["spikes"]) == 128 and set(sample["spikes"]) <= {"0", "1"}
            fired += sample["firing"]
        assert 0 < fired / 20 <= 0.5


def test_the_app_knows_which_scenarios_bring_their_own_spacecraft(client):
    own = {s["name"] for s in client.get("/api/scenarios").json()["scenarios"] if s["own"]}
    assert "failing_sensors" in own and not own & {"star_camera", "demo_detumble"}


@pytest.mark.parametrize("name", ["robust_if", "one_chip", "two_chips", "mekf_free"])
def test_sensors_fail_and_return_by_themselves(client, name):
    with client.websocket_connect("/api/live") as ws:
        ws.send_json({"cmd": "load", "yaml": text("failing_sensors"), "estimator": name})
        meta = until(ws, "meta")
        kinds = [s["type"] for s in meta["sensors"]]
        assert kinds.count("magnetometer") == 3 and "star_camera" in kinds
        if name not in meta["estimators"]:
            pytest.skip("no trained weights")
        assert meta["estimator"] == name
        for _ in range(3):
            ws.send_json({"cmd": "step"})
            sample = until(ws, "sample")
        if name == "mekf_free":
            return
        while "spikes" not in sample:
            sample = until(ws, "sample")
        assert set(sample["spikes"]) <= {"0", "1"} and 0 <= sample["firing"] <= 1


def test_the_spiking_star_tracker_looks_at_the_camera(client):
    with client.websocket_connect("/api/live") as ws:
        ws.send_json({"cmd": "load", "yaml": text("star_camera"), "seed": 6})
        until(ws, "meta")
        ws.send_json({"cmd": "speed", "value": 100})
        ws.send_json({"cmd": "play"})
        guess = until(ws, "frame")["guess"]
        assert 0 <= guess["error_deg"] <= 180 and guess["sigma_deg"] > 0
        assert not guess["sure"] or guess["error_deg"] < 0.1
        assert all(len(p) == 3 for p in guess["picked"])
        assert [len(m) for m in guess["spikes"]] == [64] * 5
        assert max(map(max, guess["spikes"][0])) == 255
