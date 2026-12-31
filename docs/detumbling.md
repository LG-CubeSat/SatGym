# Detumbling with PPO

A small network learned to stop a tumble with magnetic coils. It sees the gyro and the magnetometer.

```
satgym app                              # Controller: Learned detumble (PPO)
satgym detumble --out runs/detumble     # the policy against the classical laws
satgym train detumble --minutes 12      # train another one, on the GPU if there is one
```

Training needs `pip install -e .[gpu]`, or `.[rl]` to train on the processor with Basilisk. Flying the shipped policy needs neither.

## PPO against B-dot

![Detumble](benchmarks/detumble/demo.png)

Demo CubeSat, 256 flights each, on the [GPU engine](gpu.md). Mass, inertia, orbit, field and sensor errors are
drawn at random, with seeds that neither training nor the choice of policy used. Times are until the rate stays
below 0.5°/s.

| Start | Law | Median | 90% of flights | Final rate, median | Full-power coil time |
|---|---|---|---|---|---|
| 6°/s | B-dot | 2,370 s | 3,150 s | 0.16°/s | 2,491 s |
| 6°/s | Rate damping with the gyro | 2,310 s | 3,190 s | 0.12°/s | **1,248 s** |
| 6°/s | PPO | **1,760 s** | **2,850 s** | 0.12°/s | 2,950 s |
| 2°/s | B-dot | 1,060 s | 2,030 s | 0.15°/s | 1,996 s |
| 2°/s | Rate damping with the gyro | 1,070 s | 2,030 s | 0.12°/s | **534 s** |
| 2°/s | PPO | **670 s** | 2,040 s | 0.11°/s | 2,620 s |

- **PPO is the fastest.** Its median is 24 to 37% shorter than the best classical law. From 2°/s its slowest flights
  gain nothing.
- **It uses the most coil power**, up to five times that of rate damping. Where power is scarce, fly rate damping.
- PPO sees the gyro and the magnetometer. Rate damping is the fair comparison, because B-dot has no gyro.
- One policy, trained for 12 minutes on a shared RTX 5090 with 52 million decisions. The policy before it had
  1.3 million, from Basilisk.
- **More practice alone did not help.** The first GPU policies, with a small reward and few updates, were worse than
  the old one. A larger reward and more, smaller updates fixed it.
- It has flown only in simulation, on the demo CubeSat's family of craft.
