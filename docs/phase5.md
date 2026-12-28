# Phase 5: learning, deployment and flight software

Covers PPO, BSK-RL, Docker and LG's flight software in the loop.

## Use

```
cubesat-adcs app                                   # Controller: Learned detumble (PPO)
cubesat-adcs detumble --out runs/detumble          # PPO against the classical laws
cubesat-adcs train detumble --minutes 12           # train another policy, on the GPU if there is one
docker build -f docker/Dockerfile -t cubesat-adcs . && docker run --rm cubesat-adcs --help
cubesat-adcs flight-software configs/scenarios/demo_detumble.yaml --source path/to/FlightSoftwareV1.1
```

Training needs `pip install -e .[gpu]`, or `.[rl]` to train on the processor with Basilisk. Flying the shipped
policy needs neither. See [flight software](flight_software.md) and [CubeSats](cubesats.md) for those two parts, and
`examples/bskrl_tasking.py` for BSK-RL. The CUDA image is the same file with `--build-arg TORCH=cu134`.

## Exit checks

| Check | Result |
|---|---|
| PPO detumbles | All 512 test flights end below 0.5°/s, from 6 and from 2°/s |
| Compared with B-dot | Same flights, below |
| Docker runs the test suite | On GitHub, for the CPU image. The CUDA image is built there too, and its GPU kernels are tested on a CPU |
| LG's code closes the loop | 4 craft for 7,000 s with no reset, plus its complete FreeRTOS program over a socket for 30 s |

The full test suite passes, with LG's code included, and so do all 46 checks in the
[validation report](validation/report.md).

## PPO against B-dot

![Detumble](benchmarks/detumble/demo.png)

Demo CubeSat, 256 flights each, on the [GPU engine](gpu.md). Mass, inertia, orbit, field and sensor errors are
drawn at random, with seeds that neither training nor the choice of policy used. Times are until the rate stays
below 0.5°/s.

| Start | Law | Median | 90% of flights | Final rate, median | Full-power coil time |
|---|---|---|---|---|---|
| 6°/s | B-dot | 2,370 s | 3,150 s | 0.16°/s | 2,491 s |
| 6°/s | Rate damping with the gyro | 2,310 s | 3,190 s | 0.12°/s | **1,248 s** |
| 6°/s | PPO | **1,760 s** | **2,850 s** | 0.12°/s | 2,950 s |
| 2°/s | B-dot | 1,060 s | 2,030 s | 0.15°/s | 1,996 s |
| 2°/s | Rate damping with the gyro | 1,070 s | 2,030 s | 0.12°/s | **534 s** |
| 2°/s | PPO | **670 s** | 2,040 s | 0.11°/s | 2,620 s |

- **PPO is the fastest.** Its median is 24 to 37% shorter than the best classical law. From 2°/s its slowest flights
  gain nothing.
- **It uses the most coil power**, up to five times that of rate damping. Where power is scarce, fly rate damping.
- PPO sees the gyro and the magnetometer. Rate damping is the fair comparison, because B-dot has no gyro.
- One policy, trained for 12 minutes on a shared RTX 5090 with 52 million decisions. The policy before it had
  1.3 million, from Basilisk.
- **More practice alone did not help.** The first GPU policies, with a small reward and few updates, were worse than
  the old one. A larger reward and more, smaller updates fixed it.
- It has flown only in simulation, on the demo CubeSat's family of craft.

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

3. **The magnetorquer driver powers the wrong coils for 23 of 27 commands.** Five typing errors in
   `adcs_magnetorquer_driver.c`, found by running the real driver against a pretend board. The simulator does not
   use this file, so no flight shows it. It has not been tried on hardware.
4. **With the first two corrected, Sun pointing works in part.** The coils rest 100 ms of every 500 ms, and the
   gyro turns the last clean magnetometer reading along in between. Four craft:

   | | As written | Corrected |
   |---|---|---|
   | From 6.3°/s, after 5,000 s or more | 2.5 to 3.6°/s | 0.3 to 0.4°/s for three. The fourth went into safe mode and rose to 0.9 |
   | From 0.3°/s: reaches Sun pointing | 2 of 4, for at most 4% of the time | 4 of 4 |
   | From 0.3°/s: holds the Sun, median of the last 2,000 s | none | 2 of 4, at 8 and 10° |

   What is left: a slow craft that cannot see the Sun goes to safe mode, with its coils off, for 1,700 to 1,900 s
   at a time, and usually comes out turning faster.

Patches for LG were handed over separately, because its source is not public here. Flight records are in
[lg.json](benchmarks/flight_software/lg.json).

## Limits

- LG's slewing and target pointing modes have not been tested here.
- LG's mass, inertia, coil strength and sensor errors are still estimates.
- LG's tests are skipped on GitHub, because its source is not in this repository. Set `LG_FLIGHT_SOFTWARE` to
  its folder to run them.
- Hardware has not been connected. The messages are ready for it.
- BSK-RL plans missions and has no coils, sensor errors or faults. Only the body, orbit, tumble and wheels
  carry over.
