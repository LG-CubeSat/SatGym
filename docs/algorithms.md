# Algorithms and benchmarks

## Use

```
satgym app            # choose "Attitude from" and a pointing controller, then break a sensor
satgym simulate configs/scenarios/leo_all_sensors.yaml --controller sun
satgym bench          # regenerates every benchmark table
satgym train filter --cell gru --minutes 10
satgym train tracker --minutes 25
satgym onnx runs/models/fusion_gru.pt
tensorboard --logdir runs/tensorboard
```

`train`, `onnx` and the energy readings need `pip install -e .[neural]`. Weights go to `runs/models`;
set `SATGYM_MODELS=runs/models` to use them in the app and the benchmark.

## What was built

| Part | Method |
|---|---|
| Attitude from one moment | TRIAD and Davenport's q-method (the exact answer that QUEST approximates) |
| Attitude over time | Multiplicative extended Kalman filter (MEKF) with sensor error states |
| Start without the Sun | Eight small filters on the magnetic field alone, over some minutes |
| Star tracker | Star finding, pattern lookup in the catalogue, no starting guess |
| Learned star tracker | Convolutional network from image to attitude |
| Learned filters | Exact gyro kinematics, with a network choosing the corrections: MLP, GRU, transformer, spiking |
| Pointing | Quaternion feedback on wheels, momentum dumping by coils |
| Pointing without wheels | LG spins slowly about the axis that should face the Sun, and the coils steer the spin |
| Detumble | B-dot |

An algorithm receives only the `Observation`, the spacecraft's nominal design and what the ground would
upload: the date, an orbit about 1 km off, and the camera calibration.

### Add your own

```python
from satgym.algorithms.neural.cells import Cell, register


@register("mine")
class MyCell(Cell):
    def __init__(self, inputs, width): ...  # must set self.width
    def start(self, n, device=None, dtype=torch.float32): ...  # tuple of tensors, spacecraft first
    def forward(self, x, state): ...  # returns output [N, width] and the new state
```

It can then be trained, exported and benchmarked by name. State is explicit, so recurrent, spiking
and hybrid models fit the same interface.

## Checks

| Check | Result |
|---|---|
| Kalman filter errors outside its own 3 sigma, limit 1% | 3U 0.08% (128 craft), LG 0.25% (64), LG while its coils steer 0.04% (32) |
| Star tracker with no starting guess | Solves 256 of 256 clear views, none wrong, median error 6.1 arcsec with a clean camera |
| One command regenerates the benchmark | `satgym bench`, 25 minutes |

The filter checks in the [validation report](validation/report.md) use seeds that were never used to tune it.

## Results

Everything is in the [benchmark report](benchmarks/algorithms/report.md): 11 tasks at four levels. Held-out
conditions (new fault types, faster tumbling, other orbits) were never trained on.

**Attitude, 95% error in degrees while the method calls itself valid**

| Task | Level | Kalman | MLP | Recurrent | Transformer | Spiking | QUEST |
|---|---|---|---|---|---|---|---|
| Tracking, median | nominal | **0.16** | 0.34 | 0.43 | 0.44 | 0.47 | 1.2 |
| Tracking | nominal | 10.9 | 5.3 | 6.9 | 6.1 | **4.9** | 7.9 |
| Tracking | severe | 79 | 12 | 11 | 8.8 | **7.8** | 17 |
| Eclipse | severe | 100 | 23 | 19 | 20 | **10** | 13 |
| Tracking | held out | **13** | 142 | 148 | 37 | 119 | 36 |
| Tumbling | severe | **0.5** | 3.1 | 5.0 | 4.6 | 6.5 | 9.0 |
| Sensor failure | held out | **9.7** | 34 | 33 | 35 | 35 | 35 |

- **Use the Kalman filter by default.** Its median is the best in nominal conditions, it handles tumbling
  up to the 30 deg/s tested, and below the severe level it was never sure of a wrong answer.
- **It breaks at the severe level**, where half the samples are lost, noise is high and the gyro
  bias jumps. It was confidently wrong 28% of the time in tracking. The transformer and the spiking filter did best, with 10%.
- **Learned filters do not generalize** to fault types they never saw. When tumbling they are now usable,
  but the Kalman filter is still 6 to 10 times better.
- **The simplest network does as well as the others** in nominal conditions, so memory gains little there.
- **The spiking filter had more training than the other learned filters:** 512 neurons that can remember for up to 20 s,
  and 8 times as many flights. Each case flies only 32 craft, so see the larger test in [the spiking filter's page](attitude-filter.md).
- **The [spiking star tracker](star-tracker.md)** and the [systems for AKD1500 chips](akd1500.md) have their own pages.
- **The star CNN does not work on the default camera**, which has lasting defects like a real one. The CNN learned on a cleaner
  camera, where its error was about 3 degrees. It is kept for comparison.

The catalogue tracker answers 72% of nominal benchmark images, with a median error of 22 arcsec. It solves 99.5% of images
where the Earth, Moon and Sun take less than a fifth of the view. At the severe level it answers 8%, and one of those
20 answers was 109 degrees wrong.
These figures are from images with streaks several times too short for craft that turn at up to 1.7°/s (fixed 2026-12-31, not yet
re-run).

**Pointing with the Kalman filter, 3U with wheels**

| Task | Nominal, median | Nominal, not settled | Severe, not settled | Held out, not settled |
|---|---|---|---|---|
| Sun | 0.15 deg | 0% | 0% | 88% |
| Earth | 0.15 deg | 0% | 0% | 100% |
| Any attitude | 0.79 deg | 19% | 44% | 94% |
| 60 deg turn | 1.3 deg | 19% | 50% | 100% |

Settled means below 2 degrees until the end. The held-out level turns the mountings of three sensors, which
the filter cannot detect when no star tracker is available.

**LG has no wheels, so pointing is slow.** In 8 simulated craft, 5 were within 4 degrees of the Sun after 100
minutes and the others were 23 to 39 degrees away.

## Coils and the magnetometer

LG's coils spoil its magnetometer readings: at full power they add 6 to 10 µT, a fifth to a half of the Earth's field. Before
the pointing controller rested them, 36 to 65% of the filter's errors were outside its own 3 sigma. **Flight software should rest
the coils whenever it reads the magnetometer.**

## Limits

- Learned filters trained for 10 minutes each on 2,048 flights, sharing the GPU with another job. Longer
  training may help.
- The star CNN learned from one camera design with little noise. It took 45 minutes: 25 as `satgym train tracker`
  does, then 20 more, three quarters of it on rendered images.
- GPU energy is for the whole card, and another job was using it. Compare the sizes, not the digits.
- Estimator cases fly 32 craft and control cases 16, so one craft moves a share by 3 or 6 points.
- The LG numbers rest on assumed mass, coil strength and sensor errors until those are measured.
