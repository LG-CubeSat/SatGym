import math

import pytest
import torch

from cubesat_adcs import frames as F
from cubesat_adcs.algorithms.base import Estimate, Estimator
from cubesat_adcs.algorithms.control import Autopilot, Pointing, Target
from cubesat_adcs.algorithms.design import Design, Mission
from cubesat_adcs.algorithms.determination import (
    MEKF,
    CatalogTracker,
    FreeBodyMEKF,
    SingleFrame,
    davenport,
    quest,
    triad,
)
from cubesat_adcs.algorithms.onboard import FieldModel, Navigator, References
from cubesat_adcs.config import ScenarioTemplate
from cubesat_adcs.optics.renderer import Renderer
from cubesat_adcs.optics.scene import Scene
from cubesat_adcs.sensors.bank import Observation, Reading
from cubesat_adcs.simulation import Simulation

CLEAN = ScenarioTemplate({"include": "preset:train_3u", "faults": []})
DESIGN = Design.from_template(CLEAN)


def attitudes(n, seed=0):
    g = torch.Generator().manual_seed(seed)
    return F.canonical(F.normalize(torch.randn(n, 4, dtype=torch.float64, generator=g))), g


# ---------------------------------------------------------------- one moment


@pytest.mark.parametrize("half_turn", [False, True])
def test_wahba_solvers_recover_the_attitude(half_turn):
    q, g = attitudes(2000)
    if half_turn:  # where QUEST's usual formula fails
        q[:, 0] = 0
        q = F.normalize(q)
    r = F.normalize(torch.randn(2000, 3, 3, dtype=torch.float64, generator=g))
    b, w = F.rotate(q[:, None], r), torch.rand(2000, 3, dtype=torch.float64, generator=g) + 0.1
    w = w / w.sum(-1, keepdim=True)
    solved = [triad(b[:, 0], b[:, 1], r[:, 0], r[:, 1]), davenport(b, r, w), quest(b, r, w)]
    for x in solved:
        assert F.error_angle(x, q).max() < 1e-7


def test_quest_equals_davenport_with_noise_and_both_beat_triad():
    q, g = attitudes(4000, 1)
    r = F.normalize(torch.randn(4000, 4, 3, dtype=torch.float64, generator=g))
    b = F.normalize(F.rotate(q[:, None], r) + 0.02 * torch.randn(r.shape, generator=g).double())
    w = torch.full((4000, 4), 0.25, dtype=torch.float64)
    best, same = davenport(b, r, w), quest(b, r, w)
    assert F.error_angle(best, same).max() < 1e-6
    simple = F.error_angle(triad(b[:, 0], b[:, 1], r[:, 0], r[:, 1]), q)
    assert F.error_angle(best, q).median() < 0.6 * simple.median()


# ---------------------------------------------------------------- knowledge on board


def test_onboard_references_match_the_simulator():
    scenarios = [
        CLEAN.override({"environment": {"magnetic_error_nt": 0}}).sample(i) for i in range(6)
    ]
    with Simulation(scenarios, workers=0) as sim:
        navigate = Navigator(DESIGN, Mission.from_scenarios(scenarios))
        for _ in range(130):
            sim.step()
            ref = navigate(sim.observation)
        truth = sim.truth[-1]
    assert (ref.position - truth.position_N).norm(dim=-1).max() < 100
    assert (ref.field - truth.field_N).norm(dim=-1).max() < 5e-9
    assert torch.rad2deg(torch.acos(F.dot(ref.sun, F.normalize(truth.sun_offset_N)))).max() < 0.02


def test_without_gnss_the_uploaded_orbit_is_carried_forward():
    lg = ScenarioTemplate({"include": "preset:train_lg", "faults": []})
    scenarios = [lg.sample(i) for i in range(4)]
    with Simulation(scenarios, workers=0) as sim:
        navigate = Navigator(Design.from_template(lg), Mission.from_scenarios(scenarios, error_m=0))
        assert navigate.gnss is None
        for _ in range(400):
            ref = navigate(sim.step())
        assert (ref.position - sim.truth.position_N[-1]).norm(dim=-1).max() < 50


