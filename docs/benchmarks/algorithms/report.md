# Benchmark results

Made by `cubesat-adcs bench` in 1186 s. Each estimator case flies 32 spacecraft, control cases half as many. Seeds start at 900000. Errors count only while the method calls itself valid, so read them together with *available*.

*Under 1° for good* counts from the moment the sensors fail or recover, or from the start where none do. *Largest after arriving* counts from when the error first drops below 2° (0.5°/s for detumble), so a value equal to that limit means no overshoot.

## Lost in space

One image, no prior knowledge.

| Level | Method | Mean ° | Median ° | 95% ° | Max ° | Available | Within 1° | Failed | Sure but wrong |
|---|---|---|---|---|---|---|---|---|---|
| nominal | catalog | 0.00643 | 0.00616 | 0.0107 | 0.0155 | 72% | 72% | 28% | 0% |
| nominal | catalog_loose | 0.00652 | 0.00605 | 0.0102 | 0.0228 | 73% | 73% | 27% | 0% |
| nominal | star_spiking | 0.00659 | 0.00625 | 0.0117 | 0.0272 | 72% | 72% | 28% | 0% |
| nominal | cnn | 59.9 | 20.9 | 138 | 151 | 1% | 0% | 100% | 1% |
| nominal | star_snn | 17.1 | 12.2 | 21.5 | 22 | 1% | 0% | 100% | 1% |
| degraded | catalog | 0.021 | 0.019 | 0.0379 | 0.174 | 59% | 59% | 41% | 0% |
| degraded | catalog_loose | 0.0211 | 0.0189 | 0.0385 | 0.193 | 70% | 70% | 30% | 0% |
| degraded | star_spiking | 0.0193 | 0.0184 | 0.0307 | 0.125 | 72% | 72% | 28% | 0% |
| degraded | cnn | 130 | 130 | 130 | 130 | 0% | 0% | 100% | 0% |
| degraded | star_snn | – | – | – | – | 0% | 0% | 100% | 0% |
| severe | catalog | 5.51 | 0.0563 | 5.68 | 109 | 8% | 7% | 93% | 0% |
| severe | catalog_loose | 12.8 | 0.0642 | 109 | 118 | 15% | 13% | 87% | 2% |
| severe | star_spiking | 0.0645 | 0.0648 | 0.102 | 0.136 | 67% | 67% | 33% | 0% |
| severe | cnn | – | – | – | – | 0% | 0% | 100% | 0% |
| severe | star_snn | – | – | – | – | 0% | 0% | 100% | 0% |
| held_out | catalog | 0.0187 | 0.0179 | 0.0346 | 0.0645 | 48% | 48% | 52% | 0% |
| held_out | catalog_loose | 1.32 | 0.0179 | 0.0316 | 114 | 61% | 60% | 40% | 1% |
| held_out | star_spiking | 0.0178 | 0.0174 | 0.0288 | 0.069 | 69% | 69% | 31% | 0% |
| held_out | cnn | 95.1 | 42.9 | 142 | 147 | 1% | 0% | 100% | 1% |
| held_out | star_snn | – | – | – | – | 0% | 0% | 100% | 0% |

## Tracking

Slow turn, attitude at every step.

