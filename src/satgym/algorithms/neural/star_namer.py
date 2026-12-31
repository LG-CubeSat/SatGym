"""A star tracker that recognises stars with integrate-and-fire neurons.

The catalogue star tracker compares angles between stars with a table, within a hundredth of a degree.
It fails when the lens has moved more than that since its calibration. Here a spiking network
gives every spot in the image its name in the catalogue, or says that it is no star, from the
pattern of spots around it. Enough names that agree then give the attitude, as exactly as the
spots were measured.

Every neuron adds up what it receives for one image and fires while its potential is above its
threshold, up to 15 times, without a leak, like those in :mod:`spiking_tracker`. Weights have 8
bits. The network is too large for one AKD1500.
"""

from __future__ import annotations

import math

import torch
from torch import Tensor, nn
from torch.nn import functional as nnf
from torch.utils.checkpoint import checkpoint

from satgym import frames as F
from satgym.algorithms.determination.star_tracker import (
    LIGHT_SPEED,
    SpotFinder,
    Spots,
    StarFix,
    calibration,
)
from satgym.algorithms.determination.wahba import davenport
from satgym.algorithms.neural.spiking_tracker import IFLayer, _Fire, _whole
from satgym.optics.catalog import StarCatalog
from satgym.optics.geometry import Lens
from satgym.optics.renderer import photon_flux

BIN = 6.5e-4  # rad between neighbouring synapses for distance, about one pixel
BINS = 800  # up to 30 degrees


def star_table(band_nm, names: int = 0) -> tuple[Tensor, Tensor]:
    """Star numbers in the catalogue from bright to faint, as this camera sees them, and the
    camera's magnitude. ``names`` keeps only the brightest."""
    c = StarCatalog.load(9.0)
    flux = photon_flux(c.magnitude, c.color, tuple(band_nm))
    zero = photon_flux(torch.zeros(1).double(), torch.zeros(1).double(), tuple(band_nm))
    magnitude = -2.5 * torch.log10(flux / zero)
    order = magnitude.argsort()[: names or None]
    return order, magnitude[order]


class Pairs:
    """How far apart the spots of each image are, as places on a row of synapses."""

    def __init__(self, seen: Tensor, found: Tensor):
        k = seen.shape[1]
        gap = (seen[:, :, None] - seen[:, None]).norm(dim=-1).float()
        at = (2 * torch.asin((gap / 2).clamp(max=1)) / BIN).clamp(max=BINS - 1.001)
        self.low = at.long()  # [B, K, K]
        self.part = at - self.low
        self.there = found[:, None] & found[:, :, None]
        self.there &= ~torch.eye(k, dtype=torch.bool, device=seen.device)
        self.found = found


class Exchange(IFLayer):
    """Neurons that receive the spikes of the other spots through synapses whose strength depends
    on the distance, and the earlier spikes of their own spot."""

    def __init__(self, before: int, own: int, after: int, lanes: int):
        super().__init__(lanes + own, after, 0, bits=8)
        self.send = nn.Parameter(torch.randn(lanes, before) / math.sqrt(before))
        self.reach = nn.Parameter(torch.randn(BINS, lanes) / 3)

    def gather(self, spikes: Tensor, pairs: Tensor) -> Tensor:
        """What arrives at every spot from the others, [B, K, lanes]."""
        sent = nnf.linear(spikes, _whole(self.send, 127)[0] / 64)
        part = pairs.part[..., None].to(sent.dtype)
        there = pairs.there[..., None]
        strength = nnf.embedding(pairs.low, self.reach).to(sent.dtype) * (1 - part)
        strength = strength + nnf.embedding(pairs.low + 1, self.reach).to(sent.dtype) * part
        return (strength * there * sent[:, None]).sum(2)