def test_field_model_is_curl_free_and_divergence_free():
    """Properties any magnetic field has, which a wrong recursion would break."""
    model, year = FieldModel(), torch.tensor([2026.5], dtype=torch.float64)
    r = torch.tensor([[3.1e6, -4.4e6, 4.2e6]], dtype=torch.float64)
    h, eye = 100.0, torch.eye(3, dtype=torch.float64)
    slope = torch.cat([(model(r + h * e, year) - model(r - h * e, year)) / (2 * h) for e in eye])
    size = slope.abs().max()
    assert slope.trace().abs() < 1e-6 * size
    assert (slope - slope.mT).abs().max() < 1e-6 * size


def test_a_design_knows_typical_errors_but_no_unit():
    gyro, tracker = DESIGN.sensors["gyro"], DESIGN.sensors["star_tracker"]
    assert gyro.bias == pytest.approx(1e-3, rel=0.2) and gyro.walk == pytest.approx(1e-6)
    assert math.degrees(tracker.tilt) == pytest.approx(0.02, rel=0.2)
    assert Design.from_template(CLEAN).sensors["mag"].bias == DESIGN.sensors["mag"].bias


# ---------------------------------------------------------------- filter


def fly(template, estimators, seeds, seconds, command=None):
    """Errors [step, craft] in degrees, valid flags, and errors in units of sigma."""
    scenarios = [template.sample(s) for s in seeds]
    out = {name: ([], [], []) for name in estimators}
    with Simulation(scenarios, workers=0) as sim:
        design = Design.from_template(template)
        mission = Mission.from_scenarios(scenarios)
        filters = {name: make(design, mission) for name, make in estimators.items()}
        for _ in range(round(seconds / sim.dt)):
            obs, q = sim.observation, sim.truth.q_BN[-1]
            for name, f in filters.items():
                e = f(obs, command)
                error = F.to_rotvec(F.mul(F.conj(e.q_BN), q))
                out[name][0].append(torch.rad2deg(error.norm(dim=-1)))
                out[name][1].append(e.valid)
                if e.covariance is not None:
                    sigma = e.covariance.diagonal(dim1=-2, dim2=-1).sqrt()
                    out[name][2].append(error / sigma)
            sim.step(command)
    return {k: tuple(torch.stack(x) if x else None for x in v) for k, v in out.items()}


def test_the_filter_beats_single_frames_and_knows_its_error():
    both = {"mekf": MEKF, "single": SingleFrame}
    result = fly(CLEAN, both, range(100, 116), 20)
    error, valid, z = (x[400:] for x in result["mekf"])
    single, ok, _ = (None if x is None else x[400:] for x in (*result["single"][:2], None))
    assert valid.double().mean() > 0.6
    assert error[valid].median() < 0.1 and single[ok].median() > 0.3
    assert (z[valid].abs() < 3).double().mean() > 0.95


def test_a_free_body_needs_no_gyro():
    both = {"gyro": MEKF, "free": FreeBodyMEKF}
    seeds = range(100, 108)
    well = fly(CLEAN, {"free": FreeBodyMEKF}, seeds, 10)["free"]
    dead = {"type": "failure", "targets": ["gyro"], "start_s": 4}
    lies = {"type": "bias", "targets": ["gyro"], "severity": 0.5, "start_s": 4}
    assert well[0][400:][well[1][400:]].median() < 0.1
    for fault in (dead, lies):
        result = fly(ScenarioTemplate(CLEAN.source | {"faults": [fault]}), both, seeds, 10)
        both_say = (result["gyro"][1] & result["free"][1])[400:]
        error = {k: v[0][400:][both_say] for k, v in result.items()}
        assert error["free"].median() < 0.15
        assert error["free"].mean() < 1.2 * error["gyro"].mean()


