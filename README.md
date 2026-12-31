# SatGym

A CubeSat attitude simulator that you can watch in your browser. Use it to test how a satellite works out
where it points and how it turns, with ordinary algorithms or with neural networks, and break its sensors to see
what happens.

![The app: attitude, orbit, star camera and sensors](docs/images/app.jpg)

## Start

You need Python 3.11 or newer. The first start downloads about 130 MB of star, gravity and ephemeris data.

```
git clone https://github.com/LG-CubeSat/SatGym.git
cd SatGym
pip install -e .
cubesat-adcs fetch
cubesat-adcs app
```

The app opens at http://127.0.0.1:8050. On Windows you can also double-click `start_app.bat`.

**New here? Press Guide at the top of the app.** It explains the screen and has six short walkthroughs that set
themselves up with one click.

For an NVIDIA GPU, install PyTorch for CUDA first:
`pip install torch --index-url https://download.pytorch.org/whl/cu134`, then `pip install -e .[gpu,neural]`.

**First things to try:** pick `demo_faults` as the scenario and `Kalman` under "Attitude from", press Play, then break a
sensor. "Edit CubeSat" changes the satellite itself.

## What it does

- **Physics:** orbit, gravity, drag, sunlight pressure and Earth's magnetic field from
  [Basilisk](https://avslab.github.io/basilisk/), or a GPU version for thousands of satellites at once.
- **Sensors:** gyro, accelerometer, magnetometer, Sun sensors, horizon sensor, GNSS, star tracker, and a star
  camera that draws real stars.
- **Faults:** noise, drift, stuck or dead sensors, alone or together.
- **CubeSats:** describe one with a few numbers, and the rest is [estimated](docs/cubesats.md).
- **Attitude:** TRIAD, QUEST, a Kalman filter, a catalogue star tracker, and learned filters, one of them
  [spiking](docs/spiking.md).
- **Spiking star tracker:** [integrate-and-fire neurons only](docs/star_spiking.md). As exact as the catalogue on a
  good camera (19 arcsec), and solves 99.7% of very noisy images, where the catalogue solves 14%.
- **Whole systems for AKD1500 chips:** [star tracker and estimator](docs/akd1500_systems.md) with 1.49 million weights on one
  chip or 2.99 million on two. Better than a fair Kalman filter when the star tracker is missing or knocked out of line, but
  the filter has a good answer more often. [All results](results.md). Simulated, not yet on a real chip.
- **Control:** B-dot, pointing with wheels or coils, and a policy trained with PPO.
- **Learning:** Gymnasium environments, datasets, and training on the GPU.
- **Flight software:** LG's real ADCS code can [fly the simulated satellite](docs/flight_software.md).

All 46 [checks against independent references](docs/validation/report.md) pass. The demo CubeSat and the star camera use
typical values, not measurements of real hardware.

## In a terminal

```
cubesat-adcs simulate configs/scenarios/demo_detumble.yaml --controller bdot
cubesat-adcs train detumble --minutes 12
cubesat-adcs bench
cubesat-adcs --help
```

## In Python

```python
from cubesat_adcs.envs import CubeSatVectorEnv

env = CubeSatVectorEnv(cubesat="demo", num_envs=16)
obs, info = env.reset(seed=0)
```

## Read more

| About | Page |
|---|---|
| Physics, sensors, scenarios | [Phase 1](docs/phase1.md) |
| Star camera and app | [Phase 2](docs/phase2.md) |
| Faults, datasets, environments | [Phase 3](docs/phase3.md) |
| Algorithms and how to add yours | [Phase 4](docs/phase4.md), [benchmark](docs/benchmarks/algorithms/report.md) |
| PPO, Docker, flight software | [Phase 5](docs/phase5.md) |
| GPU physics | [GPU](docs/gpu.md) |
| Spiking networks | [Attitude filter](docs/spiking.md), [star tracker](docs/star_spiking.md), [**systems for one and two AKD1500 chips**](docs/akd1500_systems.md) and [**their results**](results.md), [first estimator for failing sensors](docs/robust_estimator.md), [first star tracker, all on one chip](docs/star_snn.md) |

[RESEARCH_PLAN.md](RESEARCH_PLAN.md) is the earlier plan for a spiking star tracker, kept for reference.

## License

[MIT](LICENSE)
