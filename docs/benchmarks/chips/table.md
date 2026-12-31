## All cases together

Mean over the cases, in points of a percent. From 20 s where trouble starts then, else from 10 s.

| Method | Against | Measure | Method | Against | Difference, 95% range |
|---|---|---|---|---|---|
| Spiking, one AKD1500 | Fair Kalman filter, star catalogue | Within 1° | 70.1% | 74.6% | -4.5 (-7.7 to -1.4) |
| Spiking, one AKD1500 | Fair Kalman filter, star catalogue | Within 5° | 78.1% | 82.1% | -3.9 (-7.4 to -0.6) |
| Spiking, one AKD1500 | Fair Kalman filter, star catalogue | Sure but wrong | 2.3% | 2.4% | -0.1 (-0.7 to +0.4) |
| Spiking, one AKD1500 | First fair filter, trusts the catalogue too much | Within 1° | 70.1% | 72.0% | -1.9 (-4.4 to +0.7) |
| Spiking, one AKD1500 | First fair filter, trusts the catalogue too much | Within 5° | 78.1% | 81.1% | -3.0 (-6.2 to +0.2) |
| Spiking, one AKD1500 | First fair filter, trusts the catalogue too much | Sure but wrong | 2.3% | 4.2% | -1.9 (-3.0 to -0.8) |
| Spiking, one AKD1500 | Fair Kalman filter, star tracker of one AKD1500 | Within 1° | 70.1% | 67.3% | +2.8 (+1.3 to +4.5) |
| Spiking, one AKD1500 | Fair Kalman filter, star tracker of one AKD1500 | Within 5° | 78.1% | 75.3% | +2.8 (+1.0 to +4.8) |
| Spiking, one AKD1500 | Fair Kalman filter, star tracker of one AKD1500 | Sure but wrong | 2.3% | 2.1% | +0.2 (-0.3 to +0.6) |
| Spiking, one AKD1500 | Spiking, one AKD1500, without the estimator's network | Within 1° | 70.1% | 67.0% | +3.1 (+1.8 to +4.6) |
| Spiking, one AKD1500 | Spiking, one AKD1500, without the estimator's network | Within 5° | 78.1% | 76.7% | +1.5 (+0.8 to +2.3) |
| Spiking, one AKD1500 | Spiking, one AKD1500, without the estimator's network | Sure but wrong | 2.3% | 4.4% | -2.1 (-2.7 to -1.6) |
| Spiking, two AKD1500s | Fair Kalman filter, star catalogue | Within 1° | 71.1% | 74.6% | -3.6 (-6.3 to -0.9) |
| Spiking, two AKD1500s | Fair Kalman filter, star catalogue | Within 5° | 79.8% | 82.1% | -2.3 (-5.1 to +0.6) |
| Spiking, two AKD1500s | Fair Kalman filter, star catalogue | Sure but wrong | 2.4% | 2.4% | -0.1 (-0.6 to +0.5) |
| Spiking, two AKD1500s | First fair filter, trusts the catalogue too much | Within 1° | 71.1% | 72.0% | -0.9 (-3.0 to +1.3) |
| Spiking, two AKD1500s | First fair filter, trusts the catalogue too much | Within 5° | 79.8% | 81.1% | -1.3 (-4.1 to +1.4) |
| Spiking, two AKD1500s | First fair filter, trusts the catalogue too much | Sure but wrong | 2.4% | 4.2% | -1.8 (-2.9 to -0.8) |
| Spiking, two AKD1500s | Fair Kalman filter, star tracker of two AKD1500s | Within 1° | 71.1% | 68.6% | +2.5 (+1.2 to +4.0) |
| Spiking, two AKD1500s | Fair Kalman filter, star tracker of two AKD1500s | Within 5° | 79.8% | 77.0% | +2.8 (+1.0 to +4.8) |
| Spiking, two AKD1500s | Fair Kalman filter, star tracker of two AKD1500s | Sure but wrong | 2.4% | 2.2% | +0.1 (-0.3 to +0.6) |
| Spiking, two AKD1500s | Spiking, two AKD1500s, without the estimator's network | Within 1° | 71.1% | 68.4% | +2.7 (+1.4 to +4.2) |
| Spiking, two AKD1500s | Spiking, two AKD1500s, without the estimator's network | Within 5° | 79.8% | 78.2% | +1.6 (+0.9 to +2.4) |
| Spiking, two AKD1500s | Spiking, two AKD1500s, without the estimator's network | Sure but wrong | 2.4% | 4.6% | -2.2 (-2.8 to -1.7) |
| Spiking, two AKD1500s | Spiking, one AKD1500 | Within 1° | 71.1% | 70.1% | +1.0 (-0.1 to +2.3) |
| Spiking, two AKD1500s | Spiking, one AKD1500 | Within 5° | 79.8% | 78.1% | +1.7 (+0.4 to +3.4) |
| Spiking, two AKD1500s | Spiking, one AKD1500 | Sure but wrong | 2.4% | 2.3% | +0.1 (-0.1 to +0.3) |

