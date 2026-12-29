import csv

import numpy as np
import pytest
import torch
from PIL import Image
from typer.testing import CliRunner

from cubesat_adcs import frames as F
from cubesat_adcs.algorithms.control import BDot
from cubesat_adcs.cli import app
from cubesat_adcs.config import ScenarioTemplate
from cubesat_adcs.config.faults import FAULT_TYPES
from cubesat_adcs.data import FrameDataset, LiveSequences, SequenceDataset, TrajectoryStore, record
from cubesat_adcs.data.store import split_trajectories
from cubesat_adcs.simulation import Simulation

FAULTS = [
    {"type": "bias", "targets": ["gyro"], "ramp_s": 1, "start_s": 0.4},
    {"type": "frozen", "targets": ["camera"], "start_s": 1.3, "duration_s": 0.6},
    {"type": "sensitivity", "targets": ["camera"], "severity": 0.5, "start_s": 2.2},
    {"type": "failure", "targets": ["mag"], "start_s": 1, "probability": 0.5},
]
SMALL = ScenarioTemplate(
    {
        "include": ["preset:train_lg", "preset:camera_mock"],
        "duration_s": 3,
        "faults": FAULTS,
        "attitude": {"omega_rad_s": {"dist": "normal", "std": 0.01, "size": 3}},
        "spacecraft": {"sensors": {"camera": {"resolution": [96, 80], "latency_s": 0.1}}},
    }
)


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    folder = tmp_path_factory.mktemp("data") / "small"
    return record(SMALL, folder, 10, seed=20, controller=BDot, workers=0, batch=6)


def test_recording_holds_the_scenarios_it_was_made_from(store):
    again = TrajectoryStore(store.folder)
    assert len(again) == 10 and again.scenarios == [SMALL.sample(s) for s in range(20, 30)]
    assert again.truth.shape == (10, 301, again.layout.width)
    assert again.commands.shape == (10, 60, 3) and np.abs(again.commands).max() > 0
    assert again.sensors["gyro"]["value"].shape == (10, 301, 3)
    kinds = {(e["target"], e["type"]) for e in again.faults}
    assert ("gyro", "bias") in kinds and ("camera", "frozen") in kinds
    assert {e["trajectory"] for e in again.faults} == set(range(10))


def test_no_trajectory_is_in_two_splits(store):
    parts = [set(store.split(s)) for s in ("train", "validation", "test")]
    assert [len(p) for p in parts] == [8, 1, 1] and set.union(*parts) == set(range(10))
    for count in (1, 3, 57, 1000):
        a, b, c = split_trajectories(list(range(count))).values()
        assert sorted(a + b + c) == list(range(count))
    # Frames and windows come from their own split's trajectories only.
    for name, allowed in zip(("train", "validation", "test"), parts, strict=True):
        frames = FrameDataset(store, name, device="cpu")
        assert set(frames.trajectories[frames.craft]) == allowed
        windows = SequenceDataset(store, name, steps=20)
        assert set(windows.trajectories[windows.craft]) == allowed


def test_identical_flights_are_refused(tmp_path):
    fixed = {
        "epoch": "2026-01-01",
        "orbit": {"type": "keplerian", "altitude_km": 500, "inclination_deg": 50},
        "attitude": {"q_BN": [1, 0, 0, 0], "omega_rad_s": [0, 0, 0.01]},
    }
    same = ScenarioTemplate({"include": "preset:lg_3u"} | fixed)
    with pytest.raises(ValueError, match="same orbit and attitude"):
        record(same, tmp_path / "x", 3, seconds=1, workers=0)


def windows_from_simulation(seeds, steps):
    """What a controller saw, collected directly."""
    crew = [SMALL.sample(s) for s in seeds]
    seen = []
    with Simulation(crew, workers=0, draw=False) as sim:
        law = BDot(crew)
        for _ in range(steps):
            seen.append((sim.observation, sim.truth[-1]))
            sim.step(law(sim.observation))
    return seen