| Level | Method | Mean ° | Median ° | 95% ° | Max ° | Available | Within 1° | Failed | Sure but wrong | Inside 3σ | Under 1° for good after s | Got there |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| nominal | triad | 2.64 | 1.25 | 7.92 | 24.8 | 82% | 36% | 47% | 11% | – | 0 | 25% |
| nominal | quest | 2.59 | 1.2 | 7.92 | 24.8 | 82% | 37% | 47% | 11% | – | 56.1 | 28% |
| nominal | mekf | 1.48 | 0.157 | 10.9 | 20.7 | 91% | 67% | 16% | 0% | 100% | 0.1 | 69% |
| nominal | fusion_mlp | 1.03 | 0.343 | 5.25 | 6.74 | 91% | 69% | 12% | 5% | 87% | 0.1 | 62% |
| nominal | fusion_gru | 1.42 | 0.432 | 6.88 | 20.4 | 91% | 63% | 19% | 8% | 91% | 0.1 | 53% |
| nominal | fusion_transformer | 1.44 | 0.439 | 6.09 | 23.5 | 91% | 64% | 16% | 7% | 95% | 0.1 | 59% |
| nominal | fusion_spiking | 1.1 | 0.472 | 4.92 | 7.5 | 91% | 66% | 16% | 4% | 94% | 0.1 | 59% |
| degraded | triad | 3.47 | 2.03 | 11.4 | 59.5 | 82% | 17% | 78% | 16% | – | 59.9 | 9% |
| degraded | quest | 3.4 | 1.98 | 11.3 | 59.5 | 82% | 17% | 78% | 16% | – | 59.9 | 9% |
| degraded | mekf | 1.66 | 0.286 | 9.64 | 20.5 | 94% | 61% | 16% | 0% | 100% | 0.3 | 59% |
| degraded | fusion_mlp | 1.11 | 0.463 | 5.93 | 6.83 | 94% | 69% | 16% | 8% | 85% | 0.1 | 62% |
| degraded | fusion_gru | 1.43 | 0.48 | 6.61 | 19.2 | 94% | 63% | 19% | 8% | 89% | 0.16 | 50% |
| degraded | fusion_transformer | 1.52 | 0.573 | 6.61 | 20.3 | 94% | 60% | 16% | 8% | 95% | 0.1 | 47% |
| degraded | fusion_spiking | 1.24 | 0.567 | 4.99 | 8.51 | 94% | 59% | 19% | 2% | 95% | 0.1 | 50% |
| severe | triad | 6.83 | 4.68 | 18 | 180 | 82% | 2% | 97% | 38% | – | – | 0% |
| severe | quest | 6.69 | 4.61 | 17.4 | 180 | 82% | 2% | 97% | 38% | – | – | 0% |
| severe | mekf | 12.8 | 3.15 | 79.3 | 128 | 94% | 23% | 47% | 28% | 60% | 24.2 | 28% |
| severe | fusion_mlp | 3.23 | 1.42 | 12.4 | 25.8 | 94% | 42% | 41% | 19% | 55% | 1.5 | 28% |
| severe | fusion_gru | 2.89 | 1.47 | 10.7 | 27.7 | 94% | 39% | 34% | 17% | 63% | 11.5 | 44% |
| severe | fusion_transformer | 2.43 | 1.23 | 8.75 | 22.2 | 94% | 41% | 22% | 10% | 86% | 44.4 | 28% |
| severe | fusion_spiking | 2.41 | 1.3 | 7.81 | 18.3 | 94% | 41% | 28% | 10% | 89% | 41.6 | 38% |
| held_out | triad | 10.4 | 3.83 | 35.5 | 180 | 66% | 1% | 100% | 26% | – | – | 0% |
| held_out | quest | 10.4 | 3.8 | 35.5 | 180 | 66% | 1% | 100% | 25% | – | – | 0% |
| held_out | mekf | 4.85 | 1.98 | 13.1 | 130 | 80% | 30% | 56% | 12% | 78% | 28.3 | 22% |
| held_out | fusion_mlp | 13.1 | 2.7 | 142 | 180 | 88% | 30% | 69% | 21% | 62% | 55.3 | 25% |
| held_out | fusion_gru | 13.3 | 2.23 | 148 | 179 | 88% | 31% | 69% | 20% | 72% | 55.5 | 28% |
| held_out | fusion_transformer | 9.19 | 3.28 | 36.7 | 160 | 88% | 21% | 78% | 31% | 65% | 55.5 | 19% |
| held_out | fusion_spiking | 13.3 | 2.35 | 119 | 180 | 88% | 31% | 72% | 22% | 61% | 54.5 | 28% |

## Tumbling

Turning at 5, 10, 20 and 30 deg/s.

