import math
from pathlib import Path

import numpy as np
import pytest
import torch

from cubesat_adcs import frames as F
from cubesat_adcs.algorithms.base import Estimator
from cubesat_adcs.algorithms.design import Design, Mission
from cubesat_adcs.algorithms.gyro import GyroGuard
from cubesat_adcs.algorithms.library import CELLS, estimators
from cubesat_adcs.algorithms.neural import training
from cubesat_adcs.algorithms.neural.cells import make_cell
from cubesat_adcs.algorithms.neural.fusion import Evidence, FusionNet, NeuralFusion
from cubesat_adcs.algorithms.neural.tracker import NeuralTracker, StarNet, nearest_rotation
from cubesat_adcs.algorithms.neural.training import (
    blank_evidence,
    check_fusion,
    collect,
    load_fusion,
    save_model,
    train_fusion,
)
from cubesat_adcs.config import ScenarioTemplate
from cubesat_adcs.simulation import Simulation

CLEAN = ScenarioTemplate({"include": "preset:train_3u", "faults": []})


def evidence(n, k=4, seed=0) -> Evidence:
    """Random but possible evidence."""
    g = torch.Generator().manual_seed(seed)

    def unit(*shape):
        return F.normalize(torch.randn(*shape, generator=g))

    def coin(*shape):
        return torch.rand(*shape, generator=g) > 0.3

    q = F.canonical(unit(n, 4))
    r = unit(n, k, 3)
    b = F.normalize(F.rotate(q[:, None], r) + 0.02 * unit(n, k, 3))
    return Evidence(
        0.03 * unit(n, 3), coin(n), b, r, coin(n, k), q, coin(n), q.clone(), coin(n), coin(n, k + 2)
    )


@pytest.mark.parametrize("name", CELLS)
def test_cells_keep_spacecraft_apart(name):
    torch.manual_seed(0)
    cell, x = make_cell(name, 6, 32).eval(), 2 * torch.randn(5, 3, 6)
    both, state = [], cell.start(3)
    for t in range(5):
        y, state = cell(x[t], state)
        both.append(y)
    alone, state = [], cell.start(1)
    for t in range(5):
        y, state = cell(x[t, 1:2], state)
        alone.append(y)
    assert torch.allclose(torch.stack(both)[:, 1:2], torch.stack(alone), atol=1e-6)
    assert all(len(s) == 1 for s in state)


@pytest.mark.parametrize("name", CELLS)
def test_every_cell_can_be_trained_through_time(name):
    net = FusionNet(4, 0.05, name, width=32)
    torch.nn.init.normal_(net.head.weight, std=0.01)
    state, total = net.start(6), 0.0
    for t in range(4):
        q, _, log_sigma, _, state = net(evidence(6, seed=t), state)
        total = total + q.square().sum() + q[:, 1].sum() + log_sigma.sum()
    total.backward()
    grads = [p.grad for p in net.cell.parameters()]
    assert all(g is not None and g.isfinite().all() for g in grads)
    assert sum(g.abs().sum() for g in grads) > 0


def test_spikes_are_all_or_nothing_and_never_constant():
    cell = make_cell("spiking", 6, 32)
    state, before = cell.start(4), torch.zeros(4, 64)
    for _ in range(20):
        _, state = cell(30 * torch.randn(4, 6).abs(), state)  # far more than it takes to fire
        spikes = torch.cat(state[2:4], 1)
        assert set(spikes.unique().tolist()) <= {0.0, 1.0} and 0 < cell.activity <= 0.5
        assert not (spikes * before).any()  # a step of silence after every spike
        before = spikes
    assert cell.habit().isfinite() and not cell.fired


def test_no_neuron_of_the_shipped_spiking_filter_is_stuck():
    from cubesat_adcs.algorithms.library import models_dir
    from cubesat_adcs.algorithms.neural.fusion import NeuralFusion
    from cubesat_adcs.algorithms.neural.training import load_fusion

    net = load_fusion(models_dir() / "fusion_spiking.pt")
    template = ScenarioTemplate({"include": "preset:train_fusion"})
    crew = [template.sample(i) for i in range(8)]
    spikes, forward = [], net.cell.forward

    def watch(x, state):
        out = forward(x, state)
        spikes.append(torch.cat(out[1][2:4], 1))
        return out

    net.cell.forward = watch
    with Simulation(crew, workers=0) as sim, torch.no_grad():
        f = NeuralFusion(Design.from_template(template), Mission.from_scenarios(crew), net)
        for _ in range(400):
            f(sim.step())
    rate = torch.stack(spikes[100:]).mean((0, 1))
    assert (rate > 0.98).sum() == 0 and (rate == 0).double().mean() < 0.1