class StarNamer(nn.Module):
    """Spots [B, K] to scores [spots, names + 1] for all spots found. The last name is "no star".

    ``width`` neurons per spot and layer, ``lanes`` that carry spikes between spots.
    """

    # Names for every spot, names that form pairs, and attitudes to try, in :class:`NamedStars`.
    GUESSES, TOP, TRIES = 2, 24, 1

    def __init__(self, names: int = 8192, width: int = 1024, lanes: int = 192, depth: int = 4):
        super().__init__()
        self.settings = {"names": names, "width": width, "lanes": lanes, "depth": depth}
        self.names = names
        self.first = IFLayer(3 * BINS, width, 0, bits=8)
        self.trade = nn.ModuleList(
            Exchange(width, 2 * width if k else width, width, lanes) for k in range(depth)
        )
        self.think = nn.ModuleList(IFLayer(width, width, 0, bits=8) for _ in range(depth))
        self.last = IFLayer(2 * width, width, 0, bits=8)
        self.name = nn.Linear(width, names + 1)

    def around(self, light: Tensor, pairs: Pairs) -> Tensor:
        """Events for every spot, one for each other spot: the first row of synapses takes all
        of them, the second the brighter ones, the third the brightest of the image."""
        n, k = light.shape
        out = torch.zeros(n * k, 3 * BINS, device=light.device)
        b, i, j = pairs.there.nonzero(as_tuple=True)
        row, low, part = b * k + i, pairs.low[b, i, j], pairs.part[b, i, j]
        order = light.argsort(1, descending=True).argsort(1)
        chosen = (torch.ones_like(part), light[b, j] > light[b, i], order[b, j] < 12)
        for m, use in enumerate(chosen):
            at = m * BINS + low
            out.index_put_((row, at), (1 - part) * use, accumulate=True)
            out.index_put_((row, at + 1), part * use, accumulate=True)
        return out[pairs.found.flatten()]

    def forward(self, seen: Tensor, light: Tensor, found: Tensor) -> Tensor:
        """``seen`` are unit vectors [B, K, 3] and ``light`` is the brightness of the spots."""
        n, k = found.shape
        pairs, self.fired = Pairs(seen, found), []

        def fire(layer, x: Tensor) -> Tensor:
            v = nnf.linear(x, layer.whole_weight() / 64)
            first, step = self._thresholds(layer, v)
            s = _Fire.apply(v * (1 / step).to(v.dtype) - (first / step).to(v.dtype), layer.most)
            self.fired.append(s.detach())
            return s / 4

        s = fire(self.first, self.around(light, pairs))
        old = None
        for trade, think in zip(self.trade, self.think, strict=True):
            every = s.new_zeros(n, k, s.shape[-1])
            every[found] = s
            if self.training:
                heard = checkpoint(trade.gather, every, pairs, use_reentrant=False)
            else:
                heard = trade.gather(every, pairs)
            own = s if old is None else torch.cat([s, old], -1)
            new = fire(trade, torch.cat([heard[found], own], -1))
            old, s = s, fire(think, new)
        return self.name(fire(self.last, torch.cat([s, old], -1)))

    @staticmethod
    def _thresholds(layer: IFLayer, v: Tensor) -> tuple[Tensor, Tensor]:
        mean, spread = layer.mean, layer.spread
        if layer.training and not layer.fixed:
            var, mean = torch.var_mean(v[::4].float(), 0, correction=0)
            spread = (var + 1e-4).sqrt()
            with torch.no_grad():
                layer.mean.lerp_(mean, 0.02)
                layer.spread.lerp_(spread, 0.02)
        step = spread / layer.gain.abs().clamp_min(1e-3)
        return mean - layer.charge * step, step