| Level | Method | Mean ° | Median ° | 95% ° | Max ° | Available | Within 1° | Failed | Sure but wrong | Inside 3σ | Under 1° for good after s | Got there |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| nominal | triad | 2.76 | 1.51 | 8.64 | 28.4 | 86% | 29% | 34% | 13% | – | 58.2 | 12% |
| nominal | quest | 2.74 | 1.48 | 8.65 | 28.4 | 86% | 29% | 34% | 13% | – | 59.9 | 16% |
| nominal | mekf | 0.963 | 0.291 | 5.63 | 16.5 | 91% | 78% | 6% | 0% | 100% | 11 | 94% |
| nominal | fusion_mlp | 1.92 | 1.15 | 5.55 | 15.4 | 91% | 39% | 12% | 6% | 90% | 41 | 34% |
| nominal | fusion_gru | 3.05 | 1.58 | 9.29 | 38.4 | 91% | 35% | 28% | 15% | 78% | 34.8 | 22% |
| nominal | fusion_transformer | 2.46 | 1.3 | 8.77 | 18.8 | 91% | 36% | 28% | 10% | 90% | 34.5 | 19% |
| nominal | fusion_spiking | 2.09 | 1.1 | 6.2 | 20.6 | 91% | 42% | 19% | 6% | 91% | 57.6 | 22% |
| degraded | triad | 2.93 | 1.65 | 8.26 | 33.4 | 84% | 24% | 50% | 12% | – | 58.6 | 16% |
| degraded | quest | 2.91 | 1.63 | 8.26 | 33.4 | 84% | 24% | 50% | 11% | – | 58.6 | 19% |
| degraded | mekf | 0.462 | 0.227 | 0.795 | 16.9 | 95% | 91% | 3% | 0% | 100% | 8 | 97% |
| degraded | fusion_mlp | 1.56 | 1.08 | 4.63 | 15.4 | 95% | 43% | 9% | 3% | 93% | 47.6 | 53% |
| degraded | fusion_gru | 2.49 | 1.58 | 7.32 | 36.9 | 95% | 31% | 16% | 9% | 84% | 43.7 | 31% |
| degraded | fusion_transformer | 2.16 | 1.44 | 6.94 | 18.1 | 95% | 35% | 16% | 9% | 92% | 48.6 | 41% |
| degraded | fusion_spiking | 2.71 | 1.3 | 9.44 | 35.7 | 95% | 37% | 28% | 12% | 88% | 51.4 | 41% |
| severe | triad | 3.21 | 1.83 | 9.38 | 35 | 84% | 20% | 69% | 15% | – | 59.2 | 12% |
| severe | quest | 3.17 | 1.81 | 9.04 | 35 | 84% | 21% | 69% | 14% | – | 59.2 | 12% |
| severe | mekf | 0.217 | 0.154 | 0.495 | 12.2 | 96% | 96% | 3% | 0% | 100% | 4.2 | 97% |
| severe | fusion_mlp | 1.25 | 0.938 | 3.05 | 12.6 | 96% | 52% | 6% | 1% | 97% | 53.8 | 59% |
| severe | fusion_gru | 1.77 | 1.26 | 5.01 | 18.9 | 96% | 37% | 12% | 4% | 94% | 55 | 38% |
| severe | fusion_transformer | 1.61 | 1.2 | 4.62 | 13.7 | 96% | 40% | 9% | 3% | 96% | 55.2 | 53% |
| severe | fusion_spiking | 2.12 | 1.36 | 6.5 | 24.6 | 96% | 35% | 12% | 7% | 91% | 57.4 | 47% |
| held_out | triad | 3.46 | 2 | 10.9 | 34 | 84% | 17% | 81% | 17% | – | 60 | 12% |
| held_out | quest | 3.4 | 1.98 | 10.3 | 34 | 84% | 17% | 78% | 17% | – | 60 | 12% |
| held_out | mekf | 0.159 | 0.119 | 0.402 | 2.41 | 97% | 97% | 3% | 0% | 99% | 2.7 | 97% |
| held_out | fusion_mlp | 1.12 | 0.912 | 2.5 | 10.7 | 97% | 54% | 3% | 1% | 99% | 56.2 | 50% |
| held_out | fusion_gru | 1.56 | 1.08 | 4.12 | 20.6 | 97% | 45% | 9% | 3% | 96% | 56 | 44% |
| held_out | fusion_transformer | 1.34 | 1.06 | 3.45 | 10.4 | 97% | 45% | 6% | 1% | 98% | 56.4 | 44% |
| held_out | fusion_spiking | 1.7 | 1.26 | 4.88 | 11.3 | 97% | 38% | 16% | 3% | 94% | 56.7 | 38% |

## Eclipse

Into or out of the shadow at 30 s.

