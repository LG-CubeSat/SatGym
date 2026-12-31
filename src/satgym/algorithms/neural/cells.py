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


class _Count(torch.autograd.Function):
    """How many whole thresholds a potential holds, up to ``most``. Backwards it is a straight line
    that flattens outside the range."""

    @staticmethod
    def forward(ctx, v, most):
        ctx.save_for_backward((v - 0.5 - v.clamp(0.5, most + 0.5) + 0.5).abs())
        return v.floor().clamp(0, most)

    @staticmethod
    def backward(ctx, grad):
        (off,) = ctx.saved_tensors
        return grad / (1 + 2 * off) ** 2, None


@register("if")
class IntegrateFire(Cell):
    """Two layers of integrate-and-fire neurons with recurrent spikes, and nothing that leaks.

    A neuron adds up its input and fires once for every whole threshold it holds, up to 15 times a
    step, and each spike takes one threshold off. What is left stays until the next step, for any
    length of time. A potential stops at ``REST``, as in the registers of a chip. Forgetting is
    something the network has to do itself, with spikes that inhibit. The output neurons only add
    up spikes and never fire.
    """

    MOST, REST, FULL = 15, -4.0, 8.0

    def __init__(self, inputs: int, width: int):
        super().__init__()
        self.neurons, self.width = width, 2 * width
        self.enter, self.deeper = nn.Linear(inputs, width), nn.Linear(width, width)
        self.back = nn.Linear(width, width, bias=False)
        self.again = nn.Linear(width, width, bias=False)
        self.leave = nn.Linear(width, width, bias=False)
        for layer, size in ((self.back, 0.1), (self.again, 0.2), (self.leave, 0.1)):
            nn.init.orthogonal_(layer.weight, size)
        self.activity = torch.zeros(())
        self.fired: list[Tensor] = []

    def start(self, n, device=None, dtype=torch.float32):
        return tuple(torch.zeros(n, self.neurons, device=device, dtype=dtype) for _ in range(4))

    def forward(self, x, state):
        v1, v2, s2, total = state
        v1 = (v1 + self.enter(x) + self.back(s2)).clamp_min(self.REST)
        s1 = _Count.apply(v1, self.MOST)
        v2 = (v2 + self.deeper(s1) + self.again(s2)).clamp_min(self.REST)
        s2 = _Count.apply(v2, self.MOST)
        total = (total + self.leave(s2)).clamp(-self.FULL, self.FULL)
        self.spikes = (s1.detach(), s2.detach())
        self.activity = (s1.mean() + s2.mean()).detach() / 2
        if self.training and torch.is_grad_enabled():
            self.fired.append(torch.cat([s1.mean(0), s2.mean(0)]))
        # A potential above the most spikes in a step is lost, as on a chip that saturates.
        rest1, rest2 = (v1 - s1).clamp(max=1.0), (v2 - s2).clamp(max=1.0)
        return torch.cat([s2 / 4, total], -1), (rest1, rest2, s2, total)

    def habit(self) -> Tensor:
        """A training cost for neurons that never fire, a small one for every spike, and a high one
        above one spike a step. Without the last, spikes that feed back can set each other off, and
        with no leak to calm them the network does not recover."""
        rate = torch.stack(self.fired).mean(0)
        self.fired = []
        silent, busy = (0.02 - rate).relu() / 0.02, (rate - 1).relu()
        return 0.1 * silent.mean() + 0.02 * rate.mean() + 0.5 * busy.mean()


@register("fixed")
class Fixed(Cell):
    """No network at all: only the constants after it learn. It shows what the physics around a
    network can do without one."""

    def __init__(self, inputs: int, width: int):
        super().__init__()
        self.width = 1

    def start(self, n, device=None, dtype=torch.float32):
        return ()

    def forward(self, x, state):
        return torch.zeros_like(x[:, :1]), ()
