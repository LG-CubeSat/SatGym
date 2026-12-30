Share of the time with an answer within 1°. In brackets: the median error of all answers, and how often the method was sure of an answer that was wrong.

## Sensors that are not on board

| Case | Kalman filter, star catalogue | Kalman filter, spiking star tracker | Same physics, no network | Learned, integrate-and-fire | Learned, leaky spiking | Learned, recurrent (GRU) | Learned, no memory |
|---|---|---|---|---|---|---|---|
| everything | 83% (0.04°, 2% wrong) | 81% (0.04°) | 71% (0.06°, 7% wrong) | 76% (0.04°, 1% wrong) | 75% (0.04°, 3% wrong) | 76% (0.04°) | 75% (0.04°) |
| no star tracker | 42% (0.29°) | 42% (0.29°) | 29% (0.96°, 15% wrong) | 35% (0.73°, 1% wrong) | 34% (0.77°, 5% wrong) | 34% (0.73°, 3% wrong) | 34% (0.65°, 2% wrong) |
| no gyro | 60% (0.14°, 21% wrong) | 58% (0.14°, 21% wrong) | 69% (0.10°, 10% wrong) | 74% (0.04°, 2% wrong) | 75% (0.04°, 3% wrong) | 76% (0.04°, 1% wrong) | 74% (0.04°, 2% wrong) |
| no Sun sensors | 74% (0.04°, 7% wrong) | 72% (0.03°) | 68% (0.05°, 6% wrong) | 69% (0.04°, 4% wrong) | 69% (0.03°, 5% wrong) | 69% (0.03°) | 68% (0.04°, 4% wrong) |
| no magnetometers | 77% (0.04°, 3% wrong) | 72% (0.03°, 1% wrong) | 68% (0.05°, 7% wrong) | 68% (0.04°, 5% wrong) | 68% (0.03°, 4% wrong) | 69% (0.03°) | 68% (0.04°, 3% wrong) |
| one magnetometer | 83% (0.04°, 2% wrong) | 81% (0.04°) | 70% (0.06°, 9% wrong) | 75% (0.04°, 1% wrong) | 74% (0.04°, 1% wrong) | 74% (0.04°) | 73% (0.04°) |
| gyro and star tracker only | 76% (0.04°, 2% wrong) | 72% (0.04°, 3% wrong) | 70% (0.04°, 6% wrong) | 68% (0.03°, 3% wrong) | 68% (0.03°, 1% wrong) | 69% (0.03°, 1% wrong) | 68% (0.04°, 4% wrong) |
| star tracker only | 59% (0.13°, 12% wrong) | 59% (0.11°, 10% wrong) | 66% (0.03°, 9% wrong) | 68% (0.03°, 4% wrong) | 68% (0.03°, 5% wrong) | 68% (0.03°, 2% wrong) | 68% (0.03°, 6% wrong) |
| no gyro, no star tracker | 20% (5.21°, 19% wrong) | 20% (5.21°, 19% wrong) | 26% (1.18°, 18% wrong) | 29% (0.96°, 5% wrong) | 31% (0.90°, 6% wrong) | 31% (0.89°, 5% wrong) | 31% (0.83°, 5% wrong) |

## Trouble from 20 to 40 s: while it lasts

| Case | Kalman filter, star catalogue | Kalman filter, spiking star tracker | Same physics, no network | Learned, integrate-and-fire | Learned, leaky spiking | Learned, recurrent (GRU) | Learned, no memory |
|---|---|---|---|---|---|---|---|
| all but the gyro silent | 78% (0.06°, 8% wrong) | 81% (0.06°) | 44% (0.91°, 26% wrong) | 70% (0.12°) | 69% (0.13°, 2% wrong) | 75% (0.12°) | 71% (0.13°) |
| gyro silent | 74% (0.06°, 11% wrong) | 74% (0.06°, 7% wrong) | 70% (0.10°, 8% wrong) | 76% (0.04°, 1% wrong) | 76% (0.04°, 2% wrong) | 79% (0.04°) | 76% (0.04°, 1% wrong) |
| gyro and star tracker silent | 67% (0.30°, 13% wrong) | 67% (0.26°, 8% wrong) | 41% (1.01°, 17% wrong) | 74% (0.14°, 1% wrong) | 75% (0.15°, 1% wrong) | 79% (0.12°) | 74% (0.16°) |
| everything silent | 40% (1.11°, 18% wrong) | 40% (1.05°, 14% wrong) | 44% (0.89°, 26% wrong) | 71% (0.12°) | 71% (0.12°, 1% wrong) | 71% (0.12°, 1% wrong) | 70% (0.12°) |
| gyro frozen | 74% (0.07°, 11% wrong) | 74% (0.06°, 7% wrong) | 70% (0.07°, 9% wrong) | 73% (0.04°, 2% wrong) | 75% (0.04°, 1% wrong) | 75% (0.04°) | 75% (0.04°, 2% wrong) |
| gyro biased | 15% (5.14°, 70% wrong) | 26% (3.65°, 55% wrong) | 68% (0.18°, 11% wrong) | 73% (0.12°, 1% wrong) | 75% (0.12°) | 75% (0.12°) | 74% (0.11°) |
| star tracker knocked by 5 deg | 82% (0.06°, 4% wrong) | 81% (0.06°) | 5% (4.86°, 69% wrong) | 16% (4.25°, 28% wrong) | 13% (5.00°, 45% wrong) | 22% (2.82°, 25% wrong) | 18% (3.01°, 25% wrong) |
| one magnetometer lies | 82% (0.04°, 3% wrong) | 81% (0.04°) | 68% (0.13°, 13% wrong) | 67% (0.04°, 3% wrong) | 68% (0.04°, 4% wrong) | 71% (0.04°) | 70% (0.04°) |