| Level | Method | Mean ° | Median ° | 95% ° | Max ° | Available | Within 1° | Failed | Sure but wrong | Inside 3σ | Under 1° for good after s | Got there |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| nominal | triad | 1.56 | 1.14 | 4.28 | 11.7 | 50% | 22% | 56% | 1% | – | 63.7 | 19% |
| nominal | quest | 1.54 | 1.13 | 4.2 | 11.7 | 50% | 22% | 56% | 1% | – | 42.4 | 19% |
| nominal | mekf | 0.876 | 0.0561 | 4.84 | 16.4 | 95% | 78% | 6% | 0% | 100% | 0.3 | 84% |
| nominal | fusion_mlp | 0.879 | 0.2 | 4.18 | 7.25 | 96% | 71% | 12% | 3% | 82% | 0.1 | 66% |
| nominal | fusion_gru | 0.986 | 0.19 | 3.6 | 27.2 | 96% | 73% | 9% | 3% | 93% | 0.1 | 69% |
| nominal | fusion_transformer | 0.787 | 0.247 | 2.61 | 10.7 | 96% | 69% | 3% | 2% | 97% | 0.1 | 62% |
| nominal | fusion_spiking | 1.82 | 0.193 | 9.27 | 59.5 | 96% | 71% | 9% | 6% | 93% | 0.1 | 66% |
| degraded | triad | 2.3 | 1.7 | 6.01 | 22.1 | 50% | 12% | 72% | 4% | – | 89.5 | 12% |
| degraded | quest | 2.27 | 1.67 | 5.9 | 22.1 | 50% | 13% | 72% | 4% | – | 89.8 | 12% |
| degraded | mekf | 1.34 | 0.141 | 8.15 | 22.7 | 98% | 78% | 9% | 0% | 100% | 0.5 | 84% |
| degraded | fusion_mlp | 0.95 | 0.312 | 4.33 | 7.48 | 99% | 75% | 12% | 4% | 79% | 0.1 | 66% |
| degraded | fusion_gru | 1.31 | 0.346 | 4.92 | 33.5 | 99% | 68% | 16% | 5% | 87% | 0.5 | 66% |
| degraded | fusion_transformer | 1.31 | 0.415 | 6.09 | 12.2 | 99% | 63% | 19% | 7% | 94% | 0.5 | 59% |
| degraded | fusion_spiking | 1.97 | 0.374 | 9.54 | 39.8 | 99% | 66% | 25% | 11% | 89% | 0.5 | 59% |
| severe | triad | 5.19 | 3.98 | 12.9 | 49.2 | 50% | 1% | 97% | 19% | – | – | 0% |
| severe | quest | 5.11 | 3.91 | 12.7 | 49.2 | 50% | 1% | 100% | 18% | – | – | 0% |
| severe | mekf | 16.1 | 1.75 | 99.6 | 180 | 98% | 39% | 34% | 30% | 61% | 38.3 | 62% |
| severe | fusion_mlp | 4.87 | 1.27 | 22.7 | 52.9 | 99% | 47% | 38% | 27% | 38% | 10.9 | 50% |
| severe | fusion_gru | 3.69 | 0.904 | 19.3 | 62.4 | 99% | 51% | 25% | 15% | 60% | 10.9 | 50% |
| severe | fusion_transformer | 3.88 | 0.975 | 19.6 | 44 | 99% | 50% | 28% | 19% | 77% | 43.7 | 50% |
| severe | fusion_spiking | 2.67 | 1 | 9.96 | 49.4 | 99% | 49% | 31% | 10% | 85% | 10.9 | 50% |
| held_out | triad | 7.01 | 2.64 | 11.1 | 180 | 61% | 2% | 100% | 11% | – | 89.4 | 6% |
| held_out | quest | 6.88 | 2.62 | 10.5 | 180 | 61% | 2% | 100% | 11% | – | 89.4 | 6% |
| held_out | mekf | 3.83 | 1.02 | 14.8 | 55 | 88% | 44% | 44% | 14% | 76% | 31.9 | 41% |
| held_out | fusion_mlp | 5.71 | 1.67 | 10.9 | 180 | 99% | 45% | 69% | 17% | 71% | 86.7 | 44% |
| held_out | fusion_gru | 5.59 | 1.37 | 14.6 | 179 | 99% | 46% | 66% | 14% | 76% | 86.7 | 47% |
| held_out | fusion_transformer | 8.59 | 2.22 | 42.2 | 160 | 99% | 32% | 69% | 30% | 63% | 86.3 | 28% |
| held_out | fusion_spiking | 7.34 | 1.4 | 36.2 | 180 | 99% | 46% | 72% | 19% | 60% | 88.5 | 47% |

## Sensor failure

Sensors fail for good at 25 s.

