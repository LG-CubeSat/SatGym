"""The estimator and the star namer that fit a BrainChip AKD1500."""

import dataclasses
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest
import torch

from cubesat_adcs import frames as F
from cubesat_adcs.algorithms.neural.estimator import Readings
from cubesat_adcs.algorithms.neural.robust_training import Window, load_estimator
from cubesat_adcs.algorithms.neural.star_coder import StarCoder, hadamard
from cubesat_adcs.algorithms.neural.star_namer import StarSpots
from cubesat_adcs.algorithms.neural.star_training import load_namer, save_namer
from cubesat_adcs.algorithms.neural.training import save_model
from cubesat_adcs.algorithms.neural.trust import SpikingDense, TrustNet
from cubesat_adcs.config import ScenarioTemplate

KINDS = [0, 0, 0, 1, 1, 1]
INERTIA = [[0.042, 0, 0], [0, 0.042, 0], [0, 0, 0.007]]
akida = pytest.mark.skipif(not importlib.util.find_spec("akida"), reason="needs akida")


@pytest.fixture(scope="module")
def skies():
    camera = ScenarioTemplate({"include": ["preset:train_3u", "preset:camera_mock"]})
    camera = camera.sample(0).spacecraft.sensors["camera"]
    torch.manual_seed(0)
    return StarSpots(camera, 64, lenses=16, device="cpu")


@pytest.fixture(scope="module")
def coder(skies):
    torch.manual_seed(0)
    net = StarCoder(64, 100).train()
    for _ in range(3):
        net(*skies.batch(8)[:3])
    return net.eval()


def readings(n: int, silent) -> tuple[Readings, torch.Tensor]:
    """Exact readings of craft that do not turn, without the ``silent`` sensors."""
    q = F.normalize(torch.randn(n, 4))
    ref = F.normalize(torch.randn(n, 2, 3))[:, [0, 0, 0, 1, 1, 1]]
    return Readings(
        rate=torch.zeros(n, 3), rate_ok=~silent[:, 6], jitter=torch.full((n,), 1e-3),
        body=F.rotate(q[:, None], ref), inertial=ref, fresh=~silent[:, :6],
        age=torch.zeros(n, 6), ratio=torch.zeros(n, 6), star=q, star_ok=~silent[:, 7],
        star_age=torch.zeros(n), star_sigma=torch.full((n,), 1e-4),
        repeats=torch.zeros(n, 8, dtype=torch.bool),
    ), q  # fmt: skip


def small(hidden: int = 40, gate: float = 16.0) -> TrustNet:
    torch.manual_seed(2)
    return TrustNet(
        KINDS, 0.1, INERTIA, hidden=hidden, sums=4, means=(0.0, 1.0), gate=gate, grains=(5.0, 20.0)
    )


def on_chip(path) -> dict:
    """Compare every number with BrainChip's software, and place the network on a virtual chip."""
    script = Path(__file__).parents[1] / "deploy" / "akd1500.py"
    command = [sys.executable, script, "build", path]
    done = subprocess.run(command, capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout.splitlines()[-1])


def test_a_fast_transform_compares_with_all_codes():
    codes = hadamard(60, 100)
    size = 128
    assert codes.shape == (60, 100) and codes.abs().eq(1).all()
    at = torch.randperm(size, generator=torch.Generator().manual_seed(size))[:100]
    x = torch.randint(0, 16, (100,)).float()
    y = torch.zeros(size).index_copy(0, at, x)
    step = 1
    while step < size:  # 7 rounds of 128 additions
        a, b = y.view(-1, 2, step).unbind(1)
        y, step = torch.stack([a + b, a - b], 1).flatten(), 2 * step
    assert torch.equal(y[:60], codes @ x)
    full = hadamard(128, 128)
    assert torch.equal(full @ full.mT, 128 * torch.eye(128))


def test_star_names_do_not_depend_on_order_or_roll(skies, coder):
    seen, light, found, _, _ = skies.batch(4)
    full, other = torch.zeros(4, 48, 65), torch.zeros(4, 48, 65)
    full[found] = coder(seen, light, found)
    turn, order = F.from_rotvec(torch.tensor([0.0, 0.0, 1.0]).double()), torch.randperm(48)
    other[found[:, order]] = coder(
        F.rotate(turn.expand(4, 48, 4), seen)[:, order], light[:, order], found[:, order]
    )
    # A distance on the edge between two whole numbers may round either way.
    same = torch.isclose(other, full[:, order], atol=1e-3).all(-1)
    assert same.double().mean() > 0.95


def test_a_star_coder_from_a_file_is_the_same(tmp_path, skies, coder):
    x = skies.batch(4)[:3]
    save_namer(tmp_path / "n.pt", coder)
    again = load_namer(tmp_path / "n.pt")
    assert isinstance(again, StarCoder) and torch.equal(again(*x), coder(*x))


def test_the_small_layer_has_a_limit():
    with pytest.raises(ValueError, match="55,000"):
        SpikingDense(10, 1000, 56)


