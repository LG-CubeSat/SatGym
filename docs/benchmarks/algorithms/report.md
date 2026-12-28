# Benchmark results

Made by `cubesat-adcs bench` in 1493 s. Each estimator case flies 32 spacecraft, control cases half as many. Seeds start at 900000. Errors count only while the method calls itself valid, so read them together with *available*.

*Under 1° for good* counts from the moment the sensors fail or recover, or from the start where none do. *Largest after arriving* counts from when the error first drops below 2° (0.5°/s for detumble), so a value equal to that limit means no overshoot.

## Lost in space

One image, no prior knowledge.

| Level | Method | Mean ° | Median ° | 95% ° | Max ° | Available | Within 1° | Failed | Sure but wrong |
|---|---|---|---|---|---|---|---|---|---|
| nominal | catalog | 0.00233 | 0.00167 | 0.00554 | 0.0191 | 72% | 72% | 28% | 0% |
| nominal | cnn | 3.23 | 2.79 | 6.95 | 11.9 | 50% | 4% | 59% | 9% |
| degraded | catalog | 0.00342 | 0.00228 | 0.00764 | 0.0587 | 72% | 72% | 28% | 0% |
| degraded | cnn | 7.48 | 6.21 | 16.2 | 23.8 | 23% | 0% | 92% | 14% |
| severe | catalog | 0.00543 | 0.00344 | 0.0123 | 0.0553 | 66% | 66% | 34% | 0% |
| severe | cnn | 119 | 131 | 171 | 179 | 17% | 0% | 100% | 17% |
| held_out | catalog | 0.00336 | 0.00231 | 0.00933 | 0.0468 | 71% | 71% | 29% | 0% |
| held_out | cnn | 5.21 | 4.75 | 10.1 | 10.6 | 5% | 1% | 97% | 2% |

## Tracking

Slow turn, attitude at every step.

| Level | Method | Mean ° | Median ° | 95% ° | Max ° | Available | Within 1° | Failed | Sure but wrong | Inside 3σ | Under 1° for good after s | Got there |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| nominal | triad | 2.64 | 1.25 | 7.92 | 24.8 | 82% | 36% | 47% | 11% | – | 0 | 25% |
| nominal | quest | 2.59 | 1.2 | 7.92 | 24.8 | 82% | 37% | 47% | 11% | – | 56.1 | 28% |
| nominal | mekf | 1.48 | 0.157 | 10.9 | 20.7 | 91% | 67% | 16% | 0% | 100% | 0.1 | 69% |
| nominal | fusion_mlp | 1.86 | 0.602 | 7.97 | 23.8 | 91% | 53% | 19% | 7% | 75% | 0.1 | 44% |
| nominal | fusion_gru | 1.4 | 0.423 | 5.9 | 25.6 | 90% | 64% | 16% | 4% | 95% | 0.1 | 56% |
| nominal | fusion_transformer | 1.74 | 0.466 | 7.11 | 22.7 | 91% | 66% | 19% | 5% | 96% | 0.1 | 59% |
| nominal | fusion_spiking | 2.18 | 0.685 | 7.62 | 29.1 | 91% | 57% | 19% | 8% | 93% | 0.1 | 47% |
| degraded | triad | 3.47 | 2.03 | 11.4 | 59.5 | 82% | 17% | 78% | 16% | – | 59.9 | 9% |
| degraded | quest | 3.4 | 1.98 | 11.3 | 59.5 | 82% | 17% | 78% | 16% | – | 59.9 | 9% |
| degraded | mekf | 1.66 | 0.286 | 9.64 | 20.5 | 94% | 61% | 16% | 0% | 100% | 0.3 | 59% |
| degraded | fusion_mlp | 2.79 | 1.06 | 15.7 | 29.8 | 94% | 46% | 31% | 9% | 69% | 2.1 | 31% |
| degraded | fusion_gru | 1.51 | 0.599 | 5.54 | 25.8 | 94% | 59% | 16% | 1% | 98% | 4.9 | 50% |
| degraded | fusion_transformer | 1.96 | 0.598 | 7.34 | 23.8 | 94% | 63% | 22% | 4% | 97% | 5.02 | 56% |
| degraded | fusion_spiking | 2.42 | 0.892 | 7.75 | 38.4 | 94% | 50% | 28% | 7% | 92% | 0.1 | 31% |
| severe | triad | 6.83 | 4.68 | 18 | 180 | 82% | 2% | 97% | 38% | – | – | 0% |
| severe | quest | 6.69 | 4.61 | 17.4 | 180 | 82% | 2% | 97% | 38% | – | – | 0% |
| severe | mekf | 12.8 | 3.15 | 79.3 | 128 | 94% | 23% | 47% | 28% | 60% | 24.2 | 28% |
| severe | fusion_mlp | 5.68 | 2.46 | 24.6 | 75.2 | 94% | 32% | 50% | 26% | 59% | 11.5 | 25% |
| severe | fusion_gru | 2.17 | 1.39 | 6.84 | 22.5 | 94% | 39% | 31% | 1% | 97% | 11.5 | 25% |
| severe | fusion_transformer | 2.34 | 1.3 | 7.13 | 21.9 | 94% | 39% | 28% | 3% | 95% | 53.3 | 38% |
| severe | fusion_spiking | 3.25 | 1.98 | 9.29 | 48.6 | 94% | 32% | 66% | 8% | 80% | 46.9 | 25% |
| held_out | triad | 10.4 | 3.83 | 35.5 | 180 | 66% | 1% | 100% | 26% | – | – | 0% |
| held_out | quest | 10.4 | 3.8 | 35.5 | 180 | 66% | 1% | 100% | 25% | – | – | 0% |
| held_out | mekf | 4.85 | 1.98 | 13.1 | 130 | 80% | 30% | 56% | 12% | 78% | 28.3 | 22% |
| held_out | fusion_mlp | 14.2 | 2.9 | 120 | 180 | 88% | 30% | 78% | 21% | 67% | 56.3 | 22% |
| held_out | fusion_gru | 10 | 2.19 | 39 | 179 | 83% | 31% | 72% | 11% | 88% | 54.5 | 25% |
| held_out | fusion_transformer | 18.3 | 3.5 | 102 | 180 | 88% | 17% | 78% | 29% | 68% | 56.5 | 19% |
| held_out | fusion_spiking | 13.5 | 2.49 | 107 | 180 | 88% | 30% | 78% | 20% | 77% | 56.3 | 22% |