def test_star_attitudes_have_at_least_the_floor_as_error(monkeypatch):
    stated = torch.tensor([[5e-6, 5e-6, 5e-5], [2e-3, 2e-3, 2e-3]], dtype=torch.float64)
    fix = torch.zeros(2, 4), torch.ones(2, dtype=torch.bool), stated
    monkeypatch.setattr(MEKF, "_track", lambda *_: fix)
    mission = Mission.from_scenarios([CLEAN.sample(i) for i in (3, 4)])
    plain = FreeBodyMEKF(DESIGN, mission)
    careful = FreeBodyMEKF(DESIGN, mission, star_floor=1e-3)
    assert torch.equal(plain._track("camera", None, None, None)[2], stated)
    sigma = careful._track("camera", None, None, None)[2]
    assert torch.allclose(sigma, (stated**2 + 1e-6).sqrt()) and (sigma >= 1e-3).all()


def test_estimators_follow_the_interface_and_restart_alone():
    scenarios = [CLEAN.sample(i) for i in (3, 4, 5)]
    for make in (MEKF, FreeBodyMEKF, SingleFrame):
        f = make(DESIGN, Mission.from_scenarios(scenarios))
        assert isinstance(f, Estimator)
        with Simulation(scenarios, workers=0) as sim:
            for _ in range(60):
                before = f(sim.step())
            new = CLEAN.sample(9)
            obs = sim.reset({1: new})
            f.reset(torch.tensor([1]), Mission.from_scenarios([new]))
            after = f(obs)
            assert F.error_angle(before.q_BN, after.q_BN)[[0, 2]].max() < 0.02
            alone = make(DESIGN, Mission.from_scenarios([new]))
            with Simulation([new], workers=0) as other:
                first = alone(other.observation)
                assert torch.allclose(first.q_BN[0], after.q_BN[1], atol=1e-9)
                for _ in range(40):
                    a, b = f(sim.step()), alone(other.step())
                assert torch.allclose(a.q_BN[1], b.q_BN[0], atol=1e-9)


def test_estimators_get_nothing_from_hidden_errors():
    """Changing a unit's true errors without changing what it reports changes no estimate."""
    a = CLEAN.sample(1)
    tree = a.model_dump()
    tree["spacecraft"]["sensors"]["gyro"]["errors"]["bias"] = [0.5, 0.5, 0.5]
    tree["spacecraft"]["sensors"]["star_tracker"]["mounting"]["misalignment_deg"] = [9, 9, 9]
    b = type(a).model_validate(tree)
    one, two = (MEKF(DESIGN, Mission.from_scenarios([s])) for s in (a, b))
    with Simulation([a], workers=0) as sim:
        for _ in range(50):
            obs = sim.step()
            assert torch.equal(one(obs).q_BN, two(obs).q_BN)


@pytest.mark.parametrize(
    "fault",
    [
        {"type": "corruption", "targets": ["star_tracker"], "severity": 0.5},
        {"type": "frozen", "targets": ["star_tracker"]},
        {"type": "bias", "targets": ["star_tracker"], "severity": 1.0},
        {"type": "failure", "targets": ["star_tracker", "fss"]},
    ],
    ids=lambda f: f["type"],
)
def test_one_bad_sensor_does_not_carry_the_filter_away(fault):
    template = CLEAN.override({"faults": [fault | {"start_s": 15}]})
    # Spacecraft whose star tracker works at the start, so that there is something to lose.
    error, valid, _ = fly(template, {"mekf": MEKF}, (0, 3, 4, 5), 40)["mekf"]
    good = error[700] < 0.2
    assert good.sum() >= 2
    assert error[-1][good].max() < 2.0 and valid[-1][good].all()


def test_losing_the_gyro_is_noticed():
    template = CLEAN.override({"faults": [{"type": "failure", "targets": ["gyro"], "start_s": 5}]})
    scenarios = [template.sample(3)]
    f = MEKF(DESIGN, Mission.from_scenarios(scenarios))
    with Simulation(scenarios, workers=0) as sim:
        for k in range(500):
            e = f(sim.step())
            if k == 200:
                before = e.covariance.diagonal(dim1=-2, dim2=-1).sum()
    assert e.covariance.diagonal(dim1=-2, dim2=-1).sum() > before


