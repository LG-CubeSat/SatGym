"""The estimator that survives missing, failing and lying sensors."""

import dataclasses
import math

import pytest
import torch

from cubesat_adcs import frames as F
from cubesat_adcs.algorithms.design import Design, Mission
from cubesat_adcs.algorithms.library import estimators, models_dir
from cubesat_adcs.algorithms.neural.cells import IntegrateFire
from cubesat_adcs.algorithms.neural.estimator import (
    EstimatorNet,
    Hub,
    Readings,
    RobustEstimator,
    first_guess,
    shut,
)
from cubesat_adcs.algorithms.neural.robust_training import break_more, star_troubles
from cubesat_adcs.algorithms.neural.training import save_model
from cubesat_adcs.config import ScenarioTemplate
from cubesat_adcs.simulation import Simulation

KINDS = [0, 0, 0, 1, 1, 1]
INERTIA = [[0.042, 0, 0], [0, 0.042, 0], [0, 0, 0.007]]


class NoStars:
    """A star tracker that sees nothing, which keeps these tests quick."""

    def __call__(self, images, years, motion=None, camera=None):
        from cubesat_adcs.algorithms.determination.star_tracker import StarFix

        n = len(images)
        q = torch.zeros(n, 4).double()
        q[:, 0] = 1
        off = torch.zeros(n, dtype=torch.bool)
        return StarFix(q, torch.ones(n, 3).double(), off, off.int())


@pytest.fixture(scope="module")
def flight():
    tree = {"include": ["preset:train_robust"], "faults": []}
    tree["spacecraft"] = {"sensors": {"camera": {"rate_hz": 1}}}
    template = ScenarioTemplate(tree)
    crew = [template.sample(i) for i in range(4)]
    return crew, Design.from_template(template), Mission.from_scenarios(crew)


def test_neurons_only_add_up_and_fire():
    torch.manual_seed(0)
    cell = IntegrateFire(3, 8).eval()
    v1, v2, s2, total = cell.start(2)
    # With no input and no bias nothing may change, for however long: nothing leaks.
    for layer in (cell.enter, cell.deeper):
        torch.nn.init.zeros_(layer.bias)
    state = (v1 + 0.6, v2 + 0.4, s2, total + 1.5)
    for _ in range(50):
        _, state = cell(torch.zeros(2, 3), state)
    assert torch.allclose(state[0], v1 + 0.6) and torch.allclose(state[1], v2 + 0.4)
    assert torch.allclose(state[3], total + 1.5)
    x = torch.randn(2, 3) * 5
    before = state
    _, state = cell(x, before)
    a, b = cell.spikes
    for s in (a, b):
        assert (s == s.round()).all() and s.min() >= 0 and s.max() <= 15
    held = (before[0] + cell.enter(x) + cell.back(before[2])).clamp_min(cell.REST)
    assert torch.allclose(state[0], (held - a).clamp(max=1.0))


def test_every_sensor_agrees_with_the_truth(flight):
    crew, design, mission = flight
    hub = Hub(design, mission, trackers={"camera": NoStars()})
    assert hub.kinds == KINDS and hub.dt == pytest.approx(0.1)
    errors, heard = [], torch.zeros(6)
    with Simulation(crew, workers=0) as sim:
        for _ in range(100):
            e = hub(sim.step())
            if e is None:
                continue
            q, w = sim.truth.q_BN[-1], sim.truth.omega_B[-1]
            assert (e.rate - w)[e.rate_ok].abs().max() < 0.02
            body = F.rotate(F.from_rotvec(w[:, None] * e.age[..., None]), e.body)
            off = (body - F.rotate(q[:, None], e.inertial)).norm(dim=-1)
            errors.append(torch.where(e.fresh, off, 0.0).amax(0))
            heard += e.fresh.sum(0)
    worst = torch.rad2deg(torch.stack(errors).amax(0))
    assert (heard[3:] > 0).all()
    assert worst[:2].max() < 1 and worst[3:].max() < 6 and worst[2] < 40


def test_untrained_estimator_follows_and_restarts(flight):
    """Even before training, physics and gentle gains keep it near the truth."""
    crew, design, mission = flight
    net = EstimatorNet(KINDS, 0.1, design.inertia.tolist(), "if", 32)
    est = RobustEstimator(design, mission, net, trackers={"camera": NoStars()})
    with Simulation(crew, workers=0) as sim:
        for _ in range(250):
            obs = sim.step()
            e = est(obs)
        assert e.q_BN.norm(dim=-1).allclose(torch.ones(4).double())
        error = torch.rad2deg(F.error_angle(e.q_BN, sim.truth.q_BN[-1]))
        assert error[est.started].max() < 25
        before = est.q[0].clone()
        est.reset(torch.tensor([1]), Mission.from_scenarios([crew[1]]))
        assert not est.started[1] and est.started[0] and torch.equal(est.q[0], before)


