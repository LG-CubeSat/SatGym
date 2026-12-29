import math

import numpy as np
import pytest
import torch
from PIL import Image
from pydantic import ValidationError
from typer.testing import CliRunner

from cubesat_adcs import frames as F
from cubesat_adcs.cli import app
from cubesat_adcs.config.schema import StarCamera
from cubesat_adcs.optics.geometry import Lens
from cubesat_adcs.optics.renderer import scatter
from cubesat_adcs.sensors import SensorBank
from cubesat_adcs.simulation import Simulation
from cubesat_adcs.truth import Truth

NO_NOISE = {
    "shot_noise": False,
    "read_noise_e": 0,
    "radiation_hits_cm2_s": 0,
}
# Only stars on a black background.
CLEAN = NO_NOISE | {
    "dark_current_e_s": 0,
    "prnu": 0,
    "hot_pixel_fraction": 0,
    "dead_pixel_fraction": 0,
    "sky_mag_arcsec2": None,
    "vignetting": 0,
    "bodies": False,
    "stray_light": {"at_30_deg": 0, "floor": 0},
}


def crew(make, n=1, rate=(0.0, 0.0, 0.0), changes=None, **camera):
    sensor = {"type": "star_camera", "resolution": [256, 256], "mounting": {"boresight": [0, 0, 1]}}
    tree = {
        "spacecraft": {"sensors": {"s": sensor | camera}},
        "attitude": {"omega_rad_s": list(rate)},
    } | (changes or {})
    return [make(tree, quiet=True, seed=i) for i in range(n)]


def record(scenarios, seconds):
    with Simulation(scenarios, workers=0) as sim:
        sim.sensors.sensors.clear()  # truth only
        return sim.run(seconds=seconds, log_hz=1e6)


def scene_at(scenarios, seconds=0.3, device="cpu"):
    """The camera and the exposure that ends at ``seconds``."""
    truth = record(scenarios, seconds)
    camera = SensorBank(scenarios, device).sensors["s"]
    rows = Truth(truth.data[-camera.history - 1 :].transpose(0, 1).to(device), truth.layout)
    return camera, camera.scene(rows, torch.arange(len(scenarios), device=device))


def test_lens_distortion_round_trip():
    configs = [
        StarCamera(type="star_camera", distortion=d, principal_offset_px=o)
        for d, o in (([-0.1, 0.05, 1e-3, -2e-3], [3, -4]), ([0.0] * 4, [0, 0]))
    ]
    lens = Lens(configs)
    pixel = torch.rand(2, 500, 2, dtype=torch.float64) * 511
    camera = torch.tensor([0, 1])[:, None].expand(2, 500)
    back = lens.project(lens.unproject(pixel, camera), camera)
    assert (back - pixel).abs().max() < 1e-6
    middle = lens.project(torch.tensor([0.0, 0, 1], dtype=torch.float64), torch.tensor(1))
    assert middle.tolist() == [255.5, 255.5]
    # The array of rays agrees with single directions.
    rays = lens.rays(torch.tensor([0, 1]))
    one = lens.unproject(torch.tensor([30.0, 40.0], dtype=torch.float64), torch.tensor(0))
    assert torch.allclose(rays[0, 40, 30].double(), one, atol=1e-6)


def test_a_star_image_keeps_its_light_and_position(make):
    camera, scene = scene_at(crew(make, **CLEAN))
    r = camera.renderer
    total = torch.zeros(256 * 256, dtype=torch.int32)
    x, y, e = (torch.tensor([v], dtype=torch.float64) for v in (100.3, 60.8, 50000.0))
    r._splat(total, scene.camera, torch.tensor([0]), x, y, e)
    image = total.view(256, 256).double() / 128
    assert image.sum() == pytest.approx(5e4, rel=1e-3)
    along = torch.arange(256.0).double()
    assert (image.sum(0) @ along / image.sum()).item() == pytest.approx(100.3, abs=2e-3)
    assert (image.sum(1) @ along / image.sum()).item() == pytest.approx(60.8, abs=2e-3)