# ---------------------------------------------------------------- star tracker

CAMERA = (
    ScenarioTemplate({"include": ["preset:train_3u", "preset:camera_mock"]})
    .sample(0)
    .spacecraft.sensors["camera"]
    .model_copy(update={"bodies": False})
)


def sky(q, camera=CAMERA, seed=0):
    n, zero = len(q), torch.zeros(len(q), 3, dtype=torch.float64)
    far = zero + torch.tensor([1.5e11, 0, 0]).double()
    scene = Scene(
        camera=torch.zeros(n, dtype=torch.long),
        q_SN=q[:, None],
        span=torch.ones(n, dtype=torch.float64),
        years=torch.full((n,), 35.0, dtype=torch.float64),
        position=zero + torch.tensor([6.9e6, 0, 0]).double(),
        velocity=zero + torch.tensor([0, 3e4, 0]).double(),
        sun=far,
        moon=-far / 400,
        pole=zero + torch.tensor([0, 0, 1.0]).double(),
        illumination=torch.zeros(n, dtype=torch.float64),
    )
    return Renderer([camera], [0], "cpu").render(scene, torch.Generator().manual_seed(seed)), scene


def test_star_tracker_solves_the_whole_sky_without_a_guess():
    q, _ = attitudes(48, 7)
    image, scene = sky(q)
    fix = CatalogTracker([CAMERA])(image, scene.years, scene.velocity)
    error = F.error_angle(fix.q_SN, q) * 206265
    assert fix.valid.double().mean() > 0.95
    # Most of the error is the calibration, which is 0.1 px (14 arcsec) out of date.
    assert error[fix.valid].median() < 25 and error[fix.valid].max() < 300
    exact = CAMERA.model_copy(update={"calibration_error_px": 0.0})
    fix = CatalogTracker([exact])(image, scene.years, scene.velocity)
    assert (F.error_angle(fix.q_SN, q) * 206265)[fix.valid].median() < 10
    # Aberration is as large as the error that would remain if it were ignored.
    still = CatalogTracker([CAMERA])(image, scene.years)
    assert (F.error_angle(still.q_SN, q) * 206265)[still.valid].median() > 12


def test_star_tracker_survives_clutter_and_refuses_nonsense():
    q, _ = attitudes(24, 8)
    messy = CAMERA.model_copy(
        update={"false_stars": 6.0, "missing_star_fraction": 0.15, "hot_pixel_fraction": 1e-3}
    )
    image, scene = sky(q, messy)
    fix = CatalogTracker([messy])(image, scene.years, scene.velocity)
    error = F.error_angle(fix.q_SN, q) * 206265
    assert fix.valid.double().mean() > 0.8 and error[fix.valid].max() < 300
    tracker, years = CatalogTracker([CAMERA]), torch.full((8,), 35.0)
    g = torch.Generator().manual_seed(0)
    noise = torch.randint(0, 4096, (8, 512, 512), generator=g).to(torch.uint16)
    assert not tracker(noise, years).valid.any()
    assert not tracker(torch.zeros_like(noise), years).valid.any()
    dots = torch.full((8, 512, 512), 64.0)
    for k in range(8):  # random dots shaped like stars, which are no constellation
        for _ in range(25):
            r, c = (int(x) for x in torch.randint(10, 500, (2,), generator=g))
            y, x = torch.meshgrid(torch.arange(-4, 5), torch.arange(-4, 5), indexing="ij")
            dots[k, r - 4 : r + 5, c - 4 : c + 5] += 900 * torch.exp(-(x * x + y * y) / 1.6)
    assert not tracker(dots.round().to(torch.uint16), years).valid.any()


# ---------------------------------------------------------------- control


