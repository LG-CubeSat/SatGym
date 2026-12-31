# Installing

SatGym runs on Windows, Linux and macOS with Python 3.11 to 3.14.

```
git clone https://github.com/LG-CubeSat/SatGym.git
cd SatGym
pip install -e .
satgym fetch      # about 130 MB, once
satgym app
```

A virtual environment or conda environment keeps its packages apart from your others:

```
conda create -n satgym python=3.12
conda activate satgym
```

On Windows, `start_app.bat` uses an environment called `satgym` if there is one in Miniconda, and otherwise the `python`
on your path.

## Optional packages

Install what you need with `pip install -e .[name]`, for example `.[gpu,neural]`.

| Name | For |
|---|---|
| `gpu` | Physics and PPO training on an NVIDIA GPU |
| `neural` | Training logs, ONNX export and energy readings |
| `rl` | PPO training on the CPU with Stable-Baselines3 |
| `akida` | Packing the spiking networks for a BrainChip AKD1500 |
| `flight` | A C compiler, if the computer has none, to build flight software |
| `validation` | The independent references used by `satgym validate` |
| `dev` | Tests and style checks |
| `bskrl` | BSK-RL. It needs an environment of its own, because it pins an old pytest |

## NVIDIA GPU

Install PyTorch for CUDA first, then the package:

```
pip install torch --index-url https://download.pytorch.org/whl/cu134
pip install -e .[gpu,neural]
```

Training works without a GPU but takes many times longer.

## Docker

```
docker build -f docker/Dockerfile -t satgym .
docker run --rm satgym --help
docker run --rm satgym simulate configs/scenarios/demo_detumble.yaml --controller bdot
```

The CUDA image is the same file with `--build-arg TORCH=cu134`. It needs the NVIDIA driver and container toolkit on the
host, and `--gpus all` when run. The app accepts connections from its own computer only, so it is not reachable from
outside a container.

## Environment variables

| Variable | Sets |
|---|---|
| `SATGYM_DATA` | Where the downloaded star catalogue is kept |
| `SATGYM_MODELS` | A folder of trained networks to use in place of the shipped ones |
| `SATGYM_CUBESATS` | Where your own CubeSat files are kept. Default: `cubesats/` |
| `LG_FLIGHT_SOFTWARE` | LG's flight software, for the tests that need it |
