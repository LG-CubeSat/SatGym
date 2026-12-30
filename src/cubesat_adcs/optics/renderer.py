"""Raw star camera frames from geometry: starlight, bodies, stray light, then the detector.

Light is counted in photoelectrons. Starlight is summed in fixed point, so the result does not
depend on the order in which a GPU adds it and repeats exactly.
"""

from __future__ import annotations

import dataclasses
import math
from collections.abc import Callable, Sequence

import numpy as np
import torch
from torch import Tensor

from cubesat_adcs import frames as F
from cubesat_adcs.batching import splice
from cubesat_adcs.config.schema import StarCamera
from cubesat_adcs.optics import bodies, defects
from cubesat_adcs.optics.catalog import YEAR, StarCatalog
from cubesat_adcs.optics.geometry import Lens
from cubesat_adcs.optics.photometry import SUN_COLOR, SUN_MAGNITUDE, photon_flux
from cubesat_adcs.optics.scene import Scene

LIGHT = 299792458.0
FIXED = 128  # fixed-point steps per electron
BRIGHTEST = 5e5  # e- per pixel from one star, beyond any full well
SPLATS = 200_000  # star images drawn at once, to bound memory
ARCSEC2 = (math.pi / 180 / 3600) ** 2

FLAKES, TRAILS = 6, 8  # the most in one image
MAPS = 512  # cameras whose pixel maps are kept, about 9 MB each at 512x512

Layer = Callable[[bodies.View], Tensor]


def scatter(values: Tensor, seed: Tensor) -> Tensor:
    """Repeatable numbers in [0, 1) from pairs of integers, the same on every device."""
    x = values * 2654435761 + seed * 1597334677 + 12345
    for shift, factor in ((15, 0x2C1B3C6D), (12, 0x297A2D39)):
        x = x & 0xFFFFFFFF
        x = (x ^ (x >> shift)) * factor
    x = x & 0xFFFFFFFF
    return (x ^ (x >> 15)).double() / 2**32


def normal(values: Tensor, seed: Tensor, stream: int) -> Tensor:
    """Like :func:`scatter`, but from a normal distribution. Each ``stream`` gives new numbers."""
    a, b = (scatter(values, seed + 7919 * (stream + k)) for k in (0, 1))
    return torch.sqrt(-2 * torch.log1p(-a)) * torch.cos(2 * math.pi * b)