def test_net_works_with_any_set_of_sensors_missing():
    torch.manual_seed(1)
    n = 64
    net = EstimatorNet(KINDS, 0.1, INERTIA, "if", 32).eval()
    q = F.normalize(torch.randn(n, 4))
    ref = F.normalize(torch.randn(n, 2, 3))[:, [0, 0, 0, 1, 1, 1]]
    silent = torch.rand(n, 8) < 0.5
    e = Readings(
        rate=torch.zeros(n, 3), rate_ok=~silent[:, 6], jitter=torch.full((n,), 1e-3),
        body=F.rotate(q[:, None], ref), inertial=ref, fresh=~silent[:, :6],
        age=torch.zeros(n, 6), ratio=torch.zeros(n, 6), star=q, star_ok=~silent[:, 7],
        star_age=torch.zeros(n), star_sigma=torch.full((n,), 1e-4),
        repeats=torch.zeros(n, 8, dtype=torch.bool),
    )  # fmt: skip
    state = net.start(n)
    for _ in range(20):
        got, rate, log_sigma, started, state = net(e, state)
    assert all(torch.isfinite(x).all() for x in (got, rate, log_sigma))
    sun, field = e.fresh[:, :3].any(1), e.fresh[:, 3:].any(1)
    apart = F.cross(ref[:, 0], ref[:, 3]).norm(dim=-1) > math.sin(math.radians(10))
    assert torch.equal(started, e.star_ok | (sun & field & apart))
    assert torch.rad2deg(F.error_angle(got, q))[started].max() < 3
    # Then nothing at all arrives for a minute.
    none = dataclasses.replace(
        e, rate_ok=e.rate_ok & False, fresh=e.fresh & False, star_ok=e.star_ok & False
    )
    for _ in range(600):
        got, rate, log_sigma, _, state = net(none, state)
    assert all(torch.isfinite(x).all() for x in (got, rate, log_sigma))
    assert torch.allclose(got.norm(dim=-1), torch.ones(n))


def test_a_lying_magnetometer_is_outvoted():
    ref = F.normalize(torch.tensor([[1.0, 0, 0], [0.2, 1.0, 0]]))[[0, 0, 0, 1, 1, 1]][None]
    body = ref.clone()
    body[0, 3] = torch.tensor([0.0, 0, 1.0])
    fresh = torch.ones(1, 6, dtype=torch.bool)
    q, ok = first_guess(body, ref, fresh, torch.tensor(KINDS))
    assert ok.all() and F.error_angle(q, torch.tensor([[1.0, 0, 0, 0]])).max() < 1e-3


def perfect(b: int, t: int) -> Readings:
    """Readings without any error, of craft that do not turn."""
    ref = F.normalize(torch.randn(b, 1, 6, 3)).expand(b, t, 6, 3)
    yes = torch.ones(b, t, dtype=torch.bool)
    q = F.normalize(torch.randn(b, 1, 4)).expand(b, t, 4)
    return Readings(
        rate=torch.zeros(b, t, 3), rate_ok=yes, jitter=torch.zeros(b, t), body=ref, inertial=ref,
        fresh=yes[..., None].expand(b, t, 6), age=torch.zeros(b, t, 6), ratio=torch.zeros(b, t, 6),
        star=q, star_ok=yes, star_age=torch.zeros(b, t), star_sigma=torch.ones(b, t),
        repeats=torch.zeros(b, t, 8, dtype=torch.bool),
    )  # fmt: skip


def test_extra_faults_break_some_things_and_not_the_references():
    torch.manual_seed(2)
    b, t = 200, 100
    e = perfect(b, t)
    ref = e.inertial
    new = break_more(e, torch.tensor(KINDS))
    assert torch.equal(new.inertial, ref)
    assert torch.allclose(new.body.norm(dim=-1), torch.ones(b, t, 6), atol=1e-4)
    share = new.fresh.float().mean()
    assert 0.5 < share < 0.95
    # Some sensors never speak, some come back, and some flights stay untouched.
    heard = new.fresh.any(1)
    assert (~heard).float().mean() > 0.03
    back = (~new.fresh[:, :-1] & new.fresh[:, 1:]).any(1)
    assert back.float().mean() > 0.1
    clean = new.fresh.all((1, 2)) & new.rate_ok.all(1) & new.star_ok.all(1)
    assert clean.float().mean() > 0.08
    lying = (new.body - ref).norm(dim=-1) > 0.05
    assert 0.02 < lying.float().mean() < 0.4
    # The star tracker gets the most trouble, or the network would believe nothing else.
    assert 0.2 < (~new.star_ok.any(1)).float().mean() < 0.45
    off = torch.rad2deg(F.error_angle(new.star, e.star)) > 1
    assert 0.2 < (off.float().mean(1) > 0.1).float().mean() < 0.55
    assert off.all(1).any() and (off.any(1) & ~off[:, 0] & ~off[:, -1]).any()


