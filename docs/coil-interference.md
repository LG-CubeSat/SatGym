# Magnetorquers and the magnetometer

A running magnetorquer makes a magnetic field at the magnetometer that can be as strong as the Earth's. With
`preset:actuators_generic` and a magnetometer at (3, 3, 4) cm, one coil at full strength adds 16 to 19 µT and all three add 34 µT.
The Earth's field in low orbit is 20 to 50 µT.

## What is modelled

| Effect | Setting | Default |
|---|---|---|
| Each coil's field at each magnetometer, from their positions | `positions_m` | on when given |
| A rod of some length rather than a point | `rod_length_m` | 0, a point |
| Current rising and fading after a command | `time_constant_s` | 5 ms |
| Proportional or on/off drive, dead band, strongest dipole | `drive`, `deadband`, `max_dipole` | proportional |
| Errors of one build in strength, alignment and position | `gain_error`, `misalignment_deg`, `position_error_m` | none |
| Magnetism left in a core: it stays until a stronger drive, or one the other way | `remanence` | 0 |
| What is left of the drive's ripple in one reading | `ripple` | 0 |
| Time one reading takes, over which the coil field is averaged | `integration_s` on the magnetometer | 0, an instant |
| Structure that shields or strengthens the field | `torquer_coupling` on the magnetometer | 1 |
| A fault that adds coil field | `interference` | off |

The first nine settings but the last two belong to `spacecraft.actuators.magnetorquers`. Both physics engines model them.

**Not modelled:** fields of reaction wheels and other electronics, cores that the Earth's field magnetizes, and soft iron beyond the
magnetometer's scale and cross-axis errors. The remanence rule is simple and has not been compared with a real core.

## Turning it on

`preset:coil_errors` sets every error in the table except the measurement time, which each magnetometer sets for itself.

```yaml
include: [preset:cubesat_3u, preset:sensors_generic, preset:actuators_generic, preset:coil_errors]
spacecraft:
  sensors:
    mag: {integration_s: 0.008}
```

Its sizes are guesses. The exception is remanence, 0.1 to 2.5% of full strength: datasheets of the 0.2 A m² NewSpace NCTR-M002 rod
give limits of [0.001](https://www.cubesatshop.com/wp-content/uploads/2016/06/NewSpace-Magnetorquer-Rod_6a-1.pdf) and
[0.005 A m²](https://www.cubesatshop.com/wp-content/uploads/2016/06/NewSpace-Magnetorquer-Rod_7b.pdf). Measure your own hardware.

## What flight software is told

The estimators take the coil field off each magnetometer reading. They know the **design**: positions, axes, rod length, and what
the driver makes of a command (dead band, on/off, limit). They do not know how one build differs from it, nor its remanence or
ripple. The Kalman filters also ignore a magnetometer while the expected coil field is above 2 µT. B-dot and the pointing
controllers rest the coils while they read.

## Checks

`tests/test_interference.py` compares the simulator with calculations written out in the test: the rod against 4,000 small dipoles
along it, the averaged reading against the dipole stepped every 0.1 ms, the size of the ripple, and what a core keeps.

## Effect on the estimators

The results in [results.md](results.md) were flown with the coils off. To see what that leaves out, 32 development spacecraft
flew 60 s three times: coils off, B-dot running ideal coils, and B-dot running coils with `preset:coil_errors` and magnetometers
that take 8 ms to read. Share of the time within 1°, and the median error, from 10 s on:

| Sensors | Coils | Fair Kalman filter | One AKD1500 | Two AKD1500s |
|---|---|---|---|---|
| All, with random faults | off | 82% (0.05°) | 83% (0.05°) | 86% (0.05°) |
| | ideal | 82% (0.05°) | 83% (0.05°) | 83% (0.05°) |
| | with errors | 81% (0.05°) | 83% (0.05°) | 83% (0.05°) |
| No star tracker | off | 50% (0.41°) | 51% (0.51°) | 50% (0.50°) |
| | ideal | 49% (0.37°) | 52% (0.45°) | 51% (0.45°) |
| | with errors | 49% (0.54°) | 52% (0.54°) | 52% (0.53°) |

**The coil errors made no clear difference at this size of test.** Without a star tracker the median error rose by 48% for the
filter and by 20% for the chips, from ideal to with errors, but the 95% ranges over spacecraft include no change (0.94 to 1.93
times for the filter, 0.92 to 1.65 for the chips). The share within 1° moved by 1.3 points at most. No network was trained with
these errors.

```
python -m satgym.evaluation.coils docs/benchmarks/coils --craft 32
```