| Level | Method | Mean ° | Median ° | 95% ° | Max ° | Available | Within 1° | Failed | Sure but wrong | Inside 3σ | Under 1° for good after s | Got there |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| nominal | triad | 2.64 | 1.25 | 7.92 | 24.8 | 82% | 36% | 47% | 11% | – | 0 | 25% |
| nominal | quest | 2.59 | 1.2 | 7.92 | 24.8 | 82% | 37% | 47% | 11% | – | 31.1 | 28% |
| nominal | mekf | 1.49 | 0.16 | 10.9 | 20.7 | 91% | 67% | 16% | 0% | 100% | 0 | 69% |
| nominal | fusion_mlp | 1.09 | 0.432 | 5.25 | 6.74 | 91% | 68% | 12% | 5% | 77% | 0 | 56% |
| nominal | fusion_gru | 1.67 | 0.631 | 6.95 | 20.4 | 91% | 57% | 22% | 10% | 89% | 0 | 41% |
| nominal | fusion_transformer | 1.8 | 0.679 | 6.9 | 24.9 | 91% | 55% | 16% | 8% | 94% | 0 | 47% |
| nominal | fusion_spiking | 1.27 | 0.673 | 5.01 | 7.5 | 91% | 60% | 19% | 4% | 95% | 0 | 47% |
| degraded | triad | 3.01 | 1.88 | 8.14 | 24.8 | 82% | 25% | 50% | 12% | – | 34.9 | 9% |
| degraded | quest | 2.96 | 1.77 | 8.14 | 24.8 | 82% | 25% | 50% | 12% | – | 34.9 | 12% |
| degraded | mekf | 1.5 | 0.177 | 10.9 | 20.7 | 91% | 66% | 16% | 0% | 100% | 0 | 66% |
| degraded | fusion_mlp | 1.27 | 0.549 | 5.25 | 6.74 | 91% | 60% | 12% | 5% | 74% | 0 | 47% |
| degraded | fusion_gru | 1.96 | 0.92 | 6.95 | 20.4 | 91% | 48% | 25% | 10% | 86% | 0 | 28% |
| degraded | fusion_transformer | 2.14 | 1 | 6.92 | 24.9 | 91% | 45% | 19% | 9% | 94% | 0 | 34% |
| degraded | fusion_spiking | 1.45 | 0.887 | 5.01 | 7.5 | 91% | 51% | 19% | 4% | 94% | 21.6 | 34% |
| severe | triad | 3.38 | 2.14 | 10.2 | 24.8 | 81% | 21% | 62% | 16% | – | 34.9 | 9% |
| severe | quest | 3.36 | 2.09 | 10.2 | 24.8 | 81% | 22% | 62% | 16% | – | 34.9 | 9% |
| severe | mekf | 1.93 | 0.822 | 9.58 | 20.7 | 93% | 50% | 16% | 1% | 96% | 0 | 22% |
| severe | fusion_mlp | 2.13 | 1.25 | 6.59 | 10 | 93% | 37% | 22% | 3% | 74% | 0 | 12% |
| severe | fusion_gru | 2.1 | 1.36 | 7.27 | 17 | 93% | 40% | 28% | 8% | 91% | 0 | 12% |
| severe | fusion_transformer | 2.43 | 1.58 | 7.05 | 14.7 | 93% | 34% | 28% | 7% | 95% | 0 | 12% |
| severe | fusion_spiking | 1.84 | 1.24 | 6.54 | 9.76 | 93% | 40% | 19% | 3% | 91% | 34.3 | 16% |
| held_out | triad | 11.8 | 5.84 | 34.7 | 122 | 82% | 15% | 97% | 45% | – | 31.1 | 3% |
| held_out | quest | 11.6 | 5.78 | 34.5 | 122 | 82% | 15% | 97% | 44% | – | – | 0% |
| held_out | mekf | 1.46 | 0.162 | 9.71 | 20.7 | 91% | 64% | 16% | 0% | 100% | 0 | 66% |
| held_out | fusion_mlp | 8.9 | 3.96 | 33.5 | 65.2 | 91% | 30% | 91% | 39% | 53% | – | 0% |
| held_out | fusion_gru | 8.91 | 4.44 | 32.6 | 64.9 | 91% | 28% | 94% | 43% | 49% | – | 0% |
| held_out | fusion_transformer | 9.41 | 4.6 | 34.7 | 68.2 | 91% | 27% | 91% | 42% | 56% | – | 0% |
| held_out | fusion_spiking | 9.55 | 4.43 | 35.3 | 70.9 | 91% | 30% | 94% | 41% | 59% | 0 | 3% |

## Fault recovery

Sensors fail from 25 s to 45 s.

