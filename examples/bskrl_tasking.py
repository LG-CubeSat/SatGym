"""Plan a CubeSat's day in BSK-RL, with the same spacecraft that this package controls.

Needs an environment of its own, because BSK-RL pins an old pytest:

    python -m venv bskrl
    bskrl/bin/pip install ".[bskrl]"        # Windows: bskrl\\Scripts\\pip
    bskrl/bin/python examples/bskrl_tasking.py
"""

import gymnasium
import numpy as np
from bsk_rl import act, data, obs, sats, scene
from bsk_rl.sim import fsw

from cubesat_adcs.config import ScenarioTemplate
from cubesat_adcs.rl.bskrl import dynamics, sat_args


def main() -> None:
    template = ScenarioTemplate.load("configs/scenarios/demo_detumble.yaml")
    # BSK-RL has no coils to stop a fast tumble, so start after that.
    slow = template.override({"attitude": {"omega_rad_s": [0.002, -0.001, 0.001]}})
    scenario = slow.sample(0)

    class CubeSat(sats.Satellite):
        observation_spec = (
            obs.SatProperties({"prop": "battery_charge_fraction"}, {"prop": "wheel_speeds"}),
            obs.Eclipse(),
        )
        action_spec = (act.Charge(duration=300.0), act.Drift(duration=300.0))
        dyn_type = dynamics(scenario)
        fsw_type = fsw.BasicFSWModel

    env = gymnasium.make(
        "SatelliteTasking-v1",
        satellite=CubeSat("cubesat", sat_args(scenario)),
        scenario=scene.UniformTargets(0),
        rewarder=data.NoReward(),
        time_limit=3000.0,
        log_level="ERROR",
        disable_env_checker=True,
    )
    env.reset(seed=0)
    craft = env.unwrapped.satellite.dynamics
    inertia = np.reshape(craft.scObject.hub.IHubPntBc_B, (3, 3)).diagonal()
    ours = scenario.spacecraft.inertia().diagonal()
    print(f"{scenario.spacecraft.name}, inertia there {inertia.round(4)}, here {ours.round(4)}")
    assert np.allclose(inertia, ours, rtol=0.05)

    over = False
    while not over:
        # Charge, which points the panels at the Sun, and drift now and then.
        choice = int(env.unwrapped.simulator.sim_time % 1500 >= 1200)
        _, _, lost, late, _ = env.step(choice)
        over = lost or late
        rate = np.degrees(np.linalg.norm(craft.omega_BN_B))
        busy = np.abs(craft.wheel_speeds_fraction).max()
        print(
            f"{env.unwrapped.simulator.sim_time:6.0f} s  {'drift' if choice else 'charge':6s}  "
            f"{rate:.3f} deg/s  wheels at {100 * busy:3.0f}%  "
            f"battery at {100 * craft.battery_charge_fraction:.0f}%"
        )
    assert not lost, "the satellite was lost"
    env.close()


if __name__ == "__main__":
    main()
