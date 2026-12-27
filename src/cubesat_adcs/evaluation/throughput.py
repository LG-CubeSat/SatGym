"""Phase 0: how fast does Basilisk run a full LEO attitude scenario on this machine?

Measures, with one persistent pool of worker processes:

* open loop    -- one long ExecuteSimulation call (recording trajectories)
* closed loop  -- stop every control step, write a dipole command, read the state
* lockstep     -- closed loop with every spacecraft synchronised through the parent

It also checks that several SPICE-driven sims can share a process without affecting
each other, because SPICE keeps its kernel pool in global state.

    cubesat-adcs benchmark [--window 2.0] [--out report.json]
"""

from __future__ import annotations

import json
import multiprocessing as mp
import os
import platform
import time
from pathlib import Path

import numpy as np

from cubesat_adcs.physics.support_data import prefetch

DYN_DT = 0.01  # s, 100 Hz dynamics (spec section 9)
CTRL_DT = 0.02  # s, 50 Hz controller (spec section 9)
EPOCHS = ("2026 MARCH 20 12:00:00.0 (UTC)", "2027 SEPTEMBER 05 03:30:00.0 (UTC)")

# 3U box: (area m^2, outward normal, centre of pressure m)
HX, HZ = 0.05, 0.17
FACETS = [
    (0.034, (1, 0, 0), (HX, 0, 0)),
    (0.034, (-1, 0, 0), (-HX, 0, 0)),
    (0.034, (0, 1, 0), (0, HX, 0)),
    (0.034, (0, -1, 0), (0, -HX, 0)),
    (0.010, (0, 0, 1), (0, 0, HZ)),
    (0.010, (0, 0, -1), (0, 0, -HZ)),
]