Share of the time with an answer within 1°. In brackets: the median error of all answers, and how often the method was sure of an answer that was wrong.

## Sensors that are not on board

| Case | Fair Kalman filter, star catalogue | Fair Kalman filter, star tracker of one AKD1500 | Fair Kalman filter, star tracker of two AKD1500s | Spiking, one AKD1500 | Spiking, two AKD1500s | Spiking, one AKD1500, without the estimator's network | Spiking, two AKD1500s, without the estimator's network | First fair filter, trusts the catalogue too much | Kalman filter, star catalogue | Kalman filter, spiking star tracker | Kalman filter, free body |
|---|---|---|---|---|---|---|---|---|---|---|---|
| everything | 86% (0.05°) | 78% (0.05°) | 80% (0.05°) | 82% (0.05°) | 83% (0.05°) | 79% (0.05°) | 81% (0.05°) | 83% (0.05°, 2% wrong) | 83% (0.05°, 3% wrong) | 80% (0.05°, 2% wrong) | 81% (0.05°) |
| no star tracker | 41% (0.54°) | 41% (0.54°) | 41% (0.54°) | 51% (0.49°, 1% wrong) | 51% (0.49°, 1% wrong) | 45% (0.53°) | 45% (0.53°) | 41% (0.54°) | 41% (0.54°) | 41% (0.54°) | 41% (0.54°) |
| no gyro | 84% (0.05°, 1% wrong) | 77% (0.05°, 1% wrong) | 78% (0.05°, 1% wrong) | 78% (0.05°) | 79% (0.05°) | 78% (0.06°, 1% wrong) | 79% (0.06°, 1% wrong) | 83% (0.05°, 1% wrong) | 46% (0.92°, 37% wrong) | 43% (1.17°, 37% wrong) | 79% (0.05°, 1% wrong) |
| no Sun sensors | 77% (0.04°) | 62% (0.04°) | 65% (0.04°) | 62% (0.03°) | 65% (0.04°) | 61% (0.04°) | 65% (0.04°) | 72% (0.04°, 4% wrong) | 71% (0.04°, 6% wrong) | 64% (0.04°, 2% wrong) | 65% (0.04°, 1% wrong) |
| no magnetometers | 76% (0.04°) | 61% (0.04°) | 63% (0.04°) | 61% (0.03°) | 63% (0.04°) | 61% (0.04°) | 63% (0.04°) | 73% (0.04°, 1% wrong) | 74% (0.04°, 1% wrong) | 63% (0.04°, 1% wrong) | 63% (0.04°, 1% wrong) |
| one magnetometer | 84% (0.05°) | 77% (0.05°) | 78% (0.05°) | 79% (0.05°) | 80% (0.05°) | 77% (0.05°) | 79% (0.05°) | 80% (0.05°, 2% wrong) | 80% (0.05°, 4% wrong) | 78% (0.05°, 1% wrong) | 79% (0.05°) |
| gyro and star tracker only | 75% (0.04°) | 60% (0.04°) | 62% (0.04°) | 60% (0.03°) | 62% (0.04°) | 60% (0.04°) | 62% (0.04°) | 70% (0.04°, 2% wrong) | 73% (0.04°, 1% wrong) | 62% (0.04°, 1% wrong) | 62% (0.04°, 1% wrong) |
| star tracker only | 66% (0.04°, 1% wrong) | 56% (0.03°) | 57% (0.03°) | 56% (0.03°, 1% wrong) | 57% (0.03°, 1% wrong) | 55% (0.04°, 2% wrong) | 56% (0.04°, 2% wrong) | 64% (0.04°, 1% wrong) | 44% (0.41°, 22% wrong) | 44% (0.30°, 14% wrong) | 57% (0.03°, 1% wrong) |
| no gyro, no star tracker | 39% (0.54°, 1% wrong) | 39% (0.54°, 1% wrong) | 39% (0.54°, 1% wrong) | 45% (0.62°) | 45% (0.62°) | 44% (0.64°, 1% wrong) | 44% (0.64°, 1% wrong) | 39% (0.54°, 1% wrong) | 15% (15.96°, 29% wrong) | 15% (15.96°, 29% wrong) | 39% (0.54°, 1% wrong) |
| star tracker 5 deg out of line | 43% (1.40°, 26% wrong) | 41% (1.25°, 24% wrong) | 40% (1.36°, 26% wrong) | 38% (1.62°, 36% wrong) | 38% (2.81°, 39% wrong) | 32% (3.76°, 45% wrong) | 32% (3.86°, 45% wrong) | 38% (1.76°, 33% wrong) | 37% (1.94°, 36% wrong) | 30% (3.71°, 50% wrong) | 40% (1.41°, 27% wrong) |