@pytest.mark.parametrize("hidden", [0, 40])
def test_any_set_of_sensors_can_be_missing(hidden, tmp_path):
    net = small(hidden).eval()
    save_model(tmp_path / "e.pt", net)
    net = load_estimator(tmp_path / "e.pt")
    n = 64
    silent = torch.rand(n, 8) < 0.5
    e, q = readings(n, silent)
    state = net.start(n)
    for _ in range(30):
        got, rate, log_sigma, started, state = net(e, state)
    assert all(torch.isfinite(x).all() for x in (got, rate, log_sigma))
    assert started[e.star_ok].all() and started.sum() > e.star_ok.sum()
    assert torch.rad2deg(F.error_angle(got, q.to(got)))[started].max() < 3
    none = dataclasses.replace(
        e, rate_ok=e.rate_ok & False, fresh=e.fresh & False, star_ok=e.star_ok & False
    )
    before = log_sigma[started].clone()
    for _ in range(300):
        got, rate, log_sigma, _, state = net(none, state)
    assert all(torch.isfinite(x).all() for x in (got, rate, log_sigma))
    assert torch.allclose(got.norm(dim=-1), torch.ones(n, dtype=got.dtype))
    assert (log_sigma[started] > before).all()  # it knows that it knows less


@pytest.mark.parametrize("gate, moves", [(0.0, True), (16.0, False)])
def test_an_impossible_star_attitude_is_refused(gate, moves):
    """The filter without a network, after a star tracker that is suddenly 5 degrees off."""
    net, n = small(0, gate).eval(), 32
    e, q = readings(n, torch.zeros(n, 8, dtype=torch.bool))
    state = net.start(n)
    for _ in range(100):
        got, *_, state = net(e, state)
    off = F.from_rotvec(F.normalize(torch.randn(n, 3)) * 0.087)
    knocked = dataclasses.replace(e, star=F.mul(e.star, off))
    for _ in range(20):
        got, *_, state = net(knocked, state)
    error = torch.rad2deg(F.error_angle(got, q.to(got)))
    assert (error > 1).all() if moves else (error < 0.5).all()


def test_a_stuck_neuron_still_learns():
    """At its limit of spikes a neuron no longer notices its input, but the training cost does."""
    cell = SpikingDense(20, 4, 3).train()
    cell.first.data[:] = -20.0
    cell(torch.full((5, 20), 7.0))
    assert (cell.spikes == 15).all()
    cell.habit().backward()
    assert (cell.first.grad < 0).all()  # a higher threshold costs less


def test_a_larger_net_begins_as_the_smaller_one():
    torch.manual_seed(4)
    new = TrustNet(KINDS, 0.1, INERTIA, hidden=60, sums=4, means=(0.0, 1.0), grains=(5.0, 20.0))
    plain = TrustNet(KINDS, 0.1, INERTIA, hidden=40, sums=4, means=(0.0, 1.0)).eval()
    torch.nn.init.normal_(plain.cell.readout, std=0.02)
    with pytest.raises(AssertionError):  # other sums
        TrustNet(KINDS, 0.1, INERTIA, hidden=40, sums=8, means=(0.0, 1.0)).go_on_from(plain)
    new.eval().go_on_from(plain)
    x = 0.8 * torch.randn(400, len(plain.gain))
    a, b = plain.cell(plain.encode(x)), new.cell(new.encode(x))
    assert torch.corrcoef(torch.stack([a.flatten(), b.flatten()]))[0, 1] > 0.9


def test_only_whole_numbers_go_in_and_out_of_the_chip():
    net = small().eval()
    x = net.encode(3 * torch.randn(50, len(net.gain) // 2))
    net.cell(x)
    for whole, most in ((x, 15), (net.cell.spikes, 15), (net.cell.potential, 1e9)):
        assert torch.equal(whole, whole.round()) and whole.abs().max() <= most
    assert x.min() == 0 and net.cell.spikes.max() > 0
    assert net.weights == 40 * (len(x[0]) + net.cell.readout.shape[0])


@akida
def test_every_number_is_the_same_on_the_chip(tmp_path, skies, coder):
    net = small()
    net.save_for_chip(tmp_path / "e.npz", 3 * torch.randn(50, len(net.gain) // 2))
    got = on_chip(tmp_path / "e.npz")
    outputs = net.cell.readout.shape[0]
    assert got["passes"] == 1 and got["numbers_equal"] == 50 * (40 + outputs)
    x = coder.events(*skies.batch(4)[:3])
    coder.save_for_chip(tmp_path / "n.npz", x)
    got = on_chip(tmp_path / "n.npz")
    assert got["passes"] == 1 and got["numbers_equal"] == 100 * len(x)


@pytest.mark.skipif(not torch.cuda.is_available(), reason="needs a graphics card")
def test_the_recorded_program_learns_the_same():
    """Training runs a stretch of decisions as one program, which may not change a slope."""
    n, steps = 8, 5
    e, q = readings(n, torch.rand(n, 8) < 0.3)
    e = e.map(lambda x: x[:, None].expand(n, steps, *x.shape[1:]).clone().cuda())
    goal, turn = q[:, None].expand(n, steps, 4).cuda(), torch.zeros(n, steps, 3).cuda()
    losses, slopes = [], []
    for fast in (False, True):
        net = small().cuda().train()
        window, state = Window(net, steps), tuple(x.clone() for x in net.start(n, "cuda"))
        go = window.recorded(goal, turn, e, state) if fast else window
        for _ in range(2):  # the second time shows whether anything is left from the first
            net.zero_grad()
            loss, *_ = go(goal, turn, *vars(e).values(), *state)
            loss.backward()
        losses.append(loss.item())
        slopes.append(net.cell.weight.grad.clone())
    assert losses[0] == pytest.approx(losses[1], rel=1e-5) and slopes[0].abs().max() > 0
    assert torch.allclose(*slopes, rtol=1e-3, atol=1e-7)