@pytest.mark.parametrize("what", ["sun", "nadir", "inertial"])
def test_targets_give_the_shortest_turn(what):
    q, g = attitudes(200, 2)
    r = F.normalize(torch.randn(200, 3, generator=g).double()) * 6.9e6
    v = F.normalize(F.cross(r, torch.randn(200, 3, generator=g).double())) * 7600
    s = F.normalize(torch.randn(200, 3, generator=g).double())
    ref = References(r, v, s, s * 3e-5, v)
    goal, _ = attitudes(200, 3)
    e = Estimate(q, torch.zeros(200, 3).double(), torch.ones(200, dtype=torch.bool))
    turn, _ = Target(what, wanted=goal).error(e, ref)
    done = F.mul(q, F.from_rotvec(turn))
    if what == "inertial":
        assert F.error_angle(done, goal).max() < 1e-9
    else:
        seen = F.rotate(done, ref.sun if what == "sun" else ref.nadir)
        assert (seen - torch.tensor([0, 0, 1.0]).double()).abs().max() < 1e-9
    assert turn.norm(dim=-1).max() <= math.pi + 1e-9


def test_wheels_deliver_the_torque_asked_for():
    control = Pointing(DESIGN, Target("sun"))
    q, _ = attitudes(5)
    ref = References(*(torch.ones(5, 3).double() * k for k in (6.9e6, 7e3, 0.577, 2e-5, 3e4)))
    e = Estimate(q, torch.zeros(5, 3).double(), torch.ones(5, dtype=torch.bool))
    wanted = control(e, ref)[:, 3:]
    asked = control.torque(e, ref)
    given = -wanted @ control.wheel_axes
    # Same direction, and only smaller where a wheel is at its limit.
    assert (F.dot(F.normalize(given), F.normalize(asked)) > 0.9).all()
    assert wanted.abs().max() <= DESIGN.wheel_torque * (1 + 1e-9)
    # Without an attitude the target means nothing: every craft makes the same search turn, with
    # its coils off.
    lost = control(e._replace(valid=~e.valid), ref)
    assert (lost[:, :3] == 0).all() and torch.allclose(lost[:, 3:], lost[:1, 3:].expand(5, -1))


def test_on_off_coils_average_to_what_was_asked():
    lg = Design.from_template(ScenarioTemplate({"include": "preset:train_lg", "faults": []}))
    control = Pointing(lg, Target("sun"))
    control.owed = torch.zeros(1, 3).double()
    wanted = torch.tensor([[0.05, -0.02, 0.0]]).double()
    given = torch.stack([control._drive(wanted) for _ in range(400)])
    assert set(given.abs().unique().tolist()) == {0.0, lg.coil_limit}
    assert given.mean(0)[0].tolist() == pytest.approx([0.05, -0.02, 0], abs=1e-3)


@pytest.mark.slow
def test_autopilot_points_at_the_sun_from_its_own_estimate():
    near = CLEAN.override({"attitude": {"omega_rad_s": [0.004, 0, -0.003]}})
    scenarios = [near.sample(i) for i in (0, 1, 4)]  # those that start nearest the Sun
    pilot = Autopilot(
        MEKF(DESIGN, Mission.from_scenarios(scenarios)), Pointing(DESIGN, Target("sun"))
    )
    with Simulation(scenarios, workers=0) as sim:
        for _ in range(round(150 / sim.dt)):
            sim.step(pilot(sim.observation))
        truth = sim.truth[-1]
    seen = F.normalize(F.rotate(truth.q_BN, truth.sun_offset_N))
    assert torch.rad2deg(torch.acos(seen[:, 2])).max() < 2


def test_a_reading_that_never_came_starts_nothing():
    nothing = Reading(
        torch.zeros(1, 3).double(),
        torch.full((1,), -torch.inf).double(),
        torch.full((1,), torch.inf).double(),
        torch.zeros(1, dtype=torch.bool),
    )
    readings = {n: nothing for n in DESIGN.sensors}
    readings["css"] = nothing._replace(value=torch.zeros(1, 6).double())
    readings["gnss"] = nothing._replace(value=torch.zeros(1, 7).double())
    readings["star_tracker"] = nothing._replace(value=torch.zeros(1, 4).double())
    f = MEKF(DESIGN, Mission.from_scenarios([CLEAN.sample(0)]))
    e = f(Observation(torch.zeros(1).double(), readings))
    assert not e.valid.any() and e.q_BN.isfinite().all()
