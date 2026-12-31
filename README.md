# SatGym

[![tests](https://github.com/LG-CubeSat/SatGym/actions/workflows/docker.yml/badge.svg)](https://github.com/LG-CubeSat/SatGym/actions/workflows/docker.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

SatGym simulates a CubeSat in low Earth orbit: how it turns, what its sensors report, and what happens when they
fail. It draws raw star camera images and provides Gymnasium environments for training. You can fly it in your browser,
from a terminal or from Python.

![The app: attitude, orbit, star camera, sensors and charts](docs/images/app.jpg)

## Install

You need Python 3.11 or newer.

```
git clone https://github.com/LG-CubeSat/SatGym.git
cd SatGym
pip install -e .
satgym fetch      # about 130 MB of star, gravity and ephemeris data, once
satgym app        # opens http://127.0.0.1:8050
```

On Windows you can also double-click `start_app.bat`. For an NVIDIA GPU, the CUDA Docker image and the optional
packages, see [installing](docs/install.md).

The **Guide** link at the top of the app explains the screen and every control, and has seven walkthroughs that set
themselves up with one click. Start with "Break a sensor".

## What is in it

| | |
|---|---|
| **Physics** | Orbit and attitude with gravity, drag, sunlight pressure, gravity gradient and the Earth's magnetic field, from [Basilisk](https://avslab.github.io/basilisk/). The same forces run on an NVIDIA GPU for thousands of spacecraft |
| **Sensors** | Gyro, accelerometer, magnetometer, coarse and fine Sun sensors, horizon sensor, GNSS, star tracker |
| **Star camera** | Raw 16-bit images of real stars, with the Earth, Moon and Sun, glare, smear, detector noise and lasting defects |
| **Actuators** | Magnetic coils, reaction wheels, thrusters |
| **Faults** | Noise, offsets, lost or frozen or dead parts, on schedule, at random, or when a condition is met |
| **CubeSats** | Describe one with a few numbers, and [the rest is estimated](docs/cubesats.md) |
| **Algorithms** | TRIAD, QUEST, Kalman filters, a catalogue star tracker, B-dot, pointing, learned filters, a PPO detumbling policy |
| **Learning** | [Gymnasium environments](docs/learning.md), datasets split by trajectory, training on the GPU |
| **Flight software** | Real ADCS code can [fly the simulated spacecraft](docs/flight-software.md) |

## Use it from Python

```python
from satgym.envs import CubeSatVectorEnv

if __name__ == "__main__":  # worker processes import this file
    env = CubeSatVectorEnv(cubesat="demo", num_envs=16)
    obs, info = env.reset(seed=0)
    obs, reward, terminated, truncated, info = env.step(env.action_space.sample())
    env.close()
```

Or through Gymnasium: `import satgym.envs`, then `gymnasium.make_vec("SatGym/Detumble-v0", num_envs=256)`.

## Speed

Control steps per second for 3U CubeSats with coils and wheels, on an RTX 5090 and a Ryzen 9 9950X3D. Another job used
half of the processor during these runs. Camera images are not included. [Details](docs/gpu.md).

| | Physics alone | With all sensors |
|---|---|---|
| Basilisk on the CPU, 512 spacecraft | 51,000 | 42,000 |
| GPU, 1,024 spacecraft | 1,900,000 | 370,000 |
| GPU, 16,384 spacecraft | 27,000,000 | 4,200,000 |

## How far to trust it

46 [checks compare the physics and sensors with independent references](docs/validation/report.md), such as astropy
for star positions and an IGRF implementation for the magnetic field. All pass.

What has not been checked matters as much. The star images have not been compared with a real camera. The demo CubeSat
and camera use typical values, not measurements of hardware. The strengths of faults and defects are estimates, and
nothing has flown.

## Example study: spiking networks on a neuromorphic chip

We used SatGym to build attitude systems from integrate-and-fire neurons that fit BrainChip's AKD1500, then compared
them with a Kalman filter that knows the same physics, over 2,880 flights with missing, failing and lying sensors.

| All 20 cases, or one of them | Kalman filter | One chip | Two chips |
|---|---|---|---|
| Within 1°, all cases | **74.6%** | 70.1% | 71.1% |
| Mean error, all cases | 0.87° | **0.52°** | 0.55° |
| Within 1°, no star tracker on board | 41.0% | **50.9%** | 51.2% |
| Within 1°, while the star tracker is knocked by 2° | 72.5% | **80.1%** | 80.4% |

The filter has a good answer more often. The networks make smaller large errors and cope better with a missing or
misaligned star tracker. They have run in BrainChip's software, not on a real chip.
[Full results](docs/results.md), [design](docs/akd1500.md).

## Documentation

[All pages](docs/README.md). The most used:

- [Scenarios, physics and conventions](docs/scenarios.md)
- [Faults, datasets and environments](docs/learning.md)
- [Star camera](docs/star-camera.md)
- [Algorithms, benchmarks and adding your own](docs/algorithms.md)

## Contributing and citing

See [CONTRIBUTING](CONTRIBUTING.md). To cite SatGym, use GitHub's "Cite this repository" button, which reads
[CITATION.cff](CITATION.cff). [MIT license](LICENSE).
