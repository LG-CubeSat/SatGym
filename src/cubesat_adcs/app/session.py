"""One live simulation in a background thread, controlled by messages and publishing snapshots."""

from __future__ import annotations

import base64
import io
import queue
import threading
import time
import traceback
from collections import deque
from collections.abc import Callable
from pathlib import Path

import numpy as np
import torch
import yaml
from PIL import Image
from pydantic import ValidationError

from cubesat_adcs import frames as F
from cubesat_adcs.algorithms.control import Autopilot, BDot, Pointing, Target
from cubesat_adcs.algorithms.design import Design, Mission
from cubesat_adcs.algorithms.library import (
    SYSTEMS,
    TITLES,
    estimators,
    has_spiking_tracker,
    models_dir,
)
from cubesat_adcs.app import camera_settings, fault_panel
from cubesat_adcs.config import ScenarioTemplate
from cubesat_adcs.config.faults import Fault
from cubesat_adcs.config.schema import Scenario
from cubesat_adcs.rl.detumble import SHIPPED, LearnedDetumble
from cubesat_adcs.sensors.bank import Reading
from cubesat_adcs.simulation import Simulation
from cubesat_adcs.truth import Truth

PERIOD = 0.05  # s of real time between snapshots
FILTER_LIMIT = 3.0  # times real time, with an attitude filter running
NEURONS = 64  # of each spiking layer that the browser draws
HISTORY = 3000  # samples kept for browsers that connect late


POINTING = {"sun": "sun", "nadir": "nadir", "inertial": "inertial"}


def policy_path() -> Path:
    return models_dir() / SHIPPED.name


def controllers_for(scenario: Scenario) -> list[str]:
    craft = scenario.spacecraft
    kinds = {s.type for s in craft.sensors.values()}
    out = ["none"]
    if craft.actuators.magnetorquers and "mag" in craft.sensors:
        out.append("bdot")
        if "gyroscope" in kinds and policy_path().is_file():
            out.append("ppo")
    if "gyroscope" in kinds and kinds & {"magnetometer", "star_tracker", "star_camera"}:
        if craft.actuators.wheels:
            out += list(POINTING)
        elif craft.actuators.magnetorquers:
            out.append("sun")  # coils alone can only hold the Sun, by spinning
    return out


def visible(frame: np.ndarray, top: int, noise: float) -> np.ndarray:
    """Brighten a raw frame for a screen, so that faint stars show. ``noise`` is in counts."""
    dark, middle = np.percentile(frame[::4, ::4], [10, 50])
    low = min(dark - noise, top / 4)
    high = min(low + 40 * max(middle - dark, noise), top)
    return (255 * np.clip((frame - low) / (high - low), 0, 1) ** 0.6).astype(np.uint8)


def explain(e: dict) -> str:
    """One pydantic error as ``spacecraft.mass_kg: what is wrong``."""
    where = ".".join(str(x) for x in e["loc"])
    message = e["msg"].removeprefix("Value error, ")
    return f"{where}: {message}" if where else message