def test_motion_smears_a_star_over_the_right_length_without_changing_its_light(make):
    rate = 0.05  # rad/s about the camera's x axis, so stars move along rows
    still = scene_at(crew(make, exposure_s=0.2, **CLEAN))
    moving = scene_at(crew(make, rate=(rate, 0, 0), exposure_s=0.2, **CLEAN))
    camera, scene = moving
    assert scene.turn.item() == pytest.approx(rate * 0.2, rel=1e-6)
    a, b = (c.renderer._star_images(s) for c, s in (still, moving))
    assert len(b[0]) > 5 * len(a[0])
    # The trail of the brightest star that stays inside the frame.
    f = camera.renderer.lens.focal[0].item()
    frame, star, u = camera.renderer.visible_stars(scene)
    ends = [
        camera.renderer.lens.project(
            F.rotate(scene.attitude(frame, torch.full_like(u[:, 0], s)), u), frame
        )
        for s in (0.0, 1.0)
    ]
    inside = [((p > 20) & (p < 235)).all(-1) for p in ends]
    k = int((inside[0] & inside[1]).nonzero()[0, 0])
    p, q = ends[0][k], ends[1][k]
    assert (q - p).norm().item() == pytest.approx(rate * 0.2 * f, rel=0.03)
    image = camera.renderer.light(scene)[0].double()
    x0, x1 = sorted((round(p[0].item()), round(q[0].item())))
    y0, y1 = sorted((round(p[1].item()), round(q[1].item())))
    near = image[y0 - 5 : y1 + 6, x0 - 5 : x1 + 6].sum()
    expected = camera.renderer.star_flux[star[k]] * camera.renderer.collect[0]
    assert near > 0.95 * expected


def test_frames_match_the_attitude_at_their_timestamp(make):
    """End to end: a turning craft, a live camera, and centroids against truth."""
    scenarios = crew(make, rate=(0.01, 0.02, 0.005), latency_s=0.03, **CLEAN)
    dt = 1 / scenarios[0].timing.dynamics_hz
    rows = []
    with Simulation(scenarios, workers=0) as sim:
        assert not sim.observation["s"].valid
        rows.append(sim.truth.data)
        for _ in range(round(0.5 / sim.dt)):
            r = sim.step()["s"]
            rows.append(sim.truth.data)
        renderer = sim.sensors.sensors["s"].renderer
        layout = sim.pool.layout
    # Exposures end at 0.2 and 0.4 s, are 0.1 s long, and arrive 0.03 s later.
    assert r.value.dtype == torch.uint16 and r.value.shape == (1, 256, 256)
    assert r.timestamp.item() == pytest.approx(0.35)
    truth = Truth(torch.cat(rows), layout)[round(r.timestamp.item() / dt)]
    years = sim.sensors.sensors["s"].epoch
    u = renderer.catalog.at(years, slice(None))
    beta = (truth.velocity_N - truth.sun_velocity_N) / 299792458.0
    ray = F.rotate(truth.q_BN, F.normalize(u + beta))
    pixel = renderer.lens.project(ray, torch.zeros(len(ray), dtype=torch.long))
    seen = (ray[:, 2] > 0.9) & ((pixel > 9) & (pixel < 246)).all(-1)
    image, checked = r.value[0].double() - 64, 0
    grid = torch.arange(-5, 6).double()
    for i in seen.nonzero()[:, 0].tolist():
        gap = (pixel[seen] - pixel[i]).norm(dim=-1)
        if renderer.magnitude[i] > 6 or (gap < 13).sum() > 1:
            continue
        x, y = pixel[i].round().long().tolist()
        box = image[y - 5 : y + 6, x - 5 : x + 6]
        found = torch.stack([box.sum(0) @ grid + x * box.sum(), box.sum(1) @ grid + y * box.sum()])
        assert (found / box.sum() - pixel[i]).norm() < 0.12, float(renderer.magnitude[i])
        checked += 1
    assert checked >= 3