## Tumbling

Turning at 5, 10, 20 and 30 deg/s.

| Level | Method | Mean ° | Median ° | 95% ° | Max ° | Available | Within 1° | Failed | Sure but wrong | Inside 3σ | Under 1° for good after s | Got there |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| nominal | triad | 2.76 | 1.51 | 8.64 | 28.4 | 86% | 29% | 34% | 13% | – | 58.2 | 12% |
| nominal | quest | 2.74 | 1.48 | 8.65 | 28.4 | 86% | 29% | 34% | 13% | – | 59.9 | 16% |
| nominal | mekf | 0.963 | 0.291 | 5.63 | 16.5 | 91% | 78% | 6% | 0% | 100% | 11 | 94% |
| nominal | fusion_mlp | 6.17 | 1.57 | 26.7 | 124 | 91% | 31% | 31% | 13% | 86% | 53.8 | 9% |
| nominal | fusion_gru | 3.43 | 1.38 | 14 | 55.7 | 90% | 34% | 34% | 8% | 93% | 53.7 | 19% |
| nominal | fusion_transformer | 3.82 | 1.34 | 19.1 | 59.2 | 91% | 34% | 31% | 8% | 93% | 56.8 | 22% |
| nominal | fusion_spiking | 4.82 | 1.98 | 18.5 | 80 | 91% | 26% | 41% | 10% | 93% | 57 | 25% |
| degraded | triad | 2.93 | 1.65 | 8.26 | 33.4 | 84% | 24% | 50% | 12% | – | 58.6 | 16% |
| degraded | quest | 2.91 | 1.63 | 8.26 | 33.4 | 84% | 24% | 50% | 11% | – | 58.6 | 19% |
| degraded | mekf | 0.462 | 0.227 | 0.795 | 16.9 | 95% | 91% | 3% | 0% | 100% | 8 | 97% |
| degraded | fusion_mlp | 6.76 | 1.86 | 31.7 | 116 | 95% | 26% | 41% | 17% | 86% | 55.9 | 31% |
| degraded | fusion_gru | 6.07 | 1.65 | 23.6 | 117 | 93% | 29% | 38% | 10% | 91% | 54.7 | 34% |
| degraded | fusion_transformer | 5.88 | 1.66 | 25.7 | 118 | 95% | 30% | 28% | 11% | 92% | 54.6 | 34% |
| degraded | fusion_spiking | 9.26 | 2.31 | 51.4 | 180 | 95% | 21% | 41% | 13% | 90% | 57.7 | 25% |
| severe | triad | 3.21 | 1.83 | 9.38 | 35 | 84% | 20% | 69% | 15% | – | 59.2 | 12% |
| severe | quest | 3.17 | 1.81 | 9.04 | 35 | 84% | 21% | 69% | 14% | – | 59.2 | 12% |
| severe | mekf | 0.217 | 0.154 | 0.495 | 12.2 | 96% | 96% | 3% | 0% | 100% | 4.2 | 97% |
| severe | fusion_mlp | 13.1 | 2.7 | 82.8 | 180 | 96% | 17% | 47% | 18% | 87% | 59.8 | 22% |
| severe | fusion_gru | 8.85 | 2.5 | 35 | 180 | 88% | 17% | 56% | 10% | 92% | 59.6 | 25% |
| severe | fusion_transformer | 11.9 | 2.65 | 75.8 | 180 | 96% | 17% | 53% | 14% | 90% | 59.8 | 28% |
| severe | fusion_spiking | 12.2 | 2.93 | 75.6 | 180 | 96% | 14% | 53% | 16% | 88% | 60 | 22% |
| held_out | triad | 3.46 | 2 | 10.9 | 34 | 84% | 17% | 81% | 17% | – | 60 | 12% |
| held_out | quest | 3.4 | 1.98 | 10.3 | 34 | 84% | 17% | 78% | 17% | – | 60 | 12% |
| held_out | mekf | 0.159 | 0.119 | 0.402 | 2.41 | 97% | 97% | 3% | 0% | 99% | 2.7 | 97% |
| held_out | fusion_mlp | 14.3 | 3.82 | 87.8 | 180 | 96% | 7% | 78% | 12% | 92% | 59.7 | 6% |
| held_out | fusion_gru | 11.9 | 3.13 | 72.7 | 180 | 86% | 9% | 69% | 9% | 93% | 59.9 | 12% |
| held_out | fusion_transformer | 13.1 | 3.34 | 81.3 | 180 | 97% | 9% | 66% | 12% | 92% | 60 | 16% |
| held_out | fusion_spiking | 14.5 | 3.93 | 91.8 | 180 | 97% | 7% | 72% | 20% | 86% | 60 | 9% |

