import pytest

from cubesat_adcs.config import ScenarioTemplate
from cubesat_adcs.physics.support_data import prefetch


@pytest.fixture(scope="session", autouse=True)
def support_data():
    return prefetch()


QUIET = {
    "gravity": "point",
    "third_body": False,
    "drag": False,
    "solar_pressure": False,
    "gravity_gradient": False,
    "residual_dipole": False,
}


@pytest.fixture
def make():
    """Build a scenario from a small set of changes. ``quiet=True`` removes all disturbances."""

    def build(changes=None, quiet=False, seed=0, include="preset:cubesat_3u"):
        base = {
            "include": include,
            "epoch": "2026-03-20T12:00:00Z",
            "orbit": {"type": "keplerian", "altitude_km": 500, "inclination_deg": 51.6},
            "attitude": {"q_BN": [0.5, 0.5, -0.5, 0.5], "omega_rad_s": [0.08, -0.06, 0.045]},
        }
        t = ScenarioTemplate(base)
        if quiet:
            t = t.override({"environment": QUIET})
        return t.override(changes or {}).sample(seed)

    return build