def test_live_and_recorded_frames_agree(make):
    scenarios = crew(make, n=2, rate=(0.01, 0.02, 0), rate_hz=8, exposure_s=0.07, **NO_NOISE)
    live, rows = [], []
    with Simulation(scenarios, workers=0) as sim:
        rows.append(sim.truth.data)
        for _ in range(round(0.7 / sim.dt)):
            r = sim.step()["s"]
            rows.append(sim.truth.data)
            if r.valid.all() and (not live or r.timestamp[0] != live[-1][0]):
                live.append((r.timestamp[0].item(), r.value.clone()))
        layout = sim.pool.layout
    stream = SensorBank(scenarios).run(Truth(torch.cat(rows), layout), chunk=17)["s"]
    assert len(live) >= 4
    for (stamp, image), t, recorded in zip(live, stream.time[:, 0], stream.value, strict=False):
        assert stamp == pytest.approx(t.item())
        assert torch.equal(image, recorded)


def test_each_detector_has_its_own_lasting_defects(make):
    dark = CLEAN | {
        "stars": False,
        "dark_current_e_s": 20,
        "hot_pixel_fraction": 1e-3,
        "dead_pixel_fraction": 1e-3,
        "sky_mag_arcsec2": 18.0,
    }
    scenarios = crew(make, n=2, **dark)
    camera, scene = scene_at(scenarios)
    a, b = camera.renderer.render(scene).long()
    assert torch.equal(torch.stack([a, b]), camera.renderer.render(scene).long())
    hot_a, hot_b = (x > x.float().median() + 20 for x in (a, b))
    assert 20 < hot_a.sum() < 80 and 20 < hot_b.sum() < 80
    assert (hot_a & hot_b).sum() < 5
    assert 40 < (camera.renderer.maps["response"][0] == 0).sum() < 95


def test_missing_and_false_stars(make):
    some = scene_at(crew(make, n=3, **CLEAN))
    full = torch.bincount(some[0].renderer.visible_stars(some[1])[0], minlength=3)
    less = scene_at(crew(make, n=3, missing_star_fraction=0.3, **CLEAN))
    frame, star, _ = less[0].renderer.visible_stars(less[1])
    kept = torch.bincount(frame, minlength=3) / full
    assert ((kept > 0.6) & (kept < 0.8)).all()
    # The same craft always misses the same stars, and another misses others.
    sets = [set(star[frame == i].tolist()) for i in range(3)]
    assert sets[0] != sets[1]
    again = less[0].renderer.visible_stars(less[1])
    assert torch.equal(star, again[1])
    share = scatter(torch.arange(100000), torch.tensor(5)).double()
    assert share.mean().item() == pytest.approx(0.5, abs=0.01)

    none = scene_at(crew(make, stars=False, false_stars=30, **CLEAN))
    r = none[0].renderer
    assert r.light(none[1]).max() > 100
    many = crew(make, n=40, stars=False, false_stars=30, **CLEAN)
    model, scene = scene_at(many)
    frame, x, y, _ = model.renderer._star_images(scene)
    seen = (x > -0.5) & (x < 255.5) & (y > -0.5) & (y < 255.5)
    assert torch.bincount(frame[seen]).double().mean() == pytest.approx(30, abs=3)


def test_false_stars_stay_among_the_stars(make):
    """The camera turns by 1.5 degrees. False stars must move with the sky, not jump."""
    scenarios = crew(make, rate=(0.0, 0.05, 0.0), stars=False, false_stars=30, **CLEAN)
    truth = record(scenarios, 0.8)
    model = SensorBank(scenarios).sensors["s"]
    seen = []
    for end in (0.3, 0.8):
        k = (truth.time[:, 0] - end).abs().argmin()
        rows = Truth(truth.data[k - model.history : k + 1].transpose(0, 1), truth.layout)
        _, u, flux = model.renderer.false_stars(model.scene(rows, torch.zeros(1, dtype=torch.long)))
        seen.append((u, flux))
    (u, f), (v, g) = seen
    same = f[:, None] == g
    assert same.any(1).float().mean() > 0.8
    i, j = same.nonzero(as_tuple=True)
    assert torch.rad2deg((u[i] - v[j]).norm(dim=-1)).max() < 0.06
    assert ((u[i] - v[j]).norm(dim=-1) > 0).float().mean() > 0.3