class StarSpots:
    """Endless made-up lists of spots with their names, for training :class:`StarNamer`.

    Every image has its own lens error, noise, blur, missing stars, false stars and junk, and in
    a quarter of them the Earth covers one side. With ``moving`` the craft turns at up to 11 deg/s,
    so stars are drawn out into streaks: they stand out less, are placed less exactly along the
    streak, and are now and then found twice. The sizes of these effects are guesses.
    """

    def __init__(
        self, camera, names: int, spots: int = 48, lenses: int = 2048, device="cuda", moving=False
    ):
        self.device, self.spots, self.names, self.camera = device, spots, names, camera
        self.moving = moving
        table, magnitude = star_table(camera.band_nm)
        keep = magnitude < 7.2
        catalog = StarCatalog.load(9.0)
        self.star = catalog.at(torch.full((int(keep.sum()),), 35.6).double(), table[keep])
        self.star = self.star.to(device)
        self.magnitude = magnitude[keep].float().to(device)
        g = torch.Generator().manual_seed(1)
        shift = (2 * torch.randn(lenses, 2, generator=g)).tolist()
        error = (2.5 * torch.rand(lenses, generator=g) ** 1.5).tolist()  # pixels
        true = [
            camera.model_copy(update={"principal_offset_px": s, "calibration_error_px": e})
            for s, e in zip(shift, error, strict=True)
        ]
        self.lens, self.belief = Lens(true, device), Lens([calibration(c) for c in true], device)
        self.reach = math.cos(math.radians(camera.half_diagonal_deg))

    @torch.no_grad()
    def batch(self, n: int, hard: float = 1.0) -> tuple[Tensor, ...]:
        """Unit vectors [n, K, 3], brightness, whether there is a spot, its name, and attitudes."""
        d, size = self.device, self.lens.width

        def even(low: float, high: float) -> Tensor:
            return low + (high - low) * torch.rand(n, device=d)

        q = F.normalize(torch.randn(n, 4, device=d, dtype=torch.float64))
        axis = F.to_dcm(q)[:, 2].float()
        frame, star = (axis @ self.star.float().mT > self.reach).nonzero(as_tuple=True)
        beta = 1e-4 * F.normalize(torch.randn(n, 3, device=d, dtype=torch.float64))
        lens = torch.randint(0, self.lens.n, (n,), device=d)
        u = F.rotate(q[frame], F.normalize(self.star[star] + beta[frame]))
        place = self.lens.project(u, lens[frame])
        # Vignetting, colours and sensitivity change how bright a star looks.
        away = (place / (size / 2) - 1).square().sum(-1).float()
        magnitude = self.magnitude[star] + even(0.05, 0.3)[frame] * torch.randn(len(star), device=d)
        magnitude = magnitude + even(0, 0.7)[frame] * away / 2
        here = torch.rand(len(star), device=d) > (hard * even(0, 0.4))[frame]
        frame, star, place, magnitude, u = (x[here] for x in (frame, star, place, magnitude, u))

        def extra(most: float, bright: float, faint: float):
            count = torch.poisson(hard * most * torch.rand(n, device=d) ** 2).long()
            who = torch.arange(n, device=d).repeat_interleave(count)
            m = bright + (faint - bright) * torch.rand(len(who), device=d)
            return who, torch.rand(len(who), 2, device=d, dtype=torch.float64) * size, m

        limit = even(4.6, 7.0)  # the faintest star that stands out from the noise
        objects = extra(40, 2.5, 6.5)
        junk, where, _ = extra(40, 0, 1)
        dim = limit[junk] - 1.2 * torch.rand(len(junk), device=d) ** 2
        frame = torch.cat([frame, objects[0], junk])
        place = torch.cat([place, objects[1], where])
        magnitude = torch.cat([magnitude, objects[2], dim])
        name = torch.full((len(frame),), self.names, device=d)
        name[: len(star)] = star.clamp(max=self.names)

        snr = 6 * 10 ** (0.4 * (limit[frame] - magnitude))
        blur = (1.3 * even(0.95, 2.8)[frame] / snr).square() + even(0.02, 0.25)[frame].square()
        # Now and then another star or a hot pixel pulls a spot aside.
        pulled = torch.rand(len(frame), device=d) < 0.04
        blur = (blur + pulled).sqrt()[:, None]
        place = place + blur * torch.randn_like(place)
        if self.moving:
            frame, place, snr, name = self._streak(u, lens, frame, place, snr, name, n)
        seen = (snr * (1 + 0.15 * torch.randn(len(snr), device=d)) > 6) & (
            (place > 4) & (place < size - 5)
        ).all(-1)
        turn = 2 * math.pi * torch.rand(n, device=d)
        edge = torch.where(torch.rand(n, device=d) < 0.25 * hard, even(-0.3, 1.0), 9.0)
        x, y = (place / (size / 2) - 1).float().unbind(-1)
        seen &= x * torch.cos(turn[frame]) + y * torch.sin(turn[frame]) < edge[frame]

        frame, place, snr, name = frame[seen], place[seen], snr[seen], name[seen]
        # The brightest spots of every image, brightest first.
        order = snr.argsort(descending=True)
        order = order[frame[order].argsort(stable=True)]
        frame = frame[order]
        count = torch.bincount(frame, minlength=n)
        rank = torch.arange(len(frame), device=d) - (count.cumsum(0) - count)[frame]
        order, frame, rank = (v[rank < self.spots] for v in (order, frame, rank))
        shape = (n, self.spots)
        found = torch.zeros(shape, dtype=torch.bool, device=d)
        found[frame, rank] = True
        light, names = torch.zeros(shape, device=d), torch.zeros(shape, dtype=torch.long, device=d)
        light[frame, rank], names[frame, rank] = snr[order], name[order]
        out = torch.zeros(*shape, 3, dtype=torch.float64, device=d)
        out[frame, rank] = self.belief.unproject(place[order], lens[frame])
        return out, light, found, names, q

    def _streak(self, u, lens, frame, place, snr, name, n: int):
        """What turning does to the spots of real stars, which come first and point along ``u`` in
        the camera frame."""
        d, stars = self.device, len(u)

        def even(low: float, high: float) -> Tensor:
            return low + (high - low) * torch.rand(n, device=d)

        # As the recordings of moving craft: half up to 4 deg/s, half from there to 11.5 deg/s.
        slow = torch.exp(even(math.log(0.001), math.log(0.07)))
        rate = torch.where(torch.rand(n, device=d) < 0.5, slow, even(0.07, 0.2))
        turn = F.normalize(torch.randn(n, 3, device=d, dtype=torch.float64)) * rate[:, None]
        who = frame[:stars]
        half = torch.linalg.cross(turn[who], u) * self.camera.exposure_s / 2
        start, end = (self.lens.project(F.normalize(u + x), lens[who]) for x in (half, -half))
        trail = end - start
        length = trail.norm(dim=-1).float()

        # The light spreads along the streak and stands out less.
        faded = snr[:stars] / (1 + length / even(2, 5)[who]).sqrt()
        # The finder may settle anywhere along it.
        slide = torch.randn(stars, device=d) * even(0.02, 0.2)[who]
        moved = place[:stars] + trail * slide[:, None]
        # A long streak can be found twice.
        twice = torch.rand(stars, device=d) < 0.5 * (1 - torch.exp(-length / 20))
        side = torch.where(torch.rand(stars, device=d) < 0.5, -1.0, 1.0)
        along = side * (0.25 + 0.25 * torch.rand(stars, device=d))
        again = (moved + trail * along[:, None])[twice]
        weaker = faded[twice] * (0.6 + 0.3 * torch.rand(int(twice.sum()), device=d))

        frame = torch.cat([frame, who[twice]])
        place = torch.cat([moved, place[stars:], again])
        snr = torch.cat([faded, snr[stars:], weaker])
        name = torch.cat([name, name[:stars][twice]])
        return frame, place, snr, name


