"""The spiking star picker, the spiking star namer, and the attitude from the names."""

import dataclasses
import importlib.util
import math
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import torch

from satgym import frames as F
from satgym.algorithms.design import Design, Mission
from satgym.algorithms.determination import MEKF
from satgym.algorithms.determination.star_tracker import (
    CatalogTracker,
    Fallback,
    Spots,
    StarFix,
    calibration,
)
from satgym.algorithms.library import has_spiking_tracker, models_dir
from satgym.algorithms.neural.star_namer import NamedStars, StarNamer, StarSpots
from satgym.algorithms.neural.star_picker import PickedSpots, StarPicker, picker_loss
from satgym.algorithms.neural.star_training import (
    load_namer,
    load_picker,
    save_namer,
    spiking_star_tracker,
    use_usual_finder_too,
)
from satgym.config import ScenarioTemplate
from satgym.evaluation.bench import CAMERA, sky_images
from satgym.simulation import Simulation

TINY = {"side": 64, "shape": ((4, 5, 2), (8, 3, 2), (8, 1, 1))}
shipped = pytest.mark.skipif(not has_spiking_tracker(), reason="no trained weights")


@pytest.fixture(scope="module")
def made_up():
    camera = ScenarioTemplate({"include": ["preset:train_3u", "preset:camera_mock"]})
    camera = camera.sample(0).spacecraft.sensors["camera"]
    torch.manual_seed(0)
    return camera, StarSpots(camera, 8192, lenses=16, device="cpu")


def perfect(names, found, count=8192):
    """Scores of a network that knows every name."""
    return 20 * torch.nn.functional.one_hot(names[found], count + 1).float()


def solve(camera, spots, scores, *how):
    seen, light, found, _, q = spots
    years = torch.full((len(q),), 35.6)
    focal = torch.full((len(q),), camera.focal_px).double()
    still = torch.zeros(len(q), 3).double()
    fix = NamedStars(8192, camera.band_nm, "cpu", *how).solve(
        Spots(seen[..., :2], light, found), seen, scores, years, still, focal
    )
    return fix, torch.rad2deg(F.error_angle(fix.q_SN, q))


def test_right_names_give_the_attitude(made_up):
    camera, spots = made_up
    batch = spots.batch(64)
    fix, error = solve(camera, batch, perfect(batch[3], batch[2]))
    many = ((batch[3] < 8192) & batch[2]).sum(1) >= 6
    assert many.sum() > 30
    assert fix.valid[many].double().mean() > 0.97
    # Lenses here are wrong by up to several pixels, and a few stars close together show roll badly.
    assert error[fix.valid].quantile(0.95) < 0.5 and error[fix.valid].max() < 3


def test_random_names_give_no_answer(made_up):
    camera, spots = made_up
    batch = spots.batch(64)
    names = torch.randint(0, 8192, batch[3].shape)
    fix, _ = solve(camera, batch, perfect(names, batch[2]))
    assert not fix.valid.any()


def test_half_the_names_wrong(made_up):
    camera, spots = made_up
    batch = spots.batch(64)
    wrong = torch.rand(batch[3].shape) < 0.5
    names = torch.where(wrong, torch.randint(0, 8192, batch[3].shape), batch[3])
    fix, error = solve(camera, batch, perfect(names, batch[2]))
    many = ((batch[3] < 8192) & batch[2] & ~wrong).sum(1) >= 6
    assert fix.valid[many].double().mean() > 0.95
    assert error[fix.valid].quantile(0.95) < 0.5 and error[fix.valid].max() < 3


def test_three_right_names_are_enough_with_the_catalogue(made_up):
    """Several attitudes are tried, and the spots without a right name decide which one is true."""
    camera, spots = made_up
    torch.manual_seed(3)
    batch = spots.batch(48, 0.3)
    _, _, found, names, _ = batch
    real = found & (names < 8192)
    right = real & (real.cumsum(1) <= 3)
    wrong = torch.randint(0, 8192, names.shape)
    scores = perfect(torch.where(right, names, wrong), found)
    fix, error = solve(camera, batch, scores, 8, 96, 8)
    before, _ = solve(camera, batch, scores)
    many = real.sum(1) >= 12
    share, old = (x.valid[many].double().mean() for x in (fix, before))
    assert share > 0.7 and old < 0.3, (share, old)
    assert error[fix.valid].max() < 1
    # And without any right name there is no answer.
    fix, _ = solve(camera, batch, perfect(wrong, found), 8, 96, 8)
    assert not fix.valid.any()


