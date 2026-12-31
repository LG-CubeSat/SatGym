# Contributing

## Set up

```
pip install -e .[dev,validation,neural,rl,gpu]
satgym fetch
```

## Before a pull request

```
ruff check src tests
ruff format src tests
pytest -n 6 -m "not slow"    # the quick tests
pytest -n 6                  # everything, including the slow ones
satgym validate              # if you changed physics, sensors or the camera
```

GitHub builds the Docker image and runs the tests in it on every push to `main`. Its computers have no GPU, so run the
tests marked `gpu` on your own machine if you touch the GPU code.

## Where things are

| Folder | Holds |
|---|---|
| `src/satgym/config` | Scenario format, CubeSat parameters, fault types |
| `src/satgym/physics` | Basilisk set-up, worker processes, GPU kernels |
| `src/satgym/sensors`, `optics`, `faults` | Sensor models, the star camera, fault injection |
| `src/satgym/algorithms` | Attitude determination, control, learned estimators |
| `src/satgym/envs`, `data`, `rl` | Gymnasium environments, datasets, reinforcement learning |
| `src/satgym/evaluation` | Validation checks, benchmarks, and the scripts that write the results |
| `src/satgym/app` | The browser app and its guide |
| `configs/scenarios` | Ready-made scenarios |

## Rules that keep results honest

- Algorithms receive an `Observation` and never the `Truth`. A test enforces this.
- A new physics or sensor model needs a check against something independent in `evaluation/validation.py`.
- Numbers in `docs/` come from scripts. Run the script again instead of editing them by hand.
- Say in the docs what has been measured and what is an estimate.
