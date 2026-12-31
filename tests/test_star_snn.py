"""The spiking star tracker: its neurons, its images, and its copy for the AKD1500."""

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
import torch

from satgym import frames as F
from satgym.algorithms.library import models_dir
from satgym.algorithms.neural.spiking_tracker import SpikingStarNet, StarImages, to_bytes
from satgym.algorithms.neural.tracker import NeuralTracker
from satgym.algorithms.neural.training import load_tracker, save_model

SCRIPT = Path(__file__).parents[1] / "deploy" / "akd1500.py"
SMALL = ((4, 5, 2, False), (8, 3, 2, True), (8, 3, 1, False), (4, 1, 1, False))


def small(most=15) -> tuple[SpikingStarNet, torch.Tensor]:
    """An untrained network with settled thresholds, and random stars."""
    torch.manual_seed(0)
    net = SpikingStarNet(64.0, 32, SMALL, (32,), most, guesses=3)
    x = 255 * (torch.rand(8, 1, 32, 32) > 0.9) * torch.rand(8, 1, 32, 32)
    x = x.round()
    for _ in range(200):
        net.solve(x)
    return net.eval(), x


@pytest.mark.parametrize("most", [15, 3, 1])
def test_neurons_only_integrate_and_fire(most):
    """Spike by spike: add up the input, fire above the threshold, subtract, and never leak."""
    net, x = small(most)
    net.solve(x)
    spikes = x
    for layer, fired in zip(net.layers, net.fired, strict=True):
        first, step = (t.view(-1, 1, 1) for t in layer.thresholds())
        potential = layer.potential(spikes).double() - first + step  # starting charge included
        count = torch.zeros_like(potential)
        for _ in range(most):
            fire = potential > step
            count += fire
            potential -= step * fire
        assert torch.equal(count.float(), fired)
        assert 0 < fired.mean() < most
        spikes = fired


def test_all_numbers_fit_the_chip():
    net, x = small()
    net.solve(x)
    assert torch.equal(net.potential, net.potential.round())
    for k, layer in enumerate(net.layers):
        chip = layer.chip()
        assert chip["weights"].abs().max() <= (127 if k == 0 else 7)
        assert torch.equal(8 * chip["act_step"], (8 * chip["act_step"]).round())
        assert chip["act_step"].min() > 0


def test_made_up_images_look_like_rendered_ones():
    from test_algorithms import CAMERA, sky

    camera = CAMERA.model_copy(update={"principal_offset_px": [0.0, 0.0]})
    torch.manual_seed(3)
    made, q = StarImages([camera], "cpu", 128).batch(12, extra=0.0, wear=0.0)
    seen = to_bytes(sky(q.double(), camera)[0], 64.0, 128)
    assert made.shape == seen.shape and seen.min() >= 0 and seen.max() <= 255
    bright = made > 60
    assert bright.sum() > 60
    assert (seen[bright] - made[bright]).abs().median() < 6
    assert 0.6 < (seen > 30).sum() / (made > 30).sum() < 1.6


def test_only_starlight_is_left():
    """Stripes, hot and blinking pixels and a bright background go away, and stars stay."""
    from test_algorithms import CAMERA, sky

    q = StarImages([CAMERA], "cpu").batch(4)[1].double()
    new = to_bytes(sky(q, CAMERA)[0], 64.0, 128) > 120
    worn = {"read_noise_e": 40, "column_noise_e": 30, "row_noise_e": 5, "hot_pixel_fraction": 0.02}
    worn |= {"blinking_pixel_fraction": 0.01, "sky_mag_arcsec2": 18.0}
    dark = sky(q, CAMERA.model_copy(update=worn | {"stars": False}))[0]
    assert (to_bytes(dark, 64.0, 128) > 0).float().mean() < 0.01
    seen = to_bytes(sky(q, CAMERA.model_copy(update=worn))[0], 64.0, 128)
    assert (seen[new] > 30).float().mean() > 0.8


def test_save_and_load(tmp_path):
    net, x = small()
    save_model(tmp_path / "x.pt", net)
    again = load_tracker(tmp_path / "x.pt")
    assert isinstance(again, SpikingStarNet)
    assert torch.equal(again.solve(x)[0], net.solve(x)[0])


def test_shipped_network_knows_the_sky():
    from test_algorithms import CAMERA, sky

    camera = CAMERA.model_copy(update={"principal_offset_px": [0.0, 0.0]})
    torch.manual_seed(5)
    _, q = StarImages([camera], "cpu").batch(32)
    net = load_tracker(models_dir() / "star_snn.pt")
    fix = NeuralTracker(net)(sky(q.double(), camera)[0])
    error = torch.rad2deg(F.error_angle(fix.q_SN, q.double()))
    assert error.median() < 30  # about 16 on many images; a random guess is off by 130 degrees


@pytest.mark.skipif(not importlib.util.find_spec("akida"), reason="needs akida")
@pytest.mark.parametrize("most", [15, 1])
def test_chip_gives_the_same_spikes(most, tmp_path):
    net, x = small(most)
    net.save_for_chip(tmp_path / "x.npz", x)
    done = subprocess.run(
        [sys.executable, SCRIPT, "build", tmp_path / "x.npz"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    report = json.loads(done.stdout)
    assert report["passes"] == 1
    assert report["numbers_equal"] == sum(f.numel() for f in net.fired) + net.potential.numel()
    assert (tmp_path / "x.fbz").stat().st_size > 1000


@pytest.mark.skipif(not importlib.util.find_spec("akida"), reason="needs akida")
def test_flight_code_gives_the_same_attitude(tmp_path):
    """Raw image to attitude in the script, without a chip, against PyTorch."""
    from PIL import Image

    net, _ = small()
    raw = (64 + 3 * np.random.default_rng(0).random((64, 64))).astype(np.uint16)
    raw[10:50:7, 5:60:9] += 900
    Image.fromarray(raw).save(tmp_path / "sky.png")
    image = torch.from_numpy(raw.astype(np.int32))[None]
    net.save_for_chip(tmp_path / "x.npz", net.prepare(image))
    done = subprocess.run(
        [sys.executable, SCRIPT, "run", tmp_path / "x.npz", tmp_path / "sky.png", "--simulate"],
        capture_output=True,
        check=False,
        text=True,
    )
    assert done.returncode == 0, done.stderr
    rows = done.stdout.replace("[", " ").replace("]", " ").splitlines()[-3:]
    got = torch.tensor([[float(v) for v in row.split()] for row in rows], dtype=torch.float64)
    want = F.to_dcm(NeuralTracker(net)(image).q_SN)[0]
    assert torch.allclose(got, want, atol=2e-4)


def test_stars_of_turning_craft_are_fainter_and_misplaced():
    from satgym.algorithms.neural.star_namer import StarSpots
    from test_algorithms import CAMERA

    def skies(moving):
        torch.manual_seed(0)
        made = StarSpots(CAMERA, 2048, lenses=32, device="cpu", moving=moving)
        _, light, found, name, _ = made.batch(256)
        return light[found & (name < 2048)]

    still, turning = skies(False), skies(True)
    assert turning.median() < 0.85 * still.median()