def test_electronics_leave_lasting_and_passing_patterns(make):
    dark = CLEAN | {"stars": False, "black_level_dn": 200, "gain_e_per_dn": 1}
    dark |= {"read_noise_e": 5, "read_noise_spread": 0.4, "column_noise_e": 10, "row_noise_e": 4}
    dark |= {"blinking_pixel_fraction": 0.01, "blinking_pixel_e": 300, "blinking_dwell_s": 1}
    camera, _ = scene_at(crew(make, **dark))
    r, g = camera.renderer, torch.Generator().manual_seed(1)
    zero, one = torch.zeros(1, 256, 256), torch.zeros(1, dtype=torch.long)

    def frames(n, seconds):
        at = [torch.tensor([seconds(k)], dtype=torch.float64) for k in range(n)]
        return torch.cat([r.expose(zero, one, g, None, t) for t in at]).double() - 200

    still = frames(200, lambda k: 5.0)
    mean = still.mean(0)
    calm = mean.sub(mean.median(0).values).abs() < 5  # pixels that are not at their upper level
    assert mean.median(0).values.std() == pytest.approx(10, rel=0.15)
    each = (still - still.median(-1, keepdim=True).values).std(0)  # without the row noise
    assert each.median() == pytest.approx(5, rel=0.1)
    assert each[calm].log().std() == pytest.approx(0.4, rel=0.15)
    assert (still.median(-1).values).std(0).mean() == pytest.approx(4, rel=0.15)
    # The same pixels are up at once, and later about half of them are others.
    moving = frames(40, lambda k: 0.5 * k)
    up = moving - mean.median(0).values > 60
    ever = up.sum(0) >= 2
    assert 0.004 < ever.double().mean() < 0.012
    flips = (up[1:, ever] != up[:-1, ever]).double().mean()
    assert 0.1 < flips < 0.4


def test_new_hot_pixels_stay_and_only_grow(make):
    camera, scene = scene_at(crew(make, hot_pixel_e_s=50000, **(CLEAN | {"stars": False})))
    r = camera.renderer
    masks = [r.render(scene, hot=torch.tensor([f]).double())[0].long() > 70 for f in (0.003, 0.01)]
    assert masks[0].double().mean() == pytest.approx(0.003, rel=0.25)
    assert masks[1].double().mean() == pytest.approx(0.01, rel=0.15)
    assert not (masks[0] & ~masks[1]).any()


def looking_at(make, target, **camera):
    """A scene with the camera turned towards ``target(scene)``, in inertial axes."""
    model, scene = scene_at(crew(make, **camera))
    z = F.normalize(target(scene))
    x = F.normalize(F.cross(z, torch.tensor([[0.3, -0.2, 0.9]], dtype=torch.float64)))
    q = F.from_dcm(torch.stack([x, F.cross(z, x), z], 1))
    scene.__dict__.pop("middle", None)
    scene.__dict__.pop("turn", None)
    object.__setattr__(scene, "q_SN", q[:, None].expand(-1, scene.q_SN.shape[1], -1))
    return model.renderer, scene


BODY = CLEAN | {"bodies": True, "stars": False}


def test_sun_saturates_unless_eclipsed(make):
    r, scene = looking_at(make, lambda s: s.sun - s.position, **BODY)
    object.__setattr__(scene, "illumination", torch.ones(1, dtype=torch.float64))
    image = r.render(scene)[0]
    lit = (image == 4095).sum().item()
    radius = r.lens.focal[0].item() * 6.957e8 / 1.496e11
    assert lit == pytest.approx(math.pi * radius**2, rel=0.25)
    object.__setattr__(scene, "illumination", torch.zeros(1, dtype=torch.float64))
    assert r.render(scene).int().unique().tolist() == [64]