def test_names_do_not_depend_on_order_or_roll(made_up):
    _, spots = made_up
    torch.manual_seed(1)
    net = StarNamer(names=50, width=32, lanes=8, depth=2)
    seen, light, found, _, _ = spots.batch(4)
    net.train()
    for _ in range(3):
        net(seen, light, found)
    net.eval()
    full = torch.zeros(4, 48, 51)
    full[found] = net(seen, light, found)
    turn = F.from_rotvec(torch.tensor([0.0, 0.0, 1.0]).double())
    order = torch.randperm(48)
    other = torch.zeros(4, 48, 51)
    other[found[:, order]] = net(
        F.rotate(turn.expand(4, 48, 4), seen)[:, order], light[:, order], found[:, order]
    )
    assert torch.allclose(other, full[:, order], atol=0.2)
    assert all(f.max() <= 15 and (f == f.round()).all() for f in net.fired)


def test_packed_weights_change_no_spike(tmp_path, made_up):
    _, spots = made_up
    net = StarNamer(names=50, width=32, lanes=8, depth=2)
    seen, light, found, _, _ = spots.batch(4)
    net(seen, light, found)
    net.eval()
    save_namer(tmp_path / "n.pt", net)
    again = load_namer(tmp_path / "n.pt")
    scores = again(seen, light, found)
    want = net(seen, light, found)
    assert all(torch.equal(a, b) for a, b in zip(net.fired, again.fired, strict=True))
    assert torch.allclose(scores, want, atol=0.05)


class Knows:
    """A star tracker that solves the images it is told to, and gives its own number as the
    attitude. Each image holds its index."""

    device, lens = "cpu", SimpleNamespace(n=1)

    def __init__(self, solves, number):
        self.solves, self.number, self.asked = torch.tensor(solves), number, []

    def __call__(self, images, years, motion=None, camera=None):
        index = images[:, 0].long()
        self.asked += index.tolist()
        n = len(index)
        q = torch.full((n, 4), float(self.number))
        return StarFix(q, q[:, :3], self.solves[index], torch.full((n,), self.number))


def test_the_second_tracker_sees_only_what_the_first_could_not_solve():
    first = Knows([True, False, True, False], 1)
    second = Knows([True, True, True, False], 2)
    fix = Fallback(first, second)(torch.arange(4.0)[:, None], torch.zeros(4))
    assert second.asked == [1, 3]
    assert fix.valid.tolist() == [True, True, True, False]
    assert fix.matched.tolist() == [1, 2, 1, 1] and fix.q_SN[:, 0].tolist() == [1, 2, 1, 1]


@shipped
def test_a_marked_namer_brings_the_usual_finder_for_fast_turns(tmp_path):
    for name in ("star_picker.pt", "star_namer.pt"):
        shutil.copy(models_dir() / "one_chip" / name, tmp_path)
    stream = sky_images(CAMERA["nominal"] | {"rate_deg_s": 8}, 32, first=3_000_000)
    cameras = next(stream).configs
    images = list(stream)
    solved = {}
    for marked in (False, True):
        if marked:
            use_usual_finder_too(tmp_path / "star_namer.pt")
        track = spiking_star_tracker(tmp_path, cameras)
        assert isinstance(track, Fallback) == marked
        solved[marked] = 0
        for image, scene in images:
            fix = track(image, scene.years, scene.velocity, scene.camera)
            error = torch.rad2deg(F.error_angle(fix.q_SN, scene.middle))
            assert (error[fix.valid] < 1).all()
            solved[marked] += int(fix.valid.sum())
    assert solved[True] > 1.5 * solved[False]


def test_picker_learns_from_the_right_pixels():
    net = StarPicker(64.0, **TINY)
    image = (64 + 2 * torch.randn(2, 128, 128)).round().clamp(0)
    score, _, noise = net(image)
    assert score.shape == image.shape
    frame, pixel = torch.tensor([0, 1]), torch.tensor([[40.2, 90.1], [100.0, 7.0]]).double()
    spots = (frame, pixel, torch.tensor([9e4, 9e4]), torch.tensor([3, -1]))
    gain = blur = torch.ones(2)
    right = torch.full_like(score, -6.0)
    right[0, 90, 40] = right[1, 7, 100] = 6.0
    swapped = torch.full_like(score, -6.0)
    swapped[0, 40, 90] = swapped[1, 100, 7] = 6.0
    good, bad = (picker_loss(s, noise, spots, gain, blur) for s in (right, swapped))
    assert good + 4 < bad