class Sim:
    """One 3U spacecraft with every section 3 disturbance and three magnetorquers."""

    def __init__(
        self,
        seed: int,
        env_dt: float = DYN_DT,
        dyn_dt: float = DYN_DT,
        gravity_degree: int = 8,
    ):
        from Basilisk.architecture import messaging
        from Basilisk.simulation import (
            GravityGradientEffector,
            MtbEffector,
            eclipse,
            exponentialAtmosphere,
            facetDragDynamicEffector,
            facetSRPDynamicEffector,
            magneticFieldWMM,
            spacecraft,
            zeroWindModel,
        )
        from Basilisk.utilities import (
            SimulationBaseClass,
            macros,
            orbitalMotion,
            simHelpers,
            simIncludeGravBody,
        )
        from Basilisk.utilities.supportDataTools.dataFetcher import DataFile, get_path

        rng = np.random.default_rng(seed)
        self.epoch = EPOCHS[seed % len(EPOCHS)]
        self._messaging, self._ns = messaging, macros.sec2nano
        sim = self.sim = SimulationBaseClass.SimBaseClass()
        proc = sim.CreateNewProcess("p")
        # Higher priority runs first: refresh the environment, then integrate.
        proc.addTask(sim.CreateNewTask("env", macros.sec2nano(env_dt)), 20)
        proc.addTask(sim.CreateNewTask("dyn", macros.sec2nano(dyn_dt)), 10)

        sc = self.sc = spacecraft.Spacecraft()
        sc.ModelTag = "sc"
        inertia = np.diag([0.0419, 0.0419, 0.0067])
        sc.hub.mHub = 4.0
        sc.hub.r_BcB_B = [[0.004], [-0.003], [0.010]]  # without an offset, drag/SRP torque cancels
        sc.hub.IHubPntBc_B = simHelpers.np2EigenMatrix3d(inertia.flatten().tolist())

        grav = self._grav = simIncludeGravBody.gravBodyFactory()
        earth = grav.createEarth()
        earth.isCentralBody = True
        earth.useSphericalHarmonicsGravityModel(
            str(get_path(DataFile.LocalGravData.GGM03S)), gravity_degree
        )
        grav.createSun()
        grav.createMoon()
        spice = self.spice = grav.createSpiceInterface(time=self.epoch)
        spice.zeroBase = "Earth"
        grav.addBodiesTo(sc)
        earth_msg, sun_msg = spice.planetStateOutMsgs[0], spice.planetStateOutMsgs[1]
        self.sun_msg = sun_msg

        epoch_msg = self._epoch_msg = simHelpers.timeStringToGregorianUTCMsg(self.epoch)
        mag = self.mag = magneticFieldWMM.MagneticFieldWMM()
        mag.configureWMMFile(str(get_path(DataFile.MagneticFieldData.WMM)))
        mag.epochInMsg.subscribeTo(epoch_msg)
        mag.planetPosInMsg.subscribeTo(earth_msg)

        atmo = exponentialAtmosphere.ExponentialAtmosphere()
        # Basilisk's stock "earth" preset extrapolates from sea level with an 8.5 km scale
        # height, giving ~1e-26 kg/m^3 at 500 km. Anchor at 500 km instead (Vallado table 8-4).
        atmo.planetRadius = 6378136.6
        atmo.scaleHeight = 63.822e3
        atmo.baseDensity = 6.967e-13 * np.exp(500e3 / atmo.scaleHeight)
        atmo.planetPosInMsg.subscribeTo(earth_msg)
        wind = zeroWindModel.ZeroWindModel()
        wind.planetPosInMsg.subscribeTo(earth_msg)
        ecl = eclipse.Eclipse()
        ecl.sunInMsg.subscribeTo(sun_msg)
        ecl.addPlanetToModel(earth_msg)
        for m in (mag, atmo, wind, ecl):
            m.addSpacecraftToModel(sc.scStateOutMsg)

        drag = facetDragDynamicEffector.FacetDragDynamicEffector()
        srp = facetSRPDynamicEffector.FacetSRPDynamicEffector()
        srp.setNumFacets(len(FACETS))
        eye = np.eye(3).tolist()
        for area, n, r in FACETS:
            drag.addFacet(area, 2.2, list(n), list(r))
            srp.addFacet(area, eye, list(n), [0.0, 0.0, 0.0], list(r), 0.2, 0.3)
        drag.atmoDensInMsg.subscribeTo(atmo.envOutMsgs[0])
        drag.windVelInMsg.subscribeTo(wind.envOutMsgs[0])
        srp.sunInMsg.subscribeTo(sun_msg)
        srp.sunEclipseInMsg.subscribeTo(ecl.eclipseOutMsgs[0])

        gg = GravityGradientEffector.GravityGradientEffector()
        gg.addPlanetName(earth.planetName)

        bars = messaging.MTBArrayConfigMsgPayload()
        bars.numMTB = 3
        bars.GtMatrix_B = np.eye(3).flatten().tolist()
        bars.maxMtbDipoles = [0.2] * 3
        self._bars = messaging.MTBArrayConfigMsg().write(bars)
        self.cmd = messaging.MTBCmdMsg().write(self._dipole([0.0, 0.0, 0.0]))
        residual = self._residual = messaging.MTBCmdMsg().write(
            self._dipole(rng.normal(0, 0.005, 3))
        )
        mtb, res = MtbEffector.MtbEffector(), MtbEffector.MtbEffector()
        for eff, msg in ((mtb, self.cmd), (res, residual)):
            eff.mtbCmdInMsg.subscribeTo(msg)
            eff.mtbParamsInMsg.subscribeTo(self._bars)
            eff.magInMsg.subscribeTo(mag.envOutMsgs[0])

        effectors = (drag, srp, gg, mtb, res)
        for i, eff in enumerate(effectors):
            eff.ModelTag = f"eff{i}"
            sc.addDynamicEffector(eff)
        for i, m in enumerate((spice, mag, atmo, wind, ecl)):
            m.ModelTag = f"env{i}"
            sim.AddModelToTask("env", m, ModelPriority=100 - i)
        for i, m in enumerate((drag, srp, sc)):
            sim.AddModelToTask("dyn", m, ModelPriority=100 - i)
        self._keep = (atmo, wind, ecl, *effectors)

        oe = orbitalMotion.ClassicElements()
        oe.a, oe.e = 6878.137e3, 0.001
        oe.i = np.radians(51.6)
        oe.Omega, oe.omega, oe.f = rng.uniform(0, 2 * np.pi, 3)
        r, v = orbitalMotion.elem2rv(earth.mu, oe)
        sc.hub.r_CN_NInit, sc.hub.v_CN_NInit = r, v
        sc.hub.sigma_BNInit = rng.uniform(-0.3, 0.3, 3).tolist()
        sc.hub.omega_BN_BInit = [0.08, -0.06, 0.045]

        self.t = 0.0
        sim.InitializeSimulation()

    def _dipole(self, m):
        p = self._messaging.MTBCmdMsgPayload()
        p.mtbDipoleCmds = [float(x) for x in m]
        return p

    def advance(self, dt: float) -> None:
        self.t += dt
        self.sim.ConfigureStopTime(self._ns(self.t))
        self.sim.ExecuteSimulation()

    def control_step(self) -> np.ndarray:
        """Advance one control period with a rate-damping command; return the state."""
        s = self.sc.scStateOutMsg.read()
        b_n = np.asarray(self.mag.envOutMsgs[0].read().magField_N)
        w = np.asarray(s.omega_BN_B)
        # Cheap stand-in for a controller. Not a real B-dot law: b_n is not rotated.
        self.cmd.write(self._dipole(np.clip(3e4 * np.cross(b_n, w), -0.2, 0.2)))
        self.advance(CTRL_DT)
        return np.concatenate([s.r_BN_N, s.v_BN_N, s.sigma_BN, w, b_n])