def test_ghosts_sit_opposite_the_sun(make):
    ghost = {"scale": -0.5, "radius_px": 6, "fraction": 1e-6}

    def beside(s):
        sun = F.normalize(s.sun - s.position)
        side = F.normalize(F.cross(sun, torch.tensor([[0.0, 0, 1]], dtype=torch.float64)))
        return sun + 0.05 * side

    r, scene = looking_at(make, beside, ghosts=[ghost], **BODY)
    object.__setattr__(scene, "illumination", torch.ones(1, dtype=torch.float64))
    image = r.light(scene)[0].double()
    sun = r.lens.project(F.rotate(scene.middle, scene.sun - scene.position), scene.camera)[0]
    expected = 127.5 - 0.5 * (sun - 127.5)
    weight = torch.where(image < image.max() / 1e3, image, 0.0)
    x, y = (weight.sum(k) @ torch.arange(256.0).double() / weight.sum() for k in (0, 1))
    assert (x.item(), y.item()) == pytest.approx(expected.tolist(), abs=0.3)
    energy = r.sun_flux * r.collect[0] * 1e-6
    assert weight.sum().item() == pytest.approx(energy.item(), rel=0.02)


def test_earth_fills_the_view_and_hides_stars(make):
    down = looking_at(make, lambda s: -s.position, **CLEAN | {"bodies": True, "limb_glow": 0})
    assert len(down[0].visible_stars(down[1])[0]) == 0
    seen = looking_at(make, lambda s: -s.position, **CLEAN)
    assert len(seen[0].visible_stars(seen[1])[0]) > 100  # bodies switched off


def test_stray_light_falls_with_angle_from_the_sun(make):
    level = []
    for degrees in (30, 40, 50):
        angle = math.radians(degrees)

        def beside(s, a=angle):
            sun = F.normalize(s.sun - s.position)
            side = F.normalize(F.cross(sun, F.normalize(s.position)))
            return math.cos(a) * sun + math.sin(a) * side

        light = {"stray_light": {"at_30_deg": 1e-7, "decades_per_10_deg": 1, "floor": 0}}
        r, scene = looking_at(make, beside, **CLEAN | light | {"stars": False, "earth_albedo": 0})
        object.__setattr__(scene, "illumination", torch.ones(1, dtype=torch.float64))
        level.append(r.light(scene)[0, 128, 128].item())
    assert level[0] == pytest.approx((r.sun_flux * r.pixel_e[0] * 1e-7).item(), rel=0.05)
    assert level[0] / level[1] == pytest.approx(10, rel=0.05)
    assert level[1] / level[2] == pytest.approx(10, rel=0.05)


def test_the_night_side_of_the_earth_is_dark(make):
    """Glare and ground light must vanish at local midnight, as seen from low orbit."""

    def horizon(s):
        up = F.normalize(s.position)
        side = F.normalize(F.cross(up, F.normalize(s.sun)))
        return side - 0.35 * up  # the edge of the Earth crosses the image

    level = {}
    for time, sign in (("noon", 1), ("midnight", -1)):
        camera = CLEAN | {"bodies": True, "stars": False, "stray_light": {}}
        r, scene = looking_at(make, horizon, **camera)
        up = F.normalize(scene.sun) * sign
        object.__setattr__(scene, "position", up * 6.88e6)
        object.__setattr__(scene, "illumination", torch.full((1,), max(sign, 0)).double())
        z = F.normalize(F.cross(up, torch.tensor([[0.0, 0, 1]], dtype=torch.float64)) - 0.4 * up)
        x = F.normalize(F.cross(up, z))
        q = F.from_dcm(torch.stack([x, F.cross(z, x), z], 1))
        object.__setattr__(scene, "q_SN", q[:, None].expand(-1, scene.q_SN.shape[1], -1))
        scene.__dict__.pop("middle", None)
        level[time] = r.light(scene)[0]
    assert level["noon"].median() > 30000
    assert level["midnight"].max() < 5


