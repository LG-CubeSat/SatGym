"""PyTorch datasets over recordings and live simulations.

Every batch is ``{"inputs": ..., "targets": ...}``. Inputs hold only what flight software could
know. Targets hold ground truth: attitude, rates, orbit, reference directions, sensor biases,
fault severities and actuator torque.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterator, Sequence

import numpy as np
import torch
from torch import Tensor
from torch.utils.data import (
    BatchSampler,
    DataLoader,
    Dataset,
    IterableDataset,
    RandomSampler,
    SequentialSampler,
)

from cubesat_adcs import frames as F
from cubesat_adcs.batching import put
from cubesat_adcs.config import ScenarioTemplate
from cubesat_adcs.data.store import TrajectoryStore
from cubesat_adcs.optics.renderer import scatter
from cubesat_adcs.sensors.bank import Observation
from cubesat_adcs.sensors.models import StarCamera
from cubesat_adcs.simulation import Simulation
from cubesat_adcs.truth import Truth

NEVER = 1e3  # s, the age given to a sensor that has not reported yet; infinity breaks networks


def truth_targets(t: Truth) -> dict[str, Tensor]:
    """The state and reference vectors to learn, as float32. ``*_N`` directions are unit."""
    out = {
        "q_BN": F.canonical(t.q_BN),
        "omega_B": t.omega_B,
        "position_N": t.position_N,
        "velocity_N": t.velocity_N,
        "sun_direction_N": F.normalize(t.sun_offset_N),
        "nadir_direction_N": -F.normalize(t.position_N),
        "field_N": t.field_N,
        "illumination": t.illumination,
        "actuator_torque_B": t.actuator_torque_B,
        "time": t.time,
    }
    return {k: v.float() for k, v in out.items()}


class _Batched(Dataset):
    """Datasets that fetch whole batches at once. ``dataset[5]`` still gives one item."""

    split: str
    epoch = 0

    def batch(self, index: np.ndarray) -> dict:
        raise NotImplementedError

    def __getitem__(self, index: int | Sequence[int]) -> dict:
        if isinstance(index, (int, np.integer)):
            if not -len(self) <= index < len(self):
                raise IndexError(index)
            return _first(self.batch(np.array([index % len(self)])))
        return self.batch(np.asarray(index))

    def set_epoch(self, epoch: int) -> None:
        """Draw new noise. The same epoch and indices always give the same batch."""
        self.epoch = epoch

    def loader(self, batch_size: int, shuffle: bool | None = None, seed: int = 0) -> DataLoader:
        """A DataLoader that asks for whole batches. Training data is shuffled by default."""
        shuffle = self.split == "train" if shuffle is None else shuffle
        order = torch.Generator().manual_seed(seed)
        sampler = RandomSampler(self, generator=order) if shuffle else SequentialSampler(self)
        return DataLoader(self, batch_size=None, sampler=BatchSampler(sampler, batch_size, False))


def _first(tree):
    return {k: _first(v) for k, v in tree.items()} if isinstance(tree, dict) else tree[0]


class FrameDataset(_Batched):
    """Single star camera images, rendered when asked for.

    Inputs: ``image`` [B, H, W], uint16. Targets: the camera's attitude ``q_SN`` and the state,
    all at the middle of the exposure, and ``severity`` of each fault type if there are faults.

    ``reorient`` turns the spacecraft to a new random attitude for every image, keeping its
    orbit and turn rate. A few trajectories then give endless different views. ``spots`` adds
    where everything that looks like a star is, see :meth:`Renderer.spots`.
    """

    def __init__(
        self,
        store: TrajectoryStore,
        split: str = "train",
        camera: str | None = None,
        device=None,
        seed: int = 0,
        reorient: bool = False,
        noise: bool = True,
        spots: bool = False,
    ):
        cameras = [n for n, kind in store.about["sensors"].items() if kind == "star_camera"]
        if camera is None and len(cameras) != 1:
            raise ValueError(f"name one of the cameras: {cameras}")
        self.store, self.split, self.name = store, split, camera or cameras[0]
        self.device = torch.device(device or ("cuda" if torch.cuda.is_available() else "cpu"))
        self.seed, self.reorient, self.noise, self.spots = seed, reorient, noise, spots
        self.trajectories = np.array(store.split(split), np.int64)
        self.data = store.sensors[self.name]
        if not len(self.trajectories):
            raise ValueError(f"the {split} split is empty")
        crew = [store.scenarios[i] for i in self.trajectories]
        self.model = StarCamera(self.name, crew, self.device)
        arrived = np.asarray(self.data["arrived"][self.trajectories])
        self.craft, self.sample = np.nonzero(arrived)

    def __len__(self) -> int:
        return len(self.craft)

    def batch(self, index: np.ndarray) -> dict:
        craft, sample = self.craft[index], self.sample[index]
        turn = self._random_turns(index) if self.reorient else None
        image, targets = self.render(craft, sample, turn, index)
        targets["trajectory"] = torch.from_numpy(self.trajectories[craft]).to(self.device)
        return {"inputs": {"image": image}, "targets": targets}

    def _random_turns(self, index: np.ndarray) -> Tensor:
        at = torch.from_numpy(index).to(self.device)
        key = torch.tensor((self.seed * 1000003 + self.epoch) % 2**31, device=self.device)
        a, b, c = (scatter(at * 4 + k, key) for k in range(3))
        two_pi = 2 * math.pi
        return torch.stack(
            [
                (1 - a).sqrt() * torch.sin(two_pi * b),
                (1 - a).sqrt() * torch.cos(two_pi * b),
                a.sqrt() * torch.sin(two_pi * c),
                a.sqrt() * torch.cos(two_pi * c),
            ],
            -1,
        )

    def render(
        self, craft: np.ndarray, sample: np.ndarray, turn: Tensor | None = None, key=()
    ) -> tuple[Tensor, dict[str, Tensor]]:
        """Images [B, H, W] and targets for samples of spacecraft within this split."""
        where, model = self.trajectories[craft], self.model
        targets = {}
        rows = self._rows(craft, sample)
        if turn is not None:
            rows.data[..., rows.layout.slices["q_BN"]] = F.mul(turn[:, None], rows.q_BN)
        camera = torch.from_numpy(craft).to(self.device)
        effects = {
            k.removeprefix("effect_"): torch.from_numpy(np.asarray(v[where, sample]))
            for k, v in self.data.items()
            if k.startswith("effect_")
        }
        effects = {k: v.to(self.device) for k, v in effects.items()}
        scene = model.scene(rows, camera, effects.get("tilt"))
        state = Truth(self._middle(rows, scene), rows.layout)
        targets = {"q_SN": F.canonical(scene.middle).float()} | truth_targets(state)
        targets["time"] = torch.from_numpy(self.data["time"][where, sample]).to(self.device).float()
        targets["hidden_share"] = model.renderer.hidden_share(scene)
        if self.spots:
            targets["spots"] = model.renderer.spots(scene)
        if "severity" in self.data:
            severity = torch.from_numpy(np.asarray(self.data["severity"][where, sample]))
            targets["severity"] = severity.to(self.device)

        frozen, shot = effects.pop("frozen", None), rows
        if frozen is not None and frozen.any():
            # The image shown is the one taken when the camera froze.
            began = self._freeze_start(where, sample)
            shot = self._rows(craft, began)
            if turn is not None:
                shot.data[..., rows.layout.slices["q_BN"]] = F.mul(turn[:, None], shot.q_BN)
        dead = effects.pop("dead", None)
        warm = None
        if model.warm_at.size:
            time = torch.from_numpy(self.data["time"][where, sample])
            warm = model.temperature_at(time, craft)
        generator = None
        if self.noise:
            entropy = [self.seed, self.epoch, *np.asarray(key, np.int64).tolist()]
            state = int(np.random.SeedSequence(entropy).generate_state(1, np.uint64)[0] >> 1)
            generator = torch.Generator(self.device).manual_seed(state)
        image = model.frames(shot, camera, generator, effects, warm)
        if dead is not None and dead.any():
            put(image, dead, 0)
        return image, targets

    def _rows(self, craft: np.ndarray, sample: np.ndarray) -> Truth:
        """Truth over each exposure [B, T], ending when the shutter closes."""
        where, model = self.trajectories[craft], self.model
        lag = model.exposure.cpu().numpy()[craft] / 2
        end = np.rint((self.data["time"][where, sample] + lag) * model.dynamics_hz).astype(int)
        ticks = (end[:, None] + np.arange(-model.history, 1)).clip(0)
        data = torch.from_numpy(self.store.truth[where[:, None], ticks]).to(self.device)
        return Truth(data, self.store.layout)

    def _middle(self, rows: Truth, scene) -> Tensor:
        """The truth row nearest the middle of each exposure, with the exact attitude."""
        back = (scene.span / 2).round().long()
        at = torch.arange(len(back), device=self.device)
        middle = rows.data[at, rows.data.shape[1] - 1 - back].clone()
        # Attitude of the body from that of the camera, undoing the same mounting.
        q_SB = F.mul(F.conj(rows.q_BN[:, -1]), scene.q_SN[:, -1])
        middle[:, rows.layout.slices["q_BN"]] = F.mul(scene.middle, F.conj(q_SB))
        return middle

    def _freeze_start(self, where: np.ndarray, sample: np.ndarray) -> np.ndarray:
        out = sample.copy()
        for j, (i, k) in enumerate(zip(where, sample, strict=True)):
            moving = np.flatnonzero(~self.data["effect_frozen"][i, : k + 1])
            out[j] = min(k, moving[-1] + 1) if len(moving) else 0
        return out


class SequenceDataset(_Batched):
    """Windows of sensor readings at the control rate, as flight software saw them.

    Inputs, for a window of S steps:

    - ``inputs[sensor]``: ``value`` [B, S, dim], ``age`` [B, S] in seconds and ``valid`` [B, S],
      the newest reading available at each step, repeated until a newer one arrives.
    - ``inputs["command"]`` [B, S, actuators]: the previous command.
    - ``inputs[camera]``, if asked for: ``image`` [B, F, H, W] with every frame that arrives in
      the window, ``step`` [B, F] when it arrives (-1 where there is none) and ``age``.

    Targets are the true state at each step [B, S, ...], plus ``bias.<sensor>`` and
    ``severity.<sensor>`` of the reading in use.
    """

    def __init__(
        self,
        store: TrajectoryStore,
        split: str = "train",
        sensors: Sequence[str] | None = None,  # all but cameras by default
        steps: int = 100,
        stride: int | None = None,  # between windows; by default they do not overlap
        device="cpu",
        seed: int = 0,
    ):
        kinds = store.about["sensors"]
        names = [n for n, k in kinds.items() if k != "star_camera"] if sensors is None else sensors
        if unknown := set(names) - set(kinds):
            raise ValueError(f"the recording has no sensors called {sorted(unknown)}")
        self.store, self.split, self.device = store, split, torch.device(device)
        self.cameras = {
            n: FrameDataset(store, split, n, device, seed)
            for n in names
            if kinds[n] == "star_camera"
        }
        self.sensors, self.steps = [n for n in names if n not in self.cameras], steps
        self.trajectories = np.array(store.split(split), np.int64)
        self.ticks = round(store.dynamics_hz / store.control_hz)
        grid = store.commands.shape[1] + 1
        if steps > grid:
            raise ValueError(f"windows of {steps} steps do not fit in {grid}")
        starts = np.arange(0, grid - steps + 1, stride or steps)
        self.craft = np.repeat(np.arange(len(self.trajectories)), len(starts))
        self.start = np.tile(starts, len(self.trajectories))
        self.clock = np.arange(grid) / store.control_hz
        self.held = {n: self._newest(n) for n in (*self.sensors, *self.cameras)}

    def _newest(self, name: str) -> np.ndarray:
        """Index of the newest usable sample at each control step [trajectory, step], or -1."""
        data, out = self.store.sensors[name], []
        for i in self.trajectories:
            there = np.flatnonzero(data["arrived"][i])
            at = np.searchsorted(data["ready"][i, there], self.clock + 1e-9, side="right") - 1
            out.append(np.where(at >= 0, there[at] if len(there) else 0, -1))
        return np.array(out, np.int32).reshape(len(self.trajectories), len(self.clock))

    def set_epoch(self, epoch: int) -> None:
        super().set_epoch(epoch)
        for c in self.cameras.values():
            c.set_epoch(epoch)

    def __len__(self) -> int:
        return len(self.craft)

    def batch(self, index: np.ndarray) -> dict:
        craft, start = self.craft[index], self.start[index]
        step = start[:, None] + np.arange(self.steps)  # [B, S]
        where = self.trajectories[craft][:, None]

        def tensor(x) -> Tensor:
            return torch.from_numpy(np.ascontiguousarray(x)).to(self.device)

        rows = tensor(self.store.truth[where, step * self.ticks])
        targets = truth_targets(Truth(rows, self.store.layout))
        last = self.store.commands[where, np.maximum(step - 1, 0)]
        inputs: dict = {"command": tensor(last * (step > 0)[..., None])}
        for name in self.sensors:
            data, held = self.store.sensors[name], self.held[name][craft[:, None], step]
            there, k = held >= 0, held.clip(0)
            age = np.where(there, self.clock[step] - data["time"][where, k], NEVER)
            inputs[name] = {
                "value": tensor(data["value"][where, k] * there[..., None]),
                "age": tensor(age.astype(np.float32)),
                "valid": tensor(data["valid"][where, k] & there),
            }
            for field in ("bias", "severity"):
                if field in data:
                    targets[f"{field}.{name}"] = tensor(data[field][where, k] * there[..., None])
        for name, camera in self.cameras.items():
            inputs[name] = self._images(name, camera, craft, step)
        return {"inputs": inputs, "targets": targets}

    def _images(self, name: str, camera: FrameDataset, craft, step) -> dict[str, Tensor]:
        held = self.held[name][craft[:, None], step]
        before = np.where(step[:, :1] > 0, self.held[name][craft, step[:, 0] - 1][:, None], -1)
        fresh = (held != np.concatenate([before, held[:, :-1]], 1)) & (held >= 0)
        slots = max(1, int(fresh.sum(1).max()))
        b, s = np.nonzero(fresh)
        slot = (np.cumsum(fresh, 1) - 1)[b, s]
        shape = len(craft), slots
        size = camera.model.renderer
        image = torch.zeros(*shape, size.height, size.width, dtype=torch.uint16, device=self.device)
        when, age = np.full(shape, -1), np.full(shape, NEVER, np.float32)
        if len(b):
            samples = held[b, s]
            frames, _ = camera.render(craft[b], samples, key=[*craft[b], *samples])
            put(image, (torch.from_numpy(b), torch.from_numpy(slot)), frames)
            time = camera.data["time"][self.trajectories[craft[b]], samples]
            when[b, slot], age[b, slot] = s, self.clock[step[b, s]] - time
        return {
            "image": image,
            "step": torch.from_numpy(when).to(self.device),
            "age": torch.from_numpy(age).to(self.device),
        }


class LiveSequences(IterableDataset):
    """Endless windows from a running simulation, in the format of :class:`SequenceDataset`.

    Nothing is written to disk. Each spacecraft starts a new episode, with the next unused seed,
    when its scenario ends. Windows never span two episodes. Cameras are left out.
    """

    def __init__(
        self,
        template: ScenarioTemplate,
        batch: int = 64,
        steps: int = 100,
        controller: Callable | None = None,  # makes a controller from a list of scenarios
        seed: int = 0,
        device="cpu",
        workers: int | None = None,
    ):
        self.template, self.size, self.steps = template, batch, steps
        self.controller, self.seed = controller, seed
        self.device, self.workers = device, workers

    def __iter__(self) -> Iterator[dict]:
        next_seed = self.seed + self.size
        crew = [self.template.sample(self.seed + i) for i in range(self.size)]
        if any(round(s.duration_s * s.timing.control_hz) + 1 < self.steps for s in crew):
            raise ValueError("a window is longer than an episode")
        with Simulation(crew, self.workers, self.device, draw=False, track=True) as sim:
            law = self.controller(crew) if self.controller else None
            command = None
            fresh = True  # the current observation has not been used yet
            while True:
                window = []
                for _ in range(self.steps):
                    if not fresh:
                        command = None if law is None else law(sim.observation)
                        sim.step(command)
                    window.append(self._look(sim, command))
                    fresh = False
                yield _stack(window)
                over = self._too_short(sim)
                if over:
                    # Controllers keep state for the whole batch, so all restart together.
                    which = range(self.size) if law else over
                    new = {i: self.template.sample(next_seed + k) for k, i in enumerate(which)}
                    next_seed += len(new)
                    sim.reset(new)
                    if law:
                        law = self.controller(sim.scenarios)
                    # Spacecraft that carry on show their last reading again.
                    fresh, command = True, None

    def _too_short(self, sim: Simulation) -> list[int]:
        """Spacecraft whose episode cannot hold another window."""
        ends = np.array([s.duration_s for s in sim.scenarios])
        return np.flatnonzero(sim.sensors.time + self.steps * sim.dt > ends + 1e-9).tolist()

    def _look(self, sim: Simulation, command) -> dict:
        obs: Observation = sim.observation
        inputs: dict = {}
        width = sim.command_width
        zero = torch.zeros(self.size, width, device=self.device)
        inputs["command"] = zero if command is None else torch.as_tensor(command).float()
        targets = truth_targets(sim.truth[-1])
        for name, r in obs.items():
            if r.value.ndim > 2:
                continue
            inputs[name] = {
                "value": r.value.float(),
                "age": r.age.clamp(max=NEVER).float(),
                "valid": r.valid,
            }
            held = sim.sensors.held_truth.get(name, (None, None))
            for field, x in zip(("bias", "severity"), held, strict=True):
                if x is not None:
                    targets[f"{field}.{name}"] = x.float()
        return {"inputs": inputs, "targets": targets}


def _stack(window: list[dict]) -> dict:
    first = window[0]
    return {
        k: _stack([w[k] for w in window])
        if isinstance(v, dict)
        else torch.stack([w[k] for w in window], 1)
        for k, v in first.items()
    }