def test_windows_are_what_the_controller_saw(store):
    windows = SequenceDataset(store, "all", steps=60)
    assert len(windows) == 10
    batch = windows[[2, 7]]
    seen = windows_from_simulation(range(20, 26), 60)  # the batch that trajectory 2 flew in
    for k, (obs, truth) in enumerate(seen):
        for name in windows.sensors:
            got, r = batch["inputs"][name], obs[name]
            assert torch.equal(got["value"][0, k], r.value[2].float()), (name, k)
            assert got["valid"][0, k] == r.valid[2]
            assert got["age"][0, k] == pytest.approx(min(r.age[2].item(), 1e3), abs=1e-5)
        assert torch.equal(batch["targets"]["omega_B"][0, k], truth.omega_B[2].float())
    gyro = batch["inputs"]["gyro"]["value"][0] - batch["targets"]["bias.gyro"][0]
    assert (gyro - batch["targets"]["omega_B"][0]).abs().max() < 0.01
    severity = batch["targets"]["severity.gyro"][0, :, FAULT_TYPES.index("bias")]
    assert severity[0] == 0 and severity[-1] == 1


def test_live_windows_match_recorded_ones(store):
    live = LiveSequences(SMALL, 10, 20, BDot, seed=20, workers=0)
    recorded = SequenceDataset(store, "all", steps=20)
    first = None
    for part, batch in zip(range(4), live, strict=False):
        if part == 3:  # new episodes
            assert (batch["targets"]["time"][:, 0] == 0).all()
            assert not torch.equal(batch["targets"]["omega_B"], first)
            break
        there = recorded[[3 * i + part for i in range(10)]]
        first = batch["targets"]["omega_B"] if part == 0 else first
        for side in ("inputs", "targets"):
            for key, value in batch[side].items():
                other = there[side][key]
                pairs = (
                    [(value, other)]
                    if not isinstance(value, dict)
                    else [(value[k], other[k]) for k in value]
                )
                for a, b in pairs:
                    assert torch.allclose(a.double(), b.double(), atol=1e-5, rtol=1e-6), key


def test_inputs_hold_no_truth(store):
    item = SequenceDataset(store, "train", steps=10)[0]
    assert set(item["inputs"]) == {"command", "gyro", "accel", "mag", "sun"}
    for name in ("gyro", "accel", "mag", "sun"):
        assert set(item["inputs"][name]) == {"value", "age", "valid"}
    frame = FrameDataset(store, "train", device="cpu")[0]
    assert set(frame["inputs"]) == {"image"}


def test_frames_match_the_live_camera(store):
    """Without noise, a frame rendered from disk is the frame the spacecraft took."""
    quiet = {"shot_noise": False, "read_noise_e": 0, "row_noise_e": 0, "radiation_hits_cm2_s": 0}
    template = SMALL.override({"spacecraft": {"sensors": {"camera": quiet}}})
    folder = store.folder.parent / "quiet"
    frames = FrameDataset(record(template, folder, 3, workers=0), "all", device="cpu")
    shots = {}
    with Simulation([template.sample(i) for i in range(3)], workers=0) as sim:
        for _ in range(60):
            r = sim.step()["camera"]
            for i in range(3):
                if r.timestamp[i].isfinite():
                    shots.setdefault((i, round(r.timestamp[i].item(), 5)), r.value[i].clone())
    batch = frames[np.arange(len(frames))]
    seen = 0
    for image, i, t in zip(
        batch["inputs"]["image"],
        batch["targets"]["trajectory"].tolist(),
        batch["targets"]["time"].tolist(),
        strict=True,
    ):
        if (i, round(t, 5)) in shots:
            assert torch.equal(image, shots[i, round(t, 5)]), (i, t)
            seen += 1
    assert seen >= 36  # including frozen and dimmed ones
    frozen = batch["targets"]["severity"][:, FAULT_TYPES.index("frozen")] > 0
    assert 6 <= frozen.sum() <= 12


def test_frames_repeat_and_labels_fit(store):
    frames = FrameDataset(store, "train", device="cpu", reorient=True, seed=1)
    a, b = frames[[3, 40, 7]], frames[[3, 40, 7]]
    assert torch.equal(a["inputs"]["image"], b["inputs"]["image"])
    frames.set_epoch(1)
    c = frames[[3, 40, 7]]
    angle = F.error_angle(a["targets"]["q_SN"].double(), c["targets"]["q_SN"].double())
    assert (angle > 0.05).all()  # a new view every epoch
    plain = FrameDataset(store, "train", device="cpu")
    many = plain[np.arange(0, len(plain), 5)]["targets"]
    for q in (many["q_SN"], many["q_BN"]):
        assert q.norm(dim=-1) == pytest.approx(torch.ones(len(q)), abs=1e-6)
    # The camera attitude is the body attitude turned by that craft's true mounting.
    for k in range(0, len(many["time"]), 7):
        s = store.scenarios[int(many["trajectory"][k])]
        dcm = torch.from_numpy(s.spacecraft.sensors["camera"].mounting.true_dcm())
        expected = F.mul(many["q_BN"][k].double(), F.from_dcm(dcm))
        assert F.error_angle(expected, many["q_SN"][k].double()) < 2e-6


