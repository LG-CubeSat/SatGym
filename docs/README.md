# SatGym documentation

The app has its own illustrated guide: start it with `satgym app` and press **Guide**.

## Using SatGym

| Page | About |
|---|---|
| [Installing](install.md) | Requirements, optional packages, GPU, Docker, environment variables |
| [Scenarios and physics](scenarios.md) | The scenario format, conventions, simplifications |
| [CubeSats](cubesats.md) | Describing a spacecraft with a few numbers |
| [Star camera](star-camera.md) | What the images contain and how accurate they are |
| [Magnetorquers and the magnetometer](coil-interference.md) | What running coils do to the readings, and to the estimators |
| [Faults, datasets and environments](learning.md) | Breaking parts, Gymnasium, training data |
| [Algorithms and benchmarks](algorithms.md) | What is built in, and adding your own |
| [GPU engine](gpu.md) | Thousands of spacecraft at once |
| [Flight software](flight-software.md) | Flying real ADCS code, and what it showed about LG's |
| [Performance notes](performance.md) | Speed of Basilisk and design choices that follow from it |

## Studies done with it

| Page | About |
|---|---|
| [Systems for one and two AKD1500 chips](akd1500.md) | Spiking star tracker and estimator on a neuromorphic chip |
| [Their results](results.md) | Against a Kalman filter, [every measure](results-tables.md) |
| [Spiking star tracker](star-tracker.md) | Attitude from one image with integrate-and-fire neurons |
| [Spiking attitude filter](attitude-filter.md) | A learned filter with leaky neurons |
| [PPO detumbling](detumbling.md) | A policy against B-dot |
| [Plan for the next training](training-plan.md) | Why the chips fail in fast turns, and what to train |

## Checks

[Validation report](validation/report.md): 46 comparisons with independent references.

## Earlier work

Kept so that older results can be traced. The pages above replace them.

- [First fault-tolerant estimator](earlier/fault-tolerant-estimator.md)
- [Star tracker in one network](earlier/one-network-star-tracker.md)
- [First research plan](earlier/research-plan.md)