def test_the_learned_filter_corrects_towards_the_sensors():
    """Even untrained, each step must shrink the error when the evidence is right."""
    net, e = FusionNet(4, 0.05), evidence(200)
    e.rate_ok[:], e.rate[:] = True, 0.0
    e.fresh[:], e.star_fresh[:] = True, True
    state = list(net.start(200))
    start = F.mul(e.q_star, F.from_rotvec(0.05 * torch.ones(200, 3)))
    state[0], state[2] = start, torch.ones(200)
    q = net(e, tuple(state))[0]
    assert (F.error_angle(q, e.q_star) < F.error_angle(start, e.q_star)).all()


def test_learned_filter_in_the_loop_saves_and_restarts(tmp_path):
    torch.manual_seed(1)
    net = FusionNet(4, 0.02, "spiking", width=32)
    save_model(tmp_path / "net.pt", net)
    scenarios = [CLEAN.sample(i) for i in (3, 4)]
    design = Design.from_template(CLEAN)
    f = NeuralFusion(design, Mission.from_scenarios(scenarios), load_fusion(tmp_path / "net.pt"))
    assert isinstance(f, Estimator)
    with Simulation(scenarios, workers=0) as sim:
        for _ in range(30):
            f(sim.step())
        new = CLEAN.sample(9)
        obs = sim.reset({1: new})
        f.reset(torch.tensor([1]), Mission.from_scenarios([new]))
        after = f(obs)
        alone = NeuralFusion(design, Mission.from_scenarios([new]), net)
        with Simulation([new], workers=0) as other:
            first = alone(other.observation)
    assert torch.allclose(first.q_BN[0], after.q_BN[1], atol=1e-6)
    assert after.q_BN.dtype == torch.float64


@pytest.mark.slow
def test_training_reduces_the_error():
    data = collect(CLEAN, range(100, 124), 15, workers=0)
    part = (data[0].map(lambda t: t[:18]), data[1][:18])
    held = (data[0].map(lambda t: t[18:]), data[1][18:])
    dt = 15 / data[1].shape[1]
    before = check_fusion(FusionNet(4, dt, "gru", 32), held)
    size = {
        "flight": 100,
        "window": 25,
        "steps": 200,
    }  # steps, so that a slow computer does as many
    net = train_fusion(part, held, dt, "gru", 32, **size, device="cpu", say=lambda s: None)
    after = check_fusion(net, held)
    assert after["log_error"] < before["log_error"] - 0.1


def test_gyro_guard_refuses_spikes_and_measures_noise():
    g = torch.Generator().manual_seed(0)
    guard = GyroGuard(2, 1e-3)
    yes = torch.ones(2, dtype=torch.bool)
    spread = torch.tensor([[1e-3], [2e-2]]).double()
    for k in range(200):
        steady = 0.1 + 1e-3 * k + spread * torch.randn(2, 3, generator=g).double()
        ok, noise = guard(steady, yes)
    assert noise[0] < 1.5e-3 and noise[1] == pytest.approx(2e-2, rel=0.35)
    ok, _ = guard(steady + 3.0, yes)
    assert not ok.any()
    assert guard(steady, yes)[0].all()
    for _ in range(4):  # a jump that stays is real
        ok, _ = guard(steady + 3.0, yes)
    assert ok.all()


# ---------------------------------------------------------------- star tracker


def test_nearest_rotation():
    q = F.normalize(torch.randn(50, 4))
    C = F.to_dcm(q)
    assert torch.allclose(nearest_rotation(3 * C), C, atol=1e-5)
    noisy = nearest_rotation(C + 0.1 * torch.randn(50, 3, 3))
    assert torch.allclose(torch.linalg.det(noisy), torch.ones(50), atol=1e-5)


def test_image_cells_find_the_light():
    net = StarNet(64.0, 1.9)
    image = torch.full((1, 512, 512), 66.0)
    image[0, 100:103, 201:204] += torch.tensor([[50, 100, 50], [100, 400, 100], [50, 100, 50.0]])
    image[0, 300, 300] += 6  # noise, not a star
    cells = net.cells(image)
    assert (cells[0, 0] > 0).sum() <= 4  # the star and its close neighbours
    row, column = 101 // 8, 202 // 8
    assert cells[0, 0].argmax() == row * 64 + column
    assert cells[0, 1, row, column] == pytest.approx(202 - (column * 8 + 3.5), abs=0.3)
    m, s = net(image)
    fix = NeuralTracker(net)(image)
    assert m.shape == (1, 3, 3) and s.shape == (1, 3) and fix.q_SN.shape == (1, 4)


