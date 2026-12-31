# Flying real flight software

The examples use LG CubeSat's ADCS code, which is not part of this repository.

LG's ADCS code can fly the simulated spacecraft in two ways. Neither changes a file in its repository.

## Compiled into a library

```
pip install -e .[flight]          # only if the computer has no C compiler
satgym flight-software configs/scenarios/demo_detumble.yaml --source path/to/FlightSoftwareV1.1 --count 4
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
sh src/satgym/flight_software/c/build_simulator.sh path/to/FlightSoftwareV1.1 path/to/build
ADCS_STANDALONE=1 path/to/build/apps/adcs/adcs_sim
```

Then, on the same computer (Windows can reach WSL this way too):

```
satgym flight-software configs/scenarios/demo_detumble.yaml --connect 127.0.0.1:9170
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

Four simulated craft flew for 7,000 s with LG's code with no reset, and its complete FreeRTOS program ran over a socket for 30 s.
LG's slewing and target pointing modes have not been tested, and its mass, inertia, coil strength and sensor errors are still
estimates. Its tests are skipped on GitHub, because its source is not in this repository. Set `LG_FLIGHT_SOFTWARE` to its folder
to run them.