def test_tiles_join_in_order():
    net = StarPicker(64.0, **TINY)
    image = torch.arange(128 * 128).view(1, 128, 128).float()
    tiles = image.unfold(1, 64, 64).unfold(2, 64, 64).flatten(0, 2)
    assert torch.equal(net.join(tiles, 128, 128), image)


def test_loosened_catalogue_forgives_the_lens():
    stream = sky_images({"calibration_error_px": 0.5}, 32)
    cameras = next(stream).configs
    solved = {1: 0, 2: 0}
    for image, scene in stream:
        for k in solved:
            fix = CatalogTracker(cameras, tolerance=k)(
                image, scene.years, scene.velocity, scene.camera
            )
            right = F.error_angle(fix.q_SN, scene.middle) < math.radians(0.5)
            assert right[fix.valid].all()
            solved[k] += int(fix.valid.sum())
    assert solved[2] > solved[1]


def test_calibration_can_be_wrong_in_a_chosen_way(made_up):
    camera = made_up[0].model_copy(update={"calibration_error_px": 1.0})
    moved = calibration(camera, np.array([1.0, 0, 0, 0]))
    assert moved.principal_offset_px[0] == camera.principal_offset_px[0] + 1
    assert calibration(camera) == calibration(camera) != moved


@shipped
@pytest.mark.parametrize("level", ["nominal", "severe"])
def test_shipped_networks_solve_new_skies(level):
    device = "cuda" if torch.cuda.is_available() else "cpu"
    stream = sky_images(CAMERA[level], 48, device, first=3_000_000)
    model = next(stream)
    track = spiking_star_tracker(models_dir(), model.configs, device)
    right = clear = 0
    for image, scene in stream:
        fix = track(image, scene.years, scene.velocity, scene.camera)
        error = torch.rad2deg(F.error_angle(fix.q_SN, scene.middle))
        assert (error[fix.valid] < 1).all()
        open_sky = model.renderer.hidden_share(scene) < 0.01
        right += int((fix.valid & open_sky).sum())
        clear += int(open_sky.sum())
    # A few of the open skies are flooded with sunlight, where nothing can be seen.
    assert right / clear > 0.75


@shipped
def test_gyro_and_star_camera_are_enough():
    tree = {"include": ["preset:train_3u", "preset:camera_mock"], "faults": []}
    template = ScenarioTemplate(tree)
    crew = [template.sample(2_050_000 + i) for i in range(4)]
    design, mission = Design.from_template(template), Mission.from_scenarios(crew)
    keep = ("gyroscope", "star_camera")
    sensors = {k: s for k, s in design.sensors.items() if s.type in keep}
    design = dataclasses.replace(design, sensors=sensors)
    trackers = {k: spiking_star_tracker(models_dir(), c) for k, c in mission.cameras.items()}
    estimate = MEKF(design, mission, trackers=trackers)
    with Simulation(crew, workers=0) as sim:
        for _ in range(50):
            e = estimate(sim.step())
        error = torch.rad2deg(F.error_angle(e.q_BN, sim.truth.q_BN[-1]))
    assert e.valid.any() and error[e.valid].max() < 0.3


@shipped
@pytest.mark.skipif(not importlib.util.find_spec("akida"), reason="needs akida")
def test_chip_picks_the_same_stars(tmp_path):
    net = load_picker(models_dir() / "star_picker.pt")
    stream = sky_images("severe", 16)
    camera = next(stream).configs[0]
    image, _ = next(stream)
    tiles = net.prepare(image[:2])[0]
    net.save_for_chip(tmp_path / "star_picker.npz", tiles)
    script = Path(__file__).parents[1] / "deploy" / "akd1500.py"
    done = subprocess.run(
        [sys.executable, script, "build", tmp_path / "star_picker.npz"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    assert '"passes": 1' in done.stdout
    assert PickedSpots(net, camera)(image[:2]).found.any()