def test_made_up_skies_look_like_rendered_ones():
    """Bright stars land in the same cells with the same light."""
    from cubesat_adcs.algorithms.neural.tracker import StarPatterns
    from test_algorithms import CAMERA, sky

    camera = CAMERA.model_copy(update={"principal_offset_px": [0.0, 0.0]})
    patterns, net = StarPatterns([camera], "cpu"), StarNet(64.0, 1.9)
    torch.manual_seed(3)
    made, q = patterns.batch(12, extra=0.0)
    seen = net.cells(sky(q.double(), camera)[0])
    bright = made[:, 0] > 400
    assert bright.sum() > 60
    ratio = seen[:, 0][bright] / made[:, 0][bright]
    assert ratio.median() == pytest.approx(1, abs=0.15)
    assert ((ratio > 0.6) & (ratio < 1.6)).float().mean() > 0.85
    offset = (seen[:, 1:] - made[:, 1:]).movedim(1, -1)[bright]
    assert offset.abs().median() < 0.4


# ---------------------------------------------------------------- export


@pytest.mark.slow
@pytest.mark.parametrize("name", [*CELLS, "cnn"])
def test_onnx_gives_the_same_answers(name, tmp_path):
    ort = pytest.importorskip("onnxruntime")
    pytest.importorskip("onnxscript")
    from cubesat_adcs.algorithms.neural.export import PARTS, export_fusion, export_tracker

    torch.manual_seed(0)
    if name == "cnn":
        net = StarNet(64.0, 1.9, size=16)
        run = ort.InferenceSession(str(export_tracker(net, tmp_path / "x.onnx")))
        image = 64 + 2 * torch.rand(1, 512, 512)
        image[0, 50:400:37, 60:400:31] += 700
        with torch.no_grad():
            wanted = net(image)
        for a, b in zip(run.run(None, {"image": image.numpy()}), wanted, strict=True):
            assert np.abs(a - b.numpy()).max() < 1e-4
        return
    net = FusionNet(4, 0.05, name, width=32)
    torch.nn.init.normal_(net.head.weight, std=0.05)
    run = ort.InferenceSession(str(export_fusion(net, tmp_path / "x.onnx")))
    state = net.start(1)
    for k in range(20):
        e = evidence(1, seed=k)
        values = [*(getattr(e, p) for p in PARTS), *state]
        given = {i.name: v.numpy() for i, v in zip(run.get_inputs(), values, strict=True)}
        with torch.no_grad():
            *out, state = net(e, state)
        for a, b in zip(run.run(None, given), [*out, *state], strict=True):
            # Processors round single precision differently.
            assert np.allclose(a.astype(float), b.numpy().astype(float), rtol=1e-4, atol=2e-4)


def test_the_library_offers_what_fits():
    lg = Design.from_template(ScenarioTemplate({"include": "preset:train_lg", "faults": []}))
    assert {"triad", "quest", "mekf"} <= set(estimators(lg))
    assert not any(k.startswith("fusion") for k in estimators(lg))  # trained on other sensors
    assert blank_evidence(2, 4).body.shape == (2, 4, 3)


# ---------------------------------------------------------------- starting and benchmarks


def test_field_start_admits_to_competing_guesses():
    from cubesat_adcs.algorithms.determination.field_start import GUESSES, FieldStart

    start = FieldStart(1, torch.eye(3).double(), 1e-3, 1e-3, 1e-3)
    start.begun[:] = True
    start.q[:] = torch.tensor([1.0, 0, 0, 0]).double()
    start.q[0, 1] = F.from_rotvec(torch.tensor([0.0, 0.5, 0]).double())
    start.P[:] = 1e-4 * torch.eye(12).double()
    off = torch.zeros(1, dtype=torch.bool)
    one = torch.ones(1).double()
    v = torch.tensor([[1.0, 0, 0]]).double()

    def spread(misfit):
        start.misfit[:] = 100.0
        start.misfit[0, :2] = torch.tensor([0.0, misfit]).double()
        P = start(off, v, one, v, v, off, one)[2]
        return P[0].diagonal()[:3].sqrt()

    assert GUESSES > 2
    assert spread(0.0)[1] == pytest.approx(0.5 / 2**0.5, rel=0.01)  # both fit equally well
    assert spread(50.0)[1] == pytest.approx(0.01, rel=0.01)  # the other one is ruled out