| Level | Method | Mean ° | Median ° | 95% ° | Max ° | Available | Within 1° | Failed | Sure but wrong | Inside 3σ | Under 1° for good after s | Got there |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| nominal | triad | 2.84 | 1.68 | 7.94 | 24.8 | 82% | 29% | 41% | 12% | – | 11.1 | 25% |
| nominal | quest | 2.79 | 1.57 | 7.94 | 24.8 | 82% | 30% | 41% | 12% | – | 11.1 | 25% |
| nominal | mekf | 1.41 | 0.174 | 10.4 | 20.7 | 92% | 67% | 12% | 0% | 100% | 0 | 69% |
| nominal | fusion_mlp | 1.16 | 0.478 | 5.32 | 6.74 | 92% | 61% | 12% | 5% | 81% | 0 | 50% |
| nominal | fusion_gru | 1.9 | 0.711 | 7.08 | 29.6 | 92% | 54% | 19% | 9% | 86% | 0 | 50% |
| nominal | fusion_transformer | 1.92 | 0.741 | 6.91 | 24 | 92% | 54% | 12% | 9% | 93% | 0.06 | 62% |
| nominal | fusion_spiking | 1.32 | 0.675 | 5.43 | 9.47 | 92% | 57% | 16% | 4% | 93% | 0.1 | 53% |
| degraded | triad | 2.66 | 1.35 | 7.77 | 24.8 | 82% | 34% | 41% | 12% | – | 11.1 | 25% |
| degraded | quest | 2.61 | 1.28 | 7.77 | 24.8 | 82% | 35% | 41% | 11% | – | 11.1 | 25% |
| degraded | mekf | 1.48 | 0.329 | 10.4 | 20.7 | 92% | 67% | 12% | 0% | 89% | 0 | 69% |
| degraded | fusion_mlp | 1.25 | 0.685 | 5.19 | 6.74 | 92% | 57% | 12% | 5% | 72% | 0 | 50% |
| degraded | fusion_gru | 1.81 | 0.746 | 7.05 | 29.7 | 92% | 56% | 19% | 9% | 80% | 0 | 50% |
| degraded | fusion_transformer | 1.71 | 0.753 | 6.67 | 24.5 | 92% | 58% | 16% | 7% | 85% | 0 | 62% |
| degraded | fusion_spiking | 1.38 | 0.796 | 6.35 | 20.1 | 92% | 57% | 16% | 5% | 83% | 0.1 | 56% |
| severe | triad | 2.67 | 1.45 | 7.69 | 24.8 | 58% | 23% | 41% | 8% | – | 11.1 | 25% |
| severe | quest | 2.62 | 1.36 | 7.69 | 24.8 | 58% | 23% | 41% | 8% | – | 11.1 | 25% |
| severe | mekf | 1.91 | 0.666 | 11 | 20.7 | 92% | 54% | 16% | 0% | 100% | 0 | 59% |
| severe | fusion_mlp | 1.51 | 0.89 | 6.1 | 7.46 | 93% | 49% | 12% | 4% | 78% | 0.1 | 50% |
| severe | fusion_gru | 2.42 | 0.967 | 9.51 | 24.6 | 93% | 47% | 19% | 14% | 79% | 0.1 | 50% |
| severe | fusion_transformer | 2.12 | 0.922 | 7.26 | 24.1 | 93% | 48% | 16% | 12% | 92% | 0.1 | 56% |
| severe | fusion_spiking | 3.51 | 0.846 | 14 | 106 | 93% | 50% | 19% | 10% | 91% | 0.1 | 53% |
| held_out | triad | 5.08 | 2.55 | 20.1 | 33.9 | 82% | 19% | 41% | 25% | – | 11.1 | 25% |
| held_out | quest | 5.04 | 2.43 | 20.1 | 33.9 | 82% | 20% | 41% | 25% | – | 11.1 | 25% |
| held_out | mekf | 2.99 | 1.09 | 15.5 | 40.3 | 92% | 45% | 28% | 5% | 89% | 0.12 | 44% |
| held_out | fusion_mlp | 4.92 | 1.99 | 23.1 | 45 | 92% | 36% | 19% | 24% | 64% | 0.1 | 44% |
| held_out | fusion_gru | 4.88 | 2.17 | 17.6 | 32.7 | 92% | 35% | 31% | 33% | 63% | 0.1 | 44% |
| held_out | fusion_transformer | 4.74 | 2.22 | 17.9 | 33.5 | 92% | 34% | 38% | 27% | 72% | 2.5 | 41% |
| held_out | fusion_spiking | 4.49 | 1.68 | 19.1 | 34 | 92% | 38% | 28% | 26% | 66% | 0.1 | 44% |

## Detumble

Stop a tumble of 2, 4, 6 and 8 deg/s with coils.

| Level | Method | Mean °/s | Median °/s | 95% °/s | Max °/s | Settling s | Largest after arriving °/s | Energy J | Not settled |
|---|---|---|---|---|---|---|---|---|---|
| nominal | bdot | 0.454 | 0.439 | 0.915 | 0.97 | 845 | 0.5 | 330 | 38% |
| degraded | bdot | 0.812 | 0.698 | 1.74 | 1.75 | 1,127 | 0.5 | 364 | 69% |
| severe | bdot | 1.21 | 0.982 | 2.61 | 2.68 | 1,329 | 0.5 | 412 | 81% |
| held_out | bdot | 1.68 | 1.29 | 3.47 | 3.56 | 1,381 | 0.5 | 476 | 81% |

## Sun pointing

Turn body +z to the sun and hold.

| Level | Method | Mean ° | Median ° | 95% ° | Max ° | Settling s | Largest after arriving ° | Energy J | Not settled |
|---|---|---|---|---|---|---|---|---|---|
| nominal | pointing+mekf | 0.186 | 0.154 | 0.375 | 0.467 | 81.4 | 2 | 68.5 | 0% |
| nominal | pointing+fusion_gru | 1.14 | 0.318 | 7.1 | 23.3 | 114 | 2 | 69 | 6% |
| degraded | pointing+mekf | 0.218 | 0.205 | 0.385 | 0.432 | 80 | 2 | 68.8 | 0% |
| degraded | pointing+fusion_gru | 2.77 | 0.296 | 26.2 | 44.7 | 73.3 | 2 | 69 | 25% |
| severe | pointing+mekf | 0.357 | 0.315 | 0.781 | 1.29 | 77.9 | 2 | 71.2 | 0% |
| severe | pointing+fusion_gru | 1.55 | 0.506 | 7.48 | 7.8 | 137 | 2 | 73 | 25% |
| held_out | pointing+mekf | 6.97 | 5.29 | 22.6 | 34.1 | 293 | 7.77 | 76.4 | 88% |
| held_out | pointing+fusion_gru | 9.64 | 6.49 | 48.9 | 61.7 | 285 | 14.8 | 78 | 88% |

## Nadir pointing

Turn body +z to the earth and hold.