class NamedStars:
    """Attitude from the names that a :class:`StarNamer` gives to spots.

    With more than one ``tries``, the attitudes with the most votes are all compared with the
    catalogue, and the one where the most spots lie on stars wins. It needs fewer right names: it
    also counts when chance would hardly ever put that many spots on stars.
    """

    LOOSE = 5e-3  # rad; a badly known lens moves stars by several pixels
    # With several tries: how many right names there have to be, if the logarithm of the odds against
    # so many spots on stars by chance is at least so much. From 6,144 images of defective cameras.
    PROOF = ((4, 15.0), (3, 21.0), (2, 30.0))
    LENS = (1.5, 1.5, 1.0)  # error of the attitude for each radian that stars typically miss by

    def __init__(
        self, names: int, band_nm, device="cpu", guesses: int = 2, top: int = 24, tries: int = 1
    ):
        self.device, self.names, self.guesses, self.top = device, names, guesses, top
        self.tries = tries
        self.order, magnitude = star_table(band_nm)
        self.order = self.order[magnitude < 6.8]
        self.catalog, self.years = StarCatalog.load(9.0), None

    def _stars(self, years: Tensor) -> Tensor:
        year = round(float(years.double().mean()), 1)
        if year != self.years:
            self.years = year
            at = torch.full((len(self.order),), year).double()
            self.star = self.catalog.at(at, self.order).to(self.device)
        return self.star

    def solve(self, spots: Spots, seen: Tensor, scores: Tensor, years, motion, focal) -> StarFix:
        """``scores`` [spots found, names + 1], ``motion`` for aberration, ``focal`` in pixels."""
        star, d = self._stars(years), self.device
        n, k = spots.found.shape
        beta, m = motion / LIGHT_SPEED, self.guesses  # names for every spot
        likely, name = scores.float().softmax(-1)[:, : self.names].topk(m, -1)
        p = torch.zeros(n, k, m, device=d)
        who = torch.zeros(n, k, m, dtype=torch.long, device=d)
        p[spots.found], who[spots.found] = likely, name
        ref = F.normalize(star[who] + beta[:, None, None])  # [B, K, M, 3]
        flat_p, flat_ref = p.flatten(1), ref.flatten(1, 2)
        flat_seen = seen[:, :, None].expand(n, k, m, 3).flatten(1, 2)

        # Every two names suggest an attitude, if their stars are as far apart as the spots.
        best = flat_p.topk(min(self.top, m * k), -1)
        i, j = torch.triu_indices(best.indices.shape[1], best.indices.shape[1], 1, device=d)
        pick = lambda x, at: x.gather(1, best.indices[:, at, None].expand(-1, -1, 3))
        a, b, c, e = (
            pick(x, at) for x, at in ((flat_seen, i), (flat_seen, j), (flat_ref, i), (flat_ref, j))
        )
        angle, true = (
            2 * torch.asin(((x - y).norm(dim=-1) / 2).clamp(max=1)) for x, y in ((a, b), (c, e))
        )
        fits = ((angle - true).abs() < self.LOOSE) & (angle > 0.035) & (true > 0.035)
        fits &= (best.values[:, i] > 0.02) & (best.values[:, j] > 0.02)

        def axes(u: Tensor, v: Tensor) -> Tensor:
            mid, across = F.normalize(u + v), F.normalize(v - u)
            return torch.stack([mid, across, F.cross(mid, across)], -1)

        C = axes(a, b) @ axes(c, e).mT  # [B, P, 3, 3]
        kind = (
            torch.float32 if self.tries > 1 else torch.float64
        )  # there are many, and it is enough
        turned = flat_ref.to(kind)[:, None] @ C.to(kind).mT
        gap = (turned - flat_seen.to(kind)[:, None]).norm(dim=-1)  # [B, P, MK]
        votes = (flat_p[:, None] * (gap < self.LOOSE)).unflatten(-1, (k, m)).amax(-1).sum(-1)
        votes = torch.where(fits, votes, -1.0)
        score, top = votes.topk(min(self.tries, votes.shape[1]), -1)  # [B, T]
        t = score.shape[1]
        q = F.from_dcm(C.gather(1, top[..., None, None].expand(-1, -1, 3, 3)).flatten(0, 1))
        ok = score.flatten() > 0

        # Names that agree with it. From here on every attitude to try is a row of its own.
        each = lambda x: x.repeat_interleave(t, 0)
        flat_seen, flat_ref, flat_p, seen, beta = map(
            each, (flat_seen, flat_ref, flat_p, seen, beta)
        )
        found, snr = each(spots.found), each(spots.snr)
        moved = F.rotate(F.conj(q)[:, None], flat_seen)
        agree = ((moved - flat_ref).norm(dim=-1) < self.LOOSE) & (flat_p > 0.02)
        named = agree.unflatten(1, (k, m)).any(-1).sum(-1)
        noise = (1.3 / snr.clamp_min(1)).square() + 0.05**2
        noise = noise / each(focal)[:, None] ** 2
        # Then every spot that lies on a bright star, with a limit that follows the lens error.
        reach = torch.full((n * t,), self.LOOSE, device=d, dtype=torch.float64)
        for _ in range(5):
            u = F.normalize(F.rotate(F.conj(q)[:, None], seen) - beta[:, None])
            at = (u.float() @ star.float().mT).argmax(-1)
            r = F.normalize(star[at] + beta[:, None])
            gap = (F.rotate(q[:, None], r) - seen).norm(dim=-1)
            match = found & (gap < reach[:, None])
            count = match.sum(-1)
            middle = torch.where(match, gap, torch.nan).nanmedian(-1).values.nan_to_num(self.LOOSE)
            error = noise + (0.6 * middle[:, None]).square()
            weight = torch.where(match, 1 / (error + gap.square()), 0.0)
            new = davenport(seen, r, weight / weight.sum(-1, keepdim=True).clamp_min(1e-30))
            q = torch.where((ok & (count >= 3))[:, None], new, q)
            used, reach = reach, (3.5 * middle).clamp(4e-4, self.LOOSE)
        if t > 1:
            # Poisson: so many spots on stars, where chance puts ``usual``.
            usual = found.sum(-1) * len(star) * used.square() / 4
            luck = count * torch.log(count / usual).clamp_min(0) - (count - usual)
            luck = torch.where(ok, torch.nan_to_num(luck), -1.0)
            best = luck.unflatten(0, (n, t)).argmax(-1) + t * torch.arange(n, device=d)
            q, seen, match, error, middle = (x[best] for x in (q, seen, match, error, middle))
            ok, named, count, luck = (x[best] for x in (ok, named, count, luck))
            self.luck, self.raw, self.count = luck, named, count
            sure = [(named >= least) & (luck > odds) for least, odds in self.PROOF]
            named = torch.where(torch.stack(sure).any(0), named.clamp_min(4), 0)
        ok = ok & (named >= 4) & (count >= 4)
        eye = torch.eye(3, dtype=torch.float64, device=d)
        info = (
            torch.where(match, 1 / error, 0.0)[..., None, None]
            * (eye - seen[..., None] * seen[..., None, :])
        ).sum(1)
        info = torch.where(ok[:, None, None], info, eye)
        spread = torch.linalg.inv(info).diagonal(dim1=-2, dim2=-1).clamp_min(0)
        # A lens that sits a little aside moves all stars alike, which no star can show. But the
        # same wear also changes the scale, and then the stars fit badly.
        lens = middle[:, None] * middle.new_tensor(self.LENS)
        spread = (spread + lens.square()).sqrt()
        return StarFix(F.canonical(q), spread, ok, torch.where(ok, named, 0))


