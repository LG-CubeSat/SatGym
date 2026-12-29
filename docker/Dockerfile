# The simulator with everything it downloads already inside.
#
#   docker build -f docker/Dockerfile -t cubesat-adcs .
#   docker build -f docker/Dockerfile -t cubesat-adcs:cuda --build-arg TORCH=cu134 .
#
# The CUDA image needs only the NVIDIA driver and container toolkit on the host, because PyTorch
# brings its own CUDA libraries. Run it with --gpus all.
FROM python:3.12-slim

ARG TORCH=cpu
# A C compiler, to build flight software.
RUN apt-get update && apt-get install -y --no-install-recommends gcc libc6-dev libgomp1 \
 && rm -rf /var/lib/apt/lists/*
RUN useradd --create-home adcs && mkdir /work && chown adcs /work
WORKDIR /work

RUN pip install --no-cache-dir "torch==2.16.0" --index-url https://download.pytorch.org/whl/${TORCH}

# The dependencies change less often than the code, so they get a layer of their own.
COPY pyproject.toml ./
RUN mkdir -p src/cubesat_adcs && touch src/cubesat_adcs/__init__.py \
 && pip install --no-cache-dir -e ".[dev,validation,neural,rl,gpu,akida]"

COPY --chown=adcs . .
USER adcs
# Ephemerides, gravity, field model and star catalogue, about 150 MB.
RUN cubesat-adcs fetch

EXPOSE 8050
ENTRYPOINT ["cubesat-adcs"]
CMD ["--help"]
