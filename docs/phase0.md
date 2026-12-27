# Phase 0: environment and Basilisk speed

Measured 2026-12-27 on a Ryzen 9 9950X3D (16 cores, 32 threads), Windows 11, Basilisk 2.12.2.
Raw numbers are in [benchmarks/basilisk_9950x3d.json](benchmarks/basilisk_9950x3d.json).

## Setup

```
conda create -n cubesat-adcs python=3.12
conda activate cubesat-adcs
pip install uv
uv pip install -e ".[dev,validation]" "torch==2.16.0+cu134" --extra-index-url https://download.pytorch.org/whl/cu134 --index-strategy unsafe-best-match
cubesat-adcs fetch        # Basilisk ephemeris, gravity and field data, about 120 MB
cubesat-adcs benchmark    # about 35 s
```

`bsk-rl` pins `pytest==7.3.1`, so the `bskrl` extra needs its own environment.

## What was timed

One 3U spacecraft per simulation at 500 km and 51.6 degrees, with:

- degree-8 Earth gravity, plus Sun and Moon
- SPICE ephemerides, WMM2025 field, exponential atmosphere, eclipse
- faceted drag and solar pressure, gravity gradient, residual dipole
- three magnetorquers

Physics runs at 100 Hz and control at 50 Hz. Sensors and rendering are not included.

## Results

Each cell gives two separate runs.

| Case | Processes | Environment at 100 Hz | Environment at 10 Hz |
|---|---|---|---|
| Open loop, physics steps/s | 1 | 37,100 / 34,400 | 55,300 / 52,900 |
| Open loop, physics steps/s | 32 | 631,000 / 615,000 | 898,000 / 903,000 |
| Closed loop, control steps/s | 1 | 6,600 / 5,300 | 7,900 / 7,200 |
| Closed loop, control steps/s | 32 | 115,000 / 110,000 | 142,000 / 143,000 |

In lockstep, every spacecraft waits for the slowest one at each control step, as a vectorized
environment does. These runs use 32 processes with the environment models at 10 Hz.

| Spacecraft | Control steps/s, all spacecraft | Speed of each spacecraft |
|---|---|---|
| 64 | 71,600 / 73,600 | about 22x real time |
| 256 | 84,300 / 106,200 | about 6.6x to 8.3x real time |

Memory is about 185 MB per process, or 6 GB for all 32.

## Decisions

- **The 256-spacecraft target stands.** It had no rate attached, so this sets one: at least
  50,000 control steps/s in total, before sensors.
- **Environment models default to 10 Hz**, with dynamics at 100 Hz. After 30 minutes this differs
  from 100 Hz models by 0.07 mm in position and 0.3 arcsec in attitude.
- **Several spacecraft share each process.** Two simulations with different epochs, interleaved in
  one process, gave results bit-identical to running each alone, so SPICE's global state is safe
  for this use.

## Basilisk 2.12 behaviour to design around

- **The stock "earth" exponential atmosphere is unusable in LEO.** It extrapolates from sea level
  and gives about 1e-26 kg/m^3 at 500 km, where about 1e-12 is expected. Drag then vanishes without
  a warning. The benchmark anchors the density at 500 km, and Phase 1 needs a proper LEO model.
- **The support-data downloader is not safe to run concurrently.** `prefetch()` runs in the parent
  before any worker starts.
- **`EclipseMsgPayload` exposes either `illuminationFactor` or `shadowFactor`**, depending on import
  order. Use `physics.bsk_compat.illumination()`.

## Carried forward

- `cedar-solve` 0.5.1 pins `numpy<2` and `Pillow<9`, which conflicts with Basilisk's
  `Pillow>=10.4`. Phase 4 needs another route for star identification.
