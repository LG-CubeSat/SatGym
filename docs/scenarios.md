# Scenarios and physics

A scenario is a YAML file that says which spacecraft flies, on what orbit, how it starts out turning, and what goes wrong.
The [validation report](validation/report.md) compares the physics with independent references.

## Use

```
satgym simulate configs/scenarios/demo_detumble.yaml --controller bdot
satgym simulate configs/scenarios/leo_all_sensors.yaml --count 8 --seed 100
satgym validate --out docs/validation     # 72 s
pytest -n 6 -m "not slow"                       # 20 s; "-m slow" adds 85 s
```

`simulate` writes `truth.npz` and `observations.npz` to `runs/`. Truth holds the resolved
scenarios, including every hidden bias. Observations hold only what onboard software would see.
Add `--vizard` to record a file for the Vizard viewer.

From Python:

```python
from satgym.algorithms.control import BDot
from satgym.config import ScenarioTemplate
from satgym.simulation import Simulation

template = ScenarioTemplate.load("configs/scenarios/demo_detumble.yaml")
scenarios = [template.sample(seed) for seed in range(16)]
if __name__ == "__main__":  # worker processes import this file
    with Simulation(scenarios) as sim:
        control = BDot(scenarios)
        for _ in range(1000):
            obs = sim.step(control(sim.observation))  # obs["mag"].value, .timestamp, .age, .valid
        sim.truth.q_BN  # for supervision and scoring only
```

## Scenarios

A scenario is YAML. It can include presets (`preset:cubesat_1u` to `12u`, `lg_3u`,
`sensors_generic`, `actuators_generic`) and override any value. Any value can be a distribution:

```yaml
mass_kg: {dist: normal, mean: 4.0, std: 0.2, low: 3.4, high: 4.6}
```

Unknown keys and physically impossible values are errors. Each random value has its own stream, so
adding one does not change the others.

## Conventions

- `q_BN` is scalar-first and turns inertial (J2000) components into body components. LG firmware
  stores the same rotation scalar-last.
- The body origin is the geometric centre. Sensor boresights are +z of the sensor frame.
- Units are SI unless a name says otherwise.

## Two Basilisk errors, corrected here

Both were found by comparison with independent references.

| Problem | Effect | Before | After |
|---|---|---|---|
| The atmosphere model gets height above a sphere, not the ellipsoid | Air density too high away from the equator | 23.5% | 0.23% |
| The Earth's rotation uses a low-accuracy formula | GNSS and field references turned, about 10 km at the equator | 0.094 deg | 0.003 deg |

## LG detumble

From the firmware simulator's tumble of 6.3 deg/s, B-dot leaves at most 0.5 deg/s after 50 minutes
in 8 random orbits. Some orbits take three times as long as others, because no torque is
available along the magnetic field.

Mass, inertia, center of mass, residual dipole, coil dipole, coil time constant, and the
magnetometer and Sun sensor are placeholders. They are listed under `provisional` in
`presets/lg_3u.yaml`. Detumble time scales with inertia and coil dipole.

## Simplifications

- Solar and geomagnetic activity are constant within a run, unless the scenario changes them.
- Eclipses use a spherical Earth without atmospheric refraction.
- The Earth reflects 30% of sunlight everywhere, for the coarse Sun sensors.
- Magnetometers feel [the magnetorquers](coil-interference.md) but not wheels or other electronics.
- Spacecraft in one batch must have the same sensors, sensor rates and actuator counts.
- Epochs must lie in 2025-2029, where the field model is valid.

## Limits of long runs

Rebuilding a spacecraft leaks about 13 kB inside Basilisk, which is 1.3 GB after 100,000 episodes, so worker processes restart after
every 5,000 spacecraft. `ppigrf`, `pymsis` and `astropy` are only needed for `validate` and the tests.