class NamingTracker:
    """:class:`StarNamer` behind the same interface as the catalogue star tracker."""

    def __init__(self, net: StarNamer, cameras, device="cpu", spots: int = 48, finder=None):
        self.net, self.device = net.to(device).eval(), device
        self.cameras = [calibration(c) for c in cameras]
        self.lens = Lens(self.cameras, device)
        self.finder = finder or SpotFinder(cameras[0], keep=spots, device=device)
        self.stars = NamedStars(
            net.names, cameras[0].band_nm, device, net.GUESSES, net.TOP, net.TRIES
        )

    def reset(self, index: Tensor, cameras=None) -> None:
        if cameras is not None:
            for i, c in zip(index.tolist(), cameras, strict=True):
                self.cameras[i] = calibration(c)
            self.lens = Lens(self.cameras, self.device)

    @torch.no_grad()
    def __call__(self, images, years, motion=None, camera=None, chunk: int = 0) -> StarFix:
        b, d = len(images), self.device
        chunk = chunk or (8 if self.net.TRIES > 1 else 32 if str(d) == "cpu" else 128)
        camera = torch.arange(b, device=d) % self.lens.n if camera is None else camera.to(d)
        motion = torch.zeros(b, 3).double().to(d) if motion is None else motion.to(d)
        parts = []
        for k in range(0, b, chunk):
            s = slice(k, k + chunk)
            spots = self.finder(images[s].to(d))
            lens = camera[s]
            seen = self.lens.unproject(spots.pixel, lens[:, None].expand(spots.found.shape))
            scores = self.net(seen, spots.snr, spots.found)
            self.spots, self.scores = spots, scores
            fix = self.stars.solve(spots, seen, scores, years[s], motion[s], self.lens.focal[lens])
            parts.append(fix)
        return StarFix(
            *(torch.cat([getattr(p, f) for p in parts]) for f in StarFix.__annotations__)
        )