def test_the_app_reads_benchmark_results(tmp_path):
    import json

    from cubesat_adcs.app.server import benchmark

    assert benchmark([tmp_path]) == []
    rows = [
        {"task": "t", "level": "nominal", "method": "m", "median_deg": 0.5, "failure_rate": 0.0},
        {"task": "t", "level": "severe", "method": "m", "median_deg": math.nan, "failure_rate": 1},
        {"task": "d", "level": "nominal", "method": "b", "median_deg_s": 2.0, "failure_rate": 0.5},
    ]
    (tmp_path / "results.json").write_text(json.dumps({"results": rows}))
    first, second = benchmark([tmp_path / "none", tmp_path])
    assert first == {
        "task": "t",
        "method": "m",
        "unit": "°",
        "nominal": [0.5, 0.0],
        "severe": [None, 1],
    }
    assert second["unit"] == "°/s" and second["nominal"] == [2.0, 0.5]
    json.dumps([first, second], allow_nan=False)


def test_benchmark_flies_and_reports():
    from cubesat_adcs.evaluation import bench

    rows = bench.run_estimators("tumbling", "nominal", 2)
    assert {"triad", "quest", "mekf"} <= {r["method"] for r in rows}
    data = {"results": rows, "cost": [], "took_s": 1, "spacecraft": 2, "first_seed": 1}
    text = bench.report(data)
    assert "Tumbling" in text and "mekf" in text
    _, crew = bench.crew("eclipse", "nominal", 1)
    assert crew[0].seed >= bench.FIRST_SEED


def test_any_trained_filter_is_found(tmp_path, monkeypatch):
    monkeypatch.setenv("CUBESAT_ADCS_MODELS", str(tmp_path))
    for name in ("mine", "gru"):
        save_model(tmp_path / f"fusion_{name}.pt", FusionNet(4, 0.02, "gru", width=16))
    names = list(estimators(Design.from_template(CLEAN)))
    assert names[-2:] == ["fusion_gru", "fusion_mine"]


# ---------------------------------------------------------------- coils and the magnetometer


def test_bdot_waits_for_a_quiet_sample_when_control_is_faster():
    """The 3U runs control at 50 Hz and its magnetometer at 20 Hz."""
    from cubesat_adcs.algorithms.control import BDot

    slow = CLEAN.override({"attitude": {"omega_rad_s": [0.0, 0.035, 0.0]}})
    crew = [slow.sample(i) for i in (1, 2)]
    law, sizes = BDot(crew, gain=3e4), []
    assert law.quiet == 3
    with Simulation(crew, workers=0) as sim:
        for _ in range(500):
            command = law(sim.observation)
            sizes.append(command[:, :3].norm(dim=-1))
            sim.step(command)
    # 3e4 * 2 deg/s * 45 uT is at most 0.05. Its own field would ask for all of the 0.2.
    assert torch.stack(sizes).max() < 0.06


def test_strong_coils_hide_the_magnetometer():
    from cubesat_adcs.algorithms.determination import SingleFrame

    lg = ScenarioTemplate({"include": "preset:train_lg", "faults": []})
    crew = [lg.sample(1)]
    f = SingleFrame(Design.from_template(lg), Mission.from_scenarios(crew))
    with Simulation(crew, workers=0) as sim:
        obs = sim.step()
        ref = f.navigate(obs)
        off, on = torch.zeros(1, 3).double(), torch.full((1, 3), 0.2).double()
        assert f.look(obs, ref, off)[2][0, -1] > 0
        assert f.look(obs, ref, on)[2][0, -1] == 0


def test_lost_craft_with_wheels_searches_by_turning():
    from cubesat_adcs.algorithms.base import Estimate
    from cubesat_adcs.algorithms.control import Pointing, Target
    from cubesat_adcs.algorithms.onboard import Navigator

    crew = [CLEAN.sample(1)]
    design = Design.from_template(CLEAN)
    law = Pointing(design, Target("sun"))
    with Simulation(crew, workers=0) as sim:
        ref = Navigator(design, Mission.from_scenarios(crew))(sim.observation)
    q, still = torch.tensor([[1.0, 0, 0, 0]]).double(), torch.zeros(1, 3).double()
    lost = Estimate(q, still, torch.tensor([False]), None)
    command = law(lost, ref)
    assert command[:, law.coils :].abs().max() > 0  # wheels start a turn
    assert (command[:, : law.coils] == 0).all()
    turning = law._search(lost)
    way = F.normalize(turning @ torch.linalg.inv(law.drag))
    there = Estimate(q, law.slew * way, torch.tensor([False]), None)
    assert law._search(there).norm() < 0.05 * turning.norm()  # at the wanted rate