def test_random_attitudes_are_uniform(store):
    frames = FrameDataset(store, "train", device="cpu", reorient=True)
    q = frames._random_turns(np.arange(20000))
    axis = F.rotate(q, torch.tensor([0.0, 0, 1]).double().expand(20000, 3))
    assert axis.mean(0).abs().max() < 0.02 and axis.square().mean(0).sub(1 / 3).abs().max() < 0.01


def test_windows_with_images(store):
    windows = SequenceDataset(store, "all", ["gyro", "camera"], steps=30, device="cpu")
    camera = windows[[0, 1]]["inputs"]["camera"]
    frames = FrameDataset(store, "all", device="cpu", noise=False)
    assert camera["image"].shape[2:] == (80, 96)
    for row in range(2):
        steps = camera["step"][row]
        there = steps >= 0
        assert there.sum() >= 5 and steps[there].diff().min() >= 1
        # Taken over 0.1 s, delayed 0.1 s, so 0.15 s old when it arrives.
        assert camera["age"][row][there].tolist() == pytest.approx(
            [0.15] * int(there.sum()), abs=1e-5
        )
    at = np.flatnonzero(frames.craft == 0)[:1]
    difference = camera["image"][0, 0].float() - frames[at]["inputs"]["image"][0].float()
    assert difference.abs().median() < 10


def test_loader(store):
    frames = FrameDataset(store, "train", device="cpu")
    loader = frames.loader(32)
    sizes = [len(b["inputs"]["image"]) for b in loader]
    assert sum(sizes) == len(frames) and set(sizes[:-1]) == {32}
    order = [b["targets"]["trajectory"].tolist() for b in loader]
    assert order[0] != sorted(order[0])


def test_record_and_export_commands(tmp_path):
    scenario = tmp_path / "s.yaml"
    scenario.write_text(
        "include: [preset:train_lg, preset:camera_mock]\n"
        "spacecraft: {sensors: {camera: {resolution: [64, 48]}}}\n"
    )
    run = CliRunner()
    base = ["record", str(scenario), "--count", "4", "--duration", "2", "--workers", "0"]
    r = run.invoke(app, [*base, "--out", str(tmp_path / "rec")])
    assert r.exit_code == 0 and "train 3" in r.output, r.output
    assert run.invoke(app, [*base, "--out", str(tmp_path / "rec")]).exit_code == 2  # not empty
    r = run.invoke(
        app,
        ["export", str(tmp_path / "rec"), "--split", "all", "--count", "7", "--device", "cpu"]
        + ["--out", str(tmp_path / "png")],
    )
    assert r.exit_code == 0, r.output
    with open(tmp_path / "png/labels.csv", newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 7 and {"q_SN.0", "omega_B.2", "trajectory"} <= set(rows[0])
    image = Image.open(tmp_path / "png" / rows[3]["file"])
    assert image.size == (64, 48) and image.mode == "I;16"


def test_recording_is_the_same_however_it_is_flown(tmp_path):
    """In one batch or several, and with or without a controller that asks for nothing."""

    class Idle:
        def __init__(self, scenarios):
            self.zero = torch.zeros(len(scenarios), 3)

        def __call__(self, obs):
            return self.zero

    broken = {"type": "failure", "targets": ["actuators"], "start_s": 0.5}
    template = SMALL.override({"faults": [*FAULTS, broken]})
    ways = [{"batch": 7}, {"batch": 3, "workers": 2}, {"batch": 4, "controller": Idle}]
    a, *others = [
        record(template, tmp_path / str(i), 7, seconds=2, **{"workers": 0} | way)
        for i, way in enumerate(ways)
    ]
    for b in others:
        assert np.array_equal(a.truth, b.truth) and a.faults == b.faults
        for name, columns in a.sensors.items():
            assert columns.keys() == b.sensors[name].keys()
            for key, x in columns.items():
                assert np.array_equal(x, b.sensors[name][key], equal_nan=True), (name, key)