## Trouble from 20 to 40 s: while it lasts

| Case | Fair Kalman filter, star catalogue | Fair Kalman filter, star tracker of one AKD1500 | Fair Kalman filter, star tracker of two AKD1500s | Spiking, one AKD1500 | Spiking, two AKD1500s | Spiking, one AKD1500, without the estimator's network | Spiking, two AKD1500s, without the estimator's network | First fair filter, trusts the catalogue too much | Kalman filter, star catalogue | Kalman filter, spiking star tracker | Kalman filter, free body |
|---|---|---|---|---|---|---|---|---|---|---|---|
| all but the gyro silent | 82% (0.09°) | 75% (0.09°) | 76% (0.09°) | 78% (0.08°) | 78% (0.09°) | 76% (0.10°) | 78% (0.11°) | 78% (0.09°, 4% wrong) | 79% (0.08°, 5% wrong) | 77% (0.09°, 2% wrong) | 77% (0.09°, 1% wrong) |
| gyro silent | 84% (0.05°) | 77% (0.05°) | 78% (0.05°) | 81% (0.05°) | 82% (0.05°) | 79% (0.06°, 1% wrong) | 80% (0.06°, 1% wrong) | 82% (0.05°, 1% wrong) | 71% (0.11°, 13% wrong) | 69% (0.10°, 11% wrong) | 79% (0.05°, 1% wrong) |
| gyro and star tracker silent | 81% (0.13°, 1% wrong) | 75% (0.13°, 1% wrong) | 76% (0.13°, 1% wrong) | 79% (0.11°, 1% wrong) | 79% (0.11°, 1% wrong) | 77% (0.15°, 1% wrong) | 78% (0.15°, 1% wrong) | 78% (0.13°, 2% wrong) | 63% (0.44°, 15% wrong) | 62% (0.43°, 12% wrong) | 77% (0.13°, 1% wrong) |
| everything silent | 74% (0.25°, 3% wrong) | 69% (0.24°, 2% wrong) | 69% (0.25°, 2% wrong) | 71% (0.19°, 2% wrong) | 71% (0.22°, 1% wrong) | 69% (0.23°, 4% wrong) | 70% (0.24°, 4% wrong) | 72% (0.23°, 4% wrong) | 37% (1.37°, 20% wrong) | 36% (1.34°, 17% wrong) | 71% (0.24°, 3% wrong) |
| gyro frozen | 84% (0.06°, 1% wrong) | 76% (0.05°) | 77% (0.06°) | 77% (0.05°, 1% wrong) | 77% (0.05°, 1% wrong) | 59% (0.28°, 20% wrong) | 60% (0.29°, 22% wrong) | 82% (0.06°, 2% wrong) | 71% (0.11°, 13% wrong) | 69% (0.11°, 10% wrong) | 78% (0.05°, 1% wrong) |
| gyro biased | 83% (0.05°, 1% wrong) | 77% (0.05°, 1% wrong) | 78% (0.05°, 1% wrong) | 80% (0.05°) | 81% (0.05°) | 78% (0.06°, 1% wrong) | 79% (0.06°, 2% wrong) | 78% (0.05°, 6% wrong) | 12% (9.07°, 75% wrong) | 17% (9.30°, 67% wrong) | 79% (0.05°, 2% wrong) |
| star tracker knocked by 2 deg | 73% (0.09°, 11% wrong) | 68% (0.10°, 8% wrong) | 69% (0.10°, 9% wrong) | 80% (0.07°, 1% wrong) | 80% (0.07°, 1% wrong) | 77% (0.09°, 1% wrong) | 78% (0.09°, 2% wrong) | 70% (0.13°, 14% wrong) | 79% (0.08°, 5% wrong) | 77% (0.11°, 4% wrong) | 69% (0.11°, 11% wrong) |
| star tracker knocked by 5 deg | 81% (0.08°, 4% wrong) | 74% (0.08°, 3% wrong) | 75% (0.08°, 3% wrong) | 80% (0.07°, 1% wrong) | 80% (0.07°, 1% wrong) | 77% (0.09°, 2% wrong) | 78% (0.09°, 1% wrong) | 77% (0.09°, 8% wrong) | 78% (0.08°, 6% wrong) | 77% (0.08°, 4% wrong) | 76% (0.08°, 4% wrong) |
| one magnetometer lies | 85% (0.05°) | 77% (0.05°) | 79% (0.05°) | 81% (0.05°) | 82% (0.05°) | 78% (0.05°) | 81% (0.05°) | 82% (0.05°, 3% wrong) | 81% (0.05°, 4% wrong) | 79% (0.05°, 2% wrong) | 80% (0.05°, 1% wrong) |

