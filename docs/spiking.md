# Spiking neural network for attitude

A filter that estimates attitude from the gyro, magnetometer, Sun sensors, horizon sensor and star tracker.
The gyro kinematics are exact. The network decides how far to trust each sensor, how to change the gyro
bias, and how sure it is. It reads sensor values, not camera images.

```
cubesat-adcs app                 # Attitude from: "Learned, spiking", then watch the spikes
cubesat-adcs train filter --cell spiking --width 256 --flights 16384 --minutes 30
python -m cubesat_adcs.evaluation.spiking docs/benchmarks/spiking     # the figure and first table
```

## The network

- Two layers of 256 leaky integrate-and-fire neurons. The second layer also feeds its spikes back to itself.
- Neurons pass on only ones and zeros. A spike empties its neuron and silences it for one step.
- Each neuron forgets at its own learned speed, from one step to 20 s. The first version forgot
  within a second, too fast to notice a sensor that drifts.
- Sensor values enter as currents, and a normal linear layer reads the averaged spikes. Those two parts are
  not spiking.
- Trained for 30 minutes on an RTX 5090, on 16,384 one-minute flights with random sensor faults. The GPU
  physics recorded them in 7 minutes.

## Results

![Learning curve, error during a flight, share of time below each error, and spikes](benchmarks/spiking/spiking.png)

**256 new flights with Basilisk physics, coils off, from 10 to 60 s.** Shares are of the whole time, so a filter
without an answer loses there.

| Filter | Median | 95% of answers below | Within 1° | Within 5° | Sure but wrong |
|---|---|---|---|---|---|
| Kalman | **0.39°** | 15° | **58%** | 77% | **4.6%** |
| Spiking | 0.78° | 7.4° | 51% | 83% | 6.0% |
| No memory (MLP) | 0.73° | **6.0°** | 53% | **85%** | 5.1% |
| Recurrent (GRU) | 0.73° | 8.3° | 52% | 82% | 8.4% |
| Transformer | 0.78° | 7.7° | 51% | 83% | 7.0% |
| QUEST | 1.7° | 9.5° | 22% | 63% | |

256 flights are too few to rank the networks, so they also flew **2,048 more** on the GPU, half of them with
B-dot running ([numbers and ranges](benchmarks/spiking/unseen_2048.json)):

| Filter | Median | 95% of answers below | Within 5° | Sure but wrong |
|---|---|---|---|---|
| Spiking | **0.90°** | 7.9° | 82% | **6.0%** |
| Spiking, before this work | 0.93° | 8.7° | 80% | 10.4% |
| No memory (MLP) | **0.90°** | **7.5°** | **83%** | 6.8% |
| Recurrent (GRU) | 0.97° | 8.4° | 81% | 9.6% |
| Transformer | 1.02° | 8.3° | 81% | 8.0% |

- **It works, and it is as good as ordinary networks.** It beats the recurrent network and the transformer, and is
  about level with the network without memory. It is the least often sure of a wrong answer among them.
- **The Kalman filter is still the best default.** Its median is half as large and keeps falling during a flight.
  The spiking network starts faster and makes fewer large errors when sensors fail.
- **It is strongest under severe faults and weaker when tumbling.** In the [benchmark](benchmarks/algorithms/report.md)
  its 95% error in severe tracking fell from 16° to 7.8°, the best of all methods. When tumbling it rose from 5.3° to
  9.4° (degraded) and from 4.2° to 6.5° (severe). Each benchmark case flies 32 craft, so single cases are uncertain.
- **Like the other networks, it fails on fault types it never saw**: 119° in held-out tracking, against 13° for
  the Kalman filter.
- **16% of the neurons fire at a step**, against 24% before. None is stuck on or off. Few spikes save energy on
  neuromorphic hardware, but nothing here was measured on such hardware.
- **The comparison favours the spiking network.** The other networks trained for 10 minutes on 2,048 flights. Half
  of those flights used an older B-dot gain, which left the magnetometer readable more often than it is now.