| Level | Method | Mean ° | Median ° | 95% ° | Max ° | Settling s | Largest after arriving ° | Energy J | Not settled |
|---|---|---|---|---|---|---|---|---|---|
| nominal | pointing+mekf | 0.216 | 0.153 | 0.641 | 0.767 | 123 | 2 | 71.2 | 0% |
| nominal | pointing+fusion_gru | 1 | 0.254 | 4.67 | 5.83 | 116 | 2 | 70.5 | 12% |
| degraded | pointing+mekf | 0.242 | 0.192 | 0.708 | 0.746 | 125 | 2 | 71.6 | 0% |
| degraded | pointing+fusion_gru | 0.9 | 0.42 | 4.08 | 5.44 | 115 | 2 | 71.1 | 12% |
| severe | pointing+mekf | 0.538 | 0.47 | 1.36 | 1.81 | 139 | 2 | 74.4 | 0% |
| severe | pointing+fusion_gru | 0.872 | 0.45 | 3.94 | 4.72 | 129 | 2 | 72.9 | 6% |
| held_out | pointing+mekf | 8.75 | 6.28 | 28.2 | 31.5 | – | 9.62 | 78.5 | 100% |
| held_out | pointing+fusion_gru | 20.3 | 7.76 | 114 | 124 | – | 14.4 | 79 | 100% |

## Inertial pointing

Reach a random attitude and hold.

| Level | Method | Mean ° | Median ° | 95% ° | Max ° | Settling s | Largest after arriving ° | Energy J | Not settled |
|---|---|---|---|---|---|---|---|---|---|
| nominal | pointing+mekf | 1.45 | 0.794 | 5.31 | 8.61 | 205 | 2 | 67.7 | 19% |
| nominal | pointing+fusion_gru | 12 | 6.21 | 52.6 | 59.4 | 131 | 2 | 68.5 | 69% |
| degraded | pointing+mekf | 1.69 | 1.06 | 5.19 | 8.42 | 207 | 2.36 | 67.6 | 19% |
| degraded | pointing+fusion_gru | 5.86 | 3.97 | 18.1 | 22.2 | 176 | 2.26 | 69.1 | 56% |
| severe | pointing+mekf | 7.81 | 1.55 | 85.1 | 88.5 | 202 | 2 | 69.3 | 44% |
| severe | pointing+fusion_gru | 3.92 | 2.98 | 11 | 14.3 | 186 | 2 | 70.9 | 62% |
| held_out | pointing+mekf | 24 | 9.42 | 69 | 79.9 | 299 | 9.12 | 71.1 | 94% |
| held_out | pointing+fusion_gru | 15.3 | 9.02 | 44.4 | 54.5 | 285 | 5.52 | 73.2 | 81% |

## Maneuver

Hold, then turn 60 deg at 200 s.

| Level | Method | Mean ° | Median ° | 95% ° | Max ° | Settling s | Largest after arriving ° | Energy J | Not settled |
|---|---|---|---|---|---|---|---|---|---|
| nominal | pointing+mekf | 1.49 | 1.34 | 3.32 | 3.49 | 94.3 | 2 | 38.2 | 19% |
| nominal | pointing+fusion_gru | 20.9 | 4.19 | 85.9 | 95.5 | 104 | 2 | 37.7 | 69% |
| degraded | pointing+mekf | 1.56 | 1.41 | 3.46 | 4.23 | 92.1 | 2 | 38.2 | 25% |
| degraded | pointing+fusion_gru | 8.07 | 2.52 | 48.9 | 53.5 | 138 | 2 | 38 | 44% |
| severe | pointing+mekf | 8.43 | 1.84 | 90.7 | 92.1 | 87 | 2 | 38.2 | 50% |
| severe | pointing+fusion_gru | 8.2 | 3.64 | 62.8 | 66.2 | 88.3 | 2 | 38.3 | 69% |
| held_out | pointing+mekf | 21.8 | 17.3 | 70.9 | 71.5 | – | 9.17 | 39.8 | 100% |
| held_out | pointing+fusion_gru | 27.5 | 15.7 | 94.5 | 107 | 156 | 2.28 | 42.2 | 81% |

## Generalization

How many times larger the 95% error is than at the nominal level. Held-out conditions were never trained on.

