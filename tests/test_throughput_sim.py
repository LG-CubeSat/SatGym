"""The benchmark is only meaningful if the scenario it times is physically sensible."""

import numpy as np
import pytest

from cubesat_adcs.evaluation.throughput import Sim, spice_isolation
from cubesat_adcs.physics.bsk_compat import illumination
from cubesat_adcs.physics.support_data import prefetch


@pytest.fixture(scope="module", autouse=True)
def support_data():
    return prefetch()


@pytest.fixture(scope="module")
def orbit():
    """Environment samples once a minute over a little more than one orbit."""
    sim = Sim(0, env_dt=0.1, dyn_dt=0.1)  # magnitudes do not need the 100 Hz step
    atmo, _, ecl, drag, srp, gg, _, residual = sim._keep
    rows = []
    for _ in range(95):
        sim.advance(60.0)
        rows.append(
            {
                "illumination": illumination(ecl.eclipseOutMsgs[0].read()),
                "density": atmo.envOutMsgs[0].read().neutralDensity,
                "field": np.linalg.norm(sim.mag.envOutMsgs[0].read().magField_N),
                "drag": np.linalg.norm(np.ravel(drag.forceExternal_B)),
                "srp": np.linalg.norm(np.ravel(srp.forceExternal_B)),
                "gravity_gradient": np.linalg.norm(np.ravel(gg.torqueExternalPntB_B)),
                "residual": np.linalg.norm(np.ravel(residual.torqueExternalPntB_B)),
            }
        )
    return {k: np.array([r[k] for r in rows]) for k in rows[0]}


def test_density_is_a_leo_value(orbit):
    # Basilisk's stock "earth" exponential preset gives ~1e-26 here.
    assert orbit["density"].min() > 1e-13
    assert orbit["density"].max() < 1e-11


def test_field_strength(orbit):
    assert orbit["field"].min() > 15e-6
    assert orbit["field"].max() < 55e-6


def test_disturbances_act_and_have_the_right_size(orbit):
    assert 1e-7 < orbit["drag"].max() < 1e-5
    assert 1e-7 < orbit["srp"].max() < 1e-6
    # 1.5 n^2 (I_t - I_a) bounds the gravity-gradient torque.
    bound = 1.5 * (1.107e-3) ** 2 * (0.0419 - 0.0067)
    assert 0.1 * bound < orbit["gravity_gradient"].max() < 1.05 * bound
    assert orbit["residual"].max() > 1e-8


def test_solar_pressure_stops_in_shadow(orbit):
    dark = orbit["illumination"] == 0
    assert dark.any() and not dark.all()
    assert orbit["srp"][dark].max() == 0


def test_sims_in_one_process_do_not_share_spice_state():
    result = spice_isolation()
    assert result["epochs_differ"]
    assert result["bit_identical"], result
