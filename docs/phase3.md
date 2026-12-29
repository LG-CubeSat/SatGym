# Phase 3: faults, randomization, datasets, training environments

Covers sections 6, 8, 9 and 10 of the specification.

![Fault panel](images/fault_panel.png)

## Use

```
cubesat-adcs app                                                   # press Faults to break something live
cubesat-adcs simulate configs/scenarios/demo_faults.yaml --controller bdot   # also writes faults.json
cubesat-adcs record configs/scenarios/star_camera.yaml --count 200 --duration 60 --out runs/stars
cubesat-adcs export runs/stars --split test --count 1000 --out runs/stars_png
cubesat-adcs scaling                                               # speed on this computer
```

### Environments

```python
import gymnasium
import cubesat_adcs.envs  # registers them

if __name__ == "__main__":  # worker processes import this file
    env = gymnasium.make_vec("CubeSat/Detumble-v0", num_envs=256)
    obs, info = env.reset(seed=0)
    obs, reward, terminated, truncated, info = env.step(env.action_space.sample())
    env.unwrapped.sim.truth  # for evaluation only
```

| Name | Spacecraft | Goal |
|---|---|---|
| `CubeSat/Detumble-v0` | Demo CubeSat, coils and wheels | Body rate below 0.5 deg/s for 10 s |
| `CubeSat/SunPointing-v0` | Generic 3U, coils and wheels | Body +z at the Sun |
| `CubeSat/NadirPointing-v0` | same | Body +z at the Earth |
| `CubeSat/InertialPointing-v0` | same | A given random attitude |

- **Actions** are in [-1, 1], one per actuator.
- **Observations** hold each sensor's newest reading, its valid flag and its age, plus the last
  command and the goal. Faults and sensor errors never appear in observations or `info`.
- **Rewards** come from the true state. Weights are first guesses, not tuned: see `envs/tasks.py`.
- **Options** include `scenario`, `task`, `sensors`, `observation="dict"` (needed for camera
  images), `output="torch"` and `device="cuda"`.

### Datasets

```python
from cubesat_adcs.data import FrameDataset, SequenceDataset, TrajectoryStore

store = TrajectoryStore("runs/stars")
frames = FrameDataset(store, "train", reorient=True)  # images rendered on demand, new views each epoch
windows = SequenceDataset(store, "train", steps=100)  # what flight software saw at each step
for epoch in range(10):
    frames.set_epoch(epoch)
    for batch in frames.loader(256):
        batch["inputs"]["image"], batch["targets"]["q_SN"]
```

Inputs hold only what flight software could know, and targets hold the truth. Recordings store
motion and sensor samples but not images. `LiveSequences` gives the same windows from a running
simulation without writing anything.

## Faults

| Type | Effect | Applies to |
|---|---|---|
| noise, bias, quantization | Random error, offset or drift, coarse steps | Most sensors |
| scale, misalignment | Calibration error, turned mounting | Vector sensors; misalignment also trackers and cameras |
| sensitivity | Less light, or a weaker actuator | Coarse sun sensors, camera, actuators |
| interference | More coil field in the magnetometer | Magnetometer |
| dropout, corruption | Lost or garbage samples | Every sensor |
| frozen, failure | Repeats the last value, or dies | Everything |
| hot pixels | Radiation makes pixels bright for good, up to 1% of them at full severity | Star camera |

A fault lasts until its end time. On the star camera, half of the extra noise is a fixed pattern that stays in place from
image to image, a garbage band always hits the same rows, and hot pixels stay hot until the fault ends.

Each fault takes a severity from 0 to 1 and can target one sensor, a type, a named group or one
actuator. It can start at a fixed or random time, ramp up, switch on and off, or wait for a
condition such as sunlight, body rate, latitude or Sun angle. Faults can overlap.
`configs/scenarios/demo_faults.yaml` shows most of this. **Full-severity sizes are my estimates of a
severe failure**, not measurements; they are listed in `config/faults.py`.

## Randomization

`preset:train_demo`, `preset:train_3u` and `preset:train_lg` draw a new orbit, date, attitude, mass, inertia, centre of
mass, drag, field error, air density, sensor errors, actuator errors and faults for every episode.
Solar activity, residual dipole and sensor temperature may also change during an episode. Anything
else is fixed within one, and trying to change it is an error.

## Results

All 32 checks in the [validation report](validation/report.md) pass, 6 of them new.

| Exit check | Result |
|---|---|
| Same seed gives the same episode | Identical alone, in a batch and across processes |
| No trajectory in two splits | 0 shared. Recordings that repeat a starting state are refused |
| Algorithms cannot see the truth | Passes: a pending fault changes nothing the agent sees until it acts |
| Gymnasium's environment checker | Passes for all four, without warnings |
| Injected faults have the configured size | Within 0.4% |
| Scaling curves | Below |

Testing found one fault in earlier work: saving a scenario and reading it back could change the last
bit of its starting attitude (2e-16), so a replay was not exact. It is now.

### Speed

![Scaling](images/environment_scaling.png)

Ryzen 9 9950X3D and RTX 5090, **with another job using half of the CPU**. Raw numbers are in
[scaling_9950x3d.json](benchmarks/scaling_9950x3d.json).

| 256 spacecraft | Physics alone, control steps/s | Whole environment, control steps/s |
|---|---|---|
| Detumble (then LG, 20 Hz) | 37,000 | 26,000 |
| Sun pointing (3U, 50 Hz) | 50,000 | 32,000 |

- **The 50,000 target for physics is met by the 3U and missed by LG**, which does 2.5 times as much
  physics per control step. Repeat this on an idle machine.
- **Images from a recording reach 3,800 to 4,000 per second** in batches of 512, below the
  renderer's own 6,100. Every image has its own lens and attitude, and is read from disk.
- Recording runs at about 400 times real time in total, after 10 s to start.
- Sensor windows load at about 15,000 per second.

## Limits

- An episode repeats exactly except for camera pixel noise, which depends on the whole batch.
- Spacecraft in one batch share sensors, sensor rates and actuator counts. Those cannot be randomized
  within a batch.
- The simulator knows no fault that damages one sensor because of another, such as a power failure.
  Target a group to make parts fail together.
- No agent has been trained yet. That is Phase 5, and it may show that rewards need changing.