## Eclipse

Into or out of the shadow at 30 s.

| Level | Method | Mean ° | Median ° | 95% ° | Max ° | Available | Within 1° | Failed | Sure but wrong | Inside 3σ | Under 1° for good after s | Got there |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| nominal | triad | 1.56 | 1.14 | 4.28 | 11.7 | 50% | 22% | 56% | 1% | – | 63.7 | 19% |
| nominal | quest | 1.54 | 1.13 | 4.2 | 11.7 | 50% | 22% | 56% | 1% | – | 42.4 | 19% |
| nominal | mekf | 0.876 | 0.0561 | 4.84 | 16.4 | 95% | 78% | 6% | 0% | 100% | 0.3 | 84% |
| nominal | fusion_mlp | 2.59 | 0.417 | 12 | 56.3 | 96% | 60% | 31% | 12% | 70% | 0.1 | 56% |
| nominal | fusion_gru | 1.09 | 0.154 | 4.89 | 40 | 88% | 65% | 34% | 1% | 95% | 0.1 | 59% |
| nominal | fusion_transformer | 1.81 | 0.252 | 7.16 | 55.2 | 96% | 66% | 22% | 3% | 96% | 0.1 | 62% |
| nominal | fusion_spiking | 7.71 | 0.351 | 49.3 | 180 | 96% | 67% | 28% | 13% | 90% | 0.1 | 59% |
| degraded | triad | 2.3 | 1.7 | 6.01 | 22.1 | 50% | 12% | 72% | 4% | – | 89.5 | 12% |
| degraded | quest | 2.27 | 1.67 | 5.9 | 22.1 | 50% | 13% | 72% | 4% | – | 89.8 | 12% |
| degraded | mekf | 1.34 | 0.141 | 8.15 | 22.7 | 98% | 78% | 9% | 0% | 100% | 0.5 | 84% |
| degraded | fusion_mlp | 4.16 | 0.717 | 23.4 | 57.5 | 99% | 54% | 31% | 19% | 63% | 0.1 | 53% |
| degraded | fusion_gru | 1.38 | 0.261 | 5.95 | 31.3 | 87% | 64% | 34% | 1% | 97% | 0.5 | 59% |
| degraded | fusion_transformer | 1.43 | 0.424 | 7.78 | 19.3 | 99% | 65% | 12% | 2% | 97% | 0.5 | 59% |
| degraded | fusion_spiking | 7.37 | 0.602 | 47.5 | 180 | 99% | 59% | 31% | 16% | 85% | 0.1 | 53% |
| severe | triad | 5.19 | 3.98 | 12.9 | 49.2 | 50% | 1% | 97% | 19% | – | – | 0% |
| severe | quest | 5.11 | 3.91 | 12.7 | 49.2 | 50% | 1% | 100% | 18% | – | – | 0% |
| severe | mekf | 16.1 | 1.75 | 99.6 | 180 | 98% | 39% | 34% | 30% | 61% | 38.3 | 62% |
| severe | fusion_mlp | 8.49 | 1.76 | 30 | 178 | 99% | 42% | 44% | 32% | 57% | 55.1 | 41% |
| severe | fusion_gru | 2.05 | 0.697 | 8.5 | 25.9 | 85% | 47% | 41% | 3% | 95% | 43.7 | 47% |
| severe | fusion_transformer | 3.25 | 1.06 | 13.3 | 54.6 | 99% | 49% | 31% | 8% | 91% | 65.1 | 47% |
| severe | fusion_spiking | 9.03 | 1.63 | 54.1 | 180 | 99% | 42% | 53% | 20% | 69% | 75.5 | 44% |
| held_out | triad | 7.01 | 2.64 | 11.1 | 180 | 61% | 2% | 100% | 11% | – | 89.4 | 6% |
| held_out | quest | 6.88 | 2.62 | 10.5 | 180 | 61% | 2% | 100% | 11% | – | 89.4 | 6% |
| held_out | mekf | 3.83 | 1.02 | 14.8 | 55 | 88% | 44% | 44% | 14% | 76% | 31.9 | 41% |
| held_out | fusion_mlp | 14.2 | 2.25 | 76.2 | 180 | 99% | 41% | 94% | 33% | 58% | 86.7 | 41% |
| held_out | fusion_gru | 5.37 | 0.678 | 10.9 | 179 | 87% | 46% | 84% | 5% | 90% | 88.4 | 50% |
| held_out | fusion_transformer | 11.9 | 2.56 | 65.3 | 165 | 99% | 26% | 66% | 24% | 70% | 88.1 | 25% |
| held_out | fusion_spiking | 10 | 1.4 | 73.6 | 180 | 99% | 46% | 81% | 17% | 79% | 89.3 | 53% |