def test_filter_gives_way_to_a_star_tracker_the_others_agree_with():
    from cubesat_adcs.algorithms.determination import MEKF

    calm = CLEAN.override({"attitude": {"omega_rad_s": [0.0, 0.0, 0.0]}})
    design = Design.from_template(calm)
    # Seeds whose star tracker sees stars for the whole test.
    crew = [calm.sample(i) for i in range(12)]
    f = MEKF(design, Mission.from_scenarios(crew))
    with Simulation(crew, workers=0) as sim:
        for _ in range(100):
            f(sim.observation)
            sim.step()
        sees = sim.observation["star_tracker"].valid & f.ready
        assert sees.sum() >= 2
        # Make it sure of an attitude turned by 30 degrees about the field.
        about = F.from_rotvec(math.radians(30) * F.normalize(f.ref.field))
        f.q = F.mul(about, f.q)
        for _ in range(200):
            e = f(sim.observation)
            sim.step()
        off = F.error_angle(e.q_BN, sim.truth.q_BN[-1])
    assert e.valid[sees].all() and torch.rad2deg(off[sees]).max() < 0.5


@pytest.mark.parametrize("target", ["sun", "inertial"])
def test_every_estimator_can_fly_the_autopilot(target, tmp_path, monkeypatch):
    from cubesat_adcs.algorithms.control import Autopilot, Pointing, Target

    monkeypatch.setenv("CUBESAT_ADCS_MODELS", str(tmp_path))
    save_model(tmp_path / "fusion_gru.pt", FusionNet(4, 0.02, "gru", width=16))
    design, crew = Design.from_template(CLEAN), [CLEAN.sample(i) for i in (1, 2)]
    goal = F.normalize(torch.ones(2, 4).double())
    for name, make in estimators(design).items():
        pilot = Autopilot(
            make(design, Mission.from_scenarios(crew)),
            Pointing(design, Target(target, wanted=goal)),
            tumbling_rad_s=1e-3 if target == "sun" else None,  # also exercise the damping
        )
        with Simulation(crew, workers=0) as sim:
            for _ in range(20):
                command = pilot(sim.observation)
                sim.step(command)
        assert command.isfinite().all(), name


def test_benchmark_survives_and_names_a_crashed_case(tmp_path, monkeypatch):
    from cubesat_adcs.evaluation import bench

    class Pool:  # runs in this process, so that the patch below counts
        def __init__(self, jobs): ...
        def __enter__(self):
            return self

        def __exit__(self, *_): ...
        def submit(self, f, *args):
            from concurrent.futures import Future

            future = Future()
            try:
                future.set_result(f(*args))
            except RuntimeError as e:
                future.set_exception(e)
            return future

    def job(item):
        if item[2] == "severe":
            raise RuntimeError("boom")
        row = {"task": item[1], "level": item[2], "method": "mekf", "median_deg": 1.0}
        return item, [row | {"p95_deg": 2.0}], 0.0

    monkeypatch.setattr(bench, "ProcessPoolExecutor", Pool)
    monkeypatch.setattr(bench, "_job", job)
    data = bench.run(tmp_path, ["tracking"], cost=False, say=lambda s: None)
    assert len(data["results"]) == 3 and len(data["crashed"]) == 1
    assert "tracking severe: RuntimeError: boom" in (tmp_path / "report.md").read_text("utf-8")


def test_shipped_filters_know_their_time_step():
    """They once believed in steps 2.5 times too long, and turned that much too far on the gyro."""
    from cubesat_adcs.algorithms.neural.training import FLIGHTS, load_fusion

    dt = 1 / ScenarioTemplate(FLIGHTS).sample(0).timing.control_hz
    paths = sorted((Path(training.__file__).parents[2] / "models").glob("fusion_*.pt"))
    assert len(paths) == 4
    assert [load_fusion(p).dt for p in paths] == [pytest.approx(dt)] * 4