def test_star_troubles_last_as_long_as_they_say():
    e = perfect(50, 90)
    bad = star_troubles(e)
    assert not bad["no star tracker"].star_ok.any()
    off = torch.rad2deg(F.error_angle(bad["knocked"].star, e.star))
    assert off[:, :30].max() < 0.1 and off[:, 60:].max() < 0.1
    assert off[:, 30:60].min() > 0.9 and off.max() < 15.1


def test_offered_only_to_spacecraft_with_the_sensors_it_learned(flight, tmp_path, monkeypatch):
    _, design, _ = flight
    monkeypatch.setenv("CUBESAT_ADCS_MODELS", str(tmp_path))
    for star in ("star_picker.pt", "star_namer.pt"):
        (tmp_path / star).touch()
    net = EstimatorNet(KINDS, 0.1, design.inertia.tolist(), "if", 32)
    save_model(tmp_path / "estimator_if.pt", net)
    assert "robust_if" in estimators(design)
    other = {"include": ["preset:train_robust"], "faults": []}
    other["spacecraft"] = {"sensors": {"mag_c": None}}
    fewer = Design.from_template(ScenarioTemplate(other))
    assert "robust_if" not in estimators(fewer)


def test_a_recorded_flight_gives_the_same_answers_as_a_live_one(tmp_path):
    from cubesat_adcs.algorithms.determination import MEKF, CatalogTracker
    from cubesat_adcs.evaluation import robust

    case = "gyro and star tracker only"
    if not (models_dir() / "star_picker.pt").exists():
        pytest.skip("no star networks")
    flight = robust.record(case, 2, 3, models_dir(), "cpu", first=5)
    _, data, names = robust.replay(flight, {"mekf": ("catalog", MEKF)})
    assert names == ["mekf"] and data.shape == (1, 30, 2, 3)
    template, crew = robust._crew(case, 5, 2)
    design, mission = Design.from_template(template), Mission.from_scenarios(crew)
    live = MEKF(
        design, mission, trackers={k: CatalogTracker(c) for k, c in mission.cameras.items()}
    )
    with Simulation(crew, workers=0) as sim:
        for i in range(round(3 / sim.dt)):
            e = live(sim.step())
            if i % 5 == 0:
                error = torch.rad2deg(F.error_angle(e.q_BN, sim.truth.q_BN[-1]))
                assert torch.allclose(error, data[0, i // 5, :, 0], atol=1e-6)


def test_a_net_that_compares_goes_on_from_one_that_does_not():
    e = perfect(4, 12)
    e.star = torch.tensor([1.0, 0, 0, 0]).expand(4, 12, 4)  # as its directions say
    torch.manual_seed(0)
    old = EstimatorNet(KINDS, 0.1, INERTIA, "if", 32).eval()
    torch.nn.init.normal_(old.head.weight, std=0.1)
    new = EstimatorNet(KINDS, 0.1, INERTIA, "if", 32, compare=True).eval()
    new.go_on_from(old)
    states = [net.start(4) for net in (old, new)]
    seen = []
    new.cell.register_forward_pre_hook(lambda _, x: seen.append(x[0][:, -4 * len(KINDS) :]))
    # Knock the star tracker from the sixth decision on: only the comparison may move.
    turn = F.from_rotvec(torch.tensor([0.1, 0.0, 0.0]))
    turn_off = torch.nn.Parameter(torch.tensor([0.05, 0.5, 0.95]))
    shut(turn_off).sum().backward()
    assert shut(turn_off).tolist() == [0.0, 0.5, 1.0] and (turn_off.grad > 1).all()
    for net in (old, new):  # full trust, which is the same for both
        net.head.bias.data[len(KINDS)] = 100.0
    for t in range(12):
        now = e.map(lambda x, t=t: x[:, t])
        if t >= 6:
            now.star = F.mul(now.star, turn.expand_as(now.star))
        a, b = old(now, states[0]), new(now, states[1])
        for x, y in zip(a[:4], b[:4], strict=True):
            torch.testing.assert_close(x, y)
        states = [a[4], b[4]]
    new.head.weight.data[len(KINDS)] = 0
    new.head.bias.data[len(KINDS)] = -5.0  # almost no trust is none at all
    now.star = F.mul(now.star, turn.expand_as(now.star))
    quiet = dataclasses.replace(now, star_ok=torch.zeros_like(now.star_ok))
    rested = [x.clone() for x in states[1]]
    new.head.weight.data.zero_()
    torch.testing.assert_close(new(now, rested)[0], new(quiet, rested)[0])
    seen = seen[:12]
    straight, knocked = (torch.stack(x).abs().amax().item() for x in (seen[:6], seen[6:]))
    assert straight < 0.3 and knocked > 1
