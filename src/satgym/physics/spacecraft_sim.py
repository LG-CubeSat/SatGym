"""One spacecraft in Basilisk, built from a resolved scenario. No torch here."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np

from satgym.config.schema import CartesianOrbit, KeplerianOrbit, Scenario, TleOrbit
from satgym.physics.actuators import TorquerDriver, valve_times
from satgym.physics.layout import TruthLayout

_UNLIMITED = 1e9
_ELLIPSOID_A, _ELLIPSOID_E2 = 6378137.0, 6.69437999014e-3  # WGS84


def reference_radius(position: np.ndarray, pole: np.ndarray) -> float:
    """What to subtract from the distance to the Earth's centre to get height (m).

    The atmosphere model takes height above the ellipsoid, but Basilisk only offers distance
    minus a constant. At 50 deg latitude that constant is 13 km too large.
    """
    r = math.sqrt(position @ position)
    z = float(position @ pole)
    rho = math.sqrt(max(r * r - z * z, 0.0))
    lat = math.atan2(z, rho * (1 - _ELLIPSOID_E2))
    for _ in range(3):
        n = _ELLIPSOID_A / math.sqrt(1 - _ELLIPSOID_E2 * math.sin(lat) ** 2)
        lat = math.atan2(z + _ELLIPSOID_E2 * n * math.sin(lat), rho)
    s, c = math.sin(lat), math.cos(lat)
    height = rho * c + z * s - _ELLIPSOID_A * math.sqrt(1 - _ELLIPSOID_E2 * s * s)
    return r - height


def perturbed_field(model: Path, error_nt: float, rng: np.random.Generator) -> str:
    """The WMM coefficient file with random errors added, ``error_nt`` rms at the surface.

    Changing coefficients keeps the field physical, which adding noise to it would not. The error
    is spread evenly over degrees 1 to 6, using the Lowes spectrum (n + 1)(g^2 + h^2).
    """
    out = []
    for line in model.read_text().splitlines():
        part = line.split()
        if len(part) == 6 and int(part[0]) <= 6:
            n, m = int(part[0]), int(part[1])
            sigma = error_nt / math.sqrt(6 * (n + 1) * (2 * n + 1))
            g, h = float(part[2]) + sigma * rng.normal(), float(part[3])
            h += sigma * rng.normal() if m else 0.0
            line = f"{n:3d}{m:3d} {g:12.4f} {h:12.4f} {part[4]:>10} {part[5]:>10}"
        out.append(line)
    return "\n".join(out) + "\n"


def spice_time(t: datetime) -> str:
    return t.strftime("%Y %B %d %H:%M:%S.%f (UTC)").upper()


def layout_for(scenario: Scenario) -> TruthLayout:
    return TruthLayout(*scenario.spacecraft.actuators.counts())


def initial_state(scenario: Scenario, mu: float) -> tuple[np.ndarray, np.ndarray]:
    """Centre-of-mass position (m) and velocity (m/s) in J2000 at the scenario epoch."""
    from Basilisk.utilities import orbitalMotion

    orbit = scenario.orbit
    if isinstance(orbit, CartesianOrbit):
        return np.array(orbit.position_m), np.array(orbit.velocity_m_s)
    if isinstance(orbit, KeplerianOrbit):
        oe = orbitalMotion.ClassicElements()
        oe.a = orbitalMotion.REQ_EARTH * 1e3 + orbit.altitude_km * 1e3
        oe.e = orbit.eccentricity
        oe.i, oe.Omega = np.radians(orbit.inclination_deg), np.radians(orbit.raan_deg)
        oe.omega, oe.f = np.radians(orbit.arg_perigee_deg), np.radians(orbit.true_anomaly_deg)
        r, v = orbitalMotion.elem2rv(mu, oe)
        return np.array(r), np.array(v)
    assert isinstance(orbit, TleOrbit)
    from Basilisk.utilities.tleHandling import _teme2j2000
    from sgp4.api import Satrec, jday

    t = scenario.epoch
    sat = Satrec.twoline2rv(orbit.line1, orbit.line2)
    jd, fr = jday(t.year, t.month, t.day, t.hour, t.minute, t.second + t.microsecond * 1e-6)
    code, r, v = sat.sgp4(jd, fr)
    if code:
        raise ValueError(f"SGP4 could not propagate this TLE to {t} (error {code})")
    age = abs(jd + fr - sat.jdsatepoch - sat.jdsatepochF)
    if age > 30:
        raise ValueError(f"the TLE is {age:.0f} days from the scenario epoch; the limit is 30")
    r, v = _teme2j2000(np.array(r) * 1e3, np.array(v) * 1e3, t.replace(tzinfo=None))
    return np.asarray(r).ravel(), np.asarray(v).ravel()


def mrp_to_quat(s: np.ndarray) -> np.ndarray:
    n = np.square(s).sum(-1, keepdims=True)
    q = np.concatenate([1 - n, 2 * s], -1) / (1 + n)
    return np.where(q[..., :1] < 0, -q, q)


def quat_to_mrp(q: np.ndarray) -> np.ndarray:
    q = np.asarray(q, float) * (1 if q[0] >= 0 else -1)
    return q[1:] / (1 + q[0])


def cross(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Row-wise cross product. np.cross is several times slower on short arrays."""
    out = np.empty(np.broadcast_shapes(a.shape, b.shape))
    out[..., 0] = a[..., 1] * b[..., 2] - a[..., 2] * b[..., 1]
    out[..., 1] = a[..., 2] * b[..., 0] - a[..., 0] * b[..., 2]
    out[..., 2] = a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]
    return out