## Sensor failure

Sensors fail for good at 25 s.

| Level | Method | Mean ° | Median ° | 95% ° | Max ° | Available | Within 1° | Failed | Sure but wrong | Inside 3σ | Under 1° for good after s | Got there |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| nominal | triad | 2.64 | 1.25 | 7.92 | 24.8 | 82% | 36% | 47% | 11% | – | 0 | 25% |
| nominal | quest | 2.59 | 1.2 | 7.92 | 24.8 | 82% | 37% | 47% | 11% | – | 31.1 | 28% |
| nominal | mekf | 1.49 | 0.16 | 10.9 | 20.7 | 91% | 67% | 16% | 0% | 100% | 0 | 69% |
| nominal | fusion_mlp | 2.4 | 1.08 | 9.12 | 27.4 | 91% | 44% | 28% | 9% | 66% | 0 | 31% |
| nominal | fusion_gru | 1.77 | 0.631 | 6.61 | 28 | 89% | 56% | 22% | 5% | 94% | 0 | 44% |
| nominal | fusion_transformer | 2.1 | 0.702 | 7.26 | 23.1 | 91% | 58% | 22% | 6% | 95% | 0 | 47% |
| nominal | fusion_spiking | 2.56 | 0.942 | 7.86 | 29.1 | 91% | 48% | 25% | 9% | 90% | 33.2 | 38% |
| degraded | triad | 3.01 | 1.88 | 8.14 | 24.8 | 82% | 25% | 50% | 12% | – | 34.9 | 9% |
| degraded | quest | 2.96 | 1.77 | 8.14 | 24.8 | 82% | 25% | 50% | 12% | – | 34.9 | 12% |
| degraded | mekf | 1.5 | 0.177 | 10.9 | 20.7 | 91% | 66% | 16% | 0% | 100% | 0 | 66% |
| degraded | fusion_mlp | 2.87 | 1.56 | 9.44 | 27.4 | 91% | 31% | 28% | 11% | 65% | 26.3 | 9% |
| degraded | fusion_gru | 2.11 | 0.921 | 6.77 | 28 | 89% | 46% | 25% | 6% | 93% | 0 | 31% |
| degraded | fusion_transformer | 2.44 | 0.959 | 8.55 | 23.1 | 91% | 47% | 22% | 6% | 95% | 0 | 31% |
| degraded | fusion_spiking | 2.84 | 1.15 | 8.16 | 29.1 | 91% | 41% | 25% | 9% | 92% | 34.6 | 28% |
| severe | triad | 3.38 | 2.14 | 10.2 | 24.8 | 81% | 21% | 62% | 16% | – | 34.9 | 9% |
| severe | quest | 3.36 | 2.09 | 10.2 | 24.8 | 81% | 22% | 62% | 16% | – | 34.9 | 9% |
| severe | mekf | 1.93 | 0.822 | 9.58 | 20.7 | 93% | 50% | 16% | 1% | 96% | 0 | 22% |
| severe | fusion_mlp | 3.43 | 1.81 | 11 | 67.5 | 93% | 28% | 41% | 10% | 80% | 29.9 | 9% |
| severe | fusion_gru | 2.63 | 1.51 | 7.67 | 17.2 | 82% | 32% | 56% | 5% | 93% | 34.3 | 12% |
| severe | fusion_transformer | 3.02 | 1.48 | 8.91 | 28.3 | 93% | 37% | 34% | 5% | 95% | 19.5 | 19% |
| severe | fusion_spiking | 3.22 | 1.6 | 9.77 | 27.5 | 93% | 33% | 38% | 5% | 97% | 24.3 | 9% |
| held_out | triad | 11.8 | 5.84 | 34.7 | 122 | 82% | 15% | 97% | 45% | – | 31.1 | 3% |
| held_out | quest | 11.6 | 5.78 | 34.5 | 122 | 82% | 15% | 97% | 44% | – | – | 0% |
| held_out | mekf | 1.46 | 0.162 | 9.71 | 20.7 | 91% | 64% | 16% | 0% | 100% | 0 | 66% |
| held_out | fusion_mlp | 10.5 | 5.09 | 36.9 | 100 | 91% | 21% | 88% | 40% | 46% | – | 0% |
| held_out | fusion_gru | 10.4 | 4.59 | 37.9 | 90.8 | 91% | 28% | 94% | 38% | 59% | – | 0% |
| held_out | fusion_transformer | 10.5 | 4.6 | 37.3 | 94.1 | 91% | 29% | 94% | 40% | 59% | – | 0% |
| held_out | fusion_spiking | 10.2 | 5.42 | 35.5 | 82.6 | 91% | 24% | 97% | 43% | 52% | – | 0% |