## Trouble from 20 to 40 s: from 5 s after it ends

| Case | Fair Kalman filter, star catalogue | Fair Kalman filter, star tracker of one AKD1500 | Fair Kalman filter, star tracker of two AKD1500s | Spiking, one AKD1500 | Spiking, two AKD1500s | Spiking, one AKD1500, without the estimator's network | Spiking, two AKD1500s, without the estimator's network | First fair filter, trusts the catalogue too much | Kalman filter, star catalogue | Kalman filter, spiking star tracker | Kalman filter, free body |
|---|---|---|---|---|---|---|---|---|---|---|---|
| all but the gyro silent | 90% (0.05°) | 82% (0.05°) | 84% (0.05°) | 83% (0.05°) | 84% (0.05°) | 83% (0.05°) | 84% (0.05°) | 87% (0.05°, 2% wrong) | 88% (0.05°, 2% wrong) | 84% (0.05°, 2% wrong) | 84% (0.05°, 1% wrong) |
| gyro silent | 89% (0.05°) | 82% (0.05°) | 84% (0.05°) | 84% (0.05°) | 86% (0.05°) | 83% (0.05°) | 84% (0.05°) | 88% (0.05°) | 71% (0.05°, 13% wrong) | 71% (0.05°, 10% wrong) | 85% (0.05°) |
| gyro and star tracker silent | 89% (0.05°) | 82% (0.05°) | 83% (0.05°) | 84% (0.05°) | 86% (0.05°) | 83% (0.05°) | 84% (0.05°) | 88% (0.05°) | 73% (0.05°, 11% wrong) | 72% (0.05°, 9% wrong) | 84% (0.05°) |
| everything silent | 88% (0.05°) | 82% (0.05°) | 83% (0.05°) | 83% (0.05°) | 84% (0.05°) | 81% (0.05°, 1% wrong) | 83% (0.05°, 1% wrong) | 87% (0.05°, 1% wrong) | 75% (0.05°, 8% wrong) | 72% (0.05°, 9% wrong) | 84% (0.05°, 1% wrong) |
| gyro frozen | 89% (0.05°) | 82% (0.05°) | 84% (0.05°) | 79% (0.05°, 2% wrong) | 79% (0.05°, 3% wrong) | 51% (0.62°, 33% wrong) | 50% (0.70°, 35% wrong) | 88% (0.05°) | 73% (0.05°, 13% wrong) | 73% (0.05°, 10% wrong) | 85% (0.05°) |
| gyro biased | 89% (0.05°) | 83% (0.05°) | 84% (0.05°) | 83% (0.05°) | 84% (0.05°) | 82% (0.05°, 1% wrong) | 84% (0.05°, 2% wrong) | 85% (0.05°, 2% wrong) | 12% (24.77°, 80% wrong) | 17% (24.75°, 73% wrong) | 85% (0.05°, 1% wrong) |
| star tracker knocked by 2 deg | 81% (0.06°, 8% wrong) | 74% (0.06°, 7% wrong) | 76% (0.07°, 8% wrong) | 82% (0.05°, 2% wrong) | 83% (0.05°, 2% wrong) | 80% (0.05°, 2% wrong) | 82% (0.05°, 4% wrong) | 79% (0.06°, 10% wrong) | 84% (0.05°, 5% wrong) | 82% (0.16°, 5% wrong) | 76% (0.07°, 10% wrong) |
| star tracker knocked by 5 deg | 88% (0.05°, 1% wrong) | 81% (0.05°, 2% wrong) | 83% (0.05°, 1% wrong) | 82% (0.05°, 2% wrong) | 83% (0.05°, 1% wrong) | 80% (0.05°, 3% wrong) | 82% (0.05°, 3% wrong) | 85% (0.05°, 3% wrong) | 84% (0.06°, 6% wrong) | 80% (0.12°, 6% wrong) | 83% (0.05°, 1% wrong) |
| one magnetometer lies | 89% (0.05°) | 82% (0.05°) | 84% (0.05°) | 84% (0.05°) | 86% (0.05°) | 82% (0.05°) | 85% (0.05°) | 87% (0.05°, 2% wrong) | 87% (0.05°, 3% wrong) | 86% (0.05°, 2% wrong) | 85% (0.05°) |

## Several random faults on every flight

| Case | Fair Kalman filter, star catalogue | Fair Kalman filter, star tracker of one AKD1500 | Fair Kalman filter, star tracker of two AKD1500s | Spiking, one AKD1500 | Spiking, two AKD1500s | Spiking, one AKD1500, without the estimator's network | Spiking, two AKD1500s, without the estimator's network | First fair filter, trusts the catalogue too much | Kalman filter, star catalogue | Kalman filter, spiking star tracker | Kalman filter, free body |
|---|---|---|---|---|---|---|---|---|---|---|---|
| random faults | 67% (0.06°, 2% wrong) | 59% (0.05°, 2% wrong) | 60% (0.05°, 2% wrong) | 68% (0.05°) | 68% (0.05°) | 64% (0.06°, 2% wrong) | 65% (0.06°, 2% wrong) | 66% (0.06°, 2% wrong) | 60% (0.08°, 8% wrong) | 55% (0.08°, 6% wrong) | 61% (0.05°, 2% wrong) |