def worker(conn) -> None:
    os.environ["OMP_NUM_THREADS"] = "1"
    sims: list[Sim] = []
    while True:
        msg = conn.recv()
        op = msg[0]
        if op == "build":
            _, n, seed, env_dt = msg
            t0 = time.perf_counter()
            sims = [Sim(seed + i, env_dt) for i in range(n)]
            conn.send(time.perf_counter() - t0)
        elif op == "open":
            t0, steps = time.perf_counter(), 0
            while time.perf_counter() - t0 < msg[1]:
                for s in sims:
                    s.advance(1.0)
                steps += len(sims) * round(1.0 / DYN_DT)
            conn.send((steps, time.perf_counter() - t0))
        elif op == "closed":
            t0, steps = time.perf_counter(), 0
            while time.perf_counter() - t0 < msg[1]:
                for s in sims:
                    s.control_step()
                steps += len(sims)
            conn.send((steps, time.perf_counter() - t0))
        elif op == "lock":
            conn.send_bytes(np.stack([s.control_step() for s in sims]).tobytes())
        elif op == "spice":
            conn.send(spice_isolation())
        elif op == "rss":
            import psutil

            conn.send(psutil.Process().memory_info().rss / 2**20)
        elif op == "stop":
            return


def spice_isolation(seconds: float = 5.0) -> dict:
    """Interleaving two sims with different epochs must match running each alone."""

    def snap(s: Sim):
        st = s.sc.scStateOutMsg.read()
        return np.concatenate([s.sun_msg.read().PositionVector, st.r_BN_N, st.sigma_BN])

    alone = []
    for seed in (0, 1):
        s = Sim(seed)
        for _ in range(int(seconds)):
            s.advance(1.0)
        alone.append(snap(s))
        del s
    pair = [Sim(0), Sim(1)]
    for _ in range(int(seconds)):
        for s in pair:
            s.advance(1.0)
    mixed = [snap(s) for s in pair]
    return {
        "bit_identical": all(np.array_equal(a, b) for a, b in zip(alone, mixed)),
        "max_abs_diff": float(max(np.abs(a - b).max() for a, b in zip(alone, mixed))),
        "epochs_differ": bool(np.linalg.norm(alone[0][:3] - alone[1][:3]) > 1e9),
    }


def run(window: float = 2.0, max_procs: int | None = None, out: Path | None = None) -> dict:
    max_procs = max_procs or min(32, os.cpu_count() or 1)
    start = time.perf_counter()
    prefetch()
    ctx = mp.get_context("spawn")
    pool = []
    for _ in range(max_procs):
        here, there = ctx.Pipe()
        p = ctx.Process(target=worker, args=(there,), daemon=True)
        p.start()
        pool.append((p, here))

    def call(n, *msg):
        for _, c in pool[:n]:
            c.send(msg)
        return [c.recv() for _, c in pool[:n]]

    def build(procs, sims, env_dt):
        for i, (_, c) in enumerate(pool[:procs]):
            c.send(("build", sims, 1000 * i, env_dt))
        return [c.recv() for _, c in pool[:procs]]

    rows = []

    def record(name, procs, sims, env_hz, **values):
        rows.append(dict(test=name, procs=procs, sims_per_proc=sims, env_hz=env_hz, **values))
        shown = "  ".join(f"{k}={v:,.4g}" for k, v in values.items())
        print(
            f"{name:9s} procs={procs:<3d} sims/proc={sims:<3d} env={env_hz:>3g}Hz  {shown}",
            flush=True,
        )

    call(max_procs, "build", 0, 0, 1.0)  # wait until every worker is up
    print(f"pool of {max_procs} ready after {time.perf_counter() - start:.1f}s")

    spice = call(1, "spice")[0]
    print("SPICE isolation:", spice)

    procs_list = sorted({1, 8, 16, max_procs})
    for env_hz in (100, 10):
        for procs in procs_list if env_hz == 10 else (1, max_procs):
            tb = build(procs, 1, 1 / env_hz)
            for mode in ("open", "closed"):
                res = call(procs, mode, window)
                rate = sum(s / t for s, t in res)
                step = DYN_DT if mode == "open" else CTRL_DT
                record(mode, procs, 1, env_hz, steps_per_s=rate, x_realtime=rate * step)
            if procs == 1:
                record("build", 1, 1, env_hz, seconds_per_sim=tb[0])

    for total in (64, 256):
        sims = total // max_procs
        if not sims:
            continue
        build(max_procs, sims, 0.1)
        n, t0 = 0, time.perf_counter()
        while time.perf_counter() - t0 < window:
            for _, c in pool:
                c.send(("lock",))
            batch = [np.frombuffer(c.recv_bytes()) for _, c in pool]
            n += 1
        dt = time.perf_counter() - t0
        assert np.isfinite(np.concatenate(batch)).all()
        record(
            "lockstep",
            max_procs,
            sims,
            10,
            spacecraft=max_procs * sims,
            batch_steps_per_s=n / dt,
            env_steps_per_s=n * max_procs * sims / dt,
            x_realtime_each=n / dt * CTRL_DT,
            rss_mb_per_proc=float(np.mean(call(max_procs, "rss"))),
        )

    for p, c in pool:
        c.send(("stop",))
    for p, _ in pool:
        p.join(5)
    total_s = time.perf_counter() - start
    print(f"total {total_s:.1f}s")
    from importlib.metadata import version

    report = {
        "cpu": platform.processor(),
        "logical_cpus": os.cpu_count(),
        "bsk": version("bsk"),
        "dyn_hz": 1 / DYN_DT,
        "ctrl_hz": 1 / CTRL_DT,
        "window_s": window,
        "spice": spice,
        "rows": rows,
    }
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, indent=2))
    return report