def rotate(q: np.ndarray, v: np.ndarray) -> np.ndarray:
    """Body components of inertial vectors, row by row."""
    q0, qv = q[:, :1], q[:, 1:]
    t = 2 * cross(v, qv)
    return v + q0 * t + cross(t, qv)


class SpacecraftSim:
    """Advance one spacecraft and return a truth row for every dynamics step.

    ``initial`` is the row at t = 0. Each call to :meth:`step` holds one command for ``ticks``
    dynamics steps and returns their rows, so the last row is the current state.
    """

    def __init__(self, scenario: Scenario, viz_file: str | None = None):
        from Basilisk.architecture import messaging
        from Basilisk.simulation import spacecraft
        from Basilisk.utilities import SimulationBaseClass, macros, simHelpers

        self.scenario, self.layout = scenario, layout_for(scenario)
        self._msg, craft = messaging, scenario.spacecraft
        self.dt = 1 / scenario.timing.dynamics_hz
        self._dt_ns = round(1e9 / scenario.timing.dynamics_hz)
        self._env_ticks = round(scenario.timing.dynamics_hz / scenario.timing.environment_hz)
        self._radius_ticks = max(1, round(scenario.timing.dynamics_hz))  # once a second
        self.tick = 0
        self._changes = sorted(scenario.changes, key=lambda c: c.time_s)
        self._scratch: Path | None = None
        self._sensor_power = sum(s.power_w for s in craft.sensors.values())

        sim = self._sim = SimulationBaseClass.SimBaseClass()
        proc = sim.CreateNewProcess("process")
        proc.addTask(sim.CreateNewTask("environment", self._dt_ns * self._env_ticks), 30)
        proc.addTask(sim.CreateNewTask("dynamics", self._dt_ns), 20)
        proc.addTask(sim.CreateNewTask("record", self._dt_ns), 10)

        sc = self._sc = spacecraft.Spacecraft()
        sc.ModelTag = "spacecraft"
        sc.hub.mHub = craft.mass_kg
        sc.hub.r_BcB_B = [[x] for x in craft.center_of_mass_m]
        sc.hub.IHubPntBc_B = simHelpers.np2EigenMatrix3d(craft.inertia().ravel().tolist())
        self._env_now: dict[str, np.ndarray] | None = None
        self._keep: list = []  # Basilisk holds raw pointers, so Python must own every part

        self._build_environment()
        self._build_actuators(macros)
        sim.AddModelToTask("dynamics", sc, ModelPriority=1)

        r, v = initial_state(scenario, self._earth.mu)
        sc.hub.r_CN_NInit, sc.hub.v_CN_NInit = r, v
        self._air.planetRadius = reference_radius(r, np.array([0.0, 0.0, 1.0]))
        sc.hub.sigma_BNInit = [[x] for x in quat_to_mrp(np.array(scenario.attitude.q_BN))]
        sc.hub.omega_BN_BInit = [[x] for x in scenario.attitude.omega_rad_s]

        self._build_recorders()
        if viz_file:
            from Basilisk.utilities import vizSupport

            vizSupport.enableUnityVisualization(sim, "record", sc, saveFile=viz_file)
        sim.InitializeSimulation()
        sim.ConfigureStopTime(0)
        sim.ExecuteSimulation()
        if self._scratch:
            self._scratch.unlink()
        self.initial = self._collect(
            1, np.zeros((1, self.layout.n_torquers)), np.zeros(self.layout.n_thrusters)
        )

    # ------------------------------------------------------------ construction

    def _add(self, task: str, model, priority: int) -> None:
        model.ModelTag = f"{type(model).__name__}{len(self._keep)}"
        self._sim.AddModelToTask(task, model, ModelPriority=priority)
        self._keep.append(model)

    def _build_environment(self) -> None:
        from Basilisk.simulation import (
            GravityGradientEffector,
            eclipse,
            facetDragDynamicEffector,
            facetSRPDynamicEffector,
            magneticFieldWMM,
            msisAtmosphere,
            zeroWindModel,
        )
        from Basilisk.utilities import simHelpers, simIncludeGravBody
        from Basilisk.utilities.supportDataTools.dataFetcher import DataFile, get_path

        env, craft, sc = self.scenario.environment, self.scenario.spacecraft, self._sc
        epoch = spice_time(self.scenario.epoch)
        epoch_msg = simHelpers.timeStringToGregorianUTCMsg(epoch)
        self._keep.append(epoch_msg)

        # The Sun and Moon are always tracked, because sensors need them, but they only pull
        # on the spacecraft when third_body is set.
        grav = self._gravity = simIncludeGravBody.gravBodyFactory()
        earth = self._earth = grav.createEarth()
        earth.isCentralBody = True
        if env.gravity != "point":
            data = DataFile.LocalGravData
            file = data.GGM03S_J2_only if env.gravity == "J2" else data.GGM03S
            degree = 2 if env.gravity == "J2" else env.gravity_degree
            earth.useSphericalHarmonicsGravityModel(str(get_path(file)), degree)
        sun, moon = grav.createSun(), grav.createMoon()
        spice = grav.createSpiceInterface(time=epoch)
        spice.zeroBase = "Earth"
        if spice.loadSpiceKernel("earth_rotation.tpc", f"{Path(__file__).parent.as_posix()}/"):
            raise RuntimeError("could not load earth_rotation.tpc")
        if env.third_body:
            grav.addBodiesTo(sc)
        else:
            from Basilisk.simulation import gravityEffector

            sc.gravField.gravBodies = gravityEffector.GravBodyVector([earth])
        self._keep += [grav, earth, sun, moon]
        self._add("environment", spice, 100)
        self._earth_msg, self._sun_msg, self._moon_msg = (
            spice.planetStateOutMsgs[i] for i in range(3)
        )

        field = self._field = magneticFieldWMM.MagneticFieldWMM()
        coefficients = Path(get_path(DataFile.MagneticFieldData.WMM))
        if env.magnetic_error_nt:
            rng = np.random.default_rng([self.scenario.seed, 0x3A6])
            with NamedTemporaryFile("w", suffix=".COF", delete=False) as f:
                f.write(perturbed_field(coefficients, env.magnetic_error_nt, rng))
            coefficients = self._scratch = Path(f.name)  # deleted once Basilisk has read it
        field.configureWMMFile(str(coefficients))
        shadow = self._shadow = eclipse.Eclipse()
        shadow.sunInMsg.subscribeTo(self._sun_msg)
        shadow.addPlanetToModel(self._earth_msg)
        air = self._air = msisAtmosphere.MsisAtmosphere()
        self._air_now = env.atmosphere
        self._activity = [self._msg.SwDataMsg() for _ in range(23)]
        self._write_activity(env.atmosphere)
        for i, msg in enumerate(self._activity):
            air.swDataInMsgs[i].subscribeTo(msg)
        wind = zeroWindModel.ZeroWindModel()
        for m in (field, air):
            m.epochInMsg.subscribeTo(epoch_msg)
        for m in (field, air, wind):
            m.planetPosInMsg.subscribeTo(self._earth_msg)
        for priority, m in enumerate((shadow, wind, air, field), start=10):
            m.addSpacecraftToModel(sc.scStateOutMsg)
            self._add("environment", m, priority)

        if env.drag:
            drag = facetDragDynamicEffector.FacetDragDynamicEffector()
            cd = craft.drag_coefficient * env.atmosphere.density_scale
            for f in craft.facets():
                normal = (np.array(f.normal) / np.linalg.norm(f.normal)).tolist()
                drag.addFacet(f.area_m2, cd, normal, f.position_m)
            drag.atmoDensInMsg.subscribeTo(air.envOutMsgs[0])
            drag.windVelInMsg.subscribeTo(wind.envOutMsgs[0])
            sc.addDynamicEffector(drag)
            self._add("dynamics", drag, 50)
        if env.solar_pressure:
            srp = facetSRPDynamicEffector.FacetSRPDynamicEffector()
            facets, eye = craft.facets(), np.eye(3).tolist()
            srp.setNumFacets(len(facets))
            for f in facets:
                normal = (np.array(f.normal) / np.linalg.norm(f.normal)).tolist()
                diffuse = craft.diffuse if f.diffuse is None else f.diffuse
                specular = craft.specular if f.specular is None else f.specular
                srp.addFacet(f.area_m2, eye, normal, [0.0] * 3, f.position_m, diffuse, specular)
            srp.sunInMsg.subscribeTo(self._sun_msg)
            srp.sunEclipseInMsg.subscribeTo(shadow.eclipseOutMsgs[0])
            sc.addDynamicEffector(srp)
            self._add("dynamics", srp, 49)
        if env.gravity_gradient:
            gradient = GravityGradientEffector.GravityGradientEffector()
            gradient.ModelTag = "gravity_gradient"
            gradient.addPlanetName(earth.planetName)
            sc.addDynamicEffector(gradient)
            self._keep.append(gradient)

    def _build_actuators(self, macros) -> None:
        from Basilisk.simulation import (
            MtbEffector,
            reactionWheelStateEffector,
            thrusterDynamicEffector,
        )
        from Basilisk.utilities import simIncludeRW

        msg, sc = self._msg, self._sc
        craft, env = self.scenario.spacecraft, self.scenario.environment
        act = craft.actuators

        # One effector carries the net dipole: residual plus all coils, already in body axes.
        self._residual = np.array(craft.residual_dipole_a_m2) * float(env.residual_dipole)
        self._torquers = TorquerDriver(act.magnetorquers) if act.magnetorquers else None
        varies = any(c.path == "spacecraft.residual_dipole_a_m2" for c in self._changes)
        if self._torquers or self._residual.any() or varies:
            bars = msg.MTBArrayConfigMsgPayload()
            bars.numMTB = 3
            bars.GtMatrix_B = np.eye(3).ravel().tolist()
            bars.maxMtbDipoles = [_UNLIMITED] * 3
            bars_msg = msg.MTBArrayConfigMsg().write(bars)
            self._dipole_msg = msg.MTBCmdMsg()
            self._write_dipole(np.zeros(3))
            mtb = MtbEffector.MtbEffector()
            mtb.mtbParamsInMsg.subscribeTo(bars_msg)
            mtb.mtbCmdInMsg.subscribeTo(self._dipole_msg)
            mtb.magInMsg.subscribeTo(self._field.envOutMsgs[0])
            sc.addDynamicEffector(mtb)
            self._keep += [bars_msg, mtb]

        self._wheels = act.wheels
        if act.wheels:
            w, factory = act.wheels, simIncludeRW.rwFactory()
            self._wheel_axes, self._wheel_gains = w.true_axes(), w.gains()
            speeds = w.initial_speed_rpm or [0.0] * w.count
            friction = w.coulomb_friction_nm > 0 or w.viscous_friction_nm_s > 0
            for axis, speed in zip(self._wheel_axes, speeds, strict=True):
                factory.create(
                    "custom",
                    axis.tolist(),
                    Js=float(w.inertia_kg_m2),
                    u_max=float(w.max_torque_nm),
                    Omega_max=float(w.max_speed_rpm),
                    Omega=float(speed),
                    useRWfriction=friction,
                    fCoulomb=float(w.coulomb_friction_nm),
                    cViscous=float(w.viscous_friction_nm_s),
                )
            wheels = self._wheel_effector = reactionWheelStateEffector.ReactionWheelStateEffector()
            factory.addToSpacecraft("wheels", wheels, sc)
            self._wheel_msg = msg.ArrayMotorTorqueMsg().write(msg.ArrayMotorTorqueMsgPayload())
            wheels.rwMotorCmdInMsg.subscribeTo(self._wheel_msg)
            self._add("dynamics", wheels, 60)
            self._keep.append(factory)

        self._thrusters = act.thrusters
        if act.thrusters:
            t = act.thrusters
            thr = self._thruster_effector = thrusterDynamicEffector.ThrusterDynamicEffector()
            for axis, gain, position in zip(t.true_axes(), t.gains(), t.positions_m, strict=True):
                unit = thrusterDynamicEffector.THRSimConfig()
                unit.thrLoc_B = [[x] for x in position]
                unit.thrDir_B = [[x] for x in axis]
                unit.MaxThrust = t.max_thrust_n * gain
                unit.steadyIsp = t.specific_impulse_s
                unit.MinOnTime = 0.0  # applied by valve_times instead
                thr.addThruster(unit)
                self._keep.append(unit)
            self._thruster_msg = msg.THRArrayOnTimeCmdMsg().write(msg.THRArrayOnTimeCmdMsgPayload())
            thr.cmdsInMsg.subscribeTo(self._thruster_msg)
            sc.addDynamicEffector(thr)
            self._add("dynamics", thr, 60)

    def _build_recorders(self) -> None:
        """Record states every step, and the environment only when it is recomputed."""
        environment = {
            "earth": self._earth_msg,
            "sun": self._sun_msg,
            "moon": self._moon_msg,
            "field": self._field.envOutMsgs[0],
            "air": self._air.envOutMsgs[0],
            "shadow": self._shadow.eclipseOutMsgs[0],
        }
        states = {"state": self._sc.scStateOutMsg}
        if self._wheels:
            for i in range(self._wheels.count):
                states[f"wheel{i}"] = self._wheel_effector.rwOutMsgs[i]
        if self._thrusters:
            for i in range(self._thrusters.count):
                states[f"thruster{i}"] = self._thruster_effector.thrusterOutMsgs[i]
        self._rec, self._env_rec = {}, {}
        for task, sources, records in (
            ("record", states, self._rec),
            ("environment", environment, self._env_rec),
        ):
            for name, m in sources.items():
                records[name] = m.recorder()
                self._sim.AddModelToTask(task, records[name], ModelPriority=-1)

    # ------------------------------------------------------------ running

    def _write_dipole(self, coils_B: np.ndarray) -> None:
        p = self._msg.MTBCmdMsgPayload()
        p.mtbDipoleCmds = (coils_B + self._residual).tolist()
        self._dipole_msg.write(p, self.tick * self._dt_ns)

    def _write_activity(self, air) -> None:
        for i, value in enumerate([air.ap] * 21 + [air.f107_average, air.f107]):
            payload = self._msg.SwDataMsgPayload(dataValue=value)
            self._activity[i].write(payload, self.tick * self._dt_ns)

    def _apply_changes(self) -> None:
        """Values that change during the episode, once their time has come."""
        env = self.scenario.environment
        while self._changes and self._changes[0].time_s <= self.tick * self.dt + 1e-9:
            c = self._changes.pop(0)
            if c.path == "spacecraft.residual_dipole_a_m2":
                self._residual = np.array(c.value) * float(env.residual_dipole)
            elif c.path.startswith("environment.atmosphere."):
                self._air_now = self._air_now.model_copy(update={c.path.split(".")[-1]: c.value})
                self._write_activity(self._air_now)
            # Anything else, such as a sensor temperature, is not part of the physics.

    def step(
        self,
        command: np.ndarray | None = None,
        ticks: int = 1,
        health: np.ndarray | None = None,
    ) -> np.ndarray:
        """Hold a command for ``ticks``. ``health`` is the fraction of its output that each
        actuator still delivers."""
        n_m, n_w, _ = counts = (
            self.layout.n_torquers,
            self.layout.n_wheels,
            self.layout.n_thrusters,
        )
        command = np.zeros(sum(counts)) if command is None else np.asarray(command, float)
        if command.shape != (sum(counts),) or not np.isfinite(command).all():
            raise ValueError(f"expected {sum(counts)} finite command values")
        health = np.ones(sum(counts)) if health is None else health
        now = self.tick * self._dt_ns
        self._apply_changes()

        dipoles = np.zeros((ticks, 0))
        if self._torquers:
            times = self.dt * np.arange(1, ticks + 1)
            dipoles, mean = self._torquers.step(command[:n_m], times, health[:n_m])
            self._write_dipole(self._torquers.body_dipole(mean))
        elif self._residual.any():
            self._write_dipole(np.zeros(3))
        if self._wheels:
            p = self._msg.ArrayMotorTorqueMsgPayload()
            p.motorTorque = ((command * health)[n_m : n_m + n_w] * self._wheel_gains).tolist()
            self._wheel_msg.write(p, now)
        open_times = np.zeros(0)
        if self._thrusters:
            t = self._thrusters
            open_times = valve_times(
                (command * health)[n_m + n_w :], t.min_on_time_s, ticks * self.dt
            )
            p = self._msg.THRArrayOnTimeCmdMsgPayload()
            p.OnTimeRequest = open_times.tolist()
            # Thrusters only act on a message whose timestamp changed. The startup message is
            # stamped 0, so a command at t = 0 needs a later stamp to be noticed.
            self._thruster_msg.write(p, now + 1)

        for r in self._rec.values():
            r.clear()
        # Refresh the atmosphere's reference radius on a fixed grid, however runs are split.
        end, grid = self.tick + ticks, self._radius_ticks
        while self.tick < end:
            if self.tick % grid == 0:
                state, earth = self._sc.scStateOutMsg.read(), self._earth_msg.read()
                pole = np.array(earth.J20002Pfix[2])
                self._air.planetRadius = reference_radius(np.array(state.r_CN_N), pole)
            self.tick = min(end, (self.tick // grid + 1) * grid)
            # ExecuteSimulation() does this too, after 30 us of progress bar and events.
            self._sim.TotalSim.StepUntilStop(self.tick * self._dt_ns, -1)
        return self._collect(ticks, dipoles, open_times)

    def _environment(self, ticks: np.ndarray) -> dict[str, np.ndarray]:
        """Environment values in force at each tick."""
        updates = int(ticks[-1] // self._env_ticks - (ticks[0] - 1) // self._env_ticks)
        if updates:
            rec, density_scale = self._env_rec, self.scenario.environment.atmosphere.density_scale
            earth, shadow = rec["earth"], rec["shadow"]
            # Basilisk names this field differently depending on import order.
            name = "illuminationFactor" if hasattr(shadow, "illuminationFactor") else "shadowFactor"
            fresh = {
                "field_N": rec["field"].magField_N,
                "sun_N": rec["sun"].PositionVector,
                "sun_velocity_N": rec["sun"].VelocityVector,
                "moon_N": rec["moon"].PositionVector,
                "dcm_PN": np.reshape(earth.J20002Pfix, (updates, 9)),
                "dcm_rate": np.reshape(earth.J20002Pfix_dot, (updates, 9)),
                "illumination": np.reshape(getattr(shadow, name), (updates, 1)),
                "density": np.reshape(rec["air"].neutralDensity, (updates, 1)) * density_scale,
            }
            for r in rec.values():
                r.clear()
            if self._env_now is None:
                self._env_now = {k: v[:1] for k, v in fresh.items()}
            table = {k: np.concatenate([self._env_now[k], v]) for k, v in fresh.items()}
            self._env_now = {k: v[-1:] for k, v in fresh.items()}
            row = ticks // self._env_ticks - (ticks[0] - 1) // self._env_ticks
            values = {k: v[row] for k, v in table.items()}
        else:
            values = dict(self._env_now)
        # The Earth turns 46 m at the equator between 10 Hz ephemeris updates. Carry it forward.
        age = (ticks % self._env_ticks)[:, None] * self.dt
        values["dcm_PN"] = values["dcm_PN"] + age * values.pop("dcm_rate")
        return values

    def _collect(self, n: int, dipoles: np.ndarray, open_times: np.ndarray) -> np.ndarray:
        rec, col = self._rec, self.layout.slices
        out = np.empty((n, self.layout.width))
        state, ticks = rec["state"], np.arange(self.tick - n + 1, self.tick + 1)
        for name, value in self._environment(ticks).items():
            out[:, col[name]] = value
        out[:, col["time"]] = (ticks * self.dt)[:, None]
        out[:, col["position_N"]] = state.r_CN_N
        out[:, col["velocity_N"]] = state.v_CN_N
        q = out[:, col["q_BN"]] = mrp_to_quat(state.sigma_BN)
        out[:, col["omega_B"]] = state.omega_BN_B
        out[:, col["omega_dot_B"]] = state.omegaDot_BN_B
        out[:, col["accel_B"]] = state.nonConservativeAccelpntB_B

        power, torque = np.full(n, float(self._sensor_power)), np.zeros((n, 3))
        if self._torquers:
            out[:, col["dipole"]] = dipoles
            power += self._torquers.power(self._torquers.current)  # cores need none
            field_B = rotate(q, out[:, col["field_N"]])
            torque += cross(self._torquers.body_dipole(dipoles), field_B)
        if self._wheels:
            logs = [rec[f"wheel{i}"] for i in range(self._wheels.count)]
            speed = out[:, col["wheel_speed"]] = np.array([x.Omega for x in logs]).T
            motor = out[:, col["wheel_torque"]] = np.array([x.u_current for x in logs]).T
            power += np.abs(speed * motor).sum(-1) + len(logs) * self._wheels.idle_power_w
            torque -= motor @ self._wheel_axes
        if self._thrusters:
            logs = [rec[f"thruster{i}"] for i in range(self._thrusters.count)]
            out[:, col["thrust"]] = np.array([x.thrustForce for x in logs]).T
            torque += sum(x.thrustTorquePntB_B for x in logs)
            power += self._thrusters.power_w * open_times.sum() / (n * self.dt)
        out[:, col["actuator_torque_B"]] = torque
        out[:, col["power"]] = power[:, None]
        return out

    def run(self, seconds: float | None = None) -> np.ndarray:
        """Coast with no commands. Returns every row, starting with the current state's row 0."""
        seconds = self.scenario.duration_s if seconds is None else seconds
        ticks = round(seconds / self.dt)
        chunk = max(1, round(60 / self.dt))
        rows = [self.initial] if self.tick == 0 else []
        while ticks > 0:
            n = min(chunk, ticks)
            rows.append(self.step(None, n))
            ticks -= n
        return np.concatenate(rows)