class Session:
    """Runs one spacecraft at a chosen speed. ``publish`` is called with dictionaries."""

    def __init__(self, publish: Callable[[dict], None]):
        self.publish = publish
        self.commands: queue.Queue[dict] = queue.Queue()
        self.lock = threading.Lock()
        self.meta: dict | None = None
        self.history: deque[dict] = deque(maxlen=HISTORY)
        self.frame: dict | None = None  # the newest camera image
        self.sim: Simulation | None = None
        self.playing, self.speed = False, 10.0
        self.estimator_name = "none"
        self.thread = threading.Thread(target=self._loop, daemon=True, name="simulation")
        self.thread.start()

    def close(self) -> None:
        self.commands.put({"cmd": "quit"})
        self.thread.join(10)

    def state(self) -> dict:
        return {
            "type": "state",
            "playing": self.playing,
            "speed": self.pace,
            "limit": self.limit,
        }

    @property
    def limit(self) -> float | None:
        """The highest speed. A filter costs more than the physics, so it cannot run faster."""
        slow = self.estimator_name.startswith(("mekf", "fusion_", "robust_", *SYSTEMS))
        return FILTER_LIMIT if slow else None

    @property
    def pace(self) -> float:
        """The chosen speed, or the limit. The choice returns when the filter is switched off."""
        return min(self.speed, self.limit or self.speed)

    def greeting(self) -> list[dict]:
        """Everything a newly connected browser needs."""
        with self.lock:
            if self.meta is None:
                return [self.state()]
            history = {"type": "history", "samples": list(self.history)}
            return [self.meta, history, *([self.frame] if self.frame else []), self.state()]

    # ------------------------------------------------------------ thread

    def _loop(self) -> None:
        torch.set_num_threads(1)
        due = 0.0  # simulated time we should have reached
        while True:
            start = time.perf_counter()
            try:
                command = self.commands.get(timeout=None if not self.playing else 1e-4)
                if command.get("cmd") == "quit":
                    if self.sim:
                        self.sim.close()
                    return
                self._handle(command)
                due = self._now()
                self.publish(self.state())
                continue
            except queue.Empty:
                pass
            except Exception as e:  # noqa: BLE001  show any mistake in the browser
                self._fail(e)
                continue
            try:
                due = min(due + PERIOD * self.pace, self._now() + 2 * PERIOD * self.pace)
                dipoles, power = [], []
                while self._now() < due - 1e-9 and time.perf_counter() - start < PERIOD:
                    self._step()
                    dipoles.append(self.sim.truth.dipole[:, 0].mean(0))
                    power.append(self.sim.truth.power[:, 0].mean())
                    if self._now() >= self.end:
                        self.playing, self.end = False, float("inf")
                        self.publish(self.state())
                        break
                if dipoles:
                    self._emit(torch.stack(dipoles).mean(0), torch.stack(power).mean())
            except Exception as e:  # noqa: BLE001
                self._fail(e)
            time.sleep(max(0.0, PERIOD - (time.perf_counter() - start)))

    def _fail(self, error: Exception) -> None:
        self.playing = False
        if isinstance(error, ValidationError):
            text = "\n".join(explain(e) for e in error.errors())
        else:
            traceback.print_exc()
            text = str(error) or type(error).__name__
        self.publish({"type": "error", "text": text})
        self.publish(self.state())

    def _now(self) -> float:
        return float(self.sim.observation.time[0]) if self.sim else 0.0

    def _handle(self, c: dict) -> None:
        kind = c.get("cmd")
        if kind == "load":
            self._load(c)
        elif kind == "play":
            self.playing = self.sim is not None and bool(c.get("on", True))
        elif kind == "speed":
            self.speed = min(max(float(c["value"]), 0.1), 1000.0)
        elif kind == "controller":
            self._set_software(str(c["name"]), self.estimator_name)
        elif kind == "estimator":
            self._set_software(self.controller_name, str(c["name"]))
        elif kind == "inject" and self.sim:
            self.sim.inject(Fault.model_validate(c["fault"]))
        elif kind == "clear_faults" and self.sim:
            self.sim.clear_faults()
        elif kind == "step" and self.sim:
            self.playing = False
            self._step()
            self._emit(self.sim.truth.dipole[:, 0].mean(0), self.sim.truth.power[:, 0].mean())
        else:
            raise ValueError(f"unknown command {kind!r}")

    def _load(self, c: dict) -> None:
        tree = yaml.safe_load(c["yaml"])
        if not isinstance(tree, dict):
            raise TypeError("the scenario must be a YAML mapping")
        template = ScenarioTemplate(tree, Path(c["folder"]))
        if c.get("cubesat"):
            template = template.with_cubesat(str(c["cubesat"]))
        scenario = template.sample(int(c.get("seed", 0)))
        kinds = {name: x.type for name, x in scenario.spacecraft.sensors.items()}
        cameras = [name for name, kind in kinds.items() if kind == "star_camera"]
        if cameras and c.get("camera"):
            scenario = camera_settings.apply(scenario, cameras[0], dict(c["camera"]))
        design = Design.from_template(template)
        # For one spacecraft the CPU is faster than a GPU, which has a high cost per operation.
        sim = Simulation([scenario], workers=0)  # raises before the old one is discarded
        self.camera, self.frame = cameras[0] if cameras else None, None
        self.spiking = None  # the star tracker for this camera, made when first needed
        if self.sim:
            self.sim.close()
        self.sim, self.scenario, self.end = sim, scenario, scenario.duration_s
        self.design, self.known, self.template = design, estimators(design), template
        self.rows = torch.zeros(1000, sim.pool.layout.width, dtype=torch.float64)
        self._remember()
        wanted, guess = str(c.get("controller", "none")), str(c.get("estimator", "none"))
        self._set_software(
            wanted if wanted in controllers_for(scenario) else "none",
            guess if guess in self.known else "none",
            announce=False,
        )
        with self.lock:
            self.history.clear()
            self.meta = self._describe()
        self.publish(self.meta)
        self._emit(sim.truth.dipole[-1, 0], sim.truth.power[-1, 0])

    def _set_software(self, name: str, estimator: str, announce: bool = True) -> None:
        """Choose a controller and an estimator. Both start again from nothing."""
        if self.sim is None or name not in controllers_for(self.scenario):
            raise ValueError(f"controller {name!r} does not fit this spacecraft")
        if estimator != "none" and estimator not in self.known:
            raise ValueError(f"estimator {estimator!r} does not fit this spacecraft")
        if name in POINTING and estimator == "none":
            estimator = "mekf"  # pointing needs to know the attitude
        self.estimator = self.controller = None
        self.firing: list[torch.Tensor] = []
        self.command, self.estimate = None, None
        if estimator != "none":
            mission = Mission.from_scenarios([self.scenario])
            self.estimator = self.known[estimator](self.design, mission)
        if name == "bdot":
            self.controller = BDot([self.scenario])
        elif name == "ppo":
            self.controller = LearnedDetumble([self.scenario], policy_path())
        elif name in POINTING:
            start = self.sim.truth.q_BN[-1]
            # A quarter turn from here, so that there is something to see.
            wanted = F.mul(start, F.from_rotvec(start.new_tensor([[0.0, np.pi / 2, 0.0]])))
            law = Pointing(self.design, Target(POINTING[name], wanted=wanted))
            self.controller = Autopilot(self.estimator, law)
        self.controller_name, self.estimator_name = name, estimator
        if self.meta and announce:
            self.meta = self.meta | {"controller": name, "estimator": estimator}
            self.publish({"type": "software", "controller": name, "estimator": estimator})

    def _step(self) -> None:
        obs, q = self.sim.observation, self.sim.truth.q_BN[-1]
        if isinstance(self.controller, Autopilot):
            self.command = self.controller(obs)
            self.estimate = self.controller.last, q
        else:
            if self.estimator:
                self.estimate = self.estimator(obs, self.command), q
            self.command = None if self.controller is None else self.controller(obs)
        if spikes := getattr(getattr(self.estimator, "net", None), "spikes", None):
            self.firing.append((torch.stack(spikes)[:, 0] > 0).float())
        self.sim.step(self.command)
        self._remember()

    def _spikes(self) -> dict:
        """For a spiking filter: who fires now, and the share that fired in a step since last time."""
        if not self.firing:
            return {}
        now, share = self.firing[-1], torch.stack(self.firing).mean()
        self.firing = []
        some = now[:, torch.linspace(0, now.shape[1] - 1, NEURONS).long()].flatten()
        return {"spikes": "".join("1" if x else "0" for x in some), "firing": float(share)}

    def _judge(self) -> list[float] | None:
        """Error of the latest estimate and the error it expects of itself (3 sigma), degrees."""
        if self.estimate is None or not bool(self.estimate[0].valid[0]):
            return None
        e, q = self.estimate
        out = [float(torch.rad2deg(F.error_angle(e.q_BN, q)[0]))]
        if e.covariance is not None:
            spread = e.covariance[0].diagonal().sum().sqrt()
            out.append(float(torch.rad2deg(3 * spread)))
        return [float(f"{x:.4g}") for x in out]

    # ------------------------------------------------------------ what the browser sees

    def _remember(self) -> None:
        block, last = self.sim.truth.data[:, 0], self.sim.sensors.tick
        ticks = torch.arange(last - len(block) + 1, last + 1) % len(self.rows)
        self.rows[ticks] = block

    def _describe(self) -> dict:
        s, craft = self.scenario, self.scenario.spacecraft
        sensors = []
        for name, cfg in craft.sensors.items():
            item = {"name": name, "type": cfg.type, "rate_hz": cfg.rate_hz}
            if hasattr(cfg, "half_angle_deg") and cfg.type != "coarse_sun_sensors":
                item["half_angle_deg"] = cfg.half_angle_deg
            if cfg.type in ("fine_sun_sensor", "horizon_sensor", "star_tracker", "star_camera"):
                item["boresight"] = cfg.mounting.nominal_dcm()[2].tolist()
            if cfg.type == "star_camera":
                item["half_angle_deg"] = cfg.half_diagonal_deg
            sensors.append(item)
        camera = craft.sensors[self.camera] if self.camera else None
        return {
            "type": "meta",
            "name": s.name,
            "seed": s.seed,
            "epoch": s.epoch.isoformat(),
            "duration_s": s.duration_s,
            "size_m": craft.size_m,
            "mass_kg": craft.mass_kg,
            "craft": craft.name,
            "provisional": craft.provisional,
            "cubesat": self.template.craft.name if self.template.craft else "",
            "left_out": self.template.left_out,
            "sensors": sensors,
            "torquers": self.sim.pool.layout.n_torquers,
            "wheels": self.sim.pool.layout.n_wheels,
            "controllers": controllers_for(s),
            "controller": self.controller_name,
            "estimators": {"none": "None"} | {k: TITLES.get(k, k) for k in self.known},
            "estimator": self.estimator_name,
            "faults": fault_panel.options(craft),
            "camera": self.camera,
            "camera_settings": camera_settings.describe(camera) if camera else [],
            "camera_view_deg": [
                round(float(np.degrees(2 * np.arctan(n / 2 / camera.focal_px))), 2)
                for n in camera.resolution
            ]
            if camera
            else None,
        }

    def _emit(self, dipole: torch.Tensor, power: torch.Tensor) -> None:
        """Publish the current state, with coil dipole and power averaged since the last one."""
        t = self.sim.truth[-1, 0]

        def numbers(x) -> list[float]:
            return [float(f"{v:.7g}") for v in torch.as_tensor(x).flatten().tolist()]

        sample = {
            "type": "sample",
            "t": round(self._now(), 6),
            "q": numbers(t.q_BN),
            "rate": numbers(torch.rad2deg(t.omega_B)),
            "r": numbers(t.position_N / 1e3),
            "v": numbers(t.velocity_N / 1e3),
            "sun": numbers(F.normalize(t.sun_offset_N)),
            "field": numbers(t.field_B * 1e6),
            "field_N": numbers(F.normalize(t.field_N)),
            "earth": numbers(t.dcm_PN),
            "lit": float(t.illumination),
            "estimate": self._judge(),
            "power": float(power),
            "dipole": numbers(dipole),
            "wheels": numbers(t.wheel_speed * 60 / (2 * np.pi)),
            "faults": [
                f | {"severity": round(f["severity"], 3)} for f in self.sim.sensors.faults.active()
            ],
            "sensors": {k: self._assess(k, r) for k, r in self.sim.observation.items()},
        } | self._spikes()
        with self.lock:
            self.history.append(sample)
        self.publish(sample)
        self._show_camera()

    def _show_camera(self) -> None:
        """Publish the newest image, with where bright stars should be according to the truth."""
        if self.camera is None:
            return
        r = self.sim.observation[self.camera]
        stamp = float(r.timestamp[0])
        if not np.isfinite(stamp) or (self.frame and self.frame["t"] == stamp):
            return
        cfg = self.scenario.spacecraft.sensors[self.camera]
        raw = r.value[0].cpu().numpy()
        top = 2**cfg.bit_depth - 1
        png = io.BytesIO()
        noise = max(cfg.read_noise_e / cfg.gain, 1.0)
        Image.fromarray(visible(raw, top, noise)).save(png, "PNG", compress_level=1)
        frame = {
            "type": "frame",
            "t": stamp,
            "width": raw.shape[1],
            "height": raw.shape[0],
            "png": base64.b64encode(png.getvalue()).decode(),
            "background": float(np.median(raw)),
            "saturated": float((raw >= top).mean()),
            "exposure_s": cfg.exposure_s,
        }
        scene = self._scene(stamp)
        frame["stars"] = [] if scene is None else self._expected_stars(scene)
        frame["guess"] = None if scene is None else self._guess(r.value, cfg, scene)
        with self.lock:
            self.frame = frame
        self.publish(frame)

    def _scene(self, stamp: float):
        """What the camera looked at, or None once the truth of that moment is forgotten."""
        sensor = self.sim.sensors.sensors[self.camera]
        end = round((stamp + sensor.lag[0].item()) * self.scenario.timing.dynamics_hz)
        ticks = torch.arange(end - sensor.history, end + 1)
        if self.sim.sensors.tick - int(ticks[0]) >= len(self.rows):
            return None
        rows = self.rows[ticks % len(self.rows)][None]
        return sensor.scene(Truth(rows, self.sim.pool.layout), torch.zeros(1, dtype=torch.long))

    def _guess(self, image, cfg, scene) -> dict | None:
        """What the spiking star tracker makes of this one image, and how far off that is."""
        # Its networks learned one lens: 512 x 512 pixels and a field of 20 degrees.
        view = cfg.resolution[0] / cfg.focal_px
        if tuple(cfg.resolution) != (512, 512) or abs(view - 0.352) > 0.01:
            return None
        if self.spiking is None:
            if not has_spiking_tracker():
                return None
            from cubesat_adcs.algorithms.neural.star_training import spiking_star_tracker

            self.spiking = spiking_star_tracker(models_dir(), [cfg])
        fix = self.spiking(image, scene.years, scene.velocity)
        spots, net = self.spiking.spots, self.spiking.finder.net
        found = spots.found[0]
        star = self.spiking.scores.argmax(-1) < self.spiking.net.names
        picked = [
            [*(round(v, 1) for v in place), int(s)]
            for place, s in zip(spots.pixel[0][found].tolist(), star.tolist(), strict=True)
        ]
        # Spikes of each layer at each place, summed over its neurons, with the four tiles joined.
        maps = [
            net.join(f.sum(1), 2 * f.shape[-1], 2 * f.shape[-1], f.shape[-1]) for f in net.fired
        ]
        maps = [torch.nn.functional.adaptive_max_pool2d(m, 64)[0] for m in maps]
        return {
            "error_deg": float(torch.rad2deg(F.error_angle(fix.q_SN, scene.middle))),
            "sigma_deg": float(torch.rad2deg(fix.sigma.amax())),
            "sure": bool(fix.valid[0]),
            "matched": int(fix.matched[0]),
            "picked": picked,  # column, row, and whether the namer believes that it is a star
            "spikes": [(255 * m / m.max().clamp_min(1)).byte().tolist() for m in maps],
        }

    def _expected_stars(self, scene, faintest: float = 5.5) -> list[list[float]]:
        """Column, row and magnitude of catalogue stars at the middle of the exposure."""
        renderer = self.sim.sensors.sensors[self.camera].renderer
        frame, star, u = renderer.visible_stars(scene)
        bright = renderer.magnitude[star] <= faintest
        frame, star, u = frame[bright], star[bright], u[bright]
        ray = F.rotate(scene.middle[frame], u)
        pixel = renderer.lens.project(ray, scene.camera[frame])
        size = torch.tensor([renderer.width, renderer.height], device=pixel.device)
        inside = (ray[:, 2] > 0) & ((pixel > -0.5) & (pixel < size - 0.5)).all(-1)
        rows = torch.cat([pixel, renderer.magnitude[star, None]], 1)[inside]
        return [[round(v, 2) for v in row] for row in rows.tolist()]

    def _assess(self, name: str, r: Reading) -> dict:
        """Compare a reading with the truth at the moment it was taken.

        Uses the mounting that flight software believes in, so a misalignment counts as error.
        """
        stamp = float(r.timestamp[0])
        if not np.isfinite(stamp):
            return {"valid": False, "age": None, "error": None}
        out = {"valid": bool(r.valid[0]), "age": round(float(r.age[0]), 4), "error": None}
        if not out["valid"]:
            return out
        cfg = self.scenario.spacecraft.sensors[name]
        if cfg.type == "star_camera":
            return out
        tick = round(stamp * self.scenario.timing.dynamics_hz)
        if self.sim.sensors.tick - tick >= len(self.rows):
            return out
        truth = Truth(self.rows[tick % len(self.rows)], self.sim.pool.layout)
        C_SB = torch.as_tensor(cfg.mounting.nominal_dcm())
        value = r.value[0].double().cpu()
        kind = cfg.type

        def angle(a, b):
            return float(torch.rad2deg(torch.atan2(F.cross(a, b).norm(), F.dot(a, b))))

        def body(v):
            return C_SB.T @ v

        if kind == "gyroscope":
            out |= {
                "error": float(torch.rad2deg((body(value) - truth.omega_B).norm())),
                "unit": "deg/s",
            }
        elif kind == "accelerometer":
            out |= {"error": float((body(value) - truth.accel_B).norm() * 1e3), "unit": "mm/s²"}
        elif kind == "magnetometer":
            field = body(value)
            out |= {"error": float((field - truth.field_B).norm() * 1e6), "unit": "µT"}
            out["value"] = [round(float(x) * 1e6, 4) for x in field]
        elif kind == "coarse_sun_sensors":
            out["value"] = [round(float(x), 3) for x in value]
        elif kind == "fine_sun_sensor":
            sun = F.normalize(F.rotate(truth.q_BN, truth.sun_offset_N))
            out |= {"error": angle(body(value), sun), "unit": "deg"}
        elif kind == "horizon_sensor":
            down = F.normalize(F.rotate(truth.q_BN, -truth.position_N))
            out |= {"error": angle(body(value), down), "unit": "deg"}
        elif kind == "gnss":
            fixed = truth.dcm_PN @ truth.position_N
            out |= {"error": float((value[:3] - fixed).norm()), "unit": "m"}
        elif kind == "star_tracker":
            expected = F.mul(truth.q_BN, F.from_dcm(C_SB))
            error = float(torch.rad2deg(F.error_angle(expected, value)) * 3600)
            out |= {"error": error, "unit": "arcsec"}
        return out