## Fault recovery

Sensors fail from 25 s to 45 s.

| Level | Method | Mean ° | Median ° | 95% ° | Max ° | Available | Within 1° | Failed | Sure but wrong | Inside 3σ | Under 1° for good after s | Got there |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| nominal | triad | 2.84 | 1.68 | 7.94 | 24.8 | 82% | 29% | 41% | 12% | – | 11.1 | 25% |
| nominal | quest | 2.79 | 1.57 | 7.94 | 24.8 | 82% | 30% | 41% | 12% | – | 11.1 | 25% |
| nominal | mekf | 1.41 | 0.174 | 10.4 | 20.7 | 92% | 67% | 12% | 0% | 100% | 0 | 69% |
| nominal | fusion_mlp | 3.41 | 1.23 | 16.3 | 49.6 | 92% | 41% | 28% | 15% | 62% | 0.1 | 41% |
| nominal | fusion_gru | 1.89 | 0.681 | 6.82 | 27.2 | 90% | 53% | 22% | 6% | 92% | 0.1 | 47% |
| nominal | fusion_transformer | 2.24 | 0.783 | 9.23 | 22.6 | 92% | 54% | 22% | 6% | 95% | 0 | 56% |
| nominal | fusion_spiking | 2.66 | 0.955 | 10.1 | 29.5 | 92% | 47% | 22% | 10% | 88% | 0.1 | 44% |
| degraded | triad | 2.66 | 1.35 | 7.77 | 24.8 | 82% | 34% | 41% | 12% | – | 11.1 | 25% |
| degraded | quest | 2.61 | 1.28 | 7.77 | 24.8 | 82% | 35% | 41% | 11% | – | 11.1 | 25% |
| degraded | mekf | 1.48 | 0.329 | 10.4 | 20.7 | 92% | 67% | 12% | 0% | 89% | 0 | 69% |
| degraded | fusion_mlp | 2.59 | 1.01 | 9.52 | 42.3 | 92% | 45% | 25% | 9% | 65% | 0 | 41% |
| degraded | fusion_gru | 1.6 | 0.715 | 6.6 | 24.7 | 90% | 57% | 19% | 5% | 84% | 0 | 50% |
| degraded | fusion_transformer | 1.93 | 0.709 | 7.3 | 22.5 | 92% | 59% | 19% | 6% | 86% | 0 | 56% |
| degraded | fusion_spiking | 2.36 | 0.94 | 7.88 | 29.1 | 92% | 52% | 19% | 8% | 83% | 0.1 | 47% |
| severe | triad | 2.67 | 1.45 | 7.69 | 24.8 | 58% | 23% | 41% | 8% | – | 11.1 | 25% |
| severe | quest | 2.62 | 1.36 | 7.69 | 24.8 | 58% | 23% | 41% | 8% | – | 11.1 | 25% |
| severe | mekf | 1.91 | 0.666 | 11 | 20.7 | 92% | 54% | 16% | 0% | 100% | 0 | 59% |
| severe | fusion_mlp | 10.5 | 1.94 | 53.1 | 180 | 93% | 32% | 34% | 25% | 55% | 0.1 | 41% |
| severe | fusion_gru | 2.33 | 0.922 | 8.22 | 62 | 84% | 43% | 22% | 5% | 94% | 0.16 | 47% |
| severe | fusion_transformer | 7.34 | 1.15 | 33.3 | 180 | 93% | 44% | 19% | 12% | 91% | 0.64 | 59% |
| severe | fusion_spiking | 13.6 | 1.39 | 92.2 | 180 | 93% | 40% | 25% | 21% | 82% | 0.2 | 44% |
| held_out | triad | 5.08 | 2.55 | 20.1 | 33.9 | 82% | 19% | 41% | 25% | – | 11.1 | 25% |
| held_out | quest | 5.04 | 2.43 | 20.1 | 33.9 | 82% | 20% | 41% | 25% | – | 11.1 | 25% |
| held_out | mekf | 2.99 | 1.09 | 15.5 | 40.3 | 92% | 45% | 28% | 5% | 89% | 0.12 | 44% |
| held_out | fusion_mlp | 6.23 | 2.89 | 23.8 | 80.7 | 92% | 29% | 28% | 29% | 53% | 0.1 | 41% |
| held_out | fusion_gru | 4.42 | 1.87 | 18.3 | 34.1 | 89% | 36% | 28% | 20% | 75% | 1.76 | 50% |
| held_out | fusion_transformer | 4.58 | 1.71 | 19.4 | 33.9 | 92% | 37% | 22% | 22% | 76% | 11 | 53% |
| held_out | fusion_spiking | 4.53 | 1.72 | 18.6 | 34 | 92% | 35% | 25% | 21% | 76% | 0.1 | 44% |

