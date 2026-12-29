# Flying real flight software

LG's ADCS code can fly the simulated spacecraft in two ways. Neither changes a file in its repository.

## Compiled into a library

```
pip install -e .[flight]          # only if the computer has no C compiler
cubesat-adcs flight-software configs/scenarios/demo_detumble.yaml --source path/to/FlightSoftwareV1.1 --count 4
```

This runs the sensor, estimation, control and housekeeping tasks exactly as written, with the gains and
limits in those files. A small stand-in for FreeRTOS runs each task when it is due. Any number of
spacecraft can fly at once, faster than real time.

`--fix field-sign` tries a correction on a temporary copy. Corrections are listed in
`flight_software/build.py`.

## As the complete program

The whole FreeRTOS program runs as its own process, and only its built-in simulator is replaced. On Linux,
macOS or WSL:

```
sh src/cubesat_adcs/flight_software/c/build_simulator.sh path/to/FlightSoftwareV1.1 path/to/build
ADCS_STANDALONE=1 path/to/build/apps/adcs/adcs_sim
```

Then, on the same computer (Windows can reach WSL this way too):

```
cubesat-adcs flight-software configs/scenarios/demo_detumble.yaml --connect 127.0.0.1:9170
```

The flight software waits for the simulator at every sensor sample, so the result hardly depends on the
speed of the computer.

## Hardware

A flight computer can use the same messages, which are in `flight_software/c/link.h`: every 10 ms one
sensor message in and one command message out, little endian, over any byte stream. On the board,
compile `simulator.c` with a `cs_exchange()` that uses its serial port, and bridge that port to TCP on
the computer. **This has not been tried on a board.** A real board cannot wait for the simulator, so the
computer would have to keep up with real time. It does so for one spacecraft.

## What the flight software receives

- Gyro, accelerometer and magnetometer readings with all their simulated errors, turned into body axes by
  the nominal mounting. The magnetometer also feels the coils.
- The Sun direction from a fine Sun sensor, or from coarse ones when no fine one sees the Sun.
- Time, and an orbit about 1 km off, as if uploaded from the ground.

It gives back a coil command, its mode, its fault flags and its own attitude estimate.
