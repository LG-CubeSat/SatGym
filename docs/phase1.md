# Phase 1: physics, conventional sensors, actuators, configuration

Everything in section 5 of the specification except the raw star camera, plus actuators and a
first controller. Results are in the [validation report](validation/report.md), which also
covers later phases.

## Use

```
cubesat-adcs simulate configs/scenarios/demo_detumble.yaml --controller bdot
cubesat-adcs simulate configs/scenarios/leo_all_sensors.yaml --count 8 --seed 100
cubesat-adcs validate --out docs/validation     # 72 s
pytest -n 6 -m "not slow"                       # 20 s; "-m slow" adds 85 s
```

`simulate` writes `truth.npz` and `observations.npz` to `runs/`. Truth holds the resolved
scenarios, including every hidden bias. Observations hold only what onboard software would see.
Add `--vizard` to record a file for the Vizard viewer.

From Python:

```python
from cubesat_adcs.algorithms.control import BDot
from cubesat_adcs.config import ScenarioTemplate
from cubesat_adcs.simulation import Simulation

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

Validation found both.

| Problem | Effect | Before | After |
|---|---|---|---|
| The atmosphere model gets height above a sphere, not the ellipsoid | Air density too high away from the equator | 23.5% | 0.23% |
| The Earth's rotation uses a low-accuracy formula | GNSS and field references turned, about 10 km at the equator | 0.094 deg | 0.003 deg |

## Speed

256 spacecraft in lockstep, 31 workers. **Another job was using about half of the CPU**, so repeat
this on an idle machine.

| Scenario | Physics only, control steps/s | With all sensors, control steps/s |
|---|---|---|
| Every sensor and actuator, 50 Hz control | 44,000 to 74,000 | 25,000 (CPU), 37,000 (CUDA) |
| LG detumble, 20 Hz control | 36,000 to 41,000 | 29,000 (CPU) |

The target is 50,000 before sensors. Under the same load, the Phase 0 benchmark gave 69,000 and
this simulator 74,000. LG does 2.5 times as much physics per control step.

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
- Magnetometers feel the coils' dipole fields but not wheels or other electronics.
- Spacecraft in one batch must have the same sensors, sensor rates and actuator counts.
- Epochs must lie in 2025-2029, where the field model is valid.

## Carried forward

- **Rebuilding a spacecraft leaks about 13 kB inside Basilisk.** That is 1.3 GB after 100,000
  episodes, so worker processes restart after every 5,000 spacecraft.
- `ppigrf`, `pymsis` and `astropy` are only needed for `validate` and the tests.
