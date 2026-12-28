# Phase 4: algorithms and benchmarks

Covers sections 11, 12 and 13 of the specification.

## Use

```
cubesat-adcs app            # choose "Attitude from" and a pointing controller, then break a sensor
cubesat-adcs simulate configs/scenarios/leo_all_sensors.yaml --controller sun
cubesat-adcs bench          # regenerates every benchmark table
cubesat-adcs train filter --cell gru --minutes 10
cubesat-adcs train tracker --minutes 25
cubesat-adcs onnx runs/models/fusion_gru.pt
tensorboard --logdir runs/tensorboard
```

`train`, `onnx` and the energy readings need `pip install -e .[neural]`. Weights go to `runs/models`;
set `CUBESAT_ADCS_MODELS=runs/models` to use them in the app and the benchmark.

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
from cubesat_adcs.algorithms.neural.cells import Cell, register

@register("mine")
class MyCell(Cell):
    def __init__(self, inputs, width): ...     # must set self.width
    def start(self, n, device=None, dtype=torch.float32): ...   # tuple of tensors, spacecraft first
    def forward(self, x, state): ...           # returns output [N, width] and the new state
```

It can then be trained, exported and benchmarked by name. State is explicit, so recurrent, spiking
and hybrid models fit the same interface.
