# Phase 5: learning, deployment and flight software

Covers PPO, BSK-RL, Docker and LG's flight software in the loop.

## Use

```
cubesat-adcs app                                   # Controller: Learned detumble (PPO)
cubesat-adcs detumble --out runs/detumble          # PPO against the classical laws
cubesat-adcs train detumble --minutes 12           # train another policy
docker build -f docker/Dockerfile -t cubesat-adcs . && docker run --rm cubesat-adcs --help
cubesat-adcs flight-software configs/scenarios/demo_detumble.yaml --source path/to/FlightSoftwareV1.1
```

Training needs `pip install -e .[rl]`. Flying the shipped policy does not. See
[flight software](flight_software.md) and [CubeSats](cubesats.md) for those two parts, and
`examples/bskrl_tasking.py` for BSK-RL. The CUDA image is the same file with `--build-arg TORCH=cu134`.

## Exit checks

| Check | Result |
|---|---|
| PPO detumbles | All 64 test flights end below 0.5°/s, from 6 and from 2°/s |
| Compared with B-dot | Same flights, below |
| Docker runs the test suite | On GitHub, for the CPU image. **The CUDA image is untested** |
| LG's code closes the loop | 4 craft for 7,000 s with no reset, plus its complete FreeRTOS program over a socket for 30 s |

The full test suite passes, with LG's code included, and so do all 38 checks in the
[validation report](validation/report.md).

## PPO against B-dot

![Detumble](benchmarks/detumble/demo.png)

Demo CubeSat, 32 flights each. Mass, inertia, orbit, field and sensor errors are drawn at random, with seeds
that training never used. Times are until the rate stays below 0.5°/s.

| Start | Law | Median | 90% of flights | Final rate, median | Full-power coil time |
|---|---|---|---|---|---|
| 6°/s | B-dot | 2,420 s | 3,110 s | 0.14°/s | 2,421 s |
| 6°/s | Rate damping with the gyro | 2,500 s | 3,110 s | 0.16°/s | **1,390 s** |
| 6°/s | PPO | 2,450 s | 3,530 s | 0.24°/s | 2,862 s |
| 2°/s | B-dot | 1,410 s | 2,260 s | 0.14°/s | 1,829 s |
| 2°/s | Rate damping with the gyro | 1,470 s | 2,190 s | 0.12°/s | **561 s** |
| 2°/s | PPO | **960 s** | 2,700 s | 0.18°/s | 2,465 s |

- **Fly B-dot or rate damping.** PPO is faster at first, and at the median from 2°/s. Its slowest flights
  take longer, it ends at a higher rate, and it uses the most coil power.
- PPO sees the gyro and the magnetometer. Rate damping is the fair comparison, because B-dot has no gyro.
- One policy, one seed, 12 minutes of training (1.3 million decisions). Nothing was rewarded for saving power.

## What LG's flight software showed

**These are findings about LG's code. Nothing in its repository was changed.**

1. **The reference magnetic field points backwards.** In `src/estimation/reference_vectors.c` the dipole
   has the wrong sign. The result is 170° from the World Magnetic Model at the median, and 10° with the sign
   changed. In flight, the attitude estimate is wrong by 170° as written and by 12° with the change (95%: 42°).
   LG's own simulator uses the same function, so its tests cannot notice. Try it with `--fix field-sign`.
2. **Detumble is slow because the magnetometer feels the coils.** The code never rests them to take a
   reading. The same four craft, starting at 6.3°/s:

   | After 5,000 s | Body rates |
   |---|---|
   | As written | 2.5 to 3.6°/s |
   | With a magnetometer that does not feel the coils | 0.15 to 0.5°/s |

   As written, none left detumble mode in 7,000 s. **The strength of the interference is my assumption**, 6 to
   10 µT at full power. It depends on where the magnetometer sits, so measure it.

Flight records are in [lg.json](benchmarks/flight_software/lg.json).

## Limits

- LG's code has mostly been flown in detumble mode. Its Sun pointing has not been tested here.
- LG's mass, inertia, coil strength and sensor errors are still estimates.
- LG's tests are skipped on GitHub, because its source is not in this repository. Set `LG_FLIGHT_SOFTWARE` to
  its folder to run them.
- Hardware has not been connected. The messages are ready for it.
- BSK-RL plans missions and has no coils, sensor errors or faults. Only the body, orbit, tumble and wheels
  carry over.