## Detumble

Stop a tumble of 2, 4, 6 and 8 deg/s with coils.

| Level | Method | Mean °/s | Median °/s | 95% °/s | Max °/s | Settling s | Largest after arriving °/s | Energy J | Not settled |
|---|---|---|---|---|---|---|---|---|---|
| nominal | bdot | 0.393 | 0.288 | 0.954 | 1.02 | 871 | 0.501 | 356 | 31% |
| degraded | bdot | 0.784 | 0.475 | 1.98 | 1.99 | 1,178 | 0.5 | 396 | 50% |
| severe | bdot | 1.23 | 0.72 | 2.95 | 3 | 1,341 | 0.5 | 449 | 75% |
| held_out | bdot | 1.7 | 1.08 | 3.83 | 3.96 | 1,260 | 0.522 | 515 | 88% |

## Sun pointing

Turn body +z to the sun and hold.

| Level | Method | Mean ° | Median ° | 95% ° | Max ° | Settling s | Largest after arriving ° | Energy J | Not settled |
|---|---|---|---|---|---|---|---|---|---|
| nominal | pointing+mekf | 0.186 | 0.154 | 0.375 | 0.467 | 81.4 | 2 | 68.5 | 0% |
| nominal | pointing+fusion_gru | 0.396 | 0.363 | 0.806 | 0.93 | 118 | 7.64 | 75.4 | 0% |
| degraded | pointing+mekf | 0.218 | 0.205 | 0.385 | 0.432 | 80 | 2 | 68.8 | 0% |
| degraded | pointing+fusion_gru | 0.684 | 0.423 | 1.98 | 6.64 | 119 | 7.58 | 76.3 | 6% |
| severe | pointing+mekf | 0.357 | 0.315 | 0.781 | 1.29 | 77.9 | 2 | 71.2 | 0% |
| severe | pointing+fusion_gru | 1.4 | 0.952 | 4.02 | 6.35 | 154 | 5.85 | 76.6 | 31% |
| held_out | pointing+mekf | 6.97 | 5.29 | 22.6 | 34.1 | 293 | 7.77 | 76.4 | 88% |
| held_out | pointing+fusion_gru | 6 | 5.32 | 14.1 | 15.9 | 285 | 8.48 | 98.6 | 69% |

## Nadir pointing

Turn body +z to the earth and hold.

