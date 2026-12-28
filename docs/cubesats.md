# CubeSats

A CubeSat is a short file with what you know about it. Everything else is estimated from that, so you can
fly a new design with one line and fill in the rest as parts are chosen.

## In the app

Pick one under **CubeSat**, and the current scenario starts again with it. **Edit CubeSat** opens all its
parameters. Empty boxes show the estimate in grey and where it comes from, and change as you type.
**Save and fly** stores your version in `cubesats/`.

## In a terminal

```
cubesat-adcs cubesat list
cubesat-adcs cubesat show large_12u
cubesat-adcs cubesat new ours --set form=6U --set mass_kg=9 --set wheels=true
cubesat-adcs simulate configs/scenarios/demo_detumble.yaml --cubesat ours --controller bdot
```

## In files and Python

```yaml
# cubesats/ours.yaml
about: Our 6U
form: 6U
mass_kg: 9
wheels: {torque_mnm: 0.5}
sensors:
  star_tracker: {noise_arcsec: 8}
  horizon: false
```

A scenario names its CubeSat with `cubesat: ours`. From Python, use
`ScenarioTemplate.load(path).with_cubesat("ours")` or `CubeSatVectorEnv(cubesat="ours")`.

Anything beyond these parameters goes under `advanced`, in the format of a scenario's `spacecraft` part.
That is how to add thrusters.

## How the gaps are filled

You need at least one of form factor, size, mass and inertia. With less than that, you get an error.

| Missing | Estimated from |
|---|---|
| Size | The form factor, or mass and inertia together as a uniform box |
| Form factor | The size, or else the nearest to the mass or inertia |
| Mass | Size and inertia, or else 1.33 kg for each unit |
| Inertia | A uniform box of this size and mass |
| Centre of mass | 2% of each side off centre |
| Coil strength | Enough torque to stop 5°/s in 10 minutes, or 1 A m² for each watt given. A real detumble takes longer, about 35 minutes, because coils cannot slow the spin along the field |
| Wheel momentum | Turns the craft at 4°/s, or 8 s at the torque given |
| Sensors fitted | Gyro, accelerometer, magnetometer and coarse Sun sensors. With wheels, also a fine Sun sensor and star tracker |
| Sensor errors | A typical part, scaled by the errors you gave: twice the noise means twice the offset |

These rules give plausible values, not measurements. Results are only as good as what you enter. Values that
look wrong, such as a 5 kg 1U or an inertia that does not fit the size, get a warning.

## Changing the CubeSat in a scenario

Orbit, attitude and faults stay the same. Faults on parts that the new CubeSat lacks are left out, and
the app and the command line say which. Learned filters appear only for craft with the sensors and the
50 Hz control rate they were trained with.

## Included

- `demo`: a made-up 3U with every sensor, coils and four wheels. The default everywhere.
- `lg_3u`: Los Gatos CubeSat, with the values that its flight software gives. The rest is estimated.
- `small_1u` and `large_12u`: examples with almost nothing given.
