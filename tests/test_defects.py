"""Defects of star cameras: each does what it says, and none is there unless asked for."""

import math

import pytest
import torch

from satgym import frames as F
from satgym.evaluation.bench import sky_images
from satgym.optics import defects

SWITCHES = {
    "corner_blur_px": 4,
    "halo_fraction": 0.4,
    "dust": 6,
    "sun_streaks": 3,
    "readout_s": 0.1,
    "blooming": 1,
    "smear": 0.01,
    "charge_trail": 0.3,
    "afterimage": 0.2,
    "bad_columns": 8,
    "band_noise_e": 30,
    "corner_glow_e_s": 5000,
    "satellite_trails": 4,
    "flakes": 4,
}

SMALL = {"resolution": [256, 256]}


def pictures(settings, count=16):
    stream = sky_images({"rate_deg_s": 2, "full_well_e": 6000} | settings, count, first=4_000_000)
    model = next(stream)
    image, scene = next(stream)
    return model.renderer, image, scene


@pytest.fixture(scope="module")
def plain():
    return pictures(SMALL)


@pytest.mark.parametrize("name", SWITCHES)
def test_each_defect_changes_the_image_and_repeats(name, plain):
    a, b = (pictures(SMALL | {name: SWITCHES[name]})[1] for _ in range(2))
    assert torch.equal(a, b)
    assert not torch.equal(a, plain[1])


def test_turning_images_are_smeared_over_the_whole_exposure():
    stream = sky_images({"rate_deg_s": 11} | SMALL, 32, first=4_000_000)
    exposure = next(stream).configs[0].exposure_s
    want = math.radians(11) * exposure
    for _, scene in stream:  # the first batch and a later one
        assert torch.allclose(scene.turn, torch.full_like(scene.turn, want), rtol=0.02)


def test_blooming_keeps_charge_and_fills_the_column():
    charge = torch.zeros(1, 40, 3)
    charge[0, 20, 1] = 950.0
    full, share = torch.full((1, 1, 1), 100.0), torch.ones(1, 1, 1)
    out = defects.bloom(charge, full, share)
    assert out.sum().item() == pytest.approx(950, abs=1)
    assert out[..., [0, 2]].sum() == 0 and out.max() <= 100
    lit = out[0, :, 1].nonzero()[:, 0]
    assert len(lit) > 9 and lit.min() < 20 < lit.max()
    half = defects.bloom(charge, full, 0.5 * share)
    assert half.sum().item() == pytest.approx(100 + 425, abs=1)


def test_charge_trails_follow_the_star_and_lose_nothing():
    charge = torch.zeros(1, 64, 2)
    charge[0, 40, 0] = 1000.0
    out = defects.trail(charge, torch.full((1, 1, 1), 0.2))
    assert out.sum().item() == pytest.approx(1000, abs=0.1)
    assert out[0, 40, 0] == pytest.approx(1000 * (1 - 0.2 * 41 / 64), abs=0.1)
    assert out[0, 41, 0] > out[0, 42, 0] > 0 and out[0, :40].sum() == 0


def test_halo_and_comets_keep_the_light_and_its_centre():
    image = torch.zeros(2, 96, 96)
    image[:, 48, 40] = 1000.0
    out = defects.halo(image, torch.tensor([0.3, 0.0]), torch.tensor([10.0, 10.0]))
    assert out[0].sum().item() == pytest.approx(1000, rel=0.02)
    assert out[0, 48, 40] == pytest.approx(700, rel=0.02) and torch.equal(out[1], image[1])
    pixel, light = torch.tensor([[400.0, 300.0]]).double(), torch.tensor([10.0]).double()
    center, blur = torch.tensor([[256.0, 256.0]]).double(), torch.tensor([5.0]).double()
    p, e = defects.comet(pixel, light, center, blur, 362.0)
    assert torch.allclose((p * e[:, None]).sum(0) / e.sum(), pixel[0])
    assert e.sum().item() == pytest.approx(10) and (p[-1] - p[0]).norm() > 0.5


def test_rolling_shutter_moves_rows_by_the_turn_since_the_middle():
    """The first and last rows see the sky half a readout before and after the middle one."""
    still = pictures({"readout_s": 0.0, "calibration_error_px": 0})
    moving = pictures({"readout_s": 0.08, "calibration_error_px": 0})
    (fa, pa, _, sa), (fb, pb, _, sb) = (r.spots(s) for r, _, s in (still, moving))
    focal, seen = still[0].lens.focal[0].item(), 0
    for i in range(4):
        a = {int(s): p for f, p, s in zip(fa, pa, sa, strict=True) if f == i and s >= 0}
        for f, p, s in zip(fb, pb, sb, strict=True):
            if f != i or int(s) not in a:
                continue
            late = abs(p[1].item() / 511 - 0.5) * 0.08
            most = 1.25 * math.radians(2) * late * focal  # px, and more if the view rolls
            assert (p - a[int(s)]).norm() < 1.5 * most + 0.05
            seen += 1
    assert seen > 100
    assert F.error_angle(still[2].middle, moving[2].middle).max() < 1e-9


def test_labels_match_the_stars_of_a_bad_camera():
    """The training labels must point at the light, also with a rolling shutter and comets."""
    renderer, _, scene = pictures(
        {"readout_s": 0.1, "corner_blur_px": 3, "dust": 0, "false_stars": 0, "bodies": False}
    )
    light = renderer._stars(scene)
    frame, pixel, electrons, _ = renderer.spots(scene)
    inside = ((pixel > 12) & (pixel < 499)).all(-1) & (electrons > electrons.quantile(0.9))
    off = []
    for f, p in zip(frame[inside].tolist(), pixel[inside], strict=True):
        x, y = p.round().long().tolist()
        patch = light[f, y - 6 : y + 7, x - 6 : x + 7].double()
        at = torch.arange(-6, 7).double()
        total = patch.sum()
        center = torch.stack([(patch.sum(0) * at).sum(), (patch.sum(1) * at).sum()]) / total
        off.append((center + p.round() - p).norm().item())
    assert torch.tensor(off).median() < 0.4