class Renderer:
    """Frames for N cameras. They must share resolution, wavelength band and bit depth."""

    def __init__(
        self,
        configs: Sequence[StarCamera],
        seeds: Sequence[int],
        device="cpu",
        layers: Sequence[tuple[Layer, str]] = (
            (bodies.earth, "earth"),
            (bodies.moon, "moon"),
            (bodies.sun, "sun"),
        ),
        batch: int | None = None,  # frames drawn at once; by default 512 on a GPU, else 32
    ):
        for name in ("band_nm", "bit_depth"):
            if len({str(getattr(c, name)) for c in configs}) > 1:
                raise ValueError(f"cameras in a batch must share {name}")
        self.configs, self.device, self.n = list(configs), torch.device(device), len(configs)
        self.batch = batch or (512 if self.device.type == "cuda" else 32)
        self.layers = list(layers)
        self.lens = Lens(configs, device)
        self.height, self.width = self.lens.height, self.lens.width
        self.seeds = torch.tensor([s % 2**31 for s in seeds], device=device)
        band = tuple(configs[0].band_nm)

        def param(read) -> Tensor:
            return torch.tensor([read(c) for c in configs], dtype=torch.float64, device=device)

        self.exposure = param(lambda c: c.exposure_s)
        self.sigma = param(lambda c: c.blur_px)
        # Electrons per photon / m^2 arriving during the exposure.
        collect = param(lambda c: c.collecting_area_m2 * c.quantum_efficiency) * self.exposure
        self.collect = collect
        self.catalog = StarCatalog.load(max(c.faintest_magnitude for c in configs), device)
        self.star_flux = photon_flux(self.catalog.magnitude, self.catalog.color, band)
        self.faintest = param(lambda c: c.faintest_magnitude if c.stars else -99.0)
        self.magnitude = self.catalog.magnitude
        self.hidden = param(lambda c: c.missing_star_fraction)
        self.aberration = param(lambda c: float(c.aberration))
        zero = torch.zeros((), dtype=torch.float64, device=device)
        self.unit_flux = photon_flux(zero, zero + SUN_COLOR, band)  # at V = 0
        self.sun_flux = self.unit_flux * 10 ** (-0.4 * SUN_MAGNITUDE)
        pixel_angle2 = 1 / self.lens.focal**2
        self.white = self.sun_flux * collect * pixel_angle2 / math.pi  # e- per pixel
        sky = param(lambda c: 10 ** (-0.4 * c.sky_mag_arcsec2) if c.sky_mag_arcsec2 else 0.0)
        self.sky = self.unit_flux * sky * collect * pixel_angle2 / ARCSEC2
        self.show_bodies = param(lambda c: float(c.bodies)) > 0
        self.albedo = param(lambda c: c.earth_albedo).float()
        self.glow = param(lambda c: c.limb_glow).float()
        self.stray = param(
            lambda c: [
                c.stray_light.at_30_deg,
                c.stray_light.decades_per_10_deg,
                c.stray_light.floor,
            ]
        )
        most = max(len(c.ghosts) for c in configs)
        none = [0.0, 1.0, 0.0]
        self.ghosts = param(
            lambda c: (
                [[g.scale, g.radius_px, g.fraction] for g in c.ghosts]
                + [none] * (most - len(c.ghosts))
            )
        )
        pixel_area = param(lambda c: (c.pixel_pitch_um * 1e-6) ** 2)
        self.pixel_e = pixel_area * param(lambda c: c.quantum_efficiency) * self.exposure
        # False stars are objects all over the sky, so that they stay in place as the camera turns.
        view = self.width * self.height / self.lens.focal**2
        self.objects = (param(lambda c: c.false_stars) * 4 * math.pi / view).round().long()
        self.false_range = param(lambda c: c.false_star_magnitudes)
        self.base_temperature = param(lambda c: c.temperature_c)
        self.dark_doubling = param(lambda c: c.dark_doubling_c)
        self.blend_rows, self.blend_columns = (
            self._blend(size, 9) for size in (self.height, self.width)
        )
        rows, columns = (
            torch.linspace(0, size - 1, 9, dtype=torch.float64, device=device)
            for size in (self.height, self.width)
        )
        self.coarse_rays = self.lens.rays(torch.arange(self.n, device=device), rows, columns)
        self.coarse_rays = self.coarse_rays.double()
        self._allocate_maps()

        self.shot = param(lambda c: float(c.shot_noise)) > 0
        self.read_noise = param(lambda c: c.read_noise_e).float()
        self.row_noise = param(lambda c: c.row_noise_e).float()
        self.hot_charge = param(lambda c: c.hot_pixel_e_s * c.exposure_s).float()
        self.dwell = param(lambda c: c.blinking_dwell_s)
        self.full_well = param(lambda c: c.full_well_e).float()
        self.gain = param(lambda c: c.gain).float()
        self.black = param(lambda c: c.black_level_dn).float()
        self.top = 2 ** configs[0].bit_depth - 1
        area_cm2 = pixel_area * 1e4 * self.width * self.height
        self.hits = param(lambda c: c.radiation_hits_cm2_s) * area_cm2 * self.exposure
        self.hit_charge = param(lambda c: c.radiation_charge_e)

        # Defects, see defects.py. Times are in units of the exposure.
        self.roll = param(lambda c: c.readout_s / c.exposure_s)
        self.period = param(lambda c: 1 / c.rate_hz / c.exposure_s)
        self.corner_blur = param(lambda c: c.corner_blur_px)
        self.halo = param(lambda c: [c.halo_fraction, c.halo_px])
        self.sun_streaks = param(lambda c: c.sun_streaks)
        self.blooming = param(lambda c: c.blooming).float()
        self.smear = param(lambda c: c.smear).float()
        self.charge_trail = param(lambda c: c.charge_trail).float()
        self.afterimage = param(lambda c: c.afterimage).float()
        self.band_noise = param(lambda c: c.band_noise_e).float()
        self.trails = param(lambda c: c.satellite_trails)
        self.flakes = param(lambda c: c.flakes)

    # ------------------------------------------------------------ fixed properties of a detector

    def _allocate_maps(self) -> None:
        """Pixel maps are made when first needed. One row serves all cameras that are alike."""
        c = self.configs
        self.shared = {
            "rays": self.lens.identical,
            "shade": not any(x.dust for x in c)
            and all(
                (x.vignetting, x.obstructions) == (c[0].vignetting, c[0].obstructions) for x in c
            ),
            "response": not any(x.prnu or x.dead_pixel_fraction or x.bad_columns for x in c),
            "dark": len({x.dark_rate_e_s * x.exposure_s for x in c}) == 1
            and not any(
                x.dsnu or x.hot_pixel_fraction * x.hot_pixel_e_s or x.corner_glow_e_s for x in c
            ),
        }
        self.shared["falloff"], self.shared["dust"] = self.shared["rays"], False
        self.shared["loud"] = not any(x.read_noise_spread for x in c)
        self.shared["column"] = not any(x.column_noise_e or x.bad_columns for x in c)
        self.shared["blink"] = not any(x.blinking_pixel_fraction * x.blinking_pixel_e for x in c)
        rows = min(self.n, max(MAPS, self.batch))
        self.maps: dict[str, Tensor] = {}
        self._slot = torch.full((self.n,), -1, device=self.device)  # camera -> row
        self._owner = torch.full((rows,), -1, device=self.device)  # row -> camera
        self._complete = False

    def _prepare(self, camera: Tensor) -> None:
        """Make the pixel maps of these cameras, replacing ones not needed now if space is short."""
        if self._complete:
            return
        needed = camera.unique()
        missing = needed[self._slot[needed] < 0]
        if not len(missing):  # split() would still give one empty part
            return
        for part in missing.split(64):
            idle = ~torch.isin(self._owner, needed)
            # Empty rows first, then rows of cameras that this batch does not use.
            free = torch.argsort((self._owner >= 0).int() + 2 * (~idle).int(), stable=True)
            row = free[: len(part)]
            old = self._owner[row]
            self._slot[old[old >= 0]] = -1
            for name, new in self._make_maps(part).items():
                if name not in self.maps:
                    size = 1 if self.shared[name] else len(self._owner)
                    self.maps[name] = new.new_zeros(size, *new.shape[1:])
                if self.shared[name]:
                    self.maps[name][0] = new[0]
                else:
                    self.maps[name][row] = new
            self._owner[row], self._slot[part] = part, row
        self._complete = bool((self._slot >= 0).all())

    def _make_maps(self, camera: Tensor) -> dict[str, Tensor]:
        """Per-pixel response, darkness and lens shading [C, H, W], from each camera's own seed."""
        h, w = self.height, self.width
        configs = [self.configs[i] for i in camera.tolist()]

        def param(read) -> Tensor:
            values = [float(read(c)) for c in configs]
            return torch.tensor(values, dtype=torch.float32, device=self.device)[:, None, None]

        y, x = torch.meshgrid(
            torch.linspace(-1, 1, h, device=self.device),
            torch.linspace(-1, 1, w, device=self.device),
            indexing="ij",
        )
        shade = 1 - param(lambda c: c.vignetting) * (x * x + y * y) / 2
        for k, c in enumerate(configs):
            for o in c.obstructions:
                edge = torch.hypot(x - o.center[0], y - o.center[1]) - o.radius
                shade[k] *= 1 - o.opacity * (0.5 - edge / o.softness).clamp(0, 1)

        pixel = torch.arange(h * w, device=self.device).view(h, w)
        seed = self.seeds[camera][:, None, None]
        specks = None
        if any(c.dust for c in self.configs):
            at = torch.arange(1 + 4 * defects.SPECKS, device=self.device)[None]
            mean = param(lambda c: c.dust)[:, 0, 0]
            specks = defects.dust(scatter(at, seed[..., 0] + 7919 * 50), mean, h, w)
            shade = shade * (1 - specks)
        u = [scatter(pixel + k * h * w, seed) for k in range(3)]
        radius, angle = torch.sqrt(-2 * torch.log1p(-u[0])), 2 * math.pi * u[1]
        normals = (radius * torch.cos(angle)).float(), (radius * torch.sin(angle)).float()
        response = 1 + param(lambda c: c.prnu) * normals[0]
        rate = param(lambda c: c.dark_rate_e_s) * torch.exp(param(lambda c: c.dsnu) * normals[1])
        share, chance = u[2].float(), param(lambda c: c.hot_pixel_fraction)
        # Among hot pixels, share / chance is again uniform, so it can set how hot each one is.
        excess = -torch.log1p(-(share / chance.clamp_min(1e-30)).clamp(max=1 - 1e-6))
        rate += torch.where(share < chance, excess * param(lambda c: c.hot_pixel_e_s), 0.0)
        dead = 1 - u[2] < param(lambda c: c.dead_pixel_fraction).double()
        if any(c.corner_glow_e_s for c in configs):
            glow = defects.corner_glow(h, w, self.seeds[camera] % 4)
            rate += glow * param(lambda c: c.corner_glow_e_s)
        column = normal(pixel[:1], seed, 12).float() * param(lambda c: c.column_noise_e)
        if any(c.bad_columns for c in configs):
            kind = scatter(pixel[:1], seed + 7919 * 52).float()
            chance = param(lambda c: c.bad_columns) / w
            bright = scatter(pixel[:1], seed + 7919 * 53).float() * 600 + 50  # e-
            column = column + bright * (kind < chance / 2)
            dead = dead | (1 - kind < chance / 2)
        rays = self.lens.rays(camera)
        share, chance = (
            scatter(pixel, seed + 7919 * 20).float(),
            param(lambda c: c.blinking_pixel_fraction),
        )
        jump = -torch.log1p(-(share / chance.clamp_min(1e-30)).clamp(max=1 - 1e-6))
        jump = torch.where(share < chance, jump * param(lambda c: c.blinking_pixel_e), 0.0)
        return {
            "loud": torch.exp(
                param(lambda c: c.read_noise_spread) * normal(pixel, seed, 10)
            ).float(),
            "column": column,
            "blink": jump,
            "shade": shade,
            "response": response.clamp_min(0).masked_fill(dead, 0),
            "dark": rate * param(lambda c: c.exposure_s),
            "rays": rays,
            "falloff": rays[..., 2] ** 4,  # brightness of an even scene towards the edge
        } | ({} if specks is None else {"dust": specks})

    def _blend(self, size: int, nodes: int) -> Tensor:
        """Weights [size, nodes] for linear interpolation between evenly spaced nodes."""
        at = torch.linspace(0, nodes - 1, size, dtype=torch.float32, device=self.device)[:, None]
        return (1 - (at - torch.arange(nodes, device=self.device)).abs()).clamp_min(0)

    def map(self, name: str, camera: Tensor) -> Tensor:
        """One pixel map for each of the given cameras, or a single one if all are alike."""
        self._prepare(camera)
        return self.maps[name] if self.shared[name] else self.maps[name][self._slot[camera]]

    def absorb(self, index: np.ndarray, other: Renderer) -> None:
        """Replace the cameras at ``index`` with those of ``other``."""
        for name in ("height", "width", "top"):
            if getattr(self, name) != getattr(other, name):
                raise ValueError("cameras in a batch must share a resolution and bit depth")
        if self.configs[0].band_nm != other.configs[0].band_nm:
            raise ValueError("cameras in a batch must share band_nm")
        if len(other.magnitude) > len(self.magnitude):  # it sees fainter stars
            self.catalog, self.star_flux = other.catalog, other.star_flux
            self.magnitude = other.magnitude
        for i, c in zip(index, other.configs, strict=True):
            self.configs[i] = c
        most = max(self.ghosts.shape[1], other.ghosts.shape[1])
        for r in (self, other):
            empty = self.ghosts.new_tensor([0.0, 1.0, 0.0]).expand(r.n, most, 3).clone()
            empty[:, : r.ghosts.shape[1]] = r.ghosts
            r.ghosts = empty
        splice(self.lens, index, other.lens)
        self.lens.identical = all(c.lens_key == self.configs[0].lens_key for c in self.configs)
        slot, owner, maps, shared = self._slot, self._owner, self.maps, self.shared
        splice(self, index, other)
        self._allocate_maps()
        if self.shared == shared:
            # Keep the maps of the cameras that stay.
            at = torch.from_numpy(index).to(self.device)
            gone = slot[at]
            owner[gone[gone >= 0]] = -1
            slot[at] = -1
            self._slot, self._owner, self.maps = slot, owner, maps

    # ------------------------------------------------------------ light

    def light(self, scene: Scene) -> Tensor:
        """Expected photoelectrons per pixel [B, H, W], without dark current."""
        camera = scene.camera
        even = self.sky[camera].float()[:, None, None] * self.map("falloff", camera)
        focused = self._stars(scene) + even
        self._add_bodies(scene, focused)
        if self.afterimage[camera].any():
            before = self._frame_before(scene)
            old = self._stars(before)
            self._add_bodies(before, old)
            focused += old * self.afterimage[camera][:, None, None]
        if self.halo[camera, 0].any():
            focused = defects.halo(focused, *self.halo[camera].unbind(-1))
        focused *= self.map("shade", camera)
        if self.flakes[camera].any():
            chance = self.flakes[camera] / FLAKES * (scene.illumination > 0)
            defects.flakes(focused, chance, self._luck(scene, FLAKES * 6, 60).unflatten(1, (-1, 6)))
        if (self.stray[:, 0] + self.stray[:, 2]).any() or self.ghosts.numel():
            focused += self._stray(scene)
        return focused * self.map("response", camera)

    def _luck(self, scene: Scene, count: int, stream: int) -> Tensor:
        """Random numbers [B, count] that are new in every frame and repeat exactly."""
        moment = (scene.years * YEAR * 1000).round().long() % 2**31
        seed = self.seeds[scene.camera] + 7919 * stream
        at = torch.arange(count, device=self.device)[None] + 1009 * moment[:, None]
        return scatter(at, seed[:, None])

    def _spin(self, scene: Scene) -> Tensor:
        """How the camera turns in one exposure [B, 3], as a rotation vector in its own axes."""
        frames = torch.arange(len(scene), device=self.device)
        a, b = (scene.attitude(frames, torch.full_like(scene.span, s)) for s in (0.0, 1.0))
        return F.to_rotvec(F.mul(F.conj(a), b))

    def _frame_before(self, scene: Scene) -> Scene:
        """The same scene one frame earlier, if the camera kept turning as it does now."""
        back = -self._spin(scene) * self.period[scene.camera, None]
        q = F.mul(scene.q_SN, F.from_rotvec(back)[:, None].expand_as(scene.q_SN))
        return dataclasses.replace(scene, q_SN=q)

    def _rolled(self, scene: Scene, frame: Tensor, ray: Tensor, spin: Tensor) -> Tensor:
        """Directions as a rolling shutter sees them: rows further down are exposed later. The
        middle row keeps the time of the frame."""
        camera = scene.camera[frame]
        row = self.lens.project(ray, camera)[:, 1].clamp(0, self.height - 1)
        late = (row / (self.height - 1) - 0.5) * self.roll[camera]
        return F.rotate(F.from_rotvec(spin[frame] * late[:, None]), ray)

    def _stars(self, scene: Scene) -> Tensor:
        total = torch.zeros(
            len(scene) * self.height * self.width, dtype=torch.int32, device=self.device
        )
        frame, x, y, electrons = self._star_images(scene)
        for i in range(0, len(frame), SPLATS):
            part = slice(i, i + SPLATS)
            self._splat(total, scene.camera, frame[part], x[part], y[part], electrons[part])
        if self.trails[scene.camera].any():
            u = self._luck(scene, TRAILS * 7, 61).unflatten(1, (-1, 7))
            sigma, chance = self.sigma[scene.camera], self.trails[scene.camera] / TRAILS
            frame, at, share, magnitude = defects.satellites(
                chance, u, sigma, self.height, self.width
            )
            light = self.unit_flux * 10 ** (-0.4 * magnitude) * self.collect[scene.camera[frame]]
            for i in range(0, len(frame), SPLATS):
                p = slice(i, i + SPLATS)
                self._splat(total, scene.camera, frame[p], *at[p].unbind(-1), (light * share)[p])
        return total.view(len(scene), self.height, self.width).float() / FIXED

    def visible_stars(self, scene: Scene) -> tuple[Tensor, Tensor, Tensor]:
        """Frame index, star index and apparent inertial direction of stars near the field."""
        c = self.catalog
        middle = scene.middle
        axis = torch.tensor([0.0, 0.0, 1.0], dtype=torch.float64, device=self.device)
        boresight = F.rotate(F.conj(middle), axis)
        half_turn = scene.turn / 2
        # One degree covers proper motion, aberration and the width of a star image.
        limit = torch.cos((self.lens.reach[scene.camera] + half_turn + 0.0175).clamp(max=1.5))
        close = c.direction.float() @ boresight.float().T > limit.float()
        close &= self.magnitude[:, None] <= self.faintest[scene.camera]
        star, frame = close.nonzero(as_tuple=True)
        return self._unhidden(scene, frame, star, c.at(scene.years[frame], star))

    def _unhidden(self, scene, frame, star, u):
        """Drop stars behind the Earth, Moon or Sun, and those this camera is set to miss."""
        camera = scene.camera[frame]
        blocked = self._blocked(scene, frame, u)
        if self.hidden.any():
            blocked |= scatter(self.catalog.hip[star], self.seeds[camera]) < self.hidden[camera]
        keep = ~blocked
        frame, star, u = frame[keep], star[keep], u[keep]
        beta = scene.velocity[frame] / LIGHT * self.aberration[scene.camera[frame], None]
        return frame, star, F.normalize(u + beta)

    def _blocked(self, scene: Scene, frame: Tensor, u: Tensor) -> Tensor:
        """Whether the Earth, Moon or Sun hides these directions."""
        r = scene.position[frame]
        # Same ellipsoid as the rendered Earth: stretch the polar axis to make it a sphere.
        k, pole = bodies.EARTH_A / bodies.EARTH_B - 1, scene.pole[frame]
        eye = (r + k * F.dot(r, pole)[:, None] * pole) / bodies.EARTH_A
        ray = F.normalize(u + k * F.dot(u, pole)[:, None] * pole)
        along = -F.dot(eye, ray)
        blocked = (along > 0) & (F.dot(eye, eye) - along**2 < 1)
        for body, radius in ((scene.moon, bodies.MOON_RADIUS), (scene.sun, bodies.SUN_RADIUS)):
            offset = body[frame] - r
            distance = offset.norm(dim=-1)
            blocked |= F.dot(u, offset) / distance > torch.cos(torch.asin(radius / distance))
        return blocked & self.show_bodies[scene.camera[frame]]

    def hidden_share(self, scene: Scene) -> Tensor:
        """The part of each image where the Earth, Moon or Sun hides the stars, from 0 to 1. The
        night side of the Earth hides them without making the image bright."""
        n, side = len(scene), 16
        at = (torch.arange(side, device=self.device, dtype=torch.float64) + 0.5) / side
        grid = torch.stack(torch.meshgrid(at, at, indexing="xy"), -1).flatten(0, 1)
        grid = grid * grid.new_tensor([self.lens.width, self.lens.height]) - 0.5
        frame = torch.arange(n, device=self.device).repeat_interleave(side**2)
        ray = self.lens.unproject(grid.repeat(n, 1), scene.camera[frame]).double()
        u = F.rotate(F.conj(scene.middle[frame]), F.normalize(ray))
        return self._blocked(scene, frame, u).view(n, -1).float().mean(-1)

    def false_stars(self, scene: Scene) -> tuple[Tensor, Tensor, Tensor]:
        """Frame index, inertial direction and flux of planets, satellites and debris in view.

        Every camera has its own set. Half stay fixed among the stars, and half drift by up to
        0.1 degrees per second.
        """
        most = int(self.objects[scene.camera].max()) if len(scene) else 0
        if not most:
            empty = scene.years[:0]
            return empty.long(), empty[:, None].expand(0, 3), empty
        k = torch.arange(most, device=self.device)[None]
        seed = self.seeds[scene.camera][:, None]
        a, b, c, d, e, f = (scatter(k, seed + 7919 * (30 + i)) for i in range(6))

        def sphere(z: Tensor, turn: Tensor) -> Tensor:
            z, turn = 2 * z - 1, 2 * math.pi * turn
            flat = (1 - z * z).clamp_min(0).sqrt()
            return torch.stack([flat * torch.cos(turn), flat * torch.sin(turn), z], -1)

        u = sphere(a, b)
        side = F.normalize(F.cross(u, sphere(c, d)))
        rate = math.radians(0.1) * (2 * e - 1).clamp_min(0)  # rad/s
        angle = (rate * (scene.years * YEAR)[:, None] % (2 * math.pi))[..., None]
        u = u * torch.cos(angle) + side * torch.sin(angle)
        axis = torch.tensor([0.0, 0.0, 1.0], dtype=torch.float64, device=self.device)
        boresight = F.rotate(F.conj(scene.middle), axis)
        limit = torch.cos((self.lens.reach[scene.camera] + scene.turn / 2 + 0.0175).clamp(max=1.5))
        near = (u * boresight[:, None]).sum(-1) > limit[:, None]
        near &= k < self.objects[scene.camera][:, None]
        frame, which = near.nonzero(as_tuple=True)
        u = u[frame, which]
        low, high = self.false_range[scene.camera[frame]].unbind(-1)
        flux = self.unit_flux * 10 ** (-0.4 * (low + (high - low) * f[frame, which]))
        keep = ~self._blocked(scene, frame, u)
        return frame[keep], u[keep], flux[keep]

    def spots(self, scene: Scene) -> tuple[Tensor, Tensor, Tensor, Tensor]:
        """Everything that looks like a star, in the middle of the exposure: frame index, pixel
        [N, 2], photoelectrons, and the row in the catalogue, or -1 for a false star."""
        frame, star, u = self.visible_stars(scene)
        flux, other = self.star_flux[star], self.false_stars(scene)
        star = torch.cat([star, torch.full_like(other[0], -1)])
        frame, u, flux = (torch.cat(x) for x in zip((frame, u, flux), other, strict=True))
        camera, ray = scene.camera[frame], F.rotate(scene.middle[frame], u)
        if self.roll[scene.camera].any():
            ray = self._rolled(scene, frame, ray, self._spin(scene))
        pixel = self.lens.project(ray, camera)
        size = pixel.new_tensor([self.width, self.height])
        inside = (ray[:, 2] > 0.05) & ((pixel > -0.5) & (pixel < size - 0.5)).all(-1)
        frame, pixel, star, camera = frame[inside], pixel[inside], star[inside], camera[inside]
        at = pixel.round().long()
        light = flux[inside] * self.collect[camera]
        shade = self.map("shade", scene.camera).expand(len(scene), -1, -1)
        return frame, pixel, light * shade[frame, at[:, 1], at[:, 0]], star

    def _star_images(self, scene: Scene):
        """Every star as a row of images along its trail."""
        frame, star, u = self.visible_stars(scene)
        flux = self.star_flux[star]
        if self.objects.any():
            extra = self.false_stars(scene)
            frame, u, flux = (torch.cat(x) for x in zip((frame, u, flux), extra, strict=True))
        camera = scene.camera[frame]

        def seen(which: Tensor, s: Tensor) -> Tensor:
            return F.rotate(scene.attitude(frame[which], s), u[which])

        every = torch.arange(len(frame), device=self.device)
        ends = [
            torch.full((len(frame),), s, dtype=torch.float64, device=self.device) for s in (0, 1)
        ]
        # Path length as an angle times the focal length; the field stretches it at most this much.
        turn = scene.turn[frame]
        stretch = 1 / torch.cos(self.lens.reach[camera]) ** 2
        chord = (seen(every, ends[1]) - seen(every, ends[0])).norm(dim=-1)
        length = torch.where(turn < 1.0, chord * 1.05, turn) * self.lens.focal[camera] * stretch
        # Gaussians up to 1.5 sigma apart add up to a trail that is smooth to 0.03%.
        count = (length / (1.5 * self.sigma[camera])).ceil().clamp(min=1).long()
        which = every.repeat_interleave(count)
        first = (count.cumsum(0) - count)[which]
        order = torch.arange(len(which), device=self.device) - first
        s = (order + 0.5) / count[which]
        ray = seen(which, s)
        if self.roll[scene.camera].any():
            ray = self._rolled(scene, frame[which], ray, self._spin(scene))
        pixel = self.lens.project(ray, camera[which])
        rate = flux * self.collect[camera]
        electrons = (rate / count)[which] * ray[:, 2].clamp_min(0)
        front, frame = ray[:, 2] > 0.05, frame[which]
        if self.corner_blur[scene.camera].any():
            camera, reach = scene.camera[frame], math.hypot(self.height, self.width) / 2
            pixel, electrons = defects.comet(
                pixel, electrons, self.lens.center[camera], self.corner_blur[camera], reach
            )
            front, frame = (x.repeat_interleave(len(defects.COMET)) for x in (front, frame))
        margin = 5 * float(self.sigma.max()) + 2
        size = torch.tensor([self.width, self.height], device=self.device)
        inside = front & ((pixel > -margin) & (pixel < size + margin)).all(-1)
        return frame[inside], pixel[inside, 0], pixel[inside, 1], electrons[inside]

    def _splat(self, total: Tensor, cameras: Tensor, frame, x, y, electrons) -> None:
        """Add Gaussian spots, integrated over each pixel."""
        sigma = self.sigma[cameras[frame]].float()
        radius = math.ceil(4 * float(self.sigma.max()) + 0.5)
        step = torch.arange(-radius, radius + 1, device=self.device)
        edges = torch.arange(-radius, radius + 2, dtype=torch.float32, device=self.device) - 0.5

        def along(p: Tensor) -> tuple[Tensor, Tensor]:
            near = p.round()
            z = (edges + (near - p).float()[:, None]) / (sigma[:, None] * math.sqrt(2))
            cdf = torch.erf(z)
            return near.long()[:, None] + step, (cdf[:, 1:] - cdf[:, :-1]) / 2

        column, wx = along(x)
        row, wy = along(y)
        wx = wx * ((column >= 0) & (column < self.width))
        wy = wy * ((row >= 0) & (row < self.height))
        value = electrons.float()[:, None, None] * wy[:, :, None] * wx[:, None, :]
        value = (value.clamp(max=BRIGHTEST) * FIXED).round().int()
        row, column = row.clamp(0, self.height - 1), column.clamp(0, self.width - 1)
        index = (frame[:, None] * self.height + row)[:, :, None] * self.width + column[:, None, :]
        total.index_add_(0, index.flatten(), value.flatten())

    def _add_bodies(self, scene: Scene, image: Tensor) -> None:
        """Draw each body in the frames it can appear in, several times if the camera turns."""
        frames = torch.arange(len(scene), device=self.device)
        shown = self.show_bodies[scene.camera]
        if not shown.any():
            return
        middle = scene.middle
        motion = scene.turn
        focal = self.lens.focal[scene.camera]
        repeats = (motion * focal / 2).ceil().clamp(1, 16).long()
        r = scene.position
        targets = {
            "earth": (-r, torch.asin(bodies.EARTH_A / r.norm(dim=-1)) + 0.03),
            "moon": (scene.moon - r, torch.full_like(motion, 0.006)),
            "sun": (scene.sun - r, torch.full_like(motion, 0.006)),
        }
        for layer, name in self.layers:
            offset, size = targets[name]
            boresight = F.rotate(middle, offset)[:, 2] / offset.norm(dim=-1)
            angle = torch.acos(boresight.clamp(-1, 1))
            near = angle < self.lens.reach[scene.camera] + size + motion / 2
            if name == "sun":
                near &= scene.illumination > 0
            chosen = frames[near & shown]
            for part in chosen.split(128):
                for j in range(int(repeats[part].max()) if len(part) else 0):
                    now = part[repeats[part] > j]  # each frame at most once per pass
                    n = repeats[now]
                    view = self._view(scene, now, (j + 0.5) / n)
                    camera = scene.camera[now]
                    scale = (self.white[camera] / n).float()[:, None, None]
                    seen = layer(view).mul_(self.map("falloff", camera)).mul_(scale)
                    image.index_add_(0, now, seen)

    def _view(self, scene: Scene, frame: Tensor, s: Tensor) -> bodies.View:
        q, r, camera = scene.attitude(frame, s), scene.position[frame], scene.camera[frame]

        def turn(v: Tensor) -> Tensor:
            return F.rotate(q, v).float()

        return bodies.View(
            rays=self.map("rays", camera),
            focal=self.lens.focal[camera].float(),
            to_earth=turn(-r),
            to_sun=turn(scene.sun[frame] - r),
            to_moon=turn(scene.moon[frame] - r),
            pole=turn(scene.pole[frame]),
            sun_at_earth=turn(F.normalize(scene.sun[frame])),
            illumination=scene.illumination[frame].float(),
            albedo=self.albedo[camera],
            glow=self.glow[camera],
        )

    def _stray(self, scene: Scene) -> Tensor:
        """Light scattered inside the baffle and lens, and ghost reflections."""
        camera, r = scene.camera, scene.position
        to_sun, to_moon = scene.sun - r, scene.moon - r
        moon_phase = -F.dot(F.normalize(to_moon), F.normalize(scene.sun - scene.moon))
        moon_e = bodies.MOON_ALBEDO * (bodies.MOON_RADIUS / to_moon.norm(dim=-1)) ** 2
        moon_e = moon_e * (1 + moon_phase) / 2
        albedo = self.albedo[camera].double() * self.show_bodies[camera]
        ground, ground_e = bodies.earthshine(r, scene.sun, albedo)
        # Unit vectors to every source, and their light at the camera relative to the Sun at 1 AU.
        towards = torch.cat(
            [F.normalize(to_sun)[:, None], F.normalize(to_moon)[:, None], ground], 1
        )
        strength = torch.cat([scene.illumination[:, None], moon_e[:, None], ground_e], 1)
        towards = F.rotate(scene.middle[:, None], towards)
        rays = self.coarse_rays[camera]
        cosine = torch.einsum("bhwi,bsi->bhws", rays, towards).clamp(-1, 1)
        at_30, decades, floor = (x[:, None, None, None] for x in self.stray[camera].unbind(-1))
        passed = at_30 * 10 ** (decades * (30 - torch.rad2deg(torch.acos(cosine))) / 10) + floor
        glare = torch.einsum("bhws,bs->bhw", passed, strength)
        glare = glare * (self.sun_flux * self.pixel_e[camera])[:, None, None]
        # The light falls off exponentially, so its logarithm is what interpolates well.
        coarse = glare.clamp_min(1e-9).log().float()
        out = (self.blend_rows @ coarse @ self.blend_columns.T).exp_()
        if self.sun_streaks[camera].any():
            self._add_sun_streaks(scene, to_sun, out)
        if any(c.dust for c in self.configs):
            out *= 1 + 3 * self.map("dust", camera)  # dust shines when light falls on it
        self._add_ghosts(scene, ((to_sun, scene.illumination), (to_moon, moon_e)), out)
        return out

    def _add_sun_streaks(self, scene: Scene, to_sun: Tensor, image: Tensor) -> None:
        """Lines of light through the place of the Sun, up to 60 degrees outside the image."""
        ray = F.rotate(scene.middle, F.normalize(to_sun))
        strong = self.sun_streaks[scene.camera]
        frame = ((ray[:, 2] > 0.5) & (scene.illumination > 0) & (strong > 0)).nonzero()[:, 0]
        if not len(frame):
            return
        camera, ray = scene.camera[frame], ray[frame]
        flat = ray[:, :2] / ray[:, 2:] * self.lens.focal[camera, None] + self.lens.center[camera]
        at = torch.arange(6, device=self.device)[None]  # the same scratches in every frame
        u = scatter(at, self.seeds[camera][:, None] + 7919 * 62)
        lines = defects.streaks_of_light(flat, u, self.height, self.width)
        image[frame] *= 1 + strong[frame].float()[:, None, None] * lines

    def _add_ghosts(self, scene: Scene, sources, image: Tensor) -> None:
        """Even discs of light, each a reflection of a bright body in or near the field."""
        if not self.ghosts.numel():
            return
        row = torch.arange(self.height, device=self.device)[:, None]
        column = torch.arange(self.width, device=self.device)
        for offset, strength in sources:
            ray = F.rotate(scene.middle, F.normalize(offset))
            inside = torch.acos(ray[:, 2].clamp(-1, 1)) < 1.3 * self.lens.reach[scene.camera]
            frame = (inside & (strength > 0)).nonzero()[:, 0]
            if not len(frame):
                continue
            camera = scene.camera[frame]
            center = self.lens.center[camera]
            spot = self.lens.project(ray[frame], camera) - center
            energy = self.sun_flux * strength[frame] * self.collect[camera]
            for k in range(self.ghosts.shape[1]):
                scale, radius, fraction = self.ghosts[camera, k].unbind(-1)
                x, y = (center + scale[:, None] * spot).float()[:, :, None, None].unbind(1)
                level = energy * fraction / (math.pi * radius.square())
                disc = 0.5 + radius.float()[:, None, None] - torch.hypot(column - x, row - y)
                image.index_add_(0, frame, disc.clamp_(0, 1) * level.float()[:, None, None])

    # ------------------------------------------------------------ detector

    def expose(
        self,
        light: Tensor,
        camera: Tensor,
        generator: torch.Generator | None,
        temperature: Tensor | None = None,
        seconds: Tensor | None = None,
        hot: Tensor | None = None,
    ) -> Tensor:
        """Turn expected photoelectrons into raw counts. Without a generator there is no noise.

        ``temperature`` [B] replaces the configured one, which only affects dark current.
        ``seconds`` [B] is when each frame was taken, which decides the state of blinking pixels.
        ``hot`` [B] is an extra fraction of pixels that radiation has turned hot. Pixels that are
        hot at one fraction are also hot at any larger one.
        """

        def each(x: Tensor) -> Tensor:
            return x[camera][:, None, None]

        dark = self.map("dark", camera)
        if hot is not None and hot.any():
            dark = dark + self._new_hot_pixels(camera, hot)
        if temperature is not None:
            warmer = (temperature - self.base_temperature[camera]) / self.dark_doubling[camera]
            dark = dark * torch.exp2(warmer).float()[:, None, None]
        charge = light + dark
        if self.smear[camera].any():
            charge += each(self.smear) * light.mean(1, keepdim=True)
        if seconds is not None:
            self._blink(charge, camera, seconds)
        if generator is not None:
            charge = self._shot_noise(charge, camera, generator)
            if self.hits.any():
                charge += self._radiation(camera, generator)
        if self.charge_trail[camera].any():
            charge = defects.trail(charge, each(self.charge_trail))
        if self.blooming[camera].any():
            charge = defects.bloom(charge, each(self.full_well), each(self.blooming))
        charge = torch.minimum(charge, each(self.full_well))
        if generator is not None:
            normal = torch.randn_like(charge, generator=generator)
            charge += normal.mul_(self.map("loud", camera)).mul_(each(self.read_noise))
            if self.row_noise.any():
                row = torch.randn(
                    len(charge), self.height, 1, generator=generator, device=charge.device
                )
                charge += row * each(self.row_noise)
            if self.band_noise[camera].any():
                u = torch.rand(len(charge), 2, generator=generator, device=charge.device)
                charge += defects.bands(self.height, u) * each(self.band_noise)
        charge = charge + self.map("column", camera)
        counts = charge.div_(each(self.gain)).add_(each(self.black)).round_()
        return counts.clamp_(0, self.top).to(torch.uint16)

    def _new_hot_pixels(self, camera: Tensor, fraction: Tensor) -> Tensor:
        """Extra dark charge [B, H, W] of pixels damaged since the camera was made."""
        pixel = torch.arange(self.height * self.width, device=self.device)
        pixel = pixel.view(1, self.height, self.width)
        seed = self.seeds[camera][:, None, None]
        damaged = scatter(pixel, seed + 7919 * 25) < fraction[:, None, None]
        size = -torch.log1p(-scatter(pixel, seed + 7919 * 26).clamp(max=1 - 1e-9))
        return (damaged * size).float() * self.hot_charge[camera][:, None, None]

    def _blink(self, charge: Tensor, camera: Tensor, seconds: Tensor) -> None:
        """Add the charge of blinking pixels that are at their upper level now."""
        blink = self.map("blink", camera).expand(charge.shape)
        frame, row, column = blink.nonzero(as_tuple=True)
        if not len(frame):
            return
        pixel, seed = row * self.width + column, self.seeds[camera[frame]]
        phase = scatter(pixel, seed + 7919 * 22)
        turn = (seconds[frame] / self.dwell[camera[frame]] + phase).floor().long()
        up = scatter(pixel + 1000003 * (turn % 2**20), seed + 7919 * 23) < 0.5
        charge[frame[up], row[up], column[up]] += blink[frame[up], row[up], column[up]]

    def _shot_noise(self, mean: Tensor, camera: Tensor, generator: torch.Generator) -> Tensor:
        """Poisson noise. Above a mean of 1000 a normal distribution stands in for it."""
        if not self.shot.any():
            return mean
        many = mean > 1000
        noisy = torch.poisson(mean.masked_fill(many, 0), generator=generator)
        bright = many.flatten(1).any(1).nonzero()[:, 0]
        if len(bright):
            m = mean[bright]
            normal = torch.randn_like(m, generator=generator)
            normal = normal.mul_(m.sqrt()).add_(m)
            noisy[bright] = torch.where(many[bright], normal, noisy[bright])
        if self.shot.all():
            return noisy
        return torch.where(self.shot[camera][:, None, None], noisy, mean)

    def _radiation(self, camera: Tensor, generator) -> Tensor:
        """Straight tracks left by charged particles."""
        count = torch.poisson(self.hits[camera], generator=generator).long()
        frame = torch.arange(len(camera), device=self.device).repeat_interleave(count)
        u = torch.rand(5, len(frame), generator=generator, dtype=torch.float64, device=self.device)
        # A particle through a layer a pixel deep at a random slant, up to about 30 pixels.
        length = (torch.tan(torch.asin(u[2].sqrt().clamp(max=0.9995)))).clamp(0.5, 30)
        points = (2 * length).ceil().long()
        which = torch.arange(len(frame), device=self.device).repeat_interleave(points)
        order = torch.arange(len(which), device=self.device) - (points.cumsum(0) - points)[which]
        along = (order + 0.5) / points[which] * length[which]
        angle = 2 * math.pi * u[3][which]
        x = (u[0][which] * self.width + along * torch.cos(angle)).floor().long()
        y = (u[1][which] * self.height + along * torch.sin(angle)).floor().long()
        # Charge per pixel crossed varies from hit to hit, with a long tail.
        per_pixel = self.hit_charge[camera[frame]] * -torch.log1p(-u[4].clamp(max=1 - 1e-9))
        charge = (per_pixel * length / points)[which]
        inside = (x >= 0) & (x < self.width) & (y >= 0) & (y < self.height)
        index = (frame[which] * self.height + y) * self.width + x
        fixed = torch.zeros(
            len(camera) * self.height * self.width, dtype=torch.int32, device=self.device
        )
        fixed.index_add_(0, index[inside], (charge[inside].clamp(max=BRIGHTEST) * FIXED).int())
        return (fixed.float() / FIXED).view(len(camera), self.height, self.width)

    def render(
        self,
        scene: Scene,
        generator: torch.Generator | None = None,
        passed: Tensor | None = None,  # [B], fraction of the light that a worn camera still sees
        temperature: Tensor | None = None,  # [B], degC
        hot: Tensor | None = None,  # [B], fraction of pixels that radiation has turned hot
    ) -> Tensor:
        """Raw frames [B, H, W], uint16."""
        parts = [torch.empty(0, self.height, self.width, dtype=torch.uint16, device=self.device)]
        for i in range(0, len(scene), self.batch):
            at = slice(i, i + self.batch)
            part = scene[at]
            light = self.light(part)
            if passed is not None:
                light *= passed[at, None, None].float()
            warm = None if temperature is None else temperature[at]
            new = None if hot is None else hot[at]
            time = part.years * YEAR
            parts.append(self.expose(light, part.camera, generator, warm, time, new))
        return torch.cat(parts)
