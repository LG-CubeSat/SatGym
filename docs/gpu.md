# Everything on the GPU

Physics, sensors, policy and learning can all run on an NVIDIA GPU, without data passing through the
processor. Use it to train or test with hundreds of spacecraft or more.

## Use

```
pip install -e .[gpu]
cubesat-adcs simulate configs/scenarios/demo_detumble.yaml --controller bdot --count 4096 --physics gpu --device cuda
cubesat-adcs train detumble --minutes 12                    # uses the GPU if there is one
cubesat-adcs detumble --device cuda --count 256             # compares the laws on many flights
cubesat-adcs scaling --gpu                                  # measures the speed
```

```python
Simulation(scenarios, device="cuda", physics="gpu")
CubeSatVectorEnv(template, 4096, physics="gpu", device="cuda", output="torch")
```

**Keep Basilisk for a few spacecraft.** One craft is slower on the GPU, so the app does not use it.

## Speed

![Speed](benchmarks/gpu/gpu_scaling.png)

3U CubeSats with coils and wheels, 100 Hz physics and 50 Hz control. RTX 5090 and Ryzen 9 9950X3D, **with
another job using half of the processor**, so Basilisk would do better on an idle computer. Raw numbers are in
[gpu_scaling.json](benchmarks/gpu/gpu_scaling.json).

| Control steps/s | Physics alone | With all sensors |
|---|---|---|
| Basilisk, 512 craft | 51,000 | 42,000 |
| GPU, 1,024 craft | 1,900,000 | 370,000 |
| GPU, 16,384 craft | 27,000,000 | 4,200,000 |

The sensors are now the slow part. Cameras are not included.

## The same physics as Basilisk

The kernels are in `physics/kernels.py`, written with [NVIDIA Warp](https://github.com/NVIDIA/warp). They take
the same steps in the same order as Basilisk: gravity harmonics, Sun and Moon, NRLMSISE-00 atmosphere, WMM2025
field, eclipse, drag, sunlight pressure, gravity gradient, coils and wheels. Position, velocity, attitude and the
main pull of the Earth use 64 bits, and the small forces 32.

`cubesat-adcs validate --only gpu_physics` flies both under the same random commands. Largest differences over
60 s and 8 craft:

| Position | Attitude | Magnetic field | Air density |
|---|---|---|---|
| 0.009 mm | 0.00005° | 0.03 nT | 0.25% |

**Long flights drift apart, up to degrees after 1,500 s for some craft.** That is not an error in the kernels.
A tumbling body amplifies tiny differences: Basilisk drifts from itself in the same way if one flight starts
1e-9 rad/s faster. Compare long flights by their statistics.

## Limits

- No thrusters and no Vizard recordings. Gravity goes up to degree 12.
- Sensor noise uses other random numbers than on the processor. A flight repeats exactly on the same engine.
- Faults work, but are decided on the processor and roughly halve the speed for large batches.
- Without a GPU the kernels run on one processor core. That is how they are tested on GitHub.
