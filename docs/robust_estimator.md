# First estimator for missing or failing sensors

> **Replaced by the [systems for one and two AKD1500 chips](akd1500_systems.md)**, which fit the chip and were compared with
> a fairer Kalman filter. The filter on this page has less physics than the networks, so its results here flatter them.

A full attitude estimator for three magnetometers, fine and coarse Sun sensors, a gyro and the
[spiking star tracker](star_spiking.md). Any of them may be missing from the start, go silent, lie, and come back. Its
network has integrate-and-fire (IF) neurons only, without a leak.

All results are simulated.

```
cubesat-adcs app                                  # scenario failing_sensors, "Fault-tolerant, integrate-and-fire"
cubesat-adcs train everything --out runs/models   # star networks, faulty flights, then the estimators
python -m cubesat_adcs.evaluation.robust docs/benchmarks/robust
```

## Results

![Error over time in eight cases of failing sensors](benchmarks/robust/outages.png)

Error of the median spacecraft out of 48. The trouble lasts from 20 to 40 s, in grey. All flights are new and use Basilisk
physics and rendered star images. All methods in the figure get the same star attitudes.

**Median error, and how often the method was sure of an answer that was wrong** (over 1° off, and more than three times what it
expected). "While it lasts" for trouble that passes, the whole flight for missing sensors:

| Case | Kalman filter | Same physics, no network | **IF network** | GRU network |
|---|---|---|---|---|
| Everything works | 0.04°, 0% | 0.06°, 7% | 0.04°, 1% | 0.04°, 0% |
| No gyro on board | 0.14°, 21% | 0.10°, 10% | **0.04°, 2%** | 0.04°, 1% |
| Star tracker only | 0.11°, 10% | 0.03°, 9% | **0.03°, 4%** | 0.03°, 2% |
| No gyro and no star tracker | 5.2°, 19% | 1.2°, 18% | **0.96°, 5%** | 0.89°, 5% |
| Gyro biased by 1.4°/s | 3.7°, 55% | 0.18°, 11% | **0.12°, 1%** | 0.12°, 0% |
| Everything silent for 20 s | 1.1°, 14% | 0.89°, 26% | **0.12°, 0%** | 0.12°, 1% |
| No star tracker on board | **0.29°, 0%** | 0.96°, 15% | 0.73°, 1% | 0.73°, 3% |
| Star tracker knocked by 5° | **0.06°, 0%** | 4.9°, 69% | 4.3°, 28% | 2.8°, 25% |
| Several random faults | 0.04°, 3% | 0.09°, 10% | 0.04°, 2% | 0.04°, 1% |

- **It wins when the gyro is the problem.** Without a gyro, 95% of its answers are within 2.4°, against 120° for the Kalman
  filter. After a gyro bias, the Kalman filter stays about 25° off even when the gyro is well again.
- **It loses when the star tracker lies.** It follows a star tracker that is knocked out of line, and the Kalman filter does not.
  That is its main weakness.
- **It loses to the Kalman filter without a star tracker**, where slow and careful averaging of weak sensors counts.
- **With all sensors working its rare large errors are larger**: 95% of answers within 1.5°, against 0.3°.
- **Every method gives no answer on about one spacecraft in six.** These see the Earth or glare instead of stars, and are in the
  Earth's shadow or lack a second direction. The shares count that time too.
- **IF neurons cost little accuracy.** The GRU makes somewhat fewer large errors, and is otherwise level.

The [whole table](benchmarks/robust/table.md) has 18 cases and seven methods. With 48 spacecraft, each one counts for 2%, so small
differences mean nothing.

## Is it the network, or the physics around it?

The learned estimators know more than this Kalman filter does: when the gyro is gone, they turn like a free rigid body and get
the rate from two star attitudes in a row, while the Kalman filter only keeps its last rate. So a control flew too: exactly the
same physics, with a constant trust in each sensor, tuned on the same flights.

- **Physics alone explains part of it.** The control also beats the Kalman filter without a gyro.
- **The network adds the rest.** It is up to 8 times more exact than the control, never clearly worse, and far less often sure of a wrong answer.
- **A Kalman filter with the same physics was not tested here.** The [newer page](akd1500_systems.md) has that comparison.

## How it works

1. **Exact:** the turning of a rigid body, 50 times a second.
2. **Learned, 10 times a second:** how far to correct the attitude, the rate and the gyro's bias with each sensor, how far to
   believe the gyro, and how sure the answer is. The network can only weigh evidence, so it cannot invent an attitude.
3. **A missing sensor looks the same as a silent one**, so one network serves every set of sensors.

Two layers of 256 IF neurons fire up to 15 times a step, and their potentials last until the next one. The input is currents, and a
normal linear layer reads the output. It has 300,826 weights and about 0.2 spikes per neuron and decision. The weights are 32-bit
numbers, so **it is not ready for the AKD1500**. With the star tracker it needs a quarter of one CPU core.

GNSS always works here, because all methods need the orbit. The accelerometer is on board but not used: in orbit it feels almost nothing.

## Training

- **3,072 one-minute flights with failing sensors**, with real star camera images that the spiking star tracker solved. Then every training batch gets
  new faults on top: sensors that are missing, come and go, flicker, freeze, drift or point elsewhere.
- **75 minutes for each network** on one RTX 5090, side by side, and 40 for the IF network.
- **The first IF network became unstable.** After 16 minutes its spikes set each other off, from 0.1 to 3 per neuron, and it did not
  recover. Smaller steps and a price on neurons that fire more than once a step fixed it. The IF results are from this second
  training, chosen by its error on training's own held-out flights, before any flight of the test above.

On 192 held-out flights, plain and with extra faults:

| | Control | IF | Leaky spiking | GRU | No memory |
|---|---|---|---|---|---|
| Median error | 0.13°, 0.18° | 0.062°, 0.074° | 0.060°, 0.069° | 0.060°, 0.064° | 0.066°, 0.083° |

## Related work

- [Federated Kalman filters for faulty sensors](https://repository.tudelft.nl/record/uuid:0e39aff6-3550-4bc1-97ed-5a2b1568a3a9) and
  [fault-tolerant attitude estimation](https://arxiv.org/abs/2506.21016) handle failures with rules and several filters.
- [Learned attitude from coarse sensors](https://arxiv.org/abs/2601.19047) reaches 2 to 3°, against 7° for TRIAD.
- [A Kalman filter that adapts in eclipse](https://pmc.ncbi.nlm.nih.gov/articles/PMC10611365/).

A short search found no spiking estimator that covers both a failing gyro and missing sensors. That is not proof that none exists.