def test_noise_repeats_with_the_seed(make):
    scenarios = crew(make, rate=(0.01, 0, 0), radiation_hits_cm2_s=50)
    truth = record(scenarios, 0.5)
    a, b = (SensorBank(scenarios).run(truth)["s"].value for _ in range(2))
    assert torch.equal(a, b)
    assert not torch.equal(a[0], a[1])
    assert a.int().max() <= 4095


def test_frames_do_not_depend_on_the_default_precision(make):
    scenarios = crew(make, ghosts=[{"scale": -0.6, "radius_px": 14, "fraction": 1e-5}])
    truth, frames = record(scenarios, 0.3), []
    try:
        for dtype in (torch.float32, torch.float64):
            torch.set_default_dtype(dtype)
            frames.append(SensorBank(scenarios).run(truth)["s"].value)
    finally:
        torch.set_default_dtype(torch.float32)
    assert torch.equal(*frames)


@pytest.mark.parametrize(
    "bad",
    [
        {"exposure_s": 0.3},
        {"band_nm": [900, 450]},
        {"focal_length_mm": 0.5},
        {"bit_depth": 8, "black_level_dn": 255},
    ],
)
def test_impossible_cameras_are_refused(bad):
    with pytest.raises(ValidationError):
        StarCamera(type="star_camera", **bad)


def test_simulate_saves_frames(tmp_path):
    args = ["simulate", "configs/scenarios/star_camera.yaml", "--duration", "0.6", "--workers"]
    result = CliRunner().invoke(app, [*args, "0", "--frames", "--out", str(tmp_path)])
    assert result.exit_code == 0, result.output
    images = sorted((tmp_path / "frames" / "camera" / "000").glob("*.png"))
    assert [p.stem for p in images] == ["000000150", "000000350"]
    frame = np.array(Image.open(images[0]))
    assert frame.dtype == np.uint16 and frame.shape == (512, 512)
    saved = np.load(tmp_path / "observations.npz")
    assert "camera.value" not in saved and "camera.timestamp" in saved


@pytest.mark.gpu
@pytest.mark.skipif(not torch.cuda.is_available(), reason="no CUDA device")
def test_cuda_and_cpu_draw_the_same_moving_scene(make):
    changes = {
        "distortion": [-0.08, 0.05, 0, 0],
        "ghosts": [{"scale": -0.6, "radius_px": 14, "fraction": 1e-5}],
    }
    scenarios = crew(make, n=4, rate=(0.02, 0.01, 0), **NO_NOISE | changes)
    frames = []
    for device in ("cpu", "cuda"):
        camera, scene = scene_at(scenarios, device=device)
        frames.append(camera.renderer.render(scene).cpu().long())
    assert (frames[0] - frames[1]).abs().max() <= 1


def test_restarting_one_spacecraft_swaps_only_its_camera(make):
    """Noiseless, so each camera must draw what it draws alone."""

    def one(seed, **camera):
        camera = (
            NO_NOISE | {"hot_pixel_fraction": 1e-3, "prnu": 0.02, "dark_current_e_s": 50} | camera
        )
        ghosts = [{"scale": -0.6, "radius_px": 9, "fraction": 1e-5}] * (seed % 3)
        return crew(make, rate=(0.01, 0.02, 0), ghosts=ghosts, **camera)[0].model_copy(
            update={"seed": seed}
        )

    def images(sim, i, steps):
        out = {}
        for _ in range(steps):
            r = sim.step()["s"]
            if r.valid[i]:
                out[round(r.timestamp[i].item(), 6)] = r.value[i].clone()
        return out

    old, new = one(1), one(2, exposure_s=0.15, focal_length_mm=20, faintest_magnitude=8.8)
    steps = 40
    with Simulation([old], workers=0) as sim:
        alone_old = images(sim, 0, 2 * steps)
    with Simulation([new], workers=0) as sim:
        alone_new = images(sim, 0, steps)
    with Simulation([one(3), old, one(4)], workers=0) as sim:
        both = images(sim, 1, steps)
        sim.reset({2: new})
        for _ in range(steps):
            r = sim.step()["s"]
            both[round(r.timestamp[1].item(), 6)] = r.value[1].clone()
            if r.valid[2]:
                stamp = round(r.timestamp[2].item(), 6)
                assert torch.equal(r.value[2], alone_new[stamp]), stamp
    assert both.keys() == alone_old.keys() and len(both) >= 3 and len(alone_new) >= 2
    for stamp, image in both.items():
        assert torch.equal(image, alone_old[stamp]), stamp


