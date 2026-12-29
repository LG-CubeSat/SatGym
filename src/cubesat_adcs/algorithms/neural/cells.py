"""Memory cells that work one step at a time: feed-forward, recurrent, transformer and spiking.

Each one maps features [N, inputs] and its state to an output [N, width] and a new state. The
state is a tuple of tensors whose first dimension is the spacecraft, so single spacecraft can be
restarted and the whole thing exports to ONNX. Add your own with :func:`register`.
"""

from __future__ import annotations

from collections.abc import Callable

import torch
from torch import Tensor, nn

State = tuple[Tensor, ...]
CELLS: dict[str, Callable[..., Cell]] = {}


def register(name: str):
    def add(cls):
        CELLS[name] = cls
        return cls

    return add


def make_cell(name: str, inputs: int, width: int) -> Cell:
    if name not in CELLS:
        raise ValueError(f"no cell called {name}; choose from {sorted(CELLS)}")
    return CELLS[name](inputs, width)


class Cell(nn.Module):
    """``start(n)`` gives the state of n spacecraft that know nothing yet."""

    width: int

    def start(self, n: int, device=None, dtype=torch.float32) -> State:
        raise NotImplementedError

    def forward(self, x: Tensor, state: State) -> tuple[Tensor, State]:
        raise NotImplementedError


@register("mlp")
class Feedforward(Cell):
    """No memory. Shows what the others gain from having one."""

    def __init__(self, inputs: int, width: int):
        super().__init__()
        self.width = width
        self.net = nn.Sequential(
            nn.Linear(inputs, width), nn.SiLU(), nn.Linear(width, width), nn.SiLU()
        )

    def start(self, n, device=None, dtype=torch.float32):
        return ()

    def forward(self, x, state):
        return self.net(x), ()


@register("gru")
class Recurrent(Cell):
    def __init__(self, inputs: int, width: int):
        super().__init__()
        self.width = width
        self.enter, self.cell = nn.Linear(inputs, width), nn.GRUCell(width, width)

    def start(self, n, device=None, dtype=torch.float32):
        return (torch.zeros(n, self.width, device=device, dtype=dtype),)

    def forward(self, x, state):
        h = self.cell(nn.functional.silu(self.enter(x)), state[0])
        return h, (h,)


@register("transformer")
class Attention(Cell):
    """Two attention layers over the last ``memory`` steps, kept as a sliding window."""

    def __init__(self, inputs: int, width: int, memory: int = 32, heads: int = 4, layers: int = 2):
        super().__init__()
        self.width, self.memory, self.heads = width, memory, heads
        self.enter = nn.Linear(inputs, width)
        self.place = nn.Parameter(torch.randn(memory, width) * 0.02)
        self.norm1 = nn.ModuleList(nn.LayerNorm(width) for _ in range(layers))
        self.norm2 = nn.ModuleList(nn.LayerNorm(width) for _ in range(layers))
        self.query = nn.ModuleList(nn.Linear(width, width) for _ in range(layers))
        self.pair = nn.ModuleList(nn.Linear(width, 2 * width) for _ in range(layers))
        self.leave = nn.ModuleList(nn.Linear(width, width) for _ in range(layers))
        self.mix = nn.ModuleList(
            nn.Sequential(nn.Linear(width, 2 * width), nn.SiLU(), nn.Linear(2 * width, width))
            for _ in range(layers)
        )

    def start(self, n, device=None, dtype=torch.float32):
        past = [
            torch.zeros(n, self.memory, self.width, device=device, dtype=dtype) for _ in self.query
        ]
        return (*past, torch.zeros(n, self.memory, device=device, dtype=dtype))

    def forward(self, x, state):
        *past, there = state
        there = torch.cat([there[:, 1:], torch.ones_like(there[:, :1])], 1)
        hide = (there[:, None, None, :] - 1) * 1e4  # added to the scores of empty places
        y, kept = self.enter(x), []
        for i, old in enumerate(past):
            seen = torch.cat([old[:, 1:], self.norm1[i](y)[:, None]], 1)
            kept.append(seen)
            k, v = self.pair[i](seen + self.place).chunk(2, -1)
            q = self.query[i](seen[:, -1:])
            q, k, v = (t.unflatten(-1, (self.heads, -1)).transpose(1, 2) for t in (q, k, v))
            score = q @ k.transpose(-1, -2) / k.shape[-1] ** 0.5 + hide
            y = y + self.leave[i]((score.softmax(-1) @ v).transpose(1, 2).flatten(1))
            y = y + self.mix[i](self.norm2[i](y))
        return y, (*kept, there)