## Trouble from 20 to 40 s: from 5 s after it ends

| Case | Kalman filter, star catalogue | Kalman filter, spiking star tracker | Same physics, no network | Learned, integrate-and-fire | Learned, leaky spiking | Learned, recurrent (GRU) | Learned, no memory |
|---|---|---|---|---|---|---|---|
| all but the gyro silent | 85% (0.04°) | 81% (0.04°) | 69% (0.07°, 6% wrong) | 71% (0.04°, 2% wrong) | 73% (0.04°, 3% wrong) | 74% (0.04°) | 74% (0.04°, 1% wrong) |
| gyro silent | 73% (0.04°, 10% wrong) | 75% (0.04°, 6% wrong) | 70% (0.06°, 8% wrong) | 73% (0.04°, 1% wrong) | 74% (0.04°, 3% wrong) | 76% (0.04°) | 73% (0.04°, 1% wrong) |
| gyro and star tracker silent | 74% (0.04°, 9% wrong) | 75% (0.04°, 6% wrong) | 70% (0.06°, 7% wrong) | 74% (0.04°) | 73% (0.04°, 3% wrong) | 76% (0.04°) | 74% (0.04°, 1% wrong) |
| everything silent | 75% (0.04°, 9% wrong) | 73% (0.04°, 8% wrong) | 68% (0.07°, 7% wrong) | 72% (0.04°, 2% wrong) | 73% (0.04°, 2% wrong) | 74% (0.04°) | 73% (0.04°, 1% wrong) |
| gyro frozen | 73% (0.04°, 10% wrong) | 75% (0.04°, 6% wrong) | 65% (0.06°, 13% wrong) | 70% (0.04°, 3% wrong) | 71% (0.04°, 1% wrong) | 70% (0.04°, 1% wrong) | 71% (0.04°, 2% wrong) |
| gyro biased | 10% (22.59°, 75% wrong) | 22% (20.97°, 60% wrong) | 65% (0.12°, 13% wrong) | 69% (0.04°, 4% wrong) | 69% (0.04°, 2% wrong) | 67% (0.04°, 5% wrong) | 67% (0.05°, 3% wrong) |
| star tracker knocked by 5 deg | 85% (0.05°) | 81% (0.07°) | 68% (0.09°, 8% wrong) | 71% (0.21°, 1% wrong) | 73% (0.05°, 3% wrong) | 73% (0.05°) | 67% (0.25°, 2% wrong) |
| one magnetometer lies | 85% (0.04°) | 81% (0.04°) | 67% (0.11°, 10% wrong) | 69% (0.04°, 2% wrong) | 70% (0.04°, 4% wrong) | 75% (0.04°, 1% wrong) | 70% (0.04°, 1% wrong) |

## Several random faults on every flight

| Case | Kalman filter, star catalogue | Kalman filter, spiking star tracker | Same physics, no network | Learned, integrate-and-fire | Learned, leaky spiking | Learned, recurrent (GRU) | Learned, no memory |
|---|---|---|---|---|---|---|---|
| random faults | 68% (0.04°, 4% wrong) | 69% (0.04°, 3% wrong) | 62% (0.09°, 10% wrong) | 68% (0.04°, 2% wrong) | 65% (0.04°, 2% wrong) | 68% (0.04°, 1% wrong) | 66% (0.05°, 2% wrong) |