def test_more_cameras_than_pixel_maps_fit(make, monkeypatch):
    from cubesat_adcs.optics import renderer

    monkeypatch.setattr(renderer, "MAPS", 4)
    scenarios = crew(make, n=9, **NO_NOISE | {"prnu": 0.05})
    camera = SensorBank(scenarios).sensors["s"]
    tight = renderer.Renderer(camera.configs, camera.seeds, batch=4)
    assert len(tight.maps.get("response", ())) == 0
    for wanted in ([0, 1, 2, 3], [8, 3, 3, 1], [5, 6, 7, 4], [0, 8, 5, 2]):
        at = torch.tensor(wanted)
        assert torch.equal(tight.map("response", at), camera.renderer.map("response", at))
        assert len(tight.maps["response"]) == 4


@pytest.mark.parametrize("device", ["cpu", "cuda"])
def test_lost_and_frozen_frames(make, device):
    if device == "cuda" and not torch.cuda.is_available():
        pytest.skip("no CUDA device")
    fault = {"type": "frozen", "targets": ["s"], "start_s": 0.7}
    scenarios = crew(make, 4, (0.05, 0, 0), {"faults": [fault]}, dropout_probability=0.4)
    with Simulation(scenarios, workers=0, device=device) as sim:
        stamps, final = [], []
        for _ in range(150):
            r = sim.step()["s"]
            stamps.append(r.timestamp.clone())
            final.append(r.value.clone())
    assert len({tuple(s.tolist()) for s in stamps}) > 3  # they lose different frames
    late = [k for k, s in enumerate(stamps) if (s > 0.7).all()]
    assert late and stamps[late[0]].tolist() != stamps[-1].tolist()
    assert torch.equal(final[late[0]], final[-1])  # new times, same old image


def test_the_star_catalogue_is_tried_again_when_every_mirror_fails(tmp_path, monkeypatch):
    from cubesat_adcs.optics import catalog

    rows, calls, waits = np.load(catalog.fetch_catalog()), [], []

    def download(host, table):
        calls.append(host)
        if len(calls) <= len(catalog.MIRRORS):
            raise OSError("HTTP Error 404")
        return rows[:, :6] if table == "I/311/hip2" else rows[:, [0, 6]]

    monkeypatch.setenv("CUBESAT_ADCS_DATA", str(tmp_path))
    monkeypatch.setattr(catalog, "_download", download)
    monkeypatch.setattr(catalog.time, "sleep", waits.append)
    assert catalog.fetch_catalog().parent == tmp_path
    assert sum(waits) == catalog.PAUSES_S[1]


def test_hidden_share_counts_the_night_side_of_the_earth():
    """Looking down shows only the Earth, day or night, and looking up shows only sky."""
    from cubesat_adcs.optics.renderer import Renderer
    from test_algorithms import CAMERA, sky

    up = torch.tensor([[math.sqrt(0.5), 0.0, -math.sqrt(0.5), 0.0]], dtype=torch.float64)
    looks = torch.cat([up, up * torch.tensor([1, 1, -1, 1])])
    _, scene = sky(looks)
    share = Renderer([CAMERA.model_copy(update={"bodies": True})], [0], "cpu").hidden_share(scene)
    assert sorted(share.tolist()) == [0.0, 1.0]