| Level | Method | Mean ° | Median ° | 95% ° | Max ° | Settling s | Largest after arriving ° | Energy J | Not settled |
|---|---|---|---|---|---|---|---|---|---|
| nominal | pointing+mekf | 0.216 | 0.153 | 0.641 | 0.767 | 123 | 2 | 71.2 | 0% |
| nominal | pointing+fusion_gru | 0.346 | 0.272 | 0.846 | 1.34 | 130 | 9.65 | 81.4 | 0% |
| degraded | pointing+mekf | 0.242 | 0.192 | 0.708 | 0.746 | 125 | 2 | 71.6 | 0% |
| degraded | pointing+fusion_gru | 0.724 | 0.286 | 3.83 | 6.9 | 129 | 6.95 | 82.2 | 6% |
| severe | pointing+mekf | 0.538 | 0.47 | 1.36 | 1.81 | 139 | 2 | 74.4 | 0% |
| severe | pointing+fusion_gru | 1.08 | 0.403 | 5.48 | 6.14 | 134 | 6.05 | 82.9 | 12% |
| held_out | pointing+mekf | 8.75 | 6.28 | 28.2 | 31.5 | – | 9.62 | 78.5 | 100% |
| held_out | pointing+fusion_gru | 6.98 | 3.79 | 37.9 | 41.7 | 290 | 11.4 | 90.2 | 81% |

## Inertial pointing

Reach a random attitude and hold.

| Level | Method | Mean ° | Median ° | 95% ° | Max ° | Settling s | Largest after arriving ° | Energy J | Not settled |
|---|---|---|---|---|---|---|---|---|---|
| nominal | pointing+mekf | 1.45 | 0.794 | 5.31 | 8.61 | 205 | 2 | 67.7 | 19% |
| nominal | pointing+fusion_gru | 7.52 | 3.05 | 36.1 | 53.4 | 193 | 9.54 | 75.6 | 62% |
| degraded | pointing+mekf | 1.69 | 1.06 | 5.19 | 8.42 | 207 | 2.36 | 67.6 | 19% |
| degraded | pointing+fusion_gru | 3.97 | 3.11 | 11.2 | 11.9 | 227 | 4.66 | 72.1 | 56% |
| severe | pointing+mekf | 7.81 | 1.55 | 85.1 | 88.5 | 202 | 2 | 69.3 | 44% |
| severe | pointing+fusion_gru | 5 | 4.41 | 13.8 | 17.2 | 153 | 6.39 | 74 | 75% |
| held_out | pointing+mekf | 24 | 9.42 | 69 | 79.9 | 299 | 9.12 | 71.1 | 94% |
| held_out | pointing+fusion_gru | 27.3 | 7.57 | 133 | 153 | 276 | 5.88 | 96.7 | 81% |

## Maneuver

Hold, then turn 60 deg at 200 s.

| Level | Method | Mean ° | Median ° | 95% ° | Max ° | Settling s | Largest after arriving ° | Energy J | Not settled |
|---|---|---|---|---|---|---|---|---|---|
| nominal | pointing+mekf | 1.49 | 1.34 | 3.32 | 3.49 | 94.3 | 2 | 38.2 | 19% |
| nominal | pointing+fusion_gru | 23.2 | 3.28 | 115 | 138 | 122 | 4.67 | 40.6 | 69% |
| degraded | pointing+mekf | 1.56 | 1.41 | 3.46 | 4.23 | 92.1 | 2 | 38.2 | 25% |
| degraded | pointing+fusion_gru | 16.2 | 2.85 | 109 | 129 | 129 | 4.21 | 42.7 | 62% |
| severe | pointing+mekf | 8.43 | 1.84 | 90.7 | 92.1 | 87 | 2 | 38.2 | 50% |
| severe | pointing+fusion_gru | 14.7 | 4.06 | 93.4 | 94 | 106 | 4.86 | 42.5 | 81% |
| held_out | pointing+mekf | 21.8 | 17.3 | 70.9 | 71.5 | – | 9.17 | 39.8 | 100% |
| held_out | pointing+fusion_gru | 43 | 19.6 | 147 | 180 | 124 | 2.15 | 56.8 | 88% |

## Generalization

How many times larger the 95% error is than at the nominal level. Held-out conditions were never trained on.