class _Spike(torch.autograd.Function):
    """A step forwards, and a smooth bump backwards so that it can be trained."""

    @staticmethod
    def forward(ctx, v):
        ctx.save_for_backward(v)
        return (v > 0).to(v.dtype)

    @staticmethod
    def backward(ctx, grad):
        (v,) = ctx.saved_tensors
        return grad / (1 + 5 * v.abs()) ** 2


@register("spiking")
class Spiking(Cell):
    """Two layers of ``width`` leaky integrate-and-fire neurons with recurrent spikes.

    Neurons talk only in ones and zeros. The output is a leaky sum of the spikes of both layers.
    Neurons forget at different speeds, from a step to 20 s at 50 steps a second, because
    some faults show at once and others only against a long memory.
    A spike empties its neuron, which then stays silent for one step, so none can be always on.
    ``habit`` is a training cost for neurons that hardly ever fire or fire most of the time,
    because both say nothing. ``activity`` is the mean spike rate of the last step, which sets
    the energy used on neuromorphic hardware.
    """

    QUIET, BUSY = 0.02, 0.25  # mean firing rates that cost nothing

    def __init__(self, inputs: int, width: int):
        super().__init__()
        self.neurons, self.width = width, 2 * width
        self.enter = nn.Linear(inputs, width)
        self.deeper = nn.Linear(width, width)
        self.again = nn.Linear(width, width, bias=False)
        nn.init.orthogonal_(self.again.weight, 0.3)
        self.leak = nn.Parameter(torch.linspace(0.5, 7.0, width).repeat(4, 1))
        self.activity = torch.zeros(())
        self.fired: list[Tensor] = []

    def start(self, n, device=None, dtype=torch.float32):
        return tuple(torch.zeros(n, self.neurons, device=device, dtype=dtype) for _ in range(6))

    def forward(self, x, state):
        v1, v2, s1, s2, out1, out2 = state
        a, b, c, d = self.leak.sigmoid()
        v1 = a * v1 * (1 - s1) + self.enter(x)
        s1 = self._fire(v1) * (1 - s1)
        v2 = b * v2 * (1 - s2) + self.deeper(s1) + self.again(s2)
        s2 = self._fire(v2) * (1 - s2)
        out1 = c * out1 + (1 - c) * s1
        out2 = d * out2 + (1 - d) * s2
        if not torch.onnx.is_in_onnx_export():
            self.spikes = (s1.detach(), s2.detach())
            self.activity = (s1.mean() + s2.mean()).detach() / 2
            if self.training and torch.is_grad_enabled():
                self.fired.append(torch.cat([s1.mean(0), s2.mean(0)]))
        return torch.cat([out1, out2], -1), (v1, v2, s1, s2, out1, out2)

    def habit(self) -> Tensor:
        """The cost of the steps since the last call."""
        rate = torch.stack(self.fired).mean(0)
        self.fired = []
        return ((self.QUIET - rate).relu() / self.QUIET + (rate - self.BUSY).relu()).mean()

    def _fire(self, v: Tensor) -> Tensor:
        if torch.onnx.is_in_onnx_export():
            return (v > 1).to(v.dtype)
        return _Spike.apply(v - 1)