| Task | Method | degraded | severe | held out |
|---|---|---|---|---|
| lost in space | catalog | 3.54 | 531 | 3.24 |
| lost in space | catalog_loose | 3.76 | 10,646 | 3.08 |
| lost in space | star_spiking | 2.62 | 8.68 | 2.45 |
| lost in space | cnn | 0.947 | – | 1.03 |
| lost in space | star_snn | – | – | – |
| tracking | triad | 1.44 | 2.27 | 4.48 |
| tracking | quest | 1.43 | 2.2 | 4.48 |
| tracking | mekf | 0.885 | 7.28 | 1.2 |
| tracking | fusion_mlp | 1.13 | 2.37 | 27 |
| tracking | fusion_gru | 0.961 | 1.55 | 21.5 |
| tracking | fusion_transformer | 1.08 | 1.44 | 6.02 |
| tracking | fusion_spiking | 1.02 | 1.59 | 24.3 |
| tumbling | triad | 0.956 | 1.08 | 1.26 |
| tumbling | quest | 0.956 | 1.05 | 1.19 |
| tumbling | mekf | 0.141 | 0.088 | 0.0714 |
| tumbling | fusion_mlp | 0.834 | 0.549 | 0.45 |
| tumbling | fusion_gru | 0.789 | 0.54 | 0.444 |
| tumbling | fusion_transformer | 0.792 | 0.527 | 0.394 |
| tumbling | fusion_spiking | 1.52 | 1.05 | 0.787 |
| eclipse | triad | 1.4 | 3.02 | 2.59 |
| eclipse | quest | 1.41 | 3.04 | 2.51 |
| eclipse | mekf | 1.68 | 20.6 | 3.07 |
| eclipse | fusion_mlp | 1.04 | 5.44 | 2.6 |
| eclipse | fusion_gru | 1.37 | 5.35 | 4.04 |
| eclipse | fusion_transformer | 2.34 | 7.54 | 16.2 |
| eclipse | fusion_spiking | 1.03 | 1.07 | 3.91 |
| sensor failure | triad | 1.03 | 1.28 | 4.38 |
| sensor failure | quest | 1.03 | 1.29 | 4.36 |
| sensor failure | mekf | 1 | 0.88 | 0.891 |
| sensor failure | fusion_mlp | 1 | 1.26 | 6.38 |
| sensor failure | fusion_gru | 1 | 1.05 | 4.69 |
| sensor failure | fusion_transformer | 1 | 1.02 | 5.03 |
| sensor failure | fusion_spiking | 1 | 1.3 | 7.05 |
| fault recovery | triad | 0.979 | 0.968 | 2.53 |
| fault recovery | quest | 0.979 | 0.969 | 2.53 |
| fault recovery | mekf | 1 | 1.05 | 1.49 |
| fault recovery | fusion_mlp | 0.976 | 1.15 | 4.34 |
| fault recovery | fusion_gru | 0.997 | 1.34 | 2.48 |
| fault recovery | fusion_transformer | 0.966 | 1.05 | 2.59 |
| fault recovery | fusion_spiking | 1.17 | 2.59 | 3.52 |
| detumble | bdot | 1.91 | 2.85 | 3.8 |
| sun pointing | pointing+mekf | 1.03 | 2.08 | 60.3 |
| sun pointing | pointing+fusion_gru | 3.69 | 1.05 | 6.89 |
| nadir pointing | pointing+mekf | 1.11 | 2.12 | 44 |
| nadir pointing | pointing+fusion_gru | 0.874 | 0.845 | 24.5 |
| inertial pointing | pointing+mekf | 0.978 | 16 | 13 |
| inertial pointing | pointing+fusion_gru | 0.344 | 0.209 | 0.845 |
| maneuver | pointing+mekf | 1.04 | 27.3 | 21.3 |
| maneuver | pointing+fusion_gru | 0.569 | 0.732 | 1.1 |

## Cost

One spacecraft or image at a time on one CPU core, and batches on the GPU. GPU energy is for the whole card with its idle draw taken off, so another program using the card adds noise.

| Method | Latency ms | Updates/s | Parameters | Storage kB | Memory kB | GPU batch | GPU ms | GPU µJ each | Spike rate |
|---|---|---|---|---|---|---|---|---|---|
| triad | 0.516 | 1,937 | 0 | 0 | 6.28 | – | – | – | – |
| quest | 0.814 | 1,228 | 0 | 0 | 6.28 | – | – | – | – |
| mekf | 0.712 | 1,404 | 0 | 0 | 35.2 | – | – | – | – |
| fusion_mlp | 1.24 | 804 | 15,757 | 63 | 0.044 | 1,024 | 2.05 | 123 | – |
| fusion_gru | 1.31 | 765 | 62,317 | 249 | 0.428 | 1,024 | 2.06 | 97.3 | – |
| fusion_transformer | 1.55 | 647 | 159,085 | 636 | 24.7 | 1,024 | 3 | 267 | – |
| fusion_spiking | 1.42 | 702 | 152,845 | 611 | 6.19 | 1,024 | 2.86 | 70.1 | 17% |
| catalog | 48.1 | 20.8 | 0 | 28,623 | – | 16 | 14.6 | 98,479 | – |
| cnn | 22 | 45.4 | 14,083,820 | 56,335 | – | 16 | 1.87 | 31,409 | – |
| star_snn | 49.1 | 20.4 | 1,749,763 | 6,999 | – | 16 | 4.97 | 65,189 | – |
| star_spiking | 127 | 7.9 | 26,790,705 | 29,155 | – | 16 | 27.5 | 278,966 | – |