| Task | Method | degraded | severe | held out |
|---|---|---|---|---|
| lost in space | catalog | 1.38 | 2.22 | 1.69 |
| lost in space | cnn | 2.33 | 24.6 | 1.45 |
| tracking | triad | 1.44 | 2.27 | 4.48 |
| tracking | quest | 1.43 | 2.2 | 4.48 |
| tracking | mekf | 0.885 | 7.28 | 1.2 |
| tracking | fusion_mlp | 1.97 | 3.08 | 15.1 |
| tracking | fusion_gru | 0.939 | 1.16 | 6.6 |
| tracking | fusion_transformer | 1.03 | 1 | 14.4 |
| tracking | fusion_spiking | 1.02 | 1.22 | 14.1 |
| tumbling | triad | 0.956 | 1.08 | 1.26 |
| tumbling | quest | 0.956 | 1.05 | 1.19 |
| tumbling | mekf | 0.141 | 0.088 | 0.0714 |
| tumbling | fusion_mlp | 1.19 | 3.1 | 3.28 |
| tumbling | fusion_gru | 1.69 | 2.5 | 5.2 |
| tumbling | fusion_transformer | 1.34 | 3.97 | 4.26 |
| tumbling | fusion_spiking | 2.77 | 4.08 | 4.95 |
| eclipse | triad | 1.4 | 3.02 | 2.59 |
| eclipse | quest | 1.41 | 3.04 | 2.51 |
| eclipse | mekf | 1.68 | 20.6 | 3.07 |
| eclipse | fusion_mlp | 1.95 | 2.5 | 6.35 |
| eclipse | fusion_gru | 1.22 | 1.74 | 2.23 |
| eclipse | fusion_transformer | 1.09 | 1.86 | 9.12 |
| eclipse | fusion_spiking | 0.963 | 1.1 | 1.49 |
| sensor failure | triad | 1.03 | 1.28 | 4.38 |
| sensor failure | quest | 1.03 | 1.29 | 4.36 |
| sensor failure | mekf | 1 | 0.88 | 0.891 |
| sensor failure | fusion_mlp | 1.04 | 1.2 | 4.05 |
| sensor failure | fusion_gru | 1.02 | 1.16 | 5.73 |
| sensor failure | fusion_transformer | 1.18 | 1.23 | 5.13 |
| sensor failure | fusion_spiking | 1.04 | 1.24 | 4.52 |
| fault recovery | triad | 0.979 | 0.968 | 2.53 |
| fault recovery | quest | 0.979 | 0.969 | 2.53 |
| fault recovery | mekf | 1 | 1.05 | 1.49 |
| fault recovery | fusion_mlp | 0.583 | 3.26 | 1.46 |
| fault recovery | fusion_gru | 0.968 | 1.21 | 2.68 |
| fault recovery | fusion_transformer | 0.79 | 3.61 | 2.1 |
| fault recovery | fusion_spiking | 0.781 | 9.13 | 1.84 |
| detumble | bdot | 2.07 | 3.1 | 4.02 |
| sun pointing | pointing+mekf | 1.03 | 2.08 | 60.3 |
| sun pointing | pointing+fusion_gru | 2.46 | 4.99 | 17.5 |
| nadir pointing | pointing+mekf | 1.11 | 2.12 | 44 |
| nadir pointing | pointing+fusion_gru | 4.53 | 6.48 | 44.8 |
| inertial pointing | pointing+mekf | 0.978 | 16 | 13 |
| inertial pointing | pointing+fusion_gru | 0.31 | 0.381 | 3.7 |
| maneuver | pointing+mekf | 1.04 | 27.3 | 21.3 |
| maneuver | pointing+fusion_gru | 0.951 | 0.812 | 1.27 |

## Cost

One spacecraft or image at a time on one CPU core, and batches on the GPU. GPU energy is for the whole card with its idle draw taken off, so another program using the card adds noise.

| Method | Latency ms | Updates/s | Parameters | Storage kB | Memory kB | GPU batch | GPU ms | GPU µJ each | Spike rate |
|---|---|---|---|---|---|---|---|---|---|
| triad | 0.58 | 1,725 | 0 | 0 | 6.28 | – | – | – | – |
| quest | 1.02 | 983 | 0 | 0 | 6.28 | – | – | – | – |
| mekf | 0.927 | 1,078 | 0 | 0 | 35.2 | – | – | – | – |
| fusion_mlp | 1.63 | 613 | 15,757 | 63 | 0.044 | 1,024 | 2.26 | 82.9 | – |
| fusion_gru | 1.71 | 586 | 62,317 | 249 | 0.428 | 1,024 | 2.07 | 54.4 | – |
| fusion_transformer | 1.5 | 666 | 159,085 | 636 | 24.7 | 1,024 | 3.02 | 143 | – |
| fusion_spiking | 1.79 | 559 | 25,261 | 101 | 1.58 | 1,024 | 2.56 | 109 | 49% |
| catalog | 47.2 | 21.2 | 0 | 28,623 | – | 16 | 18.7 | 59,283 | – |
| cnn | 22.1 | 45.3 | 14,083,820 | 56,335 | – | 16 | 1.96 | 17,052 | – |
