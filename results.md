# Results: AKD1500 systems against the fair Kalman filter

Two spiking systems, each a star tracker and an attitude estimator, against a Kalman filter that knows the same physics and
reads the stars with a catalogue. 20 cases of missing, failing and lying sensors, 144 new spacecraft in each: 2,880 simulated flights of 60 s.
Nothing here has run on a real chip.

**The chips win when the star tracker is missing or knocked out of line, in the first two seconds, and on the size of large errors.
The filter wins on how often it has a good answer: 74.6% of the time within 1°, against 70.1% and 71.1%.**

> **Corrected on 2026-12-30.** An earlier version of this comparison called the systems level within 1°, and the chips half as often
> sure of a wrong answer. That filter was not fair: the star catalogue states errors of about 1 arcsec where it is off by about
> 20, and the filter believed it. With realistic star errors, the filter is better and both claims are gone. See [the fix](#the-corrected-filter).

| | One AKD1500 | Two AKD1500s |
|---|---|---|
| Weights | 1,487,660 | 2,985,180 |
| Star tracker / estimator | 794,060 / 693,600 | 1,487,060 / 1,498,120 |

**Reading the tables.** Ranges hold 95% of repeats with other spacecraft. "Better" means that the range leaves out a tie. ★ means that it is
still clear after allowing for the 29 windows that were compared (Holm's correction). A window is one case, or the time *during* or *after* the trouble in it.
▼ marks where the filter is clearly better. 0.50× means half the error.

## Where the chips win

| Situation | Measure | Filter | One AKD1500 | Two AKD1500s |
|---|---|---|---|---|
| **No star tracker** | Within 1° | 41.0% | **50.9%** ★ | **51.2%** ★ |
| | Mean error | 2.8° | **1.4°** ★ | **1.4°** ★ |
| | Off by over 10° | 7.0% | **2.1%** | **2.0%** |
| **No gyro, no star tracker** | Within 1° | 39.4% | **45.1%** ★ | **45.0%** ★ |
| **Star tracker knocked by 2°, during** | Within 1° | 72.5% | **80.1%** | **80.4%** |
| | Sure but wrong | 11.3% | **1.3%** ★ | **1.2%** ★ |
| | Mean error | 1.1° | **0.55°** ★ | **0.57°** ★ |
| **Star tracker knocked by 5°, during** | Off by over 5° | 7.8% | **2.8%** ★ | **3.0%** ★ |
| | Sure but wrong | 4.1% | **1.4%** | **1.1%** ★ |
| **Every sensor silent for 20 s, during** | Within 0.1° | 21.0% | **31.1%** ★ | **30.3%** ★ |
| | Off by over 5° | 8.8% | **4.2%** | **4.3%** |
| **Several random faults** | Mean error | 1.4° | **0.53°** | **0.52°** ★ |
| | 95% error | 10.6° | **2.7°** | **2.7°** |
| | Sure but wrong | 2.4% | **0.3%** ★ | **0.2%** ★ |
| **First second of a flight** | Within 1° by then | 43.8% | **55.7%** | **56.9%** |
| **All cases** | Mean error | 0.87° | **0.52°** | **0.55°** |
| | 95% error | 3.7° | **2.1°** | 2.5° (tie) |
| | Flights ever off by over 5° | 10.1% | **5.4%** | **5.8%** |
| | Worst error of all | 180° | 33° | 52° |

The start and the rows for all cases are single comparisons, so they have no ★.

- **The size of the errors has a catch.** The chips answer less often, and may leave out hard moments. On moments when both answer, the chips'
  mean error is 0.79× and 0.81× that of the filter, and both are ties.
- **The estimator network helps by itself.** With the same star tracker, it is within 1° for 2.8 and 2.5 points more of the time than the
  filter, with 95% errors 0.57× and 0.61× as large.

## Where the filter wins

| Situation | Measure | Filter | One AKD1500 | Two AKD1500s |
|---|---|---|---|---|
| **All cases** | Within 1° | **74.6%** | 70.1% | 71.1% |
| | Within 0.1° | **50.8%** | 44.7% | 45.3% |
| | Any answer | **86.5%** | 80.9% | 82.6% |
| **Gyro and star tracker only** | Within 1° | **75.3%** ★ | 60.0% | 62.1% |
| **No magnetometers** | Within 1° | **75.8%** ★ | 60.8% | 63.0% |
| **No Sun sensors** | Within 1° | **76.5%** ★ | 61.8% | 65.1% |
| **Star tracker only** | Within 1° | **66.5%** ★ | 56.3% | 57.3% |
| **Gyro frozen, after** | Within 1° | **89.3%** ★ | 78.8% | 78.8% |

- **Most of this comes from the small star trackers.** They stay silent on images with few stars, where the catalogue still answers. With the same
  star tracker for both, the filter loses this lead.
- **After a fault, the chips come back more slowly.** 20 s after it ends, they are within 1° for 83.0% and 84.7% of spacecraft, against 89.1%.

**Ties:** the median error, and how often a system is sure but wrong over all cases (2.3% and 2.4%, against 2.4%).

![Every case: time within 1 degree, and the size of the large errors](docs/benchmarks/chips/chips.png)

## All cases together

Shares are over the whole time from 10 s, or from 20 s where trouble starts then. Errors are a geometric mean over the cases, while the trouble lasts.

### Against the fair Kalman filter with the star catalogue

<!-- table: total -->

| Measure | Fair Kalman filter, star catalogue | Spiking, one AKD1500 | Change (95% range) | Verdict | Spiking, two AKD1500s | Change (95% range) | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Answers at all | 86.5% | 80.9% | -5.7 (-8.8 to -2.9) | filter better | 82.6% | -4.0 (-6.6 to -1.7) | filter better |
| Within 0.05° | 35.5% | 34.9% | -0.6 (-2.9 to +1.7) | tie | 35.1% | -0.3 (-2.6 to +1.8) | tie |
| Within 0.1° | 50.8% | 44.7% | -6.0 (-8.8 to -3.6) | filter better | 45.3% | -5.5 (-8.1 to -3.2) | filter better |
| Within 0.25° | 63.4% | 55.6% | -7.8 (-11.2 to -4.9) | filter better | 56.2% | -7.2 (-10.3 to -4.5) | filter better |
| Within 0.5° | 70.5% | 63.1% | -7.4 (-10.6 to -4.6) | filter better | 64.3% | -6.2 (-9.0 to -3.6) | filter better |
| Within 1° | 74.6% | 70.1% | -4.5 (-7.7 to -1.4) | filter better | 71.1% | -3.6 (-6.3 to -0.9) | filter better |
| Within 2° | 77.7% | 73.9% | -3.8 (-7.1 to -0.5) | filter better | 74.8% | -2.9 (-5.7 to -0.1) | filter better |
| Within 5° | 82.1% | 78.1% | -3.9 (-7.4 to -0.6) | filter better | 79.8% | -2.3 (-5.1 to +0.6) | tie |
| Answer off by over 1° | 11.9% | 10.7% | -1.2 (-2.9 to +0.5) | tie | 11.5% | -0.4 (-2.1 to +1.2) | tie |
| Answer off by over 2° | 8.8% | 7.0% | -1.9 (-3.7 to -0.2) | **AKD better** | 7.8% | -1.1 (-2.9 to +0.6) | tie |
| Answer off by over 5° | 4.5% | 2.7% | -1.8 (-3.6 to +0.0) | tie | 2.8% | -1.7 (-3.6 to +0.1) | tie |
| Answer off by over 10° | 2.3% | 1.2% | -1.1 (-2.9 to +0.7) | tie | 1.0% | -1.3 (-3.0 to +0.3) | tie |
| Answer off by over 20° | 0.4% | 0.0% | -0.3 (-0.7 to -0.1) | **AKD better** | 0.0% | -0.3 (-0.7 to -0.1) | **AKD better** |
| Sure but wrong | 2.4% | 2.3% | -0.1 (-0.7 to +0.4) | tie | 2.4% | -0.1 (-0.6 to +0.5) | tie |
| Sure but wrong by over 5° | 0.7% | 0.6% | -0.1 (-0.4 to +0.2) | tie | 0.5% | -0.2 (-0.5 to +0.1) | tie |
| True error inside its own 3-sigma limit | 96.7% | 96.9% | +0.2 (-0.7 to +1.1) | tie | 96.8% | +0.1 (-0.8 to +0.9) | tie |
| Mean error | 0.872° | 0.523° | 0.60× (0.42 to 0.93) | **AKD better** | 0.550° | 0.63× (0.45 to 0.96) | **AKD better** |
| Root mean square error | 3.8° | 1.5° | 0.41× (0.26 to 0.96) | **AKD better** | 1.5° | 0.41× (0.28 to 0.95) | **AKD better** |
| Median error | 0.090° | 0.083° | 0.92× (0.86 to 1.03) | tie | 0.088° | 0.97× (0.89 to 1.09) | tie |
| 90% error | 1.4° | 0.957° | 0.69× (0.45 to 1.08) | tie | 1.1° | 0.79× (0.51 to 1.24) | tie |
| 95% error | 3.7° | 2.1° | 0.55× (0.36 to 0.96) | **AKD better** | 2.5° | 0.66× (0.43 to 1.10) | tie |
| 99% error | 10.6° | 8.5° | 0.80× (0.39 to 1.17) | tie | 7.9° | 0.74× (0.43 to 1.11) | tie |
| Median error, when both answer | 0.085° | 0.082° | 0.97× (0.90 to 1.08) | tie | 0.086° | 1.01× (0.93 to 1.13) | tie |
| 90% error, when both answer | 1.2° | 0.905° | 0.78× (0.49 to 1.36) | tie | 1.0° | 0.91× (0.56 to 1.54) | tie |
| 95% error, when both answer | 2.9° | 2.0° | 0.67× (0.44 to 1.14) | tie | 2.4° | 0.79× (0.51 to 1.29) | tie |
| 99% error, when both answer | 8.3° | 7.8° | 0.94× (0.49 to 1.33) | tie | 7.3° | 0.79× (0.49 to 1.17) | tie |
| Mean error, when both answer | 0.630° | 0.496° | 0.79× (0.59 to 1.08) | tie | 0.522° | 0.81× (0.62 to 1.10) | tie |
| Root mean square error, when both answer | 1.8° | 1.4° | 0.82× (0.54 to 1.17) | tie | 1.4° | 0.78× (0.56 to 1.09) | tie |

<!-- end -->

### Against the same filter with the chip's own star tracker

This leaves only the estimator to compare.

<!-- table: total same -->

| Measure | Fair Kalman filter, star tracker of one AKD1500 | Spiking, one AKD1500 | Change (95% range) | Verdict | Fair Kalman filter, star tracker of two AKD1500s | Spiking, two AKD1500s | Change (95% range) | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Answers at all | 79.9% | 80.9% | +0.9 (+0.6 to +1.3) | **AKD better** | 81.6% | 82.6% | +0.9 (+0.6 to +1.3) | **AKD better** |
| Within 0.05° | 33.9% | 34.9% | +1.0 (-0.2 to +2.1) | tie | 34.2% | 35.1% | +0.9 (-0.2 to +2.0) | tie |
| Within 0.1° | 44.8% | 44.7% | -0.1 (-1.3 to +1.1) | tie | 45.3% | 45.3% | +0.0 (-1.0 to +1.0) | tie |
| Within 0.25° | 56.7% | 55.6% | -1.2 (-2.5 to +0.1) | tie | 56.7% | 56.2% | -0.5 (-1.6 to +0.5) | tie |
| Within 0.5° | 63.2% | 63.1% | -0.0 (-1.1 to +1.0) | tie | 64.2% | 64.3% | +0.1 (-1.0 to +1.2) | tie |
| Within 1° | 67.3% | 70.1% | +2.8 (+1.3 to +4.5) | **AKD better** | 68.6% | 71.1% | +2.5 (+1.2 to +4.0) | **AKD better** |
| Within 2° | 70.6% | 73.9% | +3.2 (+1.5 to +5.2) | **AKD better** | 72.0% | 74.8% | +2.8 (+1.2 to +4.6) | **AKD better** |
| Within 5° | 75.3% | 78.1% | +2.8 (+1.0 to +4.8) | **AKD better** | 77.0% | 79.8% | +2.8 (+1.0 to +4.8) | **AKD better** |
| Answer off by over 1° | 12.6% | 10.7% | -1.9 (-3.4 to -0.4) | **AKD better** | 13.1% | 11.5% | -1.6 (-3.0 to -0.3) | **AKD better** |
| Answer off by over 2° | 9.3% | 7.0% | -2.3 (-4.2 to -0.6) | **AKD better** | 9.6% | 7.8% | -1.8 (-3.6 to -0.3) | **AKD better** |
| Answer off by over 5° | 4.6% | 2.7% | -1.9 (-3.8 to +0.0) | tie | 4.6% | 2.8% | -1.9 (-3.8 to -0.0) | **AKD better** |
| Answer off by over 10° | 2.3% | 1.2% | -1.1 (-2.9 to +0.8) | tie | 2.3% | 1.0% | -1.3 (-3.0 to +0.3) | tie |
| Answer off by over 20° | 0.3% | 0.0% | -0.3 (-0.7 to -0.0) | **AKD better** | 0.3% | 0.0% | -0.3 (-0.7 to -0.0) | **AKD better** |
| Sure but wrong | 2.1% | 2.3% | +0.2 (-0.3 to +0.6) | tie | 2.2% | 2.4% | +0.1 (-0.3 to +0.6) | tie |
| Sure but wrong by over 5° | 0.6% | 0.6% | -0.0 (-0.3 to +0.2) | tie | 0.6% | 0.5% | -0.1 (-0.3 to +0.1) | tie |
| True error inside its own 3-sigma limit | 97.4% | 96.9% | -0.4 (-1.1 to +0.2) | tie | 97.0% | 96.8% | -0.3 (-0.9 to +0.4) | tie |
| Mean error | 0.769° | 0.523° | 0.68× (0.51 to 0.92) | **AKD better** | 0.813° | 0.550° | 0.68× (0.52 to 0.90) | **AKD better** |
| Root mean square error | 2.3° | 1.5° | 0.68× (0.44 to 0.98) | **AKD better** | 2.4° | 1.5° | 0.64× (0.45 to 0.91) | **AKD better** |
| Median error | 0.086° | 0.083° | 0.97× (0.92 to 1.03) | tie | 0.088° | 0.088° | 1.00× (0.94 to 1.05) | tie |
| 90% error | 1.7° | 0.957° | 0.57× (0.41 to 0.86) | **AKD better** | 1.8° | 1.1° | 0.60× (0.44 to 0.86) | **AKD better** |
| 95% error | 3.6° | 2.1° | 0.57× (0.37 to 0.89) | **AKD better** | 4.1° | 2.5° | 0.61× (0.40 to 0.90) | **AKD better** |
| 99% error | 11.9° | 8.5° | 0.72× (0.37 to 1.06) | tie | 11.9° | 7.9° | 0.66× (0.39 to 0.99) | **AKD better** |
| Median error, when both answer | 0.086° | 0.082° | 0.95× (0.90 to 1.01) | tie | 0.088° | 0.086° | 0.98× (0.92 to 1.03) | tie |
| 90% error, when both answer | 1.7° | 0.888° | 0.53× (0.39 to 0.80) | **AKD better** | 1.8° | 1.0° | 0.56× (0.41 to 0.81) | **AKD better** |
| 95% error, when both answer | 3.6° | 2.0° | 0.54× (0.36 to 0.81) | **AKD better** | 4.0° | 2.3° | 0.57× (0.38 to 0.81) | **AKD better** |
| 99% error, when both answer | 11.9° | 7.8° | 0.65× (0.36 to 0.94) | **AKD better** | 11.9° | 7.1° | 0.60× (0.38 to 0.86) | **AKD better** |
| Mean error, when both answer | 0.769° | 0.492° | 0.64× (0.49 to 0.85) | **AKD better** | 0.809° | 0.510° | 0.63× (0.50 to 0.81) | **AKD better** |
| Root mean square error, when both answer | 2.3° | 1.4° | 0.63× (0.42 to 0.88) | **AKD better** | 2.4° | 1.4° | 0.59× (0.43 to 0.81) | **AKD better** |

<!-- end -->

## Head to head, moment by moment

<!-- table: duel -->

| Share of the time | One AKD1500, star catalogue | Two AKD1500s, star catalogue | One AKD1500, same star tracker | Two AKD1500s, same star tracker |
| --- | --- | --- | --- | --- |
| Both within 1° | 66.5% | 67.6% | 65.9% | 67.1% |
| Only AKD within 1° | 3.6% | 3.5% | 4.2% | 3.9% |
| Only filter within 1° | 8.1% | 7.1% | 1.4% | 1.4% |
| Neither within 1° | 21.7% | 21.8% | 28.5% | 27.5% |
| AKD within 1°, filter off by over 5° | 1.2% | 1.1% | 1.3% | 1.2% |
| Filter within 1°, AKD off by over 5° | 0.2% | 0.2% | 0.2% | 0.1% |
| Both answer | 80.0% | 81.7% | 79.9% | 81.6% |
| Both answer, AKD closer | 42.7% | 43.1% | 41.0% | 42.4% |
| Both answer, AKD at least 2 times closer | 9.9% | 10.0% | 8.2% | 8.0% |
| Both answer, filter at least 2 times closer | 12.1% | 12.8% | 5.7% | 5.4% |
| AKD at least 1° closer | 5.8% | 5.8% | 6.4% | 6.3% |
| Filter at least 1° closer | 3.7% | 4.1% | 2.4% | 2.4% |
| Only AKD answers | 0.8% | 0.9% | 1.0% | 1.0% |
| Only filter answers | 6.5% | 4.8% | 0.0% | 0.0% |

<!-- end -->

## Spacecraft by spacecraft

Share of flights in which something happens at least once. The last two columns are the filter with the chips' star trackers.

<!-- table: craft -->

| Mean over the cases | Fair Kalman filter, star catalogue | Spiking, one AKD1500 | Change (95% range) | Verdict | Spiking, two AKD1500s | Change (95% range) | Verdict | Fair Kalman filter, star tracker of one AKD1500 | Fair Kalman filter, star tracker of two AKD1500s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Sure but wrong at least once | 4.2% | 4.4% | +0.3 (-1.1 to +2.0) | tie | 4.1% | -0.0 (-1.3 to +1.3) | tie | 3.3% | 3.5% |
| Sure but wrong for 5 s without a break | 3.6% | 3.0% | -0.7 (-1.6 to +0.2) | tie | 3.1% | -0.6 (-1.5 to +0.3) | tie | 2.8% | 3.0% |
| Off by over 5° at least once | 10.1% | 5.4% | -4.7 (-7.2 to -2.3) | **AKD better** | 5.8% | -4.3 (-6.9 to -2.0) | **AKD better** | 10.0% | 10.4% |
| Off by over 10° at least once | 4.5% | 2.3% | -2.2 (-4.6 to +0.1) | tie | 2.2% | -2.4 (-4.8 to +0.0) | tie | 4.4% | 4.2% |
| Off by over 20° at least once | 1.4% | 0.2% | -1.1 (-2.3 to -0.2) | **AKD better** | 0.3% | -1.1 (-2.3 to -0.2) | **AKD better** | 1.1% | 1.2% |
| Within 1° all the time | 64.0% | 59.5% | -4.5 (-7.8 to -1.7) | filter better | 60.2% | -3.8 (-6.9 to -0.8) | filter better | 57.9% | 58.3% |
| Within 1° at least once | 82.5% | 75.9% | -6.6 (-10.3 to -3.0) | filter better | 78.1% | -4.5 (-7.7 to -1.4) | filter better | 75.1% | 77.3% |
| Worst error of all | 180° | 33° |  |  | 52° |  |  | 180° | 180° |

<!-- end -->

## Start-up

Share of spacecraft that have been within 1° by then, over the 11 cases without passing trouble.

<!-- table: start -->

| Mean over the cases | Fair Kalman filter, star catalogue | Spiking, one AKD1500 | Change (95% range) | Verdict | Spiking, two AKD1500s | Change (95% range) | Verdict | Fair Kalman filter, star tracker of one AKD1500 | Fair Kalman filter, star tracker of two AKD1500s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Within 1° by 1 s | 43.8% | 55.7% | +11.9 (+6.7 to +16.9) | **AKD better** | 56.9% | +13.1 (+8.1 to +17.9) | **AKD better** | 39.5% | 40.7% |
| Within 1° by 2 s | 52.0% | 59.1% | +7.1 (+2.8 to +11.3) | **AKD better** | 60.2% | +8.2 (+4.2 to +12.2) | **AKD better** | 46.9% | 48.1% |
| Within 1° by 5 s | 58.0% | 60.5% | +2.5 (-1.5 to +6.3) | tie | 61.4% | +3.3 (-0.3 to +6.9) | tie | 51.6% | 52.4% |
| Within 1° by 10 s | 62.1% | 61.8% | -0.3 (-4.4 to +3.5) | tie | 62.9% | +0.8 (-3.2 to +4.5) | tie | 54.5% | 55.6% |
| Within 1° by 30 s | 70.9% | 67.7% | -3.2 (-7.0 to +0.5) | tie | 69.4% | -1.5 (-5.0 to +1.9) | tie | 62.9% | 64.6% |
| Within 1° by 60 s | 75.3% | 70.4% | -4.9 (-8.2 to -1.7) | filter better | 72.5% | -2.8 (-5.7 to +0.0) | tie | 67.4% | 69.7% |

<!-- end -->

## During and after trouble

Share of spacecraft within 1° at that moment, over the 9 cases with trouble from 20 to 40 s.

<!-- table: recovery -->

| Mean over the cases | Fair Kalman filter, star catalogue | Spiking, one AKD1500 | Change (95% range) | Verdict | Spiking, two AKD1500s | Change (95% range) | Verdict | Fair Kalman filter, star tracker of one AKD1500 | Fair Kalman filter, star tracker of two AKD1500s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Within 1° at 18 s | 83.3% | 79.9% | -3.5 (-8.3 to +1.4) | tie | 79.9% | -3.5 (-8.3 to +1.4) | tie | 75.7% | 76.4% |
| Within 1° at 21 s | 82.9% | 79.4% | -3.5 (-8.4 to +1.3) | tie | 79.8% | -3.1 (-7.7 to +1.4) | tie | 75.7% | 76.4% |
| Within 1° at 25 s | 80.7% | 79.6% | -1.2 (-5.9 to +3.2) | tie | 80.1% | -0.6 (-4.9 to +3.5) | tie | 73.5% | 74.0% |
| Within 1° at 30 s | 80.5% | 79.2% | -1.2 (-5.6 to +2.9) | tie | 80.0% | -0.5 (-4.2 to +3.3) | tie | 74.6% | 75.6% |
| Within 1° at 39.9 s | 78.9% | 75.8% | -3.1 (-6.9 to +0.5) | tie | 76.3% | -2.6 (-6.2 to +0.7) | tie | 73.8% | 74.7% |
| Within 1° at 41 s | 84.0% | 79.2% | -4.7 (-9.2 to -0.5) | filter better | 80.1% | -3.9 (-7.9 to +0.1) | tie | 77.6% | 79.2% |
| Within 1° at 45 s | 86.7% | 81.2% | -5.6 (-10.0 to -1.4) | filter better | 82.5% | -4.2 (-8.2 to -0.4) | filter better | 80.2% | 81.7% |
| Within 1° at 50 s | 87.7% | 82.8% | -4.9 (-9.3 to -0.7) | filter better | 84.0% | -3.7 (-7.6 to +0.1) | tie | 80.7% | 82.5% |
| Within 1° at 60 s | 89.1% | 83.0% | -6.1 (-11.0 to -1.6) | filter better | 84.7% | -4.4 (-8.6 to -0.5) | filter better | 81.9% | 84.3% |

<!-- end -->

![Error of the median spacecraft while sensors fail](docs/benchmarks/chips/outages.png)

## The star trackers alone

About 290 new images with stars in view for each kind of camera. Solved means better than 1°. Errors are the median and the 95% error.

<!-- table: images -->

| Images | Solved, star catalogue | Solved, one AKD1500 | Solved, two AKD1500s | Error, star catalogue | Error, one AKD1500 | Error, two AKD1500s | Wrong |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Normal | 99.3% | 100.0% | 100.0% | 21 / 37″ | 20 / 36″ | 20 / 36″ | 0.0% / 0.0% / 0.0% |
| Noisier | 86.1% | 100.0% | 100.0% | 59 / 117″ | 56 / 105″ | 56 / 106″ | 0.0% / 0.0% / 0.0% |
| Much noisier | 11.1% | 97.6% | 99.0% | 170 / 338″ | 189 / 364″ | 189 / 365″ | 0.0% / 0.0% / 0.0% |
| Other defects | 70.0% | 98.6% | 99.7% | 52 / 101″ | 53 / 102″ | 52 / 102″ | 0.0% / 0.0% / 0.0% |

<!-- end -->

With one defect at a time, 247 images each. The errors are in the order star catalogue, one chip, two chips. These have no ranges.

<!-- table: defects -->

| One defect at a time | Star catalogue | One AKD1500 | Points | Two AKD1500s | Points | Median error |
| --- | --- | --- | --- | --- | --- | --- |
| Lens moved | 29.6% | 93.1% | +63.6 | 94.3% | +64.8 | 286 / 249 / 250″ |
| Random mix of all | 39.3% | 89.9% | +50.6 | 90.7% | +51.4 | 46 / 69 / 69″ |
| Satellite trails | 80.2% | 95.5% | +15.4 | 95.5% | +15.4 | 21 / 20 / 20″ |
| Radiation storm | 83.4% | 95.5% | +12.1 | 95.5% | +12.1 | 20 / 20 / 20″ |
| Bad columns | 85.8% | 95.5% | +9.7 | 95.5% | +9.7 | 27 / 19 / 19″ |
| False and missing stars | 87.4% | 93.1% | +5.7 | 94.7% | +7.3 | 20 / 20 / 20″ |
| Blooming and smear | 90.3% | 95.1% | +4.9 | 94.7% | +4.5 | 20 / 20 / 19″ |
| Dust | 93.1% | 95.5% | +2.4 | 95.5% | +2.4 | 21 / 20 / 20″ |
| Flakes near the lens | 93.1% | 95.5% | +2.4 | 95.5% | +2.4 | 20 / 20 / 20″ |
| Hot, dead and blinking pixels | 93.5% | 95.5% | +2.0 | 95.5% | +2.0 | 29 / 22 / 22″ |
| Out of focus | 95.5% | 95.5% | +0.0 | 95.5% | +0.0 | 25 / 26 / 26″ |
| Streaks of sunlight | 89.1% | 89.1% | +0.0 | 90.3% | +1.2 | 21 / 20 / 20″ |
| Charge trails | 95.5% | 95.5% | +0.0 | 95.5% | +0.0 | 30 / 28 / 28″ |
| None | 96.0% | 95.5% | -0.4 | 95.5% | -0.4 | 21 / 20 / 20″ |
| Noise and stripes | 96.0% | 95.5% | -0.4 | 95.5% | -0.4 | 27 / 27 / 28″ |
| Comet-shaped corners | 96.0% | 95.5% | -0.4 | 95.5% | -0.4 | 21 / 20 / 20″ |
| Afterimages, 1 deg/s | 96.0% | 95.5% | -0.4 | 95.5% | -0.4 | 21 / 21 / 21″ |
| Electrical bands | 96.0% | 95.5% | -0.4 | 95.5% | -0.4 | 21 / 20 / 20″ |
| Readout glow | 96.0% | 95.5% | -0.4 | 95.5% | -0.4 | 20 / 20 / 20″ |
| Haze | 95.5% | 95.1% | -0.4 | 95.1% | -0.4 | 22 / 23 / 23″ |
| Rolling shutter, 2 deg/s | 96.4% | 95.5% | -0.8 | 95.5% | -0.8 | 52 / 54 / 53″ |
| Strong glare | 86.6% | 78.9% | -7.7 | 79.8% | -6.9 | 22 / 21 / 21″ |
| **Mean** | 86.8% | 94.0% | +7.2 | 94.2% | +7.4 |  |

<!-- end -->

**Images are not flights.** The spiking trackers solve far more noisy images. In the flights, the cameras are normal and the
hard part is images with few stars, where the catalogue does better.

## Clear wins, ties and losses

Over the 29 windows: **chips clearly better** / tie / filter clearly better. In brackets: how many wins and losses keep their ★.
Windows and measures overlap a lot, so these are not independent.

<!-- table: score -->

| Measure | one AKD1500 against star catalogue | two AKD1500s against star catalogue | one AKD1500 against same star tracker | two AKD1500s against same star tracker |
| --- | --- | --- | --- | --- |
| Answers at all | **2** / 2 / 25 (2 / 25) | **2** / 3 / 24 (2 / 15) | **9** / 20 / 0 (8 / 0) | **8** / 21 / 0 (6 / 0) |
| Within 0.05° | **2** / 24 / 3 (1 / 0) | **3** / 26 / 0 (1 / 0) | **7** / 22 / 0 (1 / 0) | **7** / 22 / 0 (2 / 0) |
| Within 0.1° | **1** / 9 / 19 (1 / 19) | **1** / 8 / 20 (1 / 18) | **4** / 20 / 5 (2 / 0) | **4** / 23 / 2 (1 / 1) |
| Within 0.25° | **0** / 7 / 22 (0 / 21) | **0** / 6 / 23 (0 / 20) | **3** / 15 / 11 (1 / 1) | **3** / 20 / 6 (2 / 1) |
| Within 0.5° | **0** / 5 / 24 (0 / 22) | **0** / 6 / 23 (0 / 21) | **2** / 23 / 4 (2 / 2) | **3** / 23 / 3 (2 / 1) |
| Within 1° | **3** / 11 / 15 (2 / 7) | **3** / 15 / 11 (2 / 7) | **14** / 14 / 1 (10 / 0) | **14** / 14 / 1 (8 / 1) |
| Within 2° | **2** / 20 / 7 (2 / 5) | **2** / 21 / 6 (2 / 5) | **20** / 9 / 0 (13 / 0) | **19** / 9 / 1 (10 / 0) |
| Within 5° | **2** / 16 / 11 (2 / 5) | **2** / 22 / 5 (2 / 4) | **10** / 19 / 0 (5 / 0) | **11** / 18 / 0 (3 / 0) |
| Answer off by over 1° | **4** / 24 / 1 (2 / 0) | **2** / 24 / 3 (2 / 1) | **12** / 16 / 1 (7 / 0) | **12** / 16 / 1 (5 / 0) |
| Answer off by over 2° | **10** / 19 / 0 (4 / 0) | **6** / 21 / 2 (1 / 0) | **19** / 9 / 1 (10 / 0) | **17** / 11 / 1 (8 / 0) |
| Answer off by over 5° | **9** / 20 / 0 (1 / 0) | **9** / 20 / 0 (1 / 0) | **8** / 21 / 0 (2 / 0) | **9** / 20 / 0 (0 / 0) |
| Answer off by over 10° | **3** / 26 / 0 (1 / 0) | **3** / 26 / 0 (1 / 0) | **3** / 26 / 0 (1 / 0) | **3** / 26 / 0 (1 / 0) |
| Answer off by over 20° | **2** / 27 / 0 (0 / 0) | **2** / 27 / 0 (0 / 0) | **1** / 28 / 0 (0 / 0) | **1** / 28 / 0 (0 / 0) |
| Sure but wrong | **5** / 21 / 3 (2 / 0) | **6** / 21 / 2 (3 / 1) | **4** / 20 / 5 (2 / 1) | **4** / 22 / 3 (2 / 2) |
| Sure but wrong by over 5° | **3** / 26 / 0 (0 / 0) | **4** / 25 / 0 (0 / 0) | **1** / 28 / 0 (0 / 0) | **1** / 28 / 0 (0 / 0) |
| True error inside its own 3-sigma limit | **7** / 19 / 3 (2 / 0) | **7** / 20 / 2 (1 / 1) | **2** / 21 / 6 (2 / 4) | **4** / 18 / 7 (2 / 2) |
| Mean error | **8** / 21 / 0 (2 / 0) | **8** / 21 / 0 (3 / 0) | **13** / 16 / 0 (2 / 0) | **14** / 15 / 0 (4 / 0) |
| Root mean square error | **6** / 23 / 0 (2 / 0) | **12** / 17 / 0 (2 / 0) | **7** / 21 / 1 (1 / 0) | **12** / 17 / 0 (1 / 0) |
| Median error | **6** / 23 / 0 (4 / 0) | **4** / 25 / 0 (2 / 0) | **3** / 26 / 0 (1 / 0) | **2** / 27 / 0 (0 / 0) |
| 90% error | **3** / 25 / 1 (1 / 0) | **1** / 26 / 2 (0 / 0) | **11** / 18 / 0 (2 / 0) | **9** / 20 / 0 (1 / 0) |
| 95% error | **6** / 23 / 0 (0 / 0) | **3** / 26 / 0 (0 / 0) | **12** / 17 / 0 (0 / 0) | **10** / 19 / 0 (0 / 0) |
| 99% error | **3** / 26 / 0 (0 / 0) | **4** / 23 / 2 (0 / 0) | **3** / 26 / 0 (0 / 0) | **3** / 26 / 0 (0 / 0) |
| Median error, when both answer | **4** / 25 / 0 (0 / 0) | **0** / 28 / 1 (0 / 0) | **3** / 26 / 0 (1 / 0) | **3** / 26 / 0 (0 / 0) |
| 90% error, when both answer | **3** / 21 / 5 (2 / 0) | **2** / 21 / 6 (1 / 3) | **12** / 17 / 0 (4 / 0) | **10** / 19 / 0 (3 / 0) |
| 95% error, when both answer | **6** / 19 / 4 (1 / 4) | **4** / 21 / 4 (1 / 4) | **13** / 16 / 0 (1 / 0) | **11** / 18 / 0 (1 / 0) |
| 99% error, when both answer | **4** / 21 / 4 (3 / 4) | **5** / 20 / 4 (3 / 4) | **4** / 25 / 0 (3 / 0) | **4** / 25 / 0 (3 / 0) |
| Mean error, when both answer | **7** / 18 / 4 (4 / 4) | **9** / 16 / 4 (4 / 4) | **14** / 15 / 0 (5 / 0) | **15** / 14 / 0 (6 / 0) |
| Root mean square error, when both answer | **7** / 18 / 4 (3 / 3) | **13** / 12 / 4 (3 / 4) | **8** / 21 / 0 (3 / 0) | **14** / 15 / 0 (3 / 0) |

<!-- end -->

### Every clear win, listed

<details>
<summary>One AKD1500 against the fair Kalman filter</summary>

<!-- table: wins one -->

| Measure | Window | Fair Kalman filter, star catalogue | Spiking, one AKD1500 | Change (95% range) |
| --- | --- | --- | --- | --- |
| Answers at all | no star tracker | 68.7% | 70.3% | +1.6 (+0.3 to +3.4) ★ |
| Answers at all | no gyro, no star tracker | 63.4% | 70.3% | +7.0 (+3.8 to +10.5) ★ |
| Within 0.05° | all but the gyro silent, during | 21.3% | 26.0% | +4.6 (+0.5 to +9.0) |
| Within 0.05° | everything silent, during | 8.0% | 17.1% | +9.1 (+5.7 to +12.6) ★ |
| Within 0.1° | everything silent, during | 21.0% | 31.1% | +10.0 (+6.5 to +13.7) ★ |
| Within 1° | no star tracker | 41.0% | 50.9% | +9.8 (+5.8 to +14.2) ★ |
| Within 1° | no gyro, no star tracker | 39.4% | 45.1% | +5.7 (+2.3 to +9.2) ★ |
| Within 1° | star tracker knocked by 2 deg, during | 72.5% | 80.1% | +7.6 (+1.7 to +13.9) |
| Within 2° | no star tracker | 49.6% | 59.3% | +9.6 (+5.4 to +14.1) ★ |
| Within 2° | no gyro, no star tracker | 48.8% | 56.0% | +7.2 (+3.4 to +11.5) ★ |
| Within 5° | no star tracker | 57.3% | 64.4% | +7.1 (+3.0 to +11.4) ★ |
| Within 5° | no gyro, no star tracker | 56.5% | 63.5% | +6.9 (+3.5 to +10.6) ★ |
| Answer off by over 1° | no star tracker | 27.7% | 19.5% | -8.2 (-12.6 to -3.8) ★ |
| Answer off by over 1° | star tracker knocked by 2 deg, during | 20.8% | 8.3% | -12.5 (-17.9 to -7.5) ★ |
| Answer off by over 1° | star tracker knocked by 2 deg, after | 14.2% | 7.8% | -6.5 (-12.3 to -0.9) |
| Answer off by over 1° | star tracker knocked by 5 deg, during | 13.2% | 9.1% | -4.0 (-8.1 to -0.4) |
| Answer off by over 2° | everything | 7.0% | 4.2% | -2.8 (-5.4 to -0.5) |
| Answer off by over 2° | no star tracker | 19.1% | 11.0% | -8.0 (-12.7 to -3.4) ★ |
| Answer off by over 2° | gyro silent, during | 8.7% | 4.9% | -3.8 (-6.8 to -1.3) ★ |
| Answer off by over 2° | gyro and star tracker silent, during | 9.8% | 5.4% | -4.4 (-7.7 to -1.6) ★ |
| Answer off by over 2° | everything silent, during | 12.8% | 8.9% | -3.9 (-7.8 to -0.2) |
| Answer off by over 2° | gyro biased, during | 8.6% | 4.9% | -3.7 (-6.7 to -1.1) |
| Answer off by over 2° | star tracker knocked by 2 deg, during | 12.8% | 5.6% | -7.2 (-11.3 to -3.6) ★ |
| Answer off by over 2° | star tracker knocked by 5 deg, during | 11.9% | 6.5% | -5.4 (-9.5 to -1.7) |
| Answer off by over 2° | one magnetometer lies, during | 7.8% | 4.3% | -3.5 (-6.5 to -0.9) |
| Answer off by over 2° | random faults | 8.3% | 5.1% | -3.2 (-6.6 to -0.2) |
| Answer off by over 5° | everything | 4.8% | 2.0% | -2.8 (-5.5 to -0.4) |
| Answer off by over 5° | no star tracker | 11.4% | 5.9% | -5.5 (-9.6 to -1.5) |
| Answer off by over 5° | all but the gyro silent, after | 3.3% | 1.9% | -1.4 (-3.2 to -0.1) |
| Answer off by over 5° | everything silent, during | 8.8% | 4.2% | -4.6 (-8.9 to -0.7) |
| Answer off by over 5° | star tracker knocked by 2 deg, during | 5.6% | 2.2% | -3.4 (-6.7 to -0.5) |
| Answer off by over 5° | star tracker knocked by 5 deg, during | 7.8% | 2.8% | -5.0 (-8.7 to -1.7) ★ |
| Answer off by over 5° | one magnetometer lies, during | 5.3% | 2.3% | -3.0 (-6.2 to -0.2) |
| Answer off by over 5° | one magnetometer lies, after | 3.3% | 1.7% | -1.6 (-3.7 to -0.1) |
| Answer off by over 5° | random faults | 5.5% | 1.5% | -3.9 (-7.6 to -0.7) |
| Answer off by over 10° | no star tracker | 7.0% | 2.1% | -4.8 (-8.9 to -1.1) |
| Answer off by over 10° | one magnetometer | 3.1% | 0.4% | -2.7 (-5.2 to -0.6) ★ |
| Answer off by over 10° | random faults | 4.1% | 0.3% | -3.7 (-7.0 to -1.0) |
| Answer off by over 20° | everything silent, during | 1.4% | 0.0% | -1.3 (-3.2 to -0.0) |
| Answer off by over 20° | random faults | 1.3% | 0.0% | -1.3 (-3.3 to -0.0) |
| Sure but wrong | everything silent, during | 3.3% | 1.9% | -1.5 (-3.3 to -0.0) |
| Sure but wrong | star tracker knocked by 2 deg, during | 11.3% | 1.3% | -10.1 (-14.6 to -6.0) ★ |
| Sure but wrong | star tracker knocked by 2 deg, after | 8.4% | 2.0% | -6.3 (-11.6 to -1.3) |
| Sure but wrong | star tracker knocked by 5 deg, during | 4.1% | 1.4% | -2.7 (-5.3 to -0.6) |
| Sure but wrong | random faults | 2.4% | 0.3% | -2.1 (-3.9 to -0.6) ★ |
| Sure but wrong by over 5° | no gyro | 0.7% | 0.1% | -0.6 (-1.4 to -0.0) |
| Sure but wrong by over 5° | everything silent, during | 2.2% | 1.0% | -1.1 (-2.4 to -0.2) |
| Sure but wrong by over 5° | random faults | 1.1% | 0.0% | -1.1 (-2.5 to -0.1) |
| True error inside its own 3-sigma limit | no magnetometers | 98.4% | 99.5% | +1.1 (+0.1 to +2.3) |
| True error inside its own 3-sigma limit | gyro and star tracker only | 98.7% | 99.7% | +1.0 (+0.1 to +2.1) |
| True error inside its own 3-sigma limit | gyro biased, during | 98.1% | 99.8% | +1.7 (+0.3 to +3.6) |
| True error inside its own 3-sigma limit | star tracker knocked by 2 deg, during | 87.9% | 98.4% | +10.5 (+6.1 to +15.3) ★ |
| True error inside its own 3-sigma limit | star tracker knocked by 2 deg, after | 89.9% | 96.6% | +6.6 (+0.9 to +12.5) |
| True error inside its own 3-sigma limit | star tracker knocked by 5 deg, during | 95.7% | 98.2% | +2.5 (+0.3 to +5.3) |
| True error inside its own 3-sigma limit | random faults | 95.7% | 99.4% | +3.7 (+1.6 to +6.3) ★ |
| Mean error | no star tracker | 2.8° | 1.4° | 0.51× (0.37 to 0.69) ★ |
| Mean error | one magnetometer | 0.800° | 0.528° | 0.66× (0.46 to 0.99) |
| Mean error | gyro and star tracker silent, during | 1.0° | 0.585° | 0.58× (0.37 to 0.96) |
| Mean error | everything silent, during | 1.6° | 0.967° | 0.61× (0.41 to 0.92) |
| Mean error | star tracker knocked by 2 deg, during | 1.1° | 0.552° | 0.48× (0.29 to 0.76) ★ |
| Mean error | star tracker knocked by 2 deg, after | 0.725° | 0.464° | 0.64× (0.39 to 0.98) |
| Mean error | star tracker knocked by 5 deg, during | 1.1° | 0.617° | 0.56× (0.35 to 0.88) |
| Mean error | random faults | 1.4° | 0.526° | 0.38× (0.22 to 0.69) |
| Root mean square error | no star tracker | 5.9° | 3.0° | 0.51× (0.37 to 0.71) ★ |
| Root mean square error | one magnetometer | 2.8° | 1.6° | 0.56× (0.34 to 0.89) |
| Root mean square error | everything silent, during | 4.4° | 2.5° | 0.57× (0.35 to 0.91) |
| Root mean square error | star tracker knocked by 2 deg, during | 3.2° | 1.8° | 0.57× (0.26 to 0.99) |
| Root mean square error | star tracker knocked by 5 deg, during | 3.3° | 1.9° | 0.58× (0.31 to 0.97) |
| Root mean square error | random faults | 5.3° | 1.5° | 0.29× (0.15 to 0.54) ★ |
| Median error | no Sun sensors | 0.042° | 0.035° | 0.82× (0.75 to 0.89) ★ |
| Median error | no magnetometers | 0.042° | 0.035° | 0.82× (0.74 to 0.90) ★ |
| Median error | gyro and star tracker only | 0.042° | 0.035° | 0.82× (0.75 to 0.91) ★ |
| Median error | star tracker only | 0.040° | 0.034° | 0.86× (0.75 to 0.94) ★ |
| Median error | everything silent, during | 0.251° | 0.194° | 0.77× (0.66 to 0.95) |
| Median error | star tracker knocked by 2 deg, during | 0.093° | 0.071° | 0.76× (0.58 to 0.95) |
| 90% error | no star tracker | 10.1° | 4.5° | 0.44× (0.22 to 0.80) |
| 90% error | everything silent, during | 4.3° | 2.0° | 0.47× (0.26 to 0.98) |
| 90% error | star tracker knocked by 2 deg, during | 2.0° | 0.967° | 0.48× (0.26 to 0.81) ★ |
| 95% error | no star tracker | 14.4° | 6.5° | 0.45× (0.30 to 0.86) |
| 95% error | gyro silent, during | 5.4° | 2.2° | 0.40× (0.17 to 0.94) |
| 95% error | gyro and star tracker silent, during | 5.7° | 2.3° | 0.40× (0.20 to 0.92) |
| 95% error | star tracker knocked by 2 deg, during | 5.5° | 2.1° | 0.38× (0.18 to 0.96) |
| 95% error | star tracker knocked by 5 deg, during | 5.7° | 4.1° | 0.71× (0.20 to 0.95) |
| 95% error | random faults | 10.6° | 2.7° | 0.26× (0.13 to 0.76) |
| 99% error | no star tracker | 23.8° | 12.8° | 0.54× (0.32 to 0.82) |
| 99% error | one magnetometer | 14.7° | 9.2° | 0.63× (0.26 to 0.97) |
| 99% error | random faults | 24.1° | 9.1° | 0.38× (0.12 to 0.77) |
| Median error, when both answer | no Sun sensors | 0.038° | 0.035° | 0.91× (0.85 to 0.99) |
| Median error, when both answer | no magnetometers | 0.038° | 0.035° | 0.90× (0.83 to 0.99) |
| Median error, when both answer | gyro and star tracker only | 0.038° | 0.034° | 0.90× (0.83 to 0.99) |
| Median error, when both answer | everything silent, during | 0.235° | 0.194° | 0.83× (0.71 to 1.00) |
| 90% error, when both answer | no star tracker | 10.1° | 4.1° | 0.40× (0.19 to 0.73) ★ |
| 90% error, when both answer | no gyro, no star tracker | 5.4° | 2.9° | 0.55× (0.34 to 0.91) |
| 90% error, when both answer | star tracker knocked by 2 deg, during | 2.0° | 0.969° | 0.48× (0.22 to 0.80) ★ |
| 95% error, when both answer | no star tracker | 14.4° | 6.4° | 0.44× (0.28 to 0.83) |
| 95% error, when both answer | one magnetometer | 4.9° | 2.3° | 0.48× (0.22 to 0.99) |
| 95% error, when both answer | no gyro, no star tracker | 9.1° | 5.1° | 0.56× (0.33 to 0.78) |
| 95% error, when both answer | star tracker knocked by 2 deg, during | 6.1° | 2.1° | 0.35× (0.17 to 0.93) |
| 95% error, when both answer | star tracker knocked by 5 deg, during | 6.0° | 4.1° | 0.69× (0.20 to 0.95) |
| 95% error, when both answer | random faults | 10.9° | 2.3° | 0.21× (0.12 to 0.60) ★ |
| 99% error, when both answer | no star tracker | 23.8° | 12.3° | 0.52× (0.30 to 0.72) ★ |
| 99% error, when both answer | one magnetometer | 15.5° | 9.2° | 0.59× (0.25 to 0.93) |
| 99% error, when both answer | no gyro, no star tracker | 38.9° | 7.8° | 0.20× (0.06 to 0.77) ★ |
| 99% error, when both answer | random faults | 24.3° | 7.3° | 0.30× (0.10 to 0.39) ★ |
| Mean error, when both answer | no star tracker | 2.8° | 1.3° | 0.47× (0.35 to 0.64) ★ |
| Mean error, when both answer | one magnetometer | 0.836° | 0.524° | 0.63× (0.44 to 0.95) |
| Mean error, when both answer | no gyro, no star tracker | 2.8° | 1.2° | 0.42× (0.22 to 0.78) ★ |
| Mean error, when both answer | star tracker knocked by 2 deg, during | 1.2° | 0.554° | 0.48× (0.29 to 0.77) ★ |
| Mean error, when both answer | star tracker knocked by 2 deg, after | 0.741° | 0.465° | 0.63× (0.38 to 0.98) |
| Mean error, when both answer | star tracker knocked by 5 deg, during | 1.1° | 0.617° | 0.57× (0.35 to 0.91) |
| Mean error, when both answer | random faults | 1.4° | 0.443° | 0.32× (0.19 to 0.54) ★ |
| Root mean square error, when both answer | everything | 3.0° | 1.8° | 0.58× (0.26 to 0.99) |
| Root mean square error, when both answer | no star tracker | 5.9° | 2.7° | 0.47× (0.33 to 0.65) ★ |
| Root mean square error, when both answer | one magnetometer | 2.9° | 1.6° | 0.53× (0.32 to 0.85) |
| Root mean square error, when both answer | no gyro, no star tracker | 11.6° | 2.2° | 0.19× (0.10 to 0.70) ★ |
| Root mean square error, when both answer | star tracker knocked by 2 deg, during | 3.3° | 1.8° | 0.56× (0.25 to 0.97) |
| Root mean square error, when both answer | star tracker knocked by 5 deg, during | 3.3° | 1.9° | 0.58× (0.31 to 0.98) |
| Root mean square error, when both answer | random faults | 5.0° | 1.2° | 0.25× (0.14 to 0.45) ★ |

<!-- end -->

</details>

<details>
<summary>Two AKD1500s against the fair Kalman filter</summary>

<!-- table: wins two -->

| Measure | Window | Fair Kalman filter, star catalogue | Spiking, two AKD1500s | Change (95% range) |
| --- | --- | --- | --- | --- |
| Answers at all | no star tracker | 68.7% | 70.3% | +1.6 (+0.3 to +3.4) ★ |
| Answers at all | no gyro, no star tracker | 63.4% | 70.3% | +7.0 (+3.8 to +10.5) ★ |
| Within 0.05° | all but the gyro silent, during | 21.3% | 25.6% | +4.2 (+0.0 to +8.5) |
| Within 0.05° | gyro and star tracker silent, during | 18.3% | 23.3% | +5.0 (+1.1 to +8.9) |
| Within 0.05° | everything silent, during | 8.0% | 16.8% | +8.7 (+5.3 to +12.3) ★ |
| Within 0.1° | everything silent, during | 21.0% | 30.3% | +9.2 (+5.5 to +13.1) ★ |
| Within 1° | no star tracker | 41.0% | 51.2% | +10.2 (+6.1 to +14.7) ★ |
| Within 1° | no gyro, no star tracker | 39.4% | 45.0% | +5.6 (+2.1 to +9.2) ★ |
| Within 1° | star tracker knocked by 2 deg, during | 72.5% | 80.4% | +7.9 (+2.1 to +14.0) |
| Within 2° | no star tracker | 49.6% | 58.2% | +8.6 (+4.6 to +12.8) ★ |
| Within 2° | no gyro, no star tracker | 48.8% | 56.4% | +7.6 (+3.7 to +11.9) ★ |
| Within 5° | no star tracker | 57.3% | 64.6% | +7.3 (+3.3 to +11.6) ★ |
| Within 5° | no gyro, no star tracker | 56.5% | 63.4% | +6.8 (+3.3 to +10.6) ★ |
| Answer off by over 1° | no star tracker | 27.7% | 19.1% | -8.6 (-13.0 to -4.1) ★ |
| Answer off by over 1° | star tracker knocked by 2 deg, during | 20.8% | 10.1% | -10.7 (-15.9 to -5.8) ★ |
| Answer off by over 2° | no star tracker | 19.1% | 12.1% | -7.0 (-11.4 to -2.6) ★ |
| Answer off by over 2° | gyro silent, during | 8.7% | 5.9% | -2.8 (-5.8 to -0.2) |
| Answer off by over 2° | gyro biased, during | 8.6% | 6.2% | -2.4 (-5.3 to -0.0) |
| Answer off by over 2° | star tracker knocked by 2 deg, during | 12.8% | 7.7% | -5.0 (-9.2 to -1.2) |
| Answer off by over 2° | star tracker knocked by 5 deg, during | 11.9% | 7.7% | -4.2 (-8.2 to -0.5) |
| Answer off by over 2° | random faults | 8.3% | 4.9% | -3.4 (-6.7 to -0.3) |
| Answer off by over 5° | everything | 4.8% | 2.2% | -2.6 (-5.3 to -0.2) |
| Answer off by over 5° | no star tracker | 11.4% | 5.7% | -5.7 (-9.8 to -1.7) |
| Answer off by over 5° | all but the gyro silent, after | 3.3% | 1.8% | -1.5 (-3.5 to -0.1) |
| Answer off by over 5° | everything silent, during | 8.8% | 4.3% | -4.6 (-8.9 to -0.6) |
| Answer off by over 5° | star tracker knocked by 2 deg, during | 5.6% | 2.3% | -3.2 (-6.5 to -0.4) |
| Answer off by over 5° | star tracker knocked by 5 deg, during | 7.8% | 3.0% | -4.8 (-8.5 to -1.5) ★ |
| Answer off by over 5° | one magnetometer lies, during | 5.3% | 2.3% | -2.9 (-6.1 to -0.2) |
| Answer off by over 5° | one magnetometer lies, after | 3.3% | 1.7% | -1.6 (-3.7 to -0.0) |
| Answer off by over 5° | random faults | 5.5% | 1.5% | -4.0 (-7.6 to -0.8) |
| Answer off by over 10° | no star tracker | 7.0% | 2.0% | -5.0 (-9.0 to -1.3) |
| Answer off by over 10° | one magnetometer | 3.1% | 0.0% | -3.1 (-5.9 to -0.7) ★ |
| Answer off by over 10° | random faults | 4.1% | 0.1% | -4.0 (-7.2 to -1.4) |
| Answer off by over 20° | everything silent, during | 1.4% | 0.0% | -1.3 (-3.2 to -0.0) |
| Answer off by over 20° | random faults | 1.3% | 0.0% | -1.3 (-3.3 to -0.0) |
| Sure but wrong | no gyro | 0.9% | 0.2% | -0.7 (-1.6 to -0.1) |
| Sure but wrong | everything silent, during | 3.3% | 1.4% | -1.9 (-3.8 to -0.4) |
| Sure but wrong | star tracker knocked by 2 deg, during | 11.3% | 1.2% | -10.1 (-14.6 to -6.1) ★ |
| Sure but wrong | star tracker knocked by 2 deg, after | 8.4% | 2.1% | -6.3 (-11.6 to -1.3) |
| Sure but wrong | star tracker knocked by 5 deg, during | 4.1% | 1.1% | -3.0 (-5.5 to -0.9) ★ |
| Sure but wrong | random faults | 2.4% | 0.2% | -2.2 (-4.0 to -0.7) ★ |
| Sure but wrong by over 5° | no gyro | 0.7% | 0.0% | -0.7 (-1.4 to -0.1) |
| Sure but wrong by over 5° | everything silent, during | 2.2% | 0.8% | -1.4 (-2.8 to -0.3) |
| Sure but wrong by over 5° | star tracker knocked by 5 deg, during | 2.3% | 0.6% | -1.6 (-3.5 to -0.2) |
| Sure but wrong by over 5° | random faults | 1.1% | 0.0% | -1.1 (-2.5 to -0.1) |
| True error inside its own 3-sigma limit | no gyro | 98.8% | 99.7% | +0.9 (+0.1 to +1.9) |
| True error inside its own 3-sigma limit | everything silent, during | 96.3% | 98.3% | +2.0 (+0.4 to +4.1) |
| True error inside its own 3-sigma limit | gyro biased, during | 98.1% | 99.8% | +1.7 (+0.1 to +3.8) |
| True error inside its own 3-sigma limit | star tracker knocked by 2 deg, during | 87.9% | 98.5% | +10.7 (+6.4 to +15.5) ★ |
| True error inside its own 3-sigma limit | star tracker knocked by 2 deg, after | 89.9% | 96.8% | +6.8 (+1.2 to +12.7) |
| True error inside its own 3-sigma limit | star tracker knocked by 5 deg, during | 95.7% | 98.6% | +3.0 (+0.7 to +5.7) |
| True error inside its own 3-sigma limit | random faults | 95.7% | 99.0% | +3.3 (+1.0 to +6.0) |
| Mean error | everything | 0.799° | 0.486° | 0.61× (0.38 to 0.99) |
| Mean error | no star tracker | 2.8° | 1.4° | 0.50× (0.38 to 0.67) ★ |
| Mean error | one magnetometer | 0.800° | 0.517° | 0.65× (0.47 to 0.94) |
| Mean error | gyro and star tracker silent, during | 1.0° | 0.601° | 0.60× (0.39 to 0.96) |
| Mean error | everything silent, during | 1.6° | 0.980° | 0.62× (0.43 to 0.91) |
| Mean error | star tracker knocked by 2 deg, during | 1.1° | 0.570° | 0.50× (0.32 to 0.76) ★ |
| Mean error | star tracker knocked by 5 deg, during | 1.1° | 0.612° | 0.55× (0.36 to 0.86) |
| Mean error | random faults | 1.4° | 0.519° | 0.37× (0.22 to 0.66) ★ |
| Root mean square error | everything | 2.9° | 1.6° | 0.56× (0.29 to 0.92) |
| Root mean square error | no star tracker | 5.9° | 2.9° | 0.49× (0.36 to 0.67) ★ |
| Root mean square error | one magnetometer | 2.8° | 1.5° | 0.52× (0.35 to 0.80) |
| Root mean square error | all but the gyro silent, during | 3.5° | 1.9° | 0.55× (0.29 to 0.98) |
| Root mean square error | gyro silent, during | 3.1° | 1.7° | 0.54× (0.30 to 0.97) |
| Root mean square error | gyro and star tracker silent, during | 3.1° | 1.7° | 0.54× (0.31 to 0.96) |
| Root mean square error | everything silent, during | 4.4° | 2.4° | 0.54× (0.35 to 0.86) |
| Root mean square error | gyro biased, during | 3.0° | 1.7° | 0.55× (0.31 to 0.98) |
| Root mean square error | star tracker knocked by 2 deg, during | 3.2° | 1.7° | 0.53× (0.29 to 0.90) |
| Root mean square error | star tracker knocked by 5 deg, during | 3.3° | 1.8° | 0.55× (0.32 to 0.89) |
| Root mean square error | one magnetometer lies, during | 3.1° | 1.7° | 0.55× (0.28 to 0.98) |
| Root mean square error | random faults | 5.3° | 1.5° | 0.28× (0.15 to 0.49) ★ |
| Median error | no Sun sensors | 0.042° | 0.036° | 0.85× (0.78 to 0.94) |
| Median error | no magnetometers | 0.042° | 0.036° | 0.85× (0.78 to 0.94) ★ |
| Median error | gyro and star tracker only | 0.042° | 0.036° | 0.86× (0.79 to 0.96) |
| Median error | star tracker only | 0.040° | 0.035° | 0.87× (0.76 to 0.95) ★ |
| 90% error | no star tracker | 10.1° | 4.3° | 0.42× (0.23 to 0.78) |
| 95% error | no star tracker | 14.4° | 6.7° | 0.46× (0.31 to 0.78) |
| 95% error | star tracker knocked by 5 deg, during | 5.7° | 3.0° | 0.53× (0.23 to 0.96) |
| 95% error | random faults | 10.6° | 2.7° | 0.25× (0.13 to 0.73) |
| 99% error | no star tracker | 23.8° | 11.5° | 0.48× (0.32 to 0.78) |
| 99% error | one magnetometer | 14.7° | 7.9° | 0.54× (0.28 to 0.87) |
| 99% error | everything silent, during | 22.2° | 11.6° | 0.52× (0.34 to 0.93) |
| 99% error | random faults | 24.1° | 8.6° | 0.36× (0.11 to 0.70) |
| 90% error, when both answer | no star tracker | 10.1° | 3.7° | 0.37× (0.21 to 0.71) ★ |
| 90% error, when both answer | no gyro, no star tracker | 5.4° | 2.9° | 0.54× (0.33 to 0.91) |
| 95% error, when both answer | no star tracker | 14.4° | 6.6° | 0.46× (0.28 to 0.75) |
| 95% error, when both answer | no gyro, no star tracker | 9.1° | 5.2° | 0.57× (0.32 to 0.78) |
| 95% error, when both answer | star tracker knocked by 5 deg, during | 5.9° | 3.1° | 0.52× (0.22 to 0.95) |
| 95% error, when both answer | random faults | 10.9° | 2.3° | 0.21× (0.12 to 0.61) ★ |
| 99% error, when both answer | no star tracker | 23.8° | 11.1° | 0.47× (0.30 to 0.65) ★ |
| 99% error, when both answer | one magnetometer | 15.3° | 7.9° | 0.52× (0.27 to 0.84) |
| 99% error, when both answer | no gyro, no star tracker | 38.9° | 7.3° | 0.19× (0.06 to 0.76) ★ |
| 99% error, when both answer | everything silent, during | 20.4° | 11.6° | 0.57× (0.37 to 0.99) |
| 99% error, when both answer | random faults | 24.1° | 8.3° | 0.34× (0.09 to 0.41) ★ |
| Mean error, when both answer | everything | 0.822° | 0.486° | 0.59× (0.37 to 0.97) |
| Mean error, when both answer | no star tracker | 2.8° | 1.3° | 0.46× (0.35 to 0.62) ★ |
| Mean error, when both answer | one magnetometer | 0.821° | 0.513° | 0.62× (0.46 to 0.92) |
| Mean error, when both answer | no gyro, no star tracker | 2.8° | 1.2° | 0.42× (0.22 to 0.77) ★ |
| Mean error, when both answer | star tracker knocked by 2 deg, during | 1.2° | 0.571° | 0.49× (0.32 to 0.75) ★ |
| Mean error, when both answer | star tracker knocked by 2 deg, after | 0.739° | 0.482° | 0.65× (0.42 to 0.99) |
| Mean error, when both answer | star tracker knocked by 5 deg, during | 1.1° | 0.612° | 0.56× (0.36 to 0.87) |
| Mean error, when both answer | one magnetometer lies, during | 0.892° | 0.514° | 0.58× (0.35 to 0.99) |
| Mean error, when both answer | random faults | 1.4° | 0.445° | 0.32× (0.20 to 0.55) ★ |
| Root mean square error, when both answer | everything | 3.0° | 1.6° | 0.55× (0.28 to 0.90) |
| Root mean square error, when both answer | no star tracker | 5.9° | 2.6° | 0.45× (0.33 to 0.60) ★ |
| Root mean square error, when both answer | one magnetometer | 2.9° | 1.5° | 0.51× (0.34 to 0.78) |
| Root mean square error, when both answer | no gyro, no star tracker | 11.6° | 2.1° | 0.18× (0.10 to 0.68) ★ |
| Root mean square error, when both answer | all but the gyro silent, during | 3.5° | 1.9° | 0.54× (0.28 to 0.96) |
| Root mean square error, when both answer | gyro silent, during | 3.1° | 1.7° | 0.53× (0.29 to 0.98) |
| Root mean square error, when both answer | gyro and star tracker silent, during | 3.1° | 1.7° | 0.54× (0.30 to 0.98) |
| Root mean square error, when both answer | everything silent, during | 3.9° | 2.4° | 0.62× (0.41 to 0.96) |
| Root mean square error, when both answer | gyro biased, during | 3.1° | 1.7° | 0.54× (0.31 to 0.98) |
| Root mean square error, when both answer | star tracker knocked by 2 deg, during | 3.2° | 1.7° | 0.53× (0.28 to 0.89) |
| Root mean square error, when both answer | star tracker knocked by 5 deg, during | 3.3° | 1.8° | 0.54× (0.32 to 0.89) |
| Root mean square error, when both answer | one magnetometer lies, during | 3.1° | 1.7° | 0.54× (0.27 to 0.96) |
| Root mean square error, when both answer | random faults | 4.9° | 1.2° | 0.25× (0.14 to 0.42) ★ |

<!-- end -->

</details>

<details>
<summary>One AKD1500 against the filter with the same star tracker</summary>

<!-- table: wins one_same -->

| Measure | Window | Fair Kalman filter, star tracker of one AKD1500 | Spiking, one AKD1500 | Change (95% range) |
| --- | --- | --- | --- | --- |
| Answers at all | no star tracker | 68.7% | 70.3% | +1.6 (+0.3 to +3.4) ★ |
| Answers at all | no gyro | 86.3% | 88.6% | +2.3 (+0.5 to +4.7) ★ |
| Answers at all | one magnetometer | 88.5% | 88.6% | +0.1 (+0.0 to +0.3) |
| Answers at all | star tracker only | 59.4% | 60.3% | +0.9 (+0.1 to +2.2) ★ |
| Answers at all | no gyro, no star tracker | 63.4% | 70.3% | +7.0 (+3.8 to +10.5) ★ |
| Answers at all | star tracker 5 deg out of line | 88.8% | 88.9% | +0.1 (+0.0 to +0.2) ★ |
| Answers at all | gyro frozen, during | 88.2% | 88.4% | +0.2 (+0.1 to +0.3) ★ |
| Answers at all | star tracker knocked by 2 deg, during | 88.1% | 88.4% | +0.3 (+0.2 to +0.5) ★ |
| Answers at all | random faults | 70.1% | 76.3% | +6.2 (+2.9 to +10.2) ★ |
| Within 0.05° | all but the gyro silent, during | 22.3% | 26.0% | +3.6 (+0.5 to +6.9) |
| Within 0.05° | gyro and star tracker silent, during | 18.3% | 22.1% | +3.8 (+0.2 to +7.7) |
| Within 0.05° | everything silent, during | 9.3% | 17.1% | +7.7 (+4.6 to +11.1) ★ |
| Within 0.05° | star tracker knocked by 2 deg, during | 23.5% | 30.6% | +7.1 (+2.6 to +11.6) |
| Within 0.05° | star tracker knocked by 2 deg, after | 37.7% | 43.9% | +6.3 (+1.8 to +11.2) |
| Within 0.05° | star tracker knocked by 5 deg, during | 26.5% | 31.1% | +4.6 (+0.2 to +8.9) |
| Within 0.05° | random faults | 33.5% | 35.5% | +2.0 (+0.1 to +3.9) |
| Within 0.1° | gyro and star tracker silent, during | 38.2% | 41.7% | +3.6 (+0.1 to +7.1) |
| Within 0.1° | everything silent, during | 22.4% | 31.1% | +8.6 (+5.7 to +11.8) ★ |
| Within 0.1° | star tracker knocked by 2 deg, during | 43.8% | 52.2% | +8.4 (+3.6 to +13.3) ★ |
| Within 0.1° | random faults | 42.4% | 44.8% | +2.4 (+0.2 to +4.7) |
| Within 0.25° | everything silent, during | 44.7% | 48.6% | +3.8 (+1.6 to +6.4) ★ |
| Within 0.25° | star tracker knocked by 2 deg, during | 57.8% | 64.3% | +6.5 (+1.1 to +12.0) |
| Within 0.25° | random faults | 50.6% | 54.5% | +3.9 (+1.0 to +7.1) |
| Within 0.5° | star tracker knocked by 2 deg, during | 63.1% | 71.7% | +8.6 (+4.0 to +13.4) ★ |
| Within 0.5° | random faults | 55.9% | 62.1% | +6.2 (+3.0 to +9.8) ★ |
| Within 1° | everything | 78.1% | 81.6% | +3.5 (+1.2 to +6.1) ★ |
| Within 1° | no star tracker | 41.0% | 50.9% | +9.8 (+5.8 to +14.2) ★ |
| Within 1° | one magnetometer | 76.5% | 78.6% | +2.1 (+0.3 to +4.0) |
| Within 1° | no gyro, no star tracker | 39.4% | 45.1% | +5.7 (+2.3 to +9.2) ★ |
| Within 1° | gyro silent, during | 76.8% | 80.9% | +4.1 (+1.3 to +7.3) ★ |
| Within 1° | gyro silent, after | 81.9% | 84.1% | +2.2 (+0.3 to +4.7) |
| Within 1° | gyro and star tracker silent, during | 75.2% | 79.3% | +4.1 (+1.3 to +7.3) ★ |
| Within 1° | gyro biased, during | 76.8% | 80.5% | +3.7 (+1.2 to +6.6) ★ |
| Within 1° | star tracker knocked by 2 deg, during | 68.1% | 80.1% | +12.1 (+7.5 to +17.1) ★ |
| Within 1° | star tracker knocked by 2 deg, after | 74.5% | 81.8% | +7.4 (+2.2 to +12.8) |
| Within 1° | star tracker knocked by 5 deg, during | 74.5% | 80.0% | +5.5 (+2.4 to +9.1) ★ |
| Within 1° | one magnetometer lies, during | 77.1% | 81.3% | +4.1 (+1.3 to +7.3) ★ |
| Within 1° | one magnetometer lies, after | 81.7% | 84.3% | +2.6 (+0.6 to +5.1) |
| Within 1° | random faults | 59.2% | 68.0% | +8.7 (+5.0 to +12.9) ★ |
| Within 2° | everything | 80.2% | 84.4% | +4.2 (+1.7 to +7.1) ★ |
| Within 2° | no star tracker | 49.6% | 59.3% | +9.6 (+5.4 to +14.1) ★ |
| Within 2° | one magnetometer | 80.1% | 83.4% | +3.2 (+1.0 to +5.7) ★ |
| Within 2° | no gyro, no star tracker | 48.8% | 56.0% | +7.2 (+3.4 to +11.5) ★ |
| Within 2° | all but the gyro silent, during | 77.0% | 82.2% | +5.2 (+1.5 to +9.1) |
| Within 2° | all but the gyro silent, after | 83.6% | 86.5% | +2.9 (+0.8 to +5.5) ★ |
| Within 2° | gyro silent, during | 78.7% | 83.5% | +4.8 (+1.9 to +8.0) ★ |
| Within 2° | gyro silent, after | 83.4% | 86.3% | +2.8 (+0.7 to +5.4) |
| Within 2° | gyro and star tracker silent, during | 77.3% | 82.1% | +4.8 (+1.8 to +8.1) ★ |
| Within 2° | gyro and star tracker silent, after | 83.4% | 85.9% | +2.4 (+0.2 to +5.1) |
| Within 2° | everything silent, during | 74.2% | 78.6% | +4.4 (+1.1 to +8.1) |
| Within 2° | everything silent, after | 83.5% | 86.2% | +2.7 (+0.6 to +5.2) ★ |
| Within 2° | gyro biased, during | 79.0% | 83.5% | +4.5 (+1.7 to +7.6) ★ |
| Within 2° | gyro biased, after | 83.6% | 85.8% | +2.2 (+0.1 to +4.9) |
| Within 2° | star tracker knocked by 2 deg, during | 74.1% | 82.9% | +8.7 (+4.9 to +12.9) ★ |
| Within 2° | star tracker knocked by 2 deg, after | 81.2% | 84.9% | +3.8 (+0.2 to +7.4) |
| Within 2° | star tracker knocked by 5 deg, during | 76.5% | 82.7% | +6.1 (+2.7 to +9.9) ★ |
| Within 2° | one magnetometer lies, during | 79.2% | 84.1% | +4.8 (+1.9 to +8.1) ★ |
| Within 2° | one magnetometer lies, after | 83.4% | 86.4% | +3.0 (+0.7 to +5.9) |
| Within 2° | random faults | 61.9% | 71.3% | +9.3 (+5.3 to +13.8) ★ |
| Within 5° | everything | 83.2% | 86.6% | +3.3 (+0.7 to +6.3) |
| Within 5° | no star tracker | 57.3% | 64.4% | +7.1 (+3.0 to +11.4) ★ |
| Within 5° | no gyro, no star tracker | 56.5% | 63.5% | +6.9 (+3.5 to +10.6) ★ |
| Within 5° | all but the gyro silent, after | 85.6% | 87.7% | +2.1 (+0.3 to +4.4) ★ |
| Within 5° | gyro frozen, during | 82.7% | 85.1% | +2.4 (+0.1 to +5.0) |
| Within 5° | star tracker knocked by 2 deg, during | 82.3% | 86.2% | +3.9 (+1.0 to +7.2) |
| Within 5° | star tracker knocked by 5 deg, during | 81.3% | 86.3% | +5.0 (+1.7 to +8.6) ★ |
| Within 5° | one magnetometer lies, during | 82.9% | 86.1% | +3.2 (+0.4 to +6.4) |
| Within 5° | one magnetometer lies, after | 85.9% | 87.9% | +2.0 (+0.3 to +4.1) |
| Within 5° | random faults | 65.1% | 74.8% | +9.7 (+5.5 to +14.3) ★ |
| Answer off by over 1° | everything | 10.4% | 7.0% | -3.4 (-6.0 to -1.2) ★ |
| Answer off by over 1° | no star tracker | 27.7% | 19.5% | -8.2 (-12.6 to -3.8) ★ |
| Answer off by over 1° | one magnetometer | 12.0% | 10.0% | -1.9 (-3.8 to -0.2) |
| Answer off by over 1° | gyro silent, during | 11.6% | 7.5% | -4.1 (-7.3 to -1.3) ★ |
| Answer off by over 1° | gyro silent, after | 7.7% | 5.5% | -2.2 (-4.7 to -0.3) |
| Answer off by over 1° | gyro and star tracker silent, during | 12.3% | 8.2% | -4.1 (-7.3 to -1.3) ★ |
| Answer off by over 1° | gyro biased, during | 11.6% | 7.9% | -3.7 (-6.5 to -1.2) |
| Answer off by over 1° | star tracker knocked by 2 deg, during | 20.0% | 8.3% | -11.7 (-16.7 to -7.3) ★ |
| Answer off by over 1° | star tracker knocked by 2 deg, after | 15.1% | 7.8% | -7.3 (-12.8 to -2.2) |
| Answer off by over 1° | star tracker knocked by 5 deg, during | 14.6% | 9.1% | -5.5 (-8.9 to -2.4) ★ |
| Answer off by over 1° | one magnetometer lies, during | 11.3% | 7.1% | -4.1 (-7.3 to -1.3) ★ |
| Answer off by over 1° | one magnetometer lies, after | 7.9% | 5.3% | -2.6 (-5.1 to -0.6) |
| Answer off by over 2° | everything | 8.3% | 4.2% | -4.2 (-7.0 to -1.7) ★ |
| Answer off by over 2° | no star tracker | 19.1% | 11.0% | -8.0 (-12.7 to -3.4) ★ |
| Answer off by over 2° | one magnetometer | 8.3% | 5.2% | -3.1 (-5.6 to -0.9) |
| Answer off by over 2° | all but the gyro silent, during | 10.5% | 5.3% | -5.2 (-9.1 to -1.5) |
| Answer off by over 2° | all but the gyro silent, after | 6.0% | 3.1% | -2.9 (-5.5 to -0.8) ★ |
| Answer off by over 2° | gyro silent, during | 9.6% | 4.9% | -4.8 (-8.0 to -1.9) ★ |
| Answer off by over 2° | gyro silent, after | 6.1% | 3.3% | -2.8 (-5.4 to -0.7) |
| Answer off by over 2° | gyro and star tracker silent, during | 10.2% | 5.4% | -4.8 (-8.1 to -1.8) ★ |
| Answer off by over 2° | gyro and star tracker silent, after | 6.1% | 3.7% | -2.4 (-5.1 to -0.2) |
| Answer off by over 2° | everything silent, during | 13.3% | 8.9% | -4.4 (-8.1 to -1.1) |
| Answer off by over 2° | everything silent, after | 6.1% | 3.4% | -2.7 (-5.2 to -0.6) ★ |
| Answer off by over 2° | gyro biased, during | 9.3% | 4.9% | -4.4 (-7.5 to -1.7) ★ |
| Answer off by over 2° | gyro biased, after | 6.0% | 3.8% | -2.2 (-4.9 to -0.1) |
| Answer off by over 2° | star tracker knocked by 2 deg, during | 13.9% | 5.6% | -8.4 (-12.5 to -4.6) ★ |
| Answer off by over 2° | star tracker knocked by 2 deg, after | 8.4% | 4.6% | -3.7 (-7.4 to -0.2) |
| Answer off by over 2° | star tracker knocked by 5 deg, during | 12.5% | 6.5% | -6.1 (-9.8 to -2.7) ★ |
| Answer off by over 2° | one magnetometer lies, during | 9.2% | 4.3% | -4.8 (-8.1 to -1.9) ★ |
| Answer off by over 2° | one magnetometer lies, after | 6.2% | 3.2% | -3.0 (-5.9 to -0.7) |
| Answer off by over 2° | random faults | 8.2% | 5.1% | -3.1 (-6.4 to -0.2) |
| Answer off by over 5° | everything | 5.3% | 2.0% | -3.3 (-6.2 to -0.7) |
| Answer off by over 5° | no star tracker | 11.4% | 5.9% | -5.5 (-9.6 to -1.5) |
| Answer off by over 5° | all but the gyro silent, after | 4.0% | 1.9% | -2.1 (-4.4 to -0.3) ★ |
| Answer off by over 5° | star tracker knocked by 2 deg, during | 5.7% | 2.2% | -3.5 (-6.9 to -0.7) |
| Answer off by over 5° | star tracker knocked by 5 deg, during | 7.8% | 2.8% | -4.9 (-8.5 to -1.6) ★ |
| Answer off by over 5° | one magnetometer lies, during | 5.5% | 2.3% | -3.2 (-6.4 to -0.4) |
| Answer off by over 5° | one magnetometer lies, after | 3.7% | 1.7% | -2.0 (-4.1 to -0.3) |
| Answer off by over 5° | random faults | 5.0% | 1.5% | -3.5 (-7.0 to -0.4) |
| Answer off by over 10° | no star tracker | 7.0% | 2.1% | -4.8 (-8.9 to -1.1) |
| Answer off by over 10° | one magnetometer | 3.1% | 0.4% | -2.7 (-5.2 to -0.6) ★ |
| Answer off by over 10° | random faults | 3.7% | 0.3% | -3.4 (-6.6 to -0.9) |
| Answer off by over 20° | random faults | 0.9% | 0.0% | -0.9 (-2.5 to -0.0) |
| Sure but wrong | star tracker knocked by 2 deg, during | 8.5% | 1.3% | -7.2 (-11.3 to -3.5) ★ |
| Sure but wrong | star tracker knocked by 2 deg, after | 7.4% | 2.0% | -5.3 (-10.3 to -0.5) |
| Sure but wrong | star tracker knocked by 5 deg, during | 3.4% | 1.4% | -2.0 (-4.2 to -0.2) |
| Sure but wrong | random faults | 2.1% | 0.3% | -1.8 (-3.3 to -0.5) ★ |
| Sure but wrong by over 5° | random faults | 0.7% | 0.0% | -0.7 (-1.9 to -0.0) |
| True error inside its own 3-sigma limit | star tracker knocked by 2 deg, during | 90.2% | 98.4% | +8.2 (+4.0 to +12.9) ★ |
| True error inside its own 3-sigma limit | random faults | 95.6% | 99.4% | +3.8 (+1.5 to +6.4) ★ |
| Mean error | everything | 0.928° | 0.497° | 0.54× (0.32 to 0.87) |
| Mean error | no star tracker | 2.8° | 1.4° | 0.51× (0.37 to 0.69) ★ |
| Mean error | one magnetometer | 0.923° | 0.528° | 0.57× (0.40 to 0.84) |
| Mean error | all but the gyro silent, during | 1.2° | 0.634° | 0.53× (0.31 to 0.89) |
| Mean error | gyro silent, during | 0.994° | 0.528° | 0.53× (0.32 to 0.90) |
| Mean error | gyro and star tracker silent, during | 1.1° | 0.585° | 0.55× (0.35 to 0.90) |
| Mean error | everything silent, during | 1.5° | 0.967° | 0.64× (0.44 to 0.94) |
| Mean error | gyro biased, during | 0.979° | 0.538° | 0.55× (0.34 to 0.93) |
| Mean error | star tracker knocked by 2 deg, during | 1.2° | 0.552° | 0.45× (0.28 to 0.70) ★ |
| Mean error | star tracker knocked by 2 deg, after | 0.806° | 0.464° | 0.58× (0.36 to 0.87) |
| Mean error | star tracker knocked by 5 deg, during | 1.2° | 0.617° | 0.52× (0.33 to 0.79) |
| Mean error | one magnetometer lies, during | 0.993° | 0.520° | 0.52× (0.31 to 0.89) |
| Mean error | random faults | 1.3° | 0.526° | 0.41× (0.26 to 0.70) |
| Root mean square error | everything | 3.1° | 1.8° | 0.57× (0.26 to 0.95) |
| Root mean square error | no star tracker | 5.9° | 3.0° | 0.51× (0.37 to 0.71) ★ |
| Root mean square error | one magnetometer | 3.0° | 1.6° | 0.53× (0.32 to 0.84) |
| Root mean square error | all but the gyro silent, during | 3.6° | 2.0° | 0.55× (0.24 to 0.99) |
| Root mean square error | star tracker knocked by 2 deg, during | 3.3° | 1.8° | 0.55× (0.25 to 0.95) |
| Root mean square error | star tracker knocked by 5 deg, during | 3.4° | 1.9° | 0.57× (0.30 to 0.94) |
| Root mean square error | random faults | 4.1° | 1.5° | 0.38× (0.23 to 0.64) |
| Median error | gyro and star tracker only | 0.036° | 0.035° | 0.97× (0.94 to 1.00) |
| Median error | everything silent, during | 0.241° | 0.194° | 0.80× (0.71 to 0.93) |
| Median error | star tracker knocked by 2 deg, during | 0.101° | 0.071° | 0.70× (0.49 to 0.86) ★ |
| 90% error | no star tracker | 10.1° | 4.5° | 0.44× (0.22 to 0.80) |
| 90% error | one magnetometer | 1.7° | 1.2° | 0.68× (0.31 to 0.97) |
| 90% error | gyro silent, during | 2.5° | 0.896° | 0.36× (0.21 to 0.95) |
| 90% error | gyro and star tracker silent, during | 2.7° | 0.953° | 0.35× (0.22 to 0.92) |
| 90% error | everything silent, during | 4.2° | 2.0° | 0.48× (0.28 to 0.88) |
| 90% error | gyro biased, during | 2.2° | 0.946° | 0.44× (0.23 to 0.98) |
| 90% error | star tracker knocked by 2 deg, during | 2.4° | 0.967° | 0.40× (0.21 to 0.74) ★ |
| 90% error | star tracker knocked by 2 deg, after | 2.0° | 0.809° | 0.41× (0.24 to 0.94) |
| 90% error | star tracker knocked by 5 deg, during | 4.7° | 1.0° | 0.22× (0.16 to 0.69) ★ |
| 90% error | one magnetometer lies, during | 2.2° | 0.825° | 0.37× (0.19 to 0.99) |
| 90% error | random faults | 3.1° | 1.2° | 0.40× (0.14 to 0.86) |
| 95% error | everything | 5.8° | 1.8° | 0.31× (0.15 to 0.77) |
| 95% error | no star tracker | 14.4° | 6.5° | 0.45× (0.30 to 0.86) |
| 95% error | one magnetometer | 5.1° | 2.3° | 0.46× (0.22 to 0.89) |
| 95% error | gyro silent, during | 5.7° | 2.2° | 0.38× (0.17 to 0.86) |
| 95% error | gyro and star tracker silent, during | 5.8° | 2.3° | 0.40× (0.19 to 0.88) |
| 95% error | everything silent, after | 4.1° | 1.3° | 0.32× (0.17 to 0.99) |
| 95% error | gyro biased, during | 5.8° | 2.2° | 0.38× (0.18 to 0.88) |
| 95% error | star tracker knocked by 2 deg, during | 6.1° | 2.1° | 0.35× (0.17 to 0.78) |
| 95% error | star tracker knocked by 2 deg, after | 3.7° | 2.0° | 0.55× (0.24 to 1.00) |
| 95% error | star tracker knocked by 5 deg, during | 6.0° | 4.1° | 0.68× (0.19 to 0.93) |
| 95% error | one magnetometer lies, during | 5.9° | 2.0° | 0.34× (0.16 to 0.79) |
| 95% error | random faults | 10.6° | 2.7° | 0.26× (0.13 to 0.73) |
| 99% error | no star tracker | 23.8° | 12.8° | 0.54× (0.32 to 0.82) |
| 99% error | one magnetometer | 15.5° | 9.2° | 0.59× (0.25 to 0.93) |
| 99% error | random faults | 22.0° | 9.1° | 0.42× (0.22 to 0.79) |
| Median error, when both answer | gyro and star tracker only | 0.036° | 0.034° | 0.97× (0.94 to 0.99) |
| Median error, when both answer | everything silent, during | 0.241° | 0.194° | 0.80× (0.71 to 0.93) |
| Median error, when both answer | star tracker knocked by 2 deg, during | 0.101° | 0.071° | 0.70× (0.49 to 0.86) ★ |
| 90% error, when both answer | no star tracker | 10.1° | 4.1° | 0.40× (0.19 to 0.73) ★ |
| 90% error, when both answer | one magnetometer | 1.7° | 1.2° | 0.67× (0.31 to 0.96) |
| 90% error, when both answer | no gyro, no star tracker | 5.4° | 2.9° | 0.55× (0.34 to 0.91) |
| 90% error, when both answer | gyro silent, during | 2.5° | 0.896° | 0.36× (0.21 to 0.94) |
| 90% error, when both answer | gyro and star tracker silent, during | 2.7° | 0.953° | 0.35× (0.22 to 0.92) |
| 90% error, when both answer | everything silent, during | 4.2° | 2.0° | 0.48× (0.28 to 0.88) |
| 90% error, when both answer | gyro biased, during | 2.2° | 0.946° | 0.44× (0.23 to 0.98) |
| 90% error, when both answer | star tracker knocked by 2 deg, during | 2.4° | 0.968° | 0.40× (0.21 to 0.74) ★ |
| 90% error, when both answer | star tracker knocked by 2 deg, after | 2.0° | 0.809° | 0.41× (0.24 to 0.94) |
| 90% error, when both answer | star tracker knocked by 5 deg, during | 4.7° | 1.1° | 0.22× (0.16 to 0.69) ★ |
| 90% error, when both answer | one magnetometer lies, during | 2.2° | 0.825° | 0.37× (0.19 to 0.99) |
| 90% error, when both answer | random faults | 3.1° | 0.948° | 0.31× (0.13 to 0.72) ★ |
| 95% error, when both answer | everything | 5.8° | 1.8° | 0.31× (0.15 to 0.77) |
| 95% error, when both answer | no star tracker | 14.4° | 6.4° | 0.44× (0.28 to 0.83) |
| 95% error, when both answer | one magnetometer | 5.1° | 2.3° | 0.46× (0.22 to 0.88) |
| 95% error, when both answer | no gyro, no star tracker | 9.1° | 5.1° | 0.56× (0.33 to 0.78) |
| 95% error, when both answer | gyro silent, during | 5.7° | 2.2° | 0.38× (0.17 to 0.86) |
| 95% error, when both answer | gyro and star tracker silent, during | 5.8° | 2.3° | 0.40× (0.19 to 0.88) |
| 95% error, when both answer | everything silent, after | 4.1° | 1.3° | 0.32× (0.17 to 0.99) |
| 95% error, when both answer | gyro biased, during | 5.8° | 2.2° | 0.38× (0.18 to 0.88) |
| 95% error, when both answer | star tracker knocked by 2 deg, during | 6.1° | 2.1° | 0.35× (0.17 to 0.78) |
| 95% error, when both answer | star tracker knocked by 2 deg, after | 3.7° | 2.0° | 0.55× (0.24 to 1.00) |
| 95% error, when both answer | star tracker knocked by 5 deg, during | 6.0° | 4.1° | 0.68× (0.19 to 0.93) |
| 95% error, when both answer | one magnetometer lies, during | 5.9° | 2.0° | 0.34× (0.16 to 0.79) |
| 95% error, when both answer | random faults | 10.6° | 2.5° | 0.23× (0.11 to 0.57) ★ |
| 99% error, when both answer | no star tracker | 23.8° | 12.3° | 0.52× (0.30 to 0.72) ★ |
| 99% error, when both answer | one magnetometer | 15.5° | 9.2° | 0.59× (0.25 to 0.93) |
| 99% error, when both answer | no gyro, no star tracker | 38.9° | 7.8° | 0.20× (0.06 to 0.77) ★ |
| 99% error, when both answer | random faults | 22.0° | 7.4° | 0.33× (0.21 to 0.38) ★ |
| Mean error, when both answer | everything | 0.928° | 0.497° | 0.54× (0.32 to 0.87) |
| Mean error, when both answer | no star tracker | 2.8° | 1.3° | 0.47× (0.35 to 0.64) ★ |
| Mean error, when both answer | one magnetometer | 0.923° | 0.524° | 0.57× (0.40 to 0.84) |
| Mean error, when both answer | no gyro, no star tracker | 2.8° | 1.2° | 0.42× (0.22 to 0.78) ★ |
| Mean error, when both answer | all but the gyro silent, during | 1.2° | 0.634° | 0.53× (0.31 to 0.89) |
| Mean error, when both answer | gyro silent, during | 0.994° | 0.528° | 0.53× (0.32 to 0.90) |
| Mean error, when both answer | gyro and star tracker silent, during | 1.1° | 0.585° | 0.55× (0.35 to 0.90) |
| Mean error, when both answer | everything silent, during | 1.5° | 0.967° | 0.64× (0.44 to 0.94) |
| Mean error, when both answer | gyro biased, during | 0.979° | 0.539° | 0.55× (0.34 to 0.93) |
| Mean error, when both answer | star tracker knocked by 2 deg, during | 1.2° | 0.554° | 0.45× (0.28 to 0.71) ★ |
| Mean error, when both answer | star tracker knocked by 2 deg, after | 0.806° | 0.465° | 0.58× (0.36 to 0.87) |
| Mean error, when both answer | star tracker knocked by 5 deg, during | 1.2° | 0.617° | 0.52× (0.33 to 0.79) ★ |
| Mean error, when both answer | one magnetometer lies, during | 0.993° | 0.520° | 0.52× (0.31 to 0.89) |
| Mean error, when both answer | random faults | 1.3° | 0.432° | 0.34× (0.23 to 0.50) ★ |
| Root mean square error, when both answer | everything | 3.1° | 1.8° | 0.57× (0.26 to 0.95) |
| Root mean square error, when both answer | no star tracker | 5.9° | 2.7° | 0.47× (0.33 to 0.65) ★ |
| Root mean square error, when both answer | one magnetometer | 3.0° | 1.6° | 0.52× (0.32 to 0.82) |
| Root mean square error, when both answer | no gyro, no star tracker | 11.6° | 2.2° | 0.19× (0.10 to 0.70) ★ |
| Root mean square error, when both answer | all but the gyro silent, during | 3.6° | 2.0° | 0.55× (0.24 to 0.99) |
| Root mean square error, when both answer | star tracker knocked by 2 deg, during | 3.3° | 1.8° | 0.55× (0.25 to 0.95) |
| Root mean square error, when both answer | star tracker knocked by 5 deg, during | 3.4° | 1.9° | 0.57× (0.30 to 0.94) |
| Root mean square error, when both answer | random faults | 4.1° | 1.3° | 0.31× (0.20 to 0.44) ★ |

<!-- end -->

</details>

<details>
<summary>Two AKD1500s against the filter with the same star tracker</summary>

<!-- table: wins two_same -->

| Measure | Window | Fair Kalman filter, star tracker of two AKD1500s | Spiking, two AKD1500s | Change (95% range) |
| --- | --- | --- | --- | --- |
| Answers at all | no star tracker | 68.7% | 70.3% | +1.6 (+0.3 to +3.4) ★ |
| Answers at all | no gyro | 88.1% | 90.5% | +2.3 (+0.5 to +4.7) ★ |
| Answers at all | one magnetometer | 90.3% | 90.5% | +0.1 (+0.0 to +0.3) |
| Answers at all | star tracker only | 59.6% | 60.8% | +1.3 (+0.1 to +2.8) |
| Answers at all | no gyro, no star tracker | 63.4% | 70.3% | +7.0 (+3.8 to +10.5) ★ |
| Answers at all | star tracker 5 deg out of line | 89.9% | 90.1% | +0.1 (+0.0 to +0.2) ★ |
| Answers at all | star tracker knocked by 2 deg, during | 90.0% | 90.5% | +0.4 (+0.2 to +0.7) ★ |
| Answers at all | random faults | 71.1% | 77.0% | +6.0 (+2.8 to +9.9) ★ |
| Within 0.05° | all but the gyro silent, during | 22.0% | 25.6% | +3.5 (+0.5 to +6.6) |
| Within 0.05° | gyro and star tracker silent, during | 18.4% | 23.3% | +4.8 (+1.2 to +8.6) |
| Within 0.05° | everything silent, during | 9.3% | 16.8% | +7.4 (+4.2 to +10.7) ★ |
| Within 0.05° | star tracker knocked by 2 deg, during | 23.4% | 30.3% | +6.9 (+2.6 to +11.3) ★ |
| Within 0.05° | star tracker knocked by 2 deg, after | 38.4% | 44.0% | +5.6 (+1.0 to +10.5) |
| Within 0.05° | star tracker knocked by 5 deg, during | 26.4% | 30.5% | +4.1 (+0.1 to +8.3) |
| Within 0.05° | random faults | 33.3% | 35.2% | +1.9 (+0.3 to +3.6) |
| Within 0.1° | gyro and star tracker silent, during | 37.8% | 42.3% | +4.4 (+0.9 to +8.1) |
| Within 0.1° | everything silent, during | 22.4% | 30.3% | +7.9 (+5.0 to +10.8) ★ |
| Within 0.1° | star tracker knocked by 2 deg, during | 44.2% | 51.4% | +7.2 (+2.3 to +12.2) |
| Within 0.1° | random faults | 41.7% | 43.9% | +2.2 (+0.3 to +4.2) |
| Within 0.25° | everything silent, during | 44.2% | 47.6% | +3.4 (+1.5 to +5.6) ★ |
| Within 0.25° | star tracker knocked by 2 deg, during | 55.8% | 65.0% | +9.2 (+4.3 to +14.3) ★ |
| Within 0.25° | random faults | 50.2% | 54.6% | +4.4 (+1.5 to +7.6) |
| Within 0.5° | star tracker knocked by 2 deg, during | 63.7% | 72.8% | +9.1 (+4.7 to +14.0) ★ |
| Within 0.5° | star tracker knocked by 2 deg, after | 73.2% | 78.9% | +5.6 (+0.3 to +11.2) |
| Within 0.5° | random faults | 56.9% | 62.4% | +5.5 (+2.3 to +9.1) ★ |
| Within 1° | everything | 79.9% | 83.2% | +3.3 (+1.1 to +5.8) ★ |
| Within 1° | no star tracker | 41.0% | 51.2% | +10.2 (+6.1 to +14.7) ★ |
| Within 1° | one magnetometer | 78.3% | 80.1% | +1.8 (+0.5 to +3.2) ★ |
| Within 1° | no gyro, no star tracker | 39.4% | 45.0% | +5.6 (+2.1 to +9.2) ★ |
| Within 1° | gyro silent, during | 78.0% | 81.8% | +3.7 (+1.0 to +6.7) |
| Within 1° | gyro silent, after | 83.9% | 85.8% | +1.9 (+0.1 to +4.1) |
| Within 1° | gyro and star tracker silent, during | 75.6% | 79.4% | +3.8 (+1.0 to +6.9) |
| Within 1° | gyro and star tracker silent, after | 83.3% | 85.6% | +2.3 (+0.4 to +4.6) |
| Within 1° | gyro biased, during | 77.9% | 80.7% | +2.9 (+0.2 to +5.7) |
| Within 1° | star tracker knocked by 2 deg, during | 68.7% | 80.4% | +11.7 (+7.3 to +16.5) ★ |
| Within 1° | star tracker knocked by 2 deg, after | 76.3% | 83.1% | +6.8 (+1.6 to +12.3) |
| Within 1° | star tracker knocked by 5 deg, during | 75.1% | 80.3% | +5.1 (+2.2 to +8.4) ★ |
| Within 1° | one magnetometer lies, during | 78.7% | 82.4% | +3.7 (+1.1 to +6.7) ★ |
| Within 1° | random faults | 60.2% | 68.0% | +7.9 (+4.3 to +11.9) ★ |
| Within 2° | everything | 82.0% | 85.5% | +3.5 (+1.2 to +6.1) ★ |
| Within 2° | no star tracker | 49.6% | 58.2% | +8.6 (+4.6 to +12.8) ★ |
| Within 2° | no gyro | 82.4% | 85.0% | +2.6 (+0.3 to +5.2) |
| Within 2° | one magnetometer | 81.8% | 84.9% | +3.1 (+1.0 to +5.4) ★ |
| Within 2° | no gyro, no star tracker | 48.8% | 56.4% | +7.6 (+3.7 to +11.9) ★ |
| Within 2° | all but the gyro silent, during | 77.7% | 81.9% | +4.3 (+0.8 to +8.3) |
| Within 2° | all but the gyro silent, after | 85.0% | 87.7% | +2.7 (+0.6 to +5.3) |
| Within 2° | gyro silent, during | 80.4% | 84.4% | +4.0 (+1.3 to +7.0) ★ |
| Within 2° | gyro silent, after | 85.8% | 88.1% | +2.3 (+0.4 to +4.7) |
| Within 2° | gyro and star tracker silent, during | 78.0% | 82.3% | +4.2 (+1.4 to +7.5) ★ |
| Within 2° | gyro and star tracker silent, after | 84.8% | 87.4% | +2.6 (+0.6 to +5.1) |
| Within 2° | everything silent, during | 74.8% | 78.8% | +3.9 (+0.6 to +7.7) |
| Within 2° | everything silent, after | 84.9% | 87.4% | +2.5 (+0.5 to +5.0) |
| Within 2° | gyro biased, during | 80.1% | 84.1% | +3.9 (+1.5 to +6.8) ★ |
| Within 2° | star tracker knocked by 2 deg, during | 75.2% | 82.7% | +7.5 (+3.8 to +11.6) ★ |
| Within 2° | star tracker knocked by 5 deg, during | 77.2% | 82.4% | +5.2 (+2.1 to +8.7) ★ |
| Within 2° | one magnetometer lies, during | 80.8% | 84.4% | +3.6 (+0.9 to +6.7) |
| Within 2° | one magnetometer lies, after | 85.8% | 88.1% | +2.3 (+0.3 to +4.8) |
| Within 2° | random faults | 62.9% | 72.1% | +9.2 (+5.3 to +13.6) ★ |
| Within 5° | everything | 85.1% | 88.3% | +3.2 (+0.6 to +6.1) |
| Within 5° | no star tracker | 57.3% | 64.6% | +7.3 (+3.3 to +11.6) ★ |
| Within 5° | star tracker only | 58.7% | 59.5% | +0.8 (+0.1 to +2.0) |
| Within 5° | no gyro, no star tracker | 56.5% | 63.4% | +6.8 (+3.3 to +10.6) ★ |
| Within 5° | all but the gyro silent, during | 82.0% | 86.1% | +4.2 (+0.1 to +8.3) |
| Within 5° | all but the gyro silent, after | 87.0% | 89.2% | +2.2 (+0.2 to +4.7) |
| Within 5° | star tracker knocked by 2 deg, during | 84.1% | 88.1% | +4.0 (+1.1 to +7.3) |
| Within 5° | star tracker knocked by 5 deg, during | 82.3% | 87.2% | +4.8 (+1.6 to +8.5) |
| Within 5° | one magnetometer lies, during | 84.8% | 87.9% | +3.1 (+0.4 to +6.3) |
| Within 5° | one magnetometer lies, after | 88.0% | 90.0% | +2.0 (+0.2 to +4.2) |
| Within 5° | random faults | 66.2% | 75.5% | +9.4 (+5.3 to +14.0) ★ |
| Answer off by over 1° | everything | 10.5% | 7.3% | -3.2 (-5.7 to -1.1) ★ |
| Answer off by over 1° | no star tracker | 27.7% | 19.1% | -8.6 (-13.0 to -4.1) ★ |
| Answer off by over 1° | one magnetometer | 12.0% | 10.4% | -1.6 (-3.1 to -0.4) |
| Answer off by over 1° | gyro silent, during | 12.2% | 8.5% | -3.7 (-6.7 to -1.0) |
| Answer off by over 1° | gyro silent, after | 7.8% | 5.8% | -1.9 (-4.1 to -0.1) |
| Answer off by over 1° | gyro and star tracker silent, during | 13.3% | 9.4% | -3.8 (-6.9 to -1.0) |
| Answer off by over 1° | gyro and star tracker silent, after | 7.7% | 5.4% | -2.3 (-4.6 to -0.4) |
| Answer off by over 1° | gyro biased, during | 12.3% | 9.5% | -2.8 (-5.6 to -0.2) |
| Answer off by over 1° | star tracker knocked by 2 deg, during | 21.3% | 10.1% | -11.2 (-15.9 to -7.0) ★ |
| Answer off by over 1° | star tracker knocked by 2 deg, after | 16.8% | 10.0% | -6.8 (-12.3 to -1.6) |
| Answer off by over 1° | star tracker knocked by 5 deg, during | 15.0% | 9.9% | -5.1 (-8.3 to -2.2) ★ |
| Answer off by over 1° | one magnetometer lies, during | 11.6% | 7.9% | -3.7 (-6.7 to -1.1) ★ |
| Answer off by over 2° | everything | 8.4% | 5.0% | -3.4 (-6.0 to -1.2) ★ |
| Answer off by over 2° | no star tracker | 19.1% | 12.1% | -7.0 (-11.4 to -2.6) ★ |
| Answer off by over 2° | one magnetometer | 8.5% | 5.6% | -2.9 (-5.2 to -1.0) ★ |
| Answer off by over 2° | all but the gyro silent, during | 11.2% | 6.9% | -4.3 (-8.3 to -0.8) |
| Answer off by over 2° | all but the gyro silent, after | 6.0% | 3.3% | -2.7 (-5.3 to -0.6) |
| Answer off by over 2° | gyro silent, during | 9.9% | 5.9% | -4.0 (-7.0 to -1.3) ★ |
| Answer off by over 2° | gyro silent, after | 5.8% | 3.6% | -2.3 (-4.7 to -0.4) |
| Answer off by over 2° | gyro and star tracker silent, during | 10.9% | 6.6% | -4.2 (-7.5 to -1.4) ★ |
| Answer off by over 2° | gyro and star tracker silent, after | 6.1% | 3.6% | -2.6 (-5.1 to -0.6) |
| Answer off by over 2° | everything silent, during | 14.1% | 10.1% | -3.9 (-7.7 to -0.6) |
| Answer off by over 2° | everything silent, after | 6.1% | 3.6% | -2.5 (-5.0 to -0.5) |
| Answer off by over 2° | gyro biased, during | 10.1% | 6.2% | -3.9 (-6.7 to -1.5) ★ |
| Answer off by over 2° | star tracker knocked by 2 deg, during | 14.8% | 7.7% | -7.1 (-11.1 to -3.3) ★ |
| Answer off by over 2° | star tracker knocked by 5 deg, during | 12.9% | 7.7% | -5.1 (-8.6 to -2.0) ★ |
| Answer off by over 2° | one magnetometer lies, during | 9.4% | 5.8% | -3.6 (-6.7 to -0.9) |
| Answer off by over 2° | one magnetometer lies, after | 5.9% | 3.6% | -2.3 (-4.8 to -0.3) |
| Answer off by over 2° | random faults | 8.1% | 4.9% | -3.3 (-6.5 to -0.3) |
| Answer off by over 5° | everything | 5.3% | 2.2% | -3.1 (-6.0 to -0.5) |
| Answer off by over 5° | no star tracker | 11.4% | 5.7% | -5.7 (-9.8 to -1.7) |
| Answer off by over 5° | all but the gyro silent, during | 6.9% | 2.8% | -4.2 (-8.3 to -0.1) |
| Answer off by over 5° | all but the gyro silent, after | 4.0% | 1.8% | -2.2 (-4.7 to -0.2) |
| Answer off by over 5° | star tracker knocked by 2 deg, during | 5.9% | 2.3% | -3.5 (-6.9 to -0.7) |
| Answer off by over 5° | star tracker knocked by 5 deg, during | 7.8% | 3.0% | -4.8 (-8.4 to -1.5) |
| Answer off by over 5° | one magnetometer lies, during | 5.5% | 2.3% | -3.1 (-6.3 to -0.4) |
| Answer off by over 5° | one magnetometer lies, after | 3.7% | 1.7% | -2.0 (-4.2 to -0.2) |
| Answer off by over 5° | random faults | 4.9% | 1.5% | -3.4 (-6.9 to -0.3) |
| Answer off by over 10° | no star tracker | 7.0% | 2.0% | -5.0 (-9.0 to -1.3) |
| Answer off by over 10° | one magnetometer | 3.1% | 0.0% | -3.1 (-5.9 to -0.7) ★ |
| Answer off by over 10° | random faults | 3.7% | 0.1% | -3.6 (-6.7 to -1.1) |
| Answer off by over 20° | random faults | 0.9% | 0.0% | -0.9 (-2.5 to -0.0) |
| Sure but wrong | star tracker knocked by 2 deg, during | 9.4% | 1.2% | -8.2 (-12.5 to -4.4) ★ |
| Sure but wrong | star tracker knocked by 2 deg, after | 8.1% | 2.1% | -6.1 (-11.5 to -1.1) |
| Sure but wrong | star tracker knocked by 5 deg, during | 3.0% | 1.1% | -1.9 (-4.0 to -0.2) |
| Sure but wrong | random faults | 2.1% | 0.2% | -1.8 (-3.3 to -0.6) ★ |
| Sure but wrong by over 5° | star tracker knocked by 5 deg, during | 2.0% | 0.6% | -1.4 (-3.2 to -0.0) |
| True error inside its own 3-sigma limit | star tracker knocked by 2 deg, during | 89.2% | 98.5% | +9.3 (+5.1 to +14.0) ★ |
| True error inside its own 3-sigma limit | star tracker knocked by 2 deg, after | 90.7% | 96.8% | +6.1 (+0.6 to +11.8) |
| True error inside its own 3-sigma limit | star tracker knocked by 5 deg, during | 96.4% | 98.6% | +2.2 (+0.3 to +4.6) |
| True error inside its own 3-sigma limit | random faults | 95.4% | 99.0% | +3.7 (+1.4 to +6.3) ★ |
| Mean error | everything | 0.918° | 0.486° | 0.53× (0.34 to 0.83) |
| Mean error | no star tracker | 2.8° | 1.4° | 0.50× (0.38 to 0.67) ★ |
| Mean error | one magnetometer | 0.916° | 0.517° | 0.56× (0.41 to 0.80) ★ |
| Mean error | all but the gyro silent, during | 1.2° | 0.647° | 0.53× (0.34 to 0.86) |
| Mean error | all but the gyro silent, after | 0.699° | 0.423° | 0.60× (0.36 to 0.97) |
| Mean error | gyro silent, during | 0.993° | 0.533° | 0.54× (0.35 to 0.86) |
| Mean error | gyro and star tracker silent, during | 1.1° | 0.601° | 0.56× (0.37 to 0.86) |
| Mean error | everything silent, during | 1.5° | 0.980° | 0.64× (0.46 to 0.91) |
| Mean error | gyro biased, during | 0.985° | 0.550° | 0.56× (0.38 to 0.88) |
| Mean error | star tracker knocked by 2 deg, during | 1.2° | 0.570° | 0.46× (0.30 to 0.68) ★ |
| Mean error | star tracker knocked by 2 deg, after | 0.813° | 0.481° | 0.59× (0.39 to 0.86) |
| Mean error | star tracker knocked by 5 deg, during | 1.2° | 0.612° | 0.51× (0.34 to 0.77) ★ |
| Mean error | one magnetometer lies, during | 0.988° | 0.514° | 0.52× (0.32 to 0.85) |
| Mean error | random faults | 1.3° | 0.519° | 0.41× (0.27 to 0.68) |
| Root mean square error | everything | 3.1° | 1.6° | 0.53× (0.27 to 0.87) |
| Root mean square error | no star tracker | 5.9° | 2.9° | 0.49× (0.36 to 0.67) ★ |
| Root mean square error | one magnetometer | 2.9° | 1.5° | 0.50× (0.34 to 0.76) |
| Root mean square error | all but the gyro silent, during | 3.6° | 1.9° | 0.52× (0.28 to 0.89) |
| Root mean square error | gyro silent, during | 3.2° | 1.7° | 0.52× (0.29 to 0.93) |
| Root mean square error | gyro and star tracker silent, during | 3.2° | 1.7° | 0.53× (0.30 to 0.93) |
| Root mean square error | everything silent, during | 3.9° | 2.4° | 0.62× (0.41 to 0.94) |
| Root mean square error | gyro biased, during | 3.1° | 1.7° | 0.53× (0.30 to 0.93) |
| Root mean square error | star tracker knocked by 2 deg, during | 3.3° | 1.7° | 0.52× (0.28 to 0.86) |
| Root mean square error | star tracker knocked by 5 deg, during | 3.3° | 1.8° | 0.54× (0.31 to 0.87) |
| Root mean square error | one magnetometer lies, during | 3.2° | 1.7° | 0.53× (0.27 to 0.93) |
| Root mean square error | random faults | 4.0° | 1.5° | 0.37× (0.22 to 0.58) |
| Median error | everything silent, during | 0.252° | 0.217° | 0.86× (0.75 to 0.96) |
| Median error | star tracker knocked by 2 deg, during | 0.105° | 0.074° | 0.71× (0.47 to 0.90) |
| 90% error | no star tracker | 10.1° | 4.3° | 0.42× (0.23 to 0.78) |
| 90% error | one magnetometer | 1.7° | 1.2° | 0.69× (0.33 to 0.97) |
| 90% error | gyro silent, during | 2.5° | 0.934° | 0.37× (0.22 to 0.94) |
| 90% error | gyro and star tracker silent, during | 2.9° | 1.1° | 0.40× (0.24 to 0.90) |
| 90% error | everything silent, during | 4.3° | 2.3° | 0.53× (0.32 to 0.89) |
| 90% error | star tracker knocked by 2 deg, during | 2.6° | 1.4° | 0.52× (0.24 to 0.90) |
| 90% error | star tracker knocked by 2 deg, after | 2.0° | 1.4° | 0.71× (0.25 to 0.96) |
| 90% error | star tracker knocked by 5 deg, during | 4.6° | 1.3° | 0.28× (0.16 to 0.69) ★ |
| 90% error | random faults | 3.0° | 1.4° | 0.45× (0.16 to 0.90) |
| 95% error | everything | 5.7° | 2.2° | 0.38× (0.18 to 0.76) |
| 95% error | no star tracker | 14.4° | 6.7° | 0.46× (0.31 to 0.78) |
| 95% error | one magnetometer | 5.0° | 2.6° | 0.51× (0.25 to 0.88) |
| 95% error | gyro silent, during | 5.5° | 2.6° | 0.48× (0.20 to 0.91) |
| 95% error | gyro and star tracker silent, during | 5.6° | 2.9° | 0.52× (0.23 to 0.95) |
| 95% error | gyro biased, during | 5.6° | 2.7° | 0.48× (0.24 to 0.92) |
| 95% error | star tracker knocked by 2 deg, during | 6.2° | 2.5° | 0.40× (0.21 to 0.80) |
| 95% error | star tracker knocked by 5 deg, during | 5.9° | 3.0° | 0.51× (0.22 to 0.94) |
| 95% error | one magnetometer lies, during | 5.8° | 2.2° | 0.38× (0.18 to 0.77) |
| 95% error | random faults | 10.5° | 2.7° | 0.26× (0.13 to 0.71) |
| 99% error | no star tracker | 23.8° | 11.5° | 0.48× (0.32 to 0.78) |
| 99% error | one magnetometer | 15.3° | 7.9° | 0.52× (0.27 to 0.83) |
| 99% error | random faults | 21.9° | 8.6° | 0.39× (0.21 to 0.71) |
| Median error, when both answer | everything silent, during | 0.252° | 0.217° | 0.86× (0.75 to 0.96) |
| Median error, when both answer | star tracker knocked by 2 deg, during | 0.105° | 0.075° | 0.71× (0.47 to 0.90) |
| Median error, when both answer | random faults | 0.054° | 0.051° | 0.95× (0.76 to 0.99) |
| 90% error, when both answer | no star tracker | 10.1° | 3.7° | 0.37× (0.21 to 0.71) ★ |
| 90% error, when both answer | one magnetometer | 1.7° | 1.2° | 0.69× (0.33 to 0.96) |
| 90% error, when both answer | no gyro, no star tracker | 5.4° | 2.9° | 0.54× (0.33 to 0.91) |
| 90% error, when both answer | gyro silent, during | 2.5° | 0.934° | 0.37× (0.22 to 0.94) |
| 90% error, when both answer | gyro and star tracker silent, during | 2.9° | 1.1° | 0.40× (0.24 to 0.90) |
| 90% error, when both answer | everything silent, during | 4.3° | 2.3° | 0.53× (0.32 to 0.89) |
| 90% error, when both answer | star tracker knocked by 2 deg, during | 2.6° | 1.4° | 0.53× (0.24 to 0.90) |
| 90% error, when both answer | star tracker knocked by 2 deg, after | 2.0° | 1.4° | 0.71× (0.25 to 0.96) |
| 90% error, when both answer | star tracker knocked by 5 deg, during | 4.6° | 1.3° | 0.28× (0.16 to 0.69) ★ |
| 90% error, when both answer | random faults | 3.0° | 1.0° | 0.35× (0.14 to 0.74) ★ |
| 95% error, when both answer | everything | 5.7° | 2.2° | 0.38× (0.18 to 0.77) |
| 95% error, when both answer | no star tracker | 14.4° | 6.6° | 0.46× (0.28 to 0.75) |
| 95% error, when both answer | one magnetometer | 5.0° | 2.6° | 0.51× (0.25 to 0.86) |
| 95% error, when both answer | no gyro, no star tracker | 9.1° | 5.2° | 0.57× (0.32 to 0.78) |
| 95% error, when both answer | gyro silent, during | 5.5° | 2.6° | 0.48× (0.20 to 0.91) |
| 95% error, when both answer | gyro and star tracker silent, during | 5.6° | 2.9° | 0.52× (0.23 to 0.95) |
| 95% error, when both answer | gyro biased, during | 5.6° | 2.7° | 0.49× (0.24 to 0.92) |
| 95% error, when both answer | star tracker knocked by 2 deg, during | 6.2° | 2.5° | 0.40× (0.21 to 0.80) |
| 95% error, when both answer | star tracker knocked by 5 deg, during | 5.9° | 3.0° | 0.51× (0.22 to 0.94) |
| 95% error, when both answer | one magnetometer lies, during | 5.8° | 2.2° | 0.38× (0.18 to 0.77) |
| 95% error, when both answer | random faults | 10.5° | 2.4° | 0.23× (0.12 to 0.60) ★ |
| 99% error, when both answer | no star tracker | 23.8° | 11.1° | 0.47× (0.30 to 0.65) ★ |
| 99% error, when both answer | one magnetometer | 15.3° | 7.9° | 0.52× (0.27 to 0.82) |
| 99% error, when both answer | no gyro, no star tracker | 38.9° | 7.3° | 0.19× (0.06 to 0.76) ★ |
| 99% error, when both answer | random faults | 21.9° | 8.3° | 0.38× (0.20 to 0.40) ★ |
| Mean error, when both answer | everything | 0.918° | 0.486° | 0.53× (0.34 to 0.83) |
| Mean error, when both answer | no star tracker | 2.8° | 1.3° | 0.46× (0.35 to 0.62) ★ |
| Mean error, when both answer | one magnetometer | 0.916° | 0.513° | 0.56× (0.41 to 0.79) ★ |
| Mean error, when both answer | no gyro, no star tracker | 2.8° | 1.2° | 0.42× (0.22 to 0.77) ★ |
| Mean error, when both answer | all but the gyro silent, during | 1.2° | 0.647° | 0.53× (0.34 to 0.86) |
| Mean error, when both answer | all but the gyro silent, after | 0.699° | 0.423° | 0.60× (0.36 to 0.97) |
| Mean error, when both answer | gyro silent, during | 0.993° | 0.533° | 0.54× (0.35 to 0.86) |
| Mean error, when both answer | gyro and star tracker silent, during | 1.1° | 0.601° | 0.56× (0.37 to 0.86) |
| Mean error, when both answer | everything silent, during | 1.5° | 0.980° | 0.64× (0.46 to 0.91) |
| Mean error, when both answer | gyro biased, during | 0.985° | 0.551° | 0.56× (0.38 to 0.88) |
| Mean error, when both answer | star tracker knocked by 2 deg, during | 1.2° | 0.571° | 0.46× (0.30 to 0.68) ★ |
| Mean error, when both answer | star tracker knocked by 2 deg, after | 0.813° | 0.482° | 0.59× (0.39 to 0.86) |
| Mean error, when both answer | star tracker knocked by 5 deg, during | 1.2° | 0.612° | 0.51× (0.34 to 0.77) ★ |
| Mean error, when both answer | one magnetometer lies, during | 0.988° | 0.514° | 0.52× (0.32 to 0.85) |
| Mean error, when both answer | random faults | 1.3° | 0.434° | 0.34× (0.24 to 0.49) ★ |
| Root mean square error, when both answer | everything | 3.1° | 1.6° | 0.53× (0.27 to 0.87) |
| Root mean square error, when both answer | no star tracker | 5.9° | 2.6° | 0.45× (0.33 to 0.60) ★ |
| Root mean square error, when both answer | no gyro | 1.6° | 1.0° | 0.66× (0.44 to 0.98) |
| Root mean square error, when both answer | one magnetometer | 2.9° | 1.5° | 0.50× (0.34 to 0.75) |
| Root mean square error, when both answer | no gyro, no star tracker | 11.6° | 2.1° | 0.18× (0.10 to 0.68) ★ |
| Root mean square error, when both answer | all but the gyro silent, during | 3.6° | 1.9° | 0.52× (0.28 to 0.89) |
| Root mean square error, when both answer | gyro silent, during | 3.2° | 1.7° | 0.52× (0.29 to 0.93) |
| Root mean square error, when both answer | gyro and star tracker silent, during | 3.2° | 1.7° | 0.53× (0.30 to 0.93) |
| Root mean square error, when both answer | everything silent, during | 3.9° | 2.4° | 0.62× (0.41 to 0.94) |
| Root mean square error, when both answer | gyro biased, during | 3.1° | 1.7° | 0.53× (0.30 to 0.93) |
| Root mean square error, when both answer | star tracker knocked by 2 deg, during | 3.3° | 1.7° | 0.52× (0.28 to 0.86) |
| Root mean square error, when both answer | star tracker knocked by 5 deg, during | 3.3° | 1.8° | 0.54× (0.31 to 0.87) |
| Root mean square error, when both answer | one magnetometer lies, during | 3.2° | 1.7° | 0.53× (0.27 to 0.93) |
| Root mean square error, when both answer | random faults | 4.0° | 1.2° | 0.31× (0.19 to 0.41) ★ |

<!-- end -->

</details>

### Every clear loss, listed

<details>
<summary>One AKD1500 against the fair Kalman filter</summary>

<!-- table: losses one -->

| Measure | Window | Fair Kalman filter, star catalogue | Spiking, one AKD1500 | Change (95% range) |
| --- | --- | --- | --- | --- |
| Answers at all | everything | 94.0% | 88.6% | -5.4 (-9.0 to -2.2) ★ |
| Answers at all | no Sun sensors | 76.6% | 61.8% | -14.8 (-20.4 to -9.5) ★ |
| Answers at all | no magnetometers | 76.3% | 61.8% | -14.5 (-20.2 to -9.4) ★ |
| Answers at all | one magnetometer | 94.0% | 88.6% | -5.4 (-9.0 to -2.1) ★ |
| Answers at all | gyro and star tracker only | 75.7% | 61.8% | -13.9 (-19.4 to -8.9) ★ |
| Answers at all | star tracker only | 72.0% | 60.3% | -11.6 (-17.0 to -6.9) ★ |
| Answers at all | star tracker 5 deg out of line | 94.3% | 88.9% | -5.4 (-8.9 to -2.4) ★ |
| Answers at all | all but the gyro silent, during | 92.4% | 87.5% | -4.9 (-8.3 to -1.4) ★ |
| Answers at all | all but the gyro silent, after | 95.1% | 89.6% | -5.5 (-9.0 to -2.0) ★ |
| Answers at all | gyro silent, during | 94.0% | 88.4% | -5.6 (-9.4 to -2.2) ★ |
| Answers at all | gyro silent, after | 95.1% | 89.6% | -5.6 (-9.0 to -2.1) ★ |
| Answers at all | gyro and star tracker silent, during | 92.4% | 87.5% | -4.9 (-8.3 to -1.4) ★ |
| Answers at all | gyro and star tracker silent, after | 95.1% | 89.6% | -5.5 (-9.0 to -2.0) ★ |
| Answers at all | everything silent, during | 92.4% | 87.5% | -4.9 (-8.3 to -1.4) ★ |
| Answers at all | everything silent, after | 93.7% | 89.6% | -4.1 (-7.6 to -1.2) ★ |
| Answers at all | gyro frozen, during | 94.0% | 88.4% | -5.6 (-9.4 to -2.2) ★ |
| Answers at all | gyro frozen, after | 95.1% | 89.6% | -5.6 (-9.0 to -2.1) ★ |
| Answers at all | gyro biased, during | 93.9% | 88.4% | -5.5 (-9.1 to -2.1) ★ |
| Answers at all | gyro biased, after | 95.1% | 89.6% | -5.5 (-9.0 to -2.0) ★ |
| Answers at all | star tracker knocked by 2 deg, during | 93.3% | 88.4% | -4.9 (-8.4 to -1.7) ★ |
| Answers at all | star tracker knocked by 2 deg, after | 95.0% | 89.6% | -5.4 (-9.0 to -2.0) ★ |
| Answers at all | star tracker knocked by 5 deg, during | 94.0% | 89.2% | -4.9 (-8.3 to -1.8) ★ |
| Answers at all | star tracker knocked by 5 deg, after | 95.1% | 91.0% | -4.1 (-7.6 to -1.3) ★ |
| Answers at all | one magnetometer lies, during | 94.0% | 88.4% | -5.6 (-9.4 to -2.2) ★ |
| Answers at all | one magnetometer lies, after | 95.1% | 89.6% | -5.5 (-9.0 to -2.1) ★ |
| Within 0.05° | gyro and star tracker only | 47.0% | 43.9% | -3.1 (-6.4 to -0.0) |
| Within 0.05° | gyro and star tracker silent, after | 48.9% | 44.7% | -4.3 (-8.7 to -0.1) |
| Within 0.05° | everything silent, after | 48.5% | 44.3% | -4.2 (-8.5 to -0.2) |
| Within 0.1° | everything | 66.0% | 56.2% | -9.8 (-13.7 to -6.4) ★ |
| Within 0.1° | no gyro | 59.7% | 53.5% | -6.1 (-9.2 to -3.5) ★ |
| Within 0.1° | no Sun sensors | 64.7% | 54.2% | -10.6 (-14.7 to -7.0) ★ |
| Within 0.1° | no magnetometers | 64.7% | 54.2% | -10.5 (-14.4 to -7.1) ★ |
| Within 0.1° | one magnetometer | 65.7% | 54.6% | -11.2 (-15.2 to -7.5) ★ |
| Within 0.1° | gyro and star tracker only | 64.1% | 53.4% | -10.6 (-14.6 to -7.2) ★ |
| Within 0.1° | star tracker only | 55.3% | 51.1% | -4.2 (-6.4 to -2.3) ★ |
| Within 0.1° | all but the gyro silent, after | 66.1% | 55.9% | -10.2 (-14.8 to -6.0) ★ |
| Within 0.1° | gyro silent, during | 60.4% | 54.8% | -5.6 (-9.2 to -2.2) ★ |
| Within 0.1° | gyro silent, after | 66.0% | 55.3% | -10.7 (-15.5 to -6.4) ★ |
| Within 0.1° | gyro and star tracker silent, after | 65.1% | 53.9% | -11.2 (-16.0 to -6.6) ★ |
| Within 0.1° | everything silent, after | 65.1% | 54.3% | -10.8 (-15.4 to -6.7) ★ |
| Within 0.1° | gyro frozen, during | 56.8% | 51.4% | -5.4 (-9.1 to -2.2) ★ |
| Within 0.1° | gyro frozen, after | 64.0% | 52.2% | -11.7 (-16.7 to -7.2) ★ |
| Within 0.1° | gyro biased, during | 61.3% | 53.7% | -7.6 (-11.4 to -4.3) ★ |
| Within 0.1° | gyro biased, after | 65.2% | 55.0% | -10.3 (-15.2 to -5.7) ★ |
| Within 0.1° | star tracker knocked by 5 deg, after | 64.9% | 53.5% | -11.4 (-16.3 to -6.6) ★ |
| Within 0.1° | one magnetometer lies, during | 65.7% | 56.4% | -9.3 (-13.8 to -5.5) ★ |
| Within 0.1° | one magnetometer lies, after | 67.5% | 56.0% | -11.5 (-16.6 to -7.0) ★ |
| Within 0.25° | everything | 77.4% | 67.6% | -9.8 (-14.1 to -6.0) ★ |
| Within 0.25° | no gyro | 73.0% | 63.3% | -9.7 (-13.9 to -6.1) ★ |
| Within 0.25° | no Sun sensors | 72.2% | 58.8% | -13.4 (-18.3 to -9.0) ★ |
| Within 0.25° | no magnetometers | 72.2% | 58.7% | -13.5 (-18.7 to -8.9) ★ |
| Within 0.25° | one magnetometer | 75.0% | 64.5% | -10.5 (-14.9 to -6.6) ★ |
| Within 0.25° | gyro and star tracker only | 70.4% | 57.5% | -13.0 (-18.0 to -8.6) ★ |
| Within 0.25° | star tracker only | 61.6% | 53.2% | -8.4 (-11.8 to -5.3) ★ |
| Within 0.25° | all but the gyro silent, during | 71.2% | 63.6% | -7.6 (-12.5 to -3.0) ★ |
| Within 0.25° | all but the gyro silent, after | 79.6% | 69.0% | -10.6 (-15.2 to -6.2) ★ |
| Within 0.25° | gyro silent, during | 72.7% | 63.6% | -9.1 (-13.6 to -5.1) ★ |
| Within 0.25° | gyro silent, after | 79.4% | 69.0% | -10.4 (-15.6 to -5.6) ★ |
| Within 0.25° | gyro and star tracker silent, during | 64.2% | 59.0% | -5.2 (-9.1 to -1.6) ★ |
| Within 0.25° | gyro and star tracker silent, after | 78.8% | 68.1% | -10.7 (-15.7 to -6.3) ★ |
| Within 0.25° | everything silent, after | 77.2% | 67.5% | -9.7 (-14.4 to -5.4) ★ |
| Within 0.25° | gyro frozen, during | 72.4% | 61.0% | -11.4 (-16.3 to -7.0) ★ |
| Within 0.25° | gyro frozen, after | 79.2% | 65.2% | -14.0 (-19.9 to -8.6) ★ |
| Within 0.25° | gyro biased, during | 73.1% | 63.2% | -9.9 (-14.6 to -5.8) ★ |
| Within 0.25° | gyro biased, after | 77.5% | 67.3% | -10.2 (-15.7 to -5.0) ★ |
| Within 0.25° | star tracker knocked by 5 deg, during | 70.2% | 64.5% | -5.7 (-10.7 to -1.1) |
| Within 0.25° | star tracker knocked by 5 deg, after | 78.8% | 68.8% | -10.0 (-15.6 to -4.8) ★ |
| Within 0.25° | one magnetometer lies, during | 75.2% | 65.7% | -9.6 (-14.3 to -5.2) ★ |
| Within 0.25° | one magnetometer lies, after | 82.1% | 71.1% | -11.1 (-16.5 to -6.1) ★ |
| Within 0.5° | everything | 82.5% | 74.3% | -8.2 (-12.4 to -4.5) ★ |
| Within 0.5° | no gyro | 79.4% | 71.2% | -8.2 (-11.9 to -4.9) ★ |
| Within 0.5° | no Sun sensors | 75.8% | 60.4% | -15.3 (-21.0 to -10.2) ★ |
| Within 0.5° | no magnetometers | 74.9% | 60.7% | -14.2 (-19.7 to -9.1) ★ |
| Within 0.5° | one magnetometer | 79.5% | 70.7% | -8.7 (-12.7 to -5.2) ★ |
| Within 0.5° | gyro and star tracker only | 73.1% | 59.3% | -13.8 (-19.1 to -9.0) ★ |
| Within 0.5° | star tracker only | 64.5% | 54.7% | -9.8 (-13.7 to -6.4) ★ |
| Within 0.5° | star tracker 5 deg out of line | 32.7% | 27.6% | -5.1 (-9.2 to -1.0) |
| Within 0.5° | all but the gyro silent, during | 77.1% | 68.9% | -8.2 (-12.8 to -4.2) ★ |
| Within 0.5° | all but the gyro silent, after | 87.4% | 77.4% | -10.0 (-14.7 to -5.5) ★ |
| Within 0.5° | gyro silent, during | 79.0% | 71.8% | -7.2 (-11.0 to -3.9) ★ |
| Within 0.5° | gyro silent, after | 87.4% | 78.5% | -8.9 (-13.4 to -4.7) ★ |
| Within 0.5° | gyro and star tracker silent, during | 75.4% | 69.6% | -5.8 (-9.3 to -2.7) ★ |
| Within 0.5° | gyro and star tracker silent, after | 86.7% | 77.7% | -9.0 (-13.6 to -4.8) ★ |
| Within 0.5° | everything silent, during | 63.1% | 58.5% | -4.5 (-7.6 to -1.8) ★ |
| Within 0.5° | everything silent, after | 84.9% | 76.9% | -8.0 (-12.3 to -4.1) ★ |
| Within 0.5° | gyro frozen, during | 79.2% | 68.2% | -11.0 (-15.6 to -6.9) ★ |
| Within 0.5° | gyro frozen, after | 87.6% | 72.7% | -14.9 (-20.9 to -9.2) ★ |
| Within 0.5° | gyro biased, during | 78.7% | 71.8% | -6.9 (-11.0 to -3.3) ★ |
| Within 0.5° | gyro biased, after | 86.5% | 77.9% | -8.6 (-13.3 to -4.3) ★ |
| Within 0.5° | star tracker knocked by 5 deg, during | 76.9% | 71.7% | -5.2 (-9.7 to -1.0) |
| Within 0.5° | star tracker knocked by 5 deg, after | 85.8% | 76.5% | -9.3 (-14.7 to -4.0) ★ |
| Within 0.5° | one magnetometer lies, during | 81.2% | 72.4% | -8.9 (-13.3 to -5.0) ★ |
| Within 0.5° | one magnetometer lies, after | 87.3% | 78.9% | -8.4 (-13.5 to -3.4) ★ |
| Within 1° | no gyro | 84.1% | 77.8% | -6.3 (-10.1 to -2.9) ★ |
| Within 1° | no Sun sensors | 76.5% | 61.8% | -14.8 (-20.4 to -9.5) ★ |
| Within 1° | no magnetometers | 75.8% | 60.8% | -15.0 (-20.6 to -9.8) ★ |
| Within 1° | one magnetometer | 83.9% | 78.6% | -5.3 (-9.4 to -1.6) |
| Within 1° | gyro and star tracker only | 75.3% | 60.0% | -15.3 (-20.7 to -10.2) ★ |
| Within 1° | star tracker only | 66.5% | 56.3% | -10.2 (-14.4 to -6.6) ★ |
| Within 1° | all but the gyro silent, after | 89.5% | 83.4% | -6.2 (-11.0 to -1.5) |
| Within 1° | gyro silent, after | 89.3% | 84.1% | -5.2 (-10.0 to -0.8) |
| Within 1° | gyro and star tracker silent, after | 88.6% | 83.7% | -4.9 (-9.5 to -0.4) |
| Within 1° | everything silent, after | 87.9% | 83.4% | -4.5 (-8.9 to -0.3) |
| Within 1° | gyro frozen, during | 83.8% | 76.9% | -6.9 (-11.6 to -2.8) ★ |
| Within 1° | gyro frozen, after | 89.3% | 78.8% | -10.5 (-15.7 to -5.7) ★ |
| Within 1° | gyro biased, after | 88.6% | 83.0% | -5.5 (-10.2 to -1.1) |
| Within 1° | star tracker knocked by 5 deg, after | 87.8% | 81.8% | -6.0 (-11.0 to -1.1) |
| Within 1° | one magnetometer lies, after | 89.3% | 84.3% | -5.0 (-9.6 to -0.6) |
| Within 2° | no gyro | 87.2% | 83.3% | -3.9 (-7.6 to -0.3) |
| Within 2° | no Sun sensors | 76.5% | 61.8% | -14.8 (-20.4 to -9.5) ★ |
| Within 2° | no magnetometers | 76.2% | 61.0% | -15.2 (-20.8 to -10.0) ★ |
| Within 2° | gyro and star tracker only | 75.6% | 60.7% | -14.9 (-20.4 to -9.8) ★ |
| Within 2° | star tracker only | 68.3% | 57.5% | -10.8 (-15.4 to -6.8) ★ |
| Within 2° | star tracker 5 deg out of line | 54.1% | 46.0% | -8.1 (-14.9 to -1.3) |
| Within 2° | gyro frozen, after | 90.2% | 83.6% | -6.5 (-11.3 to -2.1) ★ |
| Within 5° | no gyro | 90.0% | 86.4% | -3.6 (-7.5 to -0.1) |
| Within 5° | no Sun sensors | 76.5% | 61.8% | -14.8 (-20.4 to -9.5) ★ |
| Within 5° | no magnetometers | 76.2% | 61.7% | -14.5 (-20.1 to -9.4) ★ |
| Within 5° | gyro and star tracker only | 75.6% | 61.7% | -13.9 (-19.3 to -8.8) ★ |
| Within 5° | star tracker only | 70.4% | 59.0% | -11.4 (-16.3 to -6.9) ★ |
| Within 5° | all but the gyro silent, after | 91.8% | 87.7% | -4.1 (-8.2 to -0.3) |
| Within 5° | gyro silent, after | 92.5% | 87.8% | -4.8 (-9.0 to -0.8) |
| Within 5° | gyro and star tracker silent, after | 92.5% | 87.5% | -5.0 (-9.4 to -0.9) |
| Within 5° | gyro frozen, after | 92.5% | 86.0% | -6.5 (-10.4 to -2.8) ★ |
| Within 5° | gyro biased, after | 92.7% | 87.9% | -4.8 (-9.0 to -0.6) |
| Within 5° | star tracker knocked by 2 deg, after | 92.2% | 87.9% | -4.3 (-8.6 to -0.1) |
| Answer off by over 1° | gyro frozen, after | 5.8% | 10.8% | +5.0 (+1.4 to +9.0) |
| Sure but wrong | no star tracker | 0.5% | 1.0% | +0.6 (+0.0 to +1.3) |
| Sure but wrong | star tracker 5 deg out of line | 25.6% | 35.8% | +10.2 (+2.5 to +18.3) |
| Sure but wrong | gyro frozen, after | 0.0% | 2.1% | +2.1 (+0.1 to +4.6) |
| True error inside its own 3-sigma limit | no star tracker | 99.3% | 98.5% | -0.9 (-1.9 to -0.0) |
| True error inside its own 3-sigma limit | star tracker 5 deg out of line | 72.8% | 59.7% | -13.1 (-21.5 to -5.5) |
| True error inside its own 3-sigma limit | gyro frozen, after | 99.1% | 95.9% | -3.2 (-6.8 to -0.1) |
| 90% error | gyro frozen, after | 0.347° | 1.3° | 3.64× (1.32 to 6.12) |
| 90% error, when both answer | no gyro | 0.646° | 1.0° | 1.56× (1.06 to 2.65) |
| 90% error, when both answer | no Sun sensors | 0.069° | 0.128° | 1.84× (1.08 to 2.72) |
| 90% error, when both answer | no magnetometers | 0.072° | 0.132° | 1.84× (1.06 to 2.69) |
| 90% error, when both answer | gyro and star tracker only | 0.072° | 0.159° | 2.22× (1.13 to 3.53) |
| 90% error, when both answer | star tracker only | 0.133° | 0.400° | 3.02× (1.16 to 5.96) |
| 95% error, when both answer | no Sun sensors | 0.096° | 0.237° | 2.46× (1.69 to 4.40) ★ |
| 95% error, when both answer | no magnetometers | 0.096° | 0.250° | 2.59× (1.71 to 3.72) ★ |
| 95% error, when both answer | gyro and star tracker only | 0.101° | 0.344° | 3.39× (1.98 to 12.03) ★ |
| 95% error, when both answer | star tracker only | 0.416° | 1.8° | 4.26× (1.94 to 9.72) ★ |
| 99% error, when both answer | no Sun sensors | 0.166° | 0.662° | 3.99× (2.20 to 5.09) ★ |
| 99% error, when both answer | no magnetometers | 0.211° | 2.7° | 12.58× (1.54 to 25.06) ★ |
| 99% error, when both answer | gyro and star tracker only | 0.192° | 2.7° | 13.82× (2.44 to 23.89) ★ |
| 99% error, when both answer | star tracker only | 3.0° | 9.0° | 3.00× (1.45 to 7.96) ★ |
| Mean error, when both answer | no Sun sensors | 0.044° | 0.066° | 1.52× (1.18 to 1.91) ★ |
| Mean error, when both answer | no magnetometers | 0.045° | 0.102° | 2.26× (1.14 to 3.85) ★ |
| Mean error, when both answer | gyro and star tracker only | 0.045° | 0.127° | 2.83× (1.39 to 4.55) ★ |
| Mean error, when both answer | star tracker only | 0.148° | 0.401° | 2.71× (1.51 to 5.43) ★ |
| Root mean square error, when both answer | no Sun sensors | 0.052° | 0.129° | 2.48× (1.63 to 3.16) ★ |
| Root mean square error, when both answer | no magnetometers | 0.062° | 0.430° | 6.92× (1.26 to 11.70) |
| Root mean square error, when both answer | gyro and star tracker only | 0.062° | 0.476° | 7.74× (2.05 to 12.37) ★ |
| Root mean square error, when both answer | star tracker only | 0.629° | 2.0° | 3.15× (1.42 to 7.70) ★ |

<!-- end -->

</details>

<details>
<summary>Two AKD1500s against the fair Kalman filter</summary>

<!-- table: losses two -->

| Measure | Window | Fair Kalman filter, star catalogue | Spiking, two AKD1500s | Change (95% range) |
| --- | --- | --- | --- | --- |
| Answers at all | everything | 94.0% | 90.5% | -3.6 (-6.5 to -1.0) ★ |
| Answers at all | no Sun sensors | 76.6% | 65.3% | -11.2 (-16.0 to -6.7) ★ |
| Answers at all | no magnetometers | 76.3% | 65.3% | -11.0 (-15.7 to -6.6) ★ |
| Answers at all | one magnetometer | 94.0% | 90.5% | -3.5 (-6.4 to -1.0) ★ |
| Answers at all | gyro and star tracker only | 75.7% | 65.3% | -10.4 (-15.1 to -6.0) ★ |
| Answers at all | star tracker only | 72.0% | 60.8% | -11.1 (-16.1 to -6.7) ★ |
| Answers at all | star tracker 5 deg out of line | 94.3% | 90.1% | -4.2 (-7.4 to -1.6) ★ |
| Answers at all | all but the gyro silent, during | 92.4% | 88.9% | -3.5 (-6.2 to -0.7) |
| Answers at all | all but the gyro silent, after | 95.1% | 91.0% | -4.1 (-7.6 to -1.2) ★ |
| Answers at all | gyro silent, during | 94.0% | 90.2% | -3.8 (-6.9 to -1.1) ★ |
| Answers at all | gyro silent, after | 95.1% | 91.7% | -3.5 (-6.9 to -0.7) |
| Answers at all | gyro and star tracker silent, during | 92.4% | 88.9% | -3.5 (-6.2 to -0.7) |
| Answers at all | gyro and star tracker silent, after | 95.1% | 91.0% | -4.1 (-7.6 to -1.3) ★ |
| Answers at all | everything silent, during | 92.4% | 88.9% | -3.5 (-6.2 to -0.7) |
| Answers at all | everything silent, after | 93.7% | 91.0% | -2.7 (-5.5 to -0.6) |
| Answers at all | gyro frozen, during | 94.0% | 90.0% | -4.0 (-7.3 to -1.3) ★ |
| Answers at all | gyro frozen, after | 95.1% | 91.0% | -4.2 (-7.6 to -1.4) ★ |
| Answers at all | gyro biased, during | 93.9% | 90.2% | -3.6 (-6.7 to -1.0) ★ |
| Answers at all | gyro biased, after | 95.1% | 91.7% | -3.4 (-6.8 to -0.6) |
| Answers at all | star tracker knocked by 2 deg, during | 93.3% | 90.5% | -2.8 (-5.6 to -0.5) |
| Answers at all | star tracker knocked by 5 deg, during | 94.0% | 90.2% | -3.9 (-7.0 to -1.1) ★ |
| Answers at all | star tracker knocked by 5 deg, after | 95.1% | 91.7% | -3.4 (-6.8 to -0.6) |
| Answers at all | one magnetometer lies, during | 94.0% | 90.2% | -3.7 (-6.8 to -1.0) ★ |
| Answers at all | one magnetometer lies, after | 95.1% | 91.7% | -3.5 (-6.9 to -0.7) |
| Within 0.1° | everything | 66.0% | 57.2% | -8.8 (-12.7 to -5.5) ★ |
| Within 0.1° | no gyro | 59.7% | 54.8% | -4.8 (-7.7 to -2.3) ★ |
| Within 0.1° | no Sun sensors | 64.7% | 54.8% | -9.9 (-13.9 to -6.5) ★ |
| Within 0.1° | no magnetometers | 64.7% | 55.2% | -9.5 (-13.3 to -6.1) ★ |
| Within 0.1° | one magnetometer | 65.7% | 55.8% | -9.9 (-13.8 to -6.5) ★ |
| Within 0.1° | gyro and star tracker only | 64.1% | 54.0% | -10.1 (-14.0 to -6.7) ★ |
| Within 0.1° | star tracker only | 55.3% | 51.8% | -3.5 (-5.5 to -1.7) ★ |
| Within 0.1° | all but the gyro silent, after | 66.1% | 56.1% | -10.0 (-14.6 to -5.9) ★ |
| Within 0.1° | gyro silent, during | 60.4% | 55.2% | -5.2 (-8.8 to -1.9) ★ |
| Within 0.1° | gyro silent, after | 66.0% | 57.2% | -8.8 (-13.3 to -5.0) ★ |
| Within 0.1° | gyro and star tracker silent, after | 65.1% | 55.1% | -10.1 (-14.4 to -6.1) ★ |
| Within 0.1° | everything silent, after | 65.1% | 55.1% | -10.0 (-14.4 to -6.1) ★ |
| Within 0.1° | gyro frozen, during | 56.8% | 52.7% | -4.1 (-7.7 to -0.9) |
| Within 0.1° | gyro frozen, after | 64.0% | 53.5% | -10.5 (-15.3 to -6.3) ★ |
| Within 0.1° | gyro biased, during | 61.3% | 55.0% | -6.3 (-10.1 to -3.0) ★ |
| Within 0.1° | gyro biased, after | 65.2% | 56.8% | -8.5 (-12.8 to -4.5) ★ |
| Within 0.1° | star tracker knocked by 5 deg, after | 64.9% | 54.5% | -10.4 (-15.3 to -5.6) ★ |
| Within 0.1° | one magnetometer lies, during | 65.7% | 57.0% | -8.7 (-13.2 to -4.9) ★ |
| Within 0.1° | one magnetometer lies, after | 67.5% | 57.7% | -9.8 (-14.7 to -5.4) ★ |
| Within 0.1° | random faults | 48.5% | 43.9% | -4.6 (-8.4 to -0.9) |
| Within 0.25° | everything | 77.4% | 68.5% | -8.9 (-12.7 to -5.5) ★ |
| Within 0.25° | no gyro | 73.0% | 65.0% | -8.0 (-11.6 to -4.8) ★ |
| Within 0.25° | no Sun sensors | 72.2% | 60.0% | -12.2 (-16.8 to -8.1) ★ |
| Within 0.25° | no magnetometers | 72.2% | 59.7% | -12.5 (-17.5 to -8.0) ★ |
| Within 0.25° | one magnetometer | 75.0% | 66.2% | -8.8 (-12.9 to -5.2) ★ |
| Within 0.25° | gyro and star tracker only | 70.4% | 58.3% | -12.1 (-17.1 to -7.7) ★ |
| Within 0.25° | star tracker only | 61.6% | 54.3% | -7.3 (-10.6 to -4.4) ★ |
| Within 0.25° | star tracker 5 deg out of line | 19.7% | 15.8% | -3.9 (-7.4 to -0.4) |
| Within 0.25° | all but the gyro silent, during | 71.2% | 64.0% | -7.2 (-12.1 to -2.8) ★ |
| Within 0.25° | all but the gyro silent, after | 79.6% | 70.0% | -9.6 (-14.2 to -5.1) ★ |
| Within 0.25° | gyro silent, during | 72.7% | 65.3% | -7.4 (-11.5 to -3.9) ★ |
| Within 0.25° | gyro silent, after | 79.4% | 69.0% | -10.5 (-15.7 to -5.7) ★ |
| Within 0.25° | gyro and star tracker silent, during | 64.2% | 59.4% | -4.8 (-8.7 to -1.1) |
| Within 0.25° | gyro and star tracker silent, after | 78.8% | 68.1% | -10.7 (-15.7 to -6.2) ★ |
| Within 0.25° | everything silent, after | 77.2% | 67.5% | -9.7 (-14.4 to -5.3) ★ |
| Within 0.25° | gyro frozen, during | 72.4% | 61.6% | -10.8 (-15.5 to -6.7) ★ |
| Within 0.25° | gyro frozen, after | 79.2% | 64.6% | -14.7 (-20.4 to -9.7) ★ |
| Within 0.25° | gyro biased, during | 73.1% | 64.4% | -8.7 (-13.0 to -4.8) ★ |
| Within 0.25° | gyro biased, after | 77.5% | 69.1% | -8.3 (-13.9 to -3.3) ★ |
| Within 0.25° | star tracker knocked by 5 deg, during | 70.2% | 65.1% | -5.1 (-9.8 to -0.6) |
| Within 0.25° | star tracker knocked by 5 deg, after | 78.8% | 69.2% | -9.6 (-15.2 to -4.5) ★ |
| Within 0.25° | one magnetometer lies, during | 75.2% | 67.0% | -8.2 (-12.6 to -4.0) ★ |
| Within 0.25° | one magnetometer lies, after | 82.1% | 72.4% | -9.7 (-14.9 to -5.0) ★ |
| Within 0.5° | everything | 82.5% | 76.7% | -5.8 (-9.4 to -2.6) ★ |
| Within 0.5° | no gyro | 79.4% | 72.3% | -7.1 (-10.3 to -4.2) ★ |
| Within 0.5° | no Sun sensors | 75.8% | 64.2% | -11.6 (-16.3 to -7.2) ★ |
| Within 0.5° | no magnetometers | 74.9% | 61.6% | -13.3 (-18.4 to -8.5) ★ |
| Within 0.5° | one magnetometer | 79.5% | 72.2% | -7.3 (-10.8 to -4.1) ★ |
| Within 0.5° | gyro and star tracker only | 73.1% | 60.3% | -12.8 (-17.9 to -8.2) ★ |
| Within 0.5° | star tracker only | 64.5% | 55.7% | -8.8 (-12.7 to -5.5) ★ |
| Within 0.5° | star tracker 5 deg out of line | 32.7% | 27.3% | -5.4 (-9.8 to -1.1) |
| Within 0.5° | all but the gyro silent, during | 77.1% | 69.2% | -7.8 (-12.7 to -3.6) ★ |
| Within 0.5° | all but the gyro silent, after | 87.4% | 79.7% | -7.7 (-12.2 to -3.4) ★ |
| Within 0.5° | gyro silent, during | 79.0% | 73.1% | -5.9 (-9.6 to -2.5) ★ |
| Within 0.5° | gyro silent, after | 87.4% | 80.6% | -6.8 (-11.0 to -2.9) ★ |
| Within 0.5° | gyro and star tracker silent, during | 75.4% | 70.1% | -5.3 (-9.1 to -1.9) ★ |
| Within 0.5° | gyro and star tracker silent, after | 86.7% | 79.7% | -7.0 (-11.5 to -3.0) ★ |
| Within 0.5° | everything silent, during | 63.1% | 58.5% | -4.6 (-8.3 to -1.3) ★ |
| Within 0.5° | everything silent, after | 84.9% | 78.1% | -6.8 (-11.1 to -2.7) ★ |
| Within 0.5° | gyro frozen, during | 79.2% | 68.6% | -10.6 (-14.9 to -6.6) ★ |
| Within 0.5° | gyro frozen, after | 87.6% | 72.8% | -14.8 (-20.8 to -9.5) ★ |
| Within 0.5° | gyro biased, during | 78.7% | 72.4% | -6.2 (-9.9 to -2.9) ★ |
| Within 0.5° | gyro biased, after | 86.5% | 80.1% | -6.4 (-10.7 to -2.6) ★ |
| Within 0.5° | star tracker knocked by 5 deg, after | 85.8% | 78.9% | -6.9 (-12.3 to -1.6) |
| Within 0.5° | one magnetometer lies, during | 81.2% | 74.0% | -7.2 (-11.3 to -3.5) ★ |
| Within 0.5° | one magnetometer lies, after | 87.3% | 81.2% | -6.1 (-10.5 to -1.9) ★ |
| Within 1° | no gyro | 84.1% | 79.0% | -5.1 (-8.6 to -1.9) ★ |
| Within 1° | no Sun sensors | 76.5% | 65.1% | -11.5 (-16.2 to -7.0) ★ |
| Within 1° | no magnetometers | 75.8% | 63.0% | -12.9 (-17.9 to -8.3) ★ |
| Within 1° | one magnetometer | 83.9% | 80.1% | -3.8 (-7.1 to -0.9) |
| Within 1° | gyro and star tracker only | 75.3% | 62.1% | -13.2 (-18.3 to -8.6) ★ |
| Within 1° | star tracker only | 66.5% | 57.3% | -9.2 (-13.3 to -5.6) ★ |
| Within 1° | all but the gyro silent, during | 82.2% | 77.8% | -4.3 (-8.7 to -0.0) |
| Within 1° | all but the gyro silent, after | 89.5% | 84.2% | -5.4 (-9.7 to -1.1) |
| Within 1° | gyro frozen, during | 83.8% | 77.2% | -6.5 (-10.6 to -2.8) ★ |
| Within 1° | gyro frozen, after | 89.3% | 78.8% | -10.5 (-15.6 to -5.8) ★ |
| Within 1° | gyro biased, after | 88.6% | 84.0% | -4.5 (-8.3 to -1.0) |
| Within 2° | no Sun sensors | 76.5% | 65.1% | -11.4 (-16.1 to -6.8) ★ |
| Within 2° | no magnetometers | 76.2% | 63.9% | -12.3 (-17.2 to -7.9) ★ |
| Within 2° | gyro and star tracker only | 75.6% | 63.5% | -12.1 (-16.9 to -7.7) ★ |
| Within 2° | star tracker only | 68.3% | 58.2% | -10.0 (-14.5 to -6.1) ★ |
| Within 2° | star tracker 5 deg out of line | 54.1% | 42.9% | -11.2 (-18.2 to -4.4) ★ |
| Within 2° | gyro frozen, after | 90.2% | 84.3% | -5.9 (-10.4 to -1.8) |
| Within 5° | no Sun sensors | 76.5% | 65.3% | -11.2 (-16.0 to -6.7) ★ |
| Within 5° | no magnetometers | 76.2% | 65.3% | -10.9 (-15.6 to -6.4) ★ |
| Within 5° | gyro and star tracker only | 75.6% | 65.3% | -10.3 (-14.9 to -5.9) ★ |
| Within 5° | star tracker only | 70.4% | 59.5% | -10.9 (-15.6 to -6.6) ★ |
| Within 5° | gyro frozen, after | 92.5% | 87.8% | -4.7 (-8.3 to -1.3) |
| Answer off by over 1° | no magnetometers | 0.5% | 2.4% | +1.9 (+0.1 to +4.2) |
| Answer off by over 1° | gyro and star tracker only | 0.4% | 3.2% | +2.8 (+0.6 to +5.4) |
| Answer off by over 1° | gyro frozen, after | 5.8% | 12.1% | +6.3 (+2.7 to +10.7) ★ |
| Answer off by over 2° | no magnetometers | 0.1% | 1.4% | +1.3 (+0.1 to +2.9) |
| Answer off by over 2° | gyro and star tracker only | 0.1% | 1.8% | +1.7 (+0.4 to +3.4) |
| Sure but wrong | star tracker 5 deg out of line | 25.6% | 38.7% | +13.1 (+5.6 to +21.3) ★ |
| Sure but wrong | gyro frozen, after | 0.0% | 2.6% | +2.6 (+0.6 to +5.1) |
| True error inside its own 3-sigma limit | star tracker 5 deg out of line | 72.8% | 57.0% | -15.8 (-24.3 to -8.2) ★ |
| True error inside its own 3-sigma limit | gyro frozen, after | 99.1% | 94.9% | -4.2 (-7.9 to -0.9) |
| 90% error | no gyro | 0.760° | 1.4° | 1.88× (1.02 to 2.99) |
| 90% error | gyro frozen, after | 0.347° | 1.5° | 4.21× (1.48 to 6.84) |
| 99% error | no magnetometers | 0.709° | 2.7° | 3.85× (1.23 to 6.87) |
| 99% error | gyro and star tracker only | 0.864° | 2.7° | 3.18× (1.85 to 4.08) |
| Median error, when both answer | star tracker 5 deg out of line | 1.2° | 2.8° | 2.36× (1.02 to 4.17) |
| 90% error, when both answer | no gyro | 0.660° | 1.1° | 1.63× (1.10 to 2.81) |
| 90% error, when both answer | no Sun sensors | 0.078° | 0.187° | 2.40× (1.50 to 3.60) ★ |
| 90% error, when both answer | no magnetometers | 0.082° | 0.184° | 2.24× (1.40 to 5.29) ★ |
| 90% error, when both answer | gyro and star tracker only | 0.082° | 0.265° | 3.23× (1.61 to 8.98) ★ |
| 90% error, when both answer | star tracker only | 0.140° | 0.307° | 2.19× (1.06 to 4.33) |
| 90% error, when both answer | gyro frozen, after | 0.338° | 1.5° | 4.33× (1.21 to 6.86) |
| 95% error, when both answer | no Sun sensors | 0.120° | 0.376° | 3.13× (1.93 to 3.82) ★ |
| 95% error, when both answer | no magnetometers | 0.123° | 0.632° | 5.16× (1.89 to 15.22) ★ |
| 95% error, when both answer | gyro and star tracker only | 0.132° | 0.984° | 7.45× (2.46 to 16.32) ★ |
| 95% error, when both answer | star tracker only | 0.389° | 1.4° | 3.49× (1.71 to 9.41) ★ |
| 99% error, when both answer | no Sun sensors | 0.341° | 0.612° | 1.79× (1.28 to 7.18) ★ |
| 99% error, when both answer | no magnetometers | 0.328° | 2.7° | 8.29× (2.66 to 14.14) ★ |
| 99% error, when both answer | gyro and star tracker only | 0.527° | 2.7° | 5.20× (2.93 to 14.92) ★ |
| 99% error, when both answer | star tracker only | 2.9° | 8.2° | 2.84× (1.35 to 8.73) ★ |
| Mean error, when both answer | no Sun sensors | 0.051° | 0.083° | 1.64× (1.28 to 2.13) ★ |
| Mean error, when both answer | no magnetometers | 0.053° | 0.147° | 2.77× (1.60 to 4.34) ★ |
| Mean error, when both answer | gyro and star tracker only | 0.057° | 0.174° | 3.07× (1.83 to 4.62) ★ |
| Mean error, when both answer | star tracker only | 0.148° | 0.407° | 2.74× (1.37 to 5.39) ★ |
| Root mean square error, when both answer | no Sun sensors | 0.076° | 0.199° | 2.63× (1.48 to 4.50) ★ |
| Root mean square error, when both answer | no magnetometers | 0.093° | 0.480° | 5.17× (2.54 to 9.28) ★ |
| Root mean square error, when both answer | gyro and star tracker only | 0.107° | 0.532° | 4.97× (2.90 to 8.89) ★ |
| Root mean square error, when both answer | star tracker only | 0.659° | 2.3° | 3.49× (1.35 to 8.03) ★ |

<!-- end -->

</details>

<details>
<summary>One AKD1500 against the filter with the same star tracker</summary>

<!-- table: losses one_same -->

| Measure | Window | Fair Kalman filter, star tracker of one AKD1500 | Spiking, one AKD1500 | Change (95% range) |
| --- | --- | --- | --- | --- |
| Within 0.1° | gyro silent, after | 58.6% | 55.3% | -3.3 (-6.6 to -0.2) |
| Within 0.1° | gyro frozen, after | 56.9% | 52.2% | -4.7 (-8.5 to -1.3) |
| Within 0.1° | gyro biased, after | 58.7% | 55.0% | -3.8 (-7.2 to -0.2) |
| Within 0.1° | star tracker knocked by 5 deg, after | 57.5% | 53.5% | -4.0 (-7.4 to -0.8) |
| Within 0.1° | one magnetometer lies, after | 59.8% | 56.0% | -3.8 (-6.8 to -1.1) |
| Within 0.25° | no gyro | 65.2% | 63.3% | -1.9 (-3.7 to -0.3) |
| Within 0.25° | one magnetometer | 67.1% | 64.5% | -2.6 (-4.3 to -1.1) ★ |
| Within 0.25° | all but the gyro silent, after | 71.8% | 69.0% | -2.8 (-5.2 to -0.6) |
| Within 0.25° | gyro silent, after | 72.0% | 69.0% | -3.0 (-6.0 to -0.3) |
| Within 0.25° | gyro and star tracker silent, after | 71.6% | 68.1% | -3.5 (-6.7 to -0.6) |
| Within 0.25° | everything silent, after | 70.0% | 67.5% | -2.5 (-4.9 to -0.4) |
| Within 0.25° | gyro frozen, after | 70.2% | 65.2% | -4.9 (-8.8 to -1.3) |
| Within 0.25° | gyro biased, during | 66.8% | 63.2% | -3.5 (-6.6 to -0.6) |
| Within 0.25° | gyro biased, after | 71.8% | 67.3% | -4.5 (-8.0 to -1.3) |
| Within 0.25° | star tracker knocked by 5 deg, after | 72.8% | 68.8% | -4.1 (-8.2 to -0.2) |
| Within 0.25° | one magnetometer lies, after | 73.9% | 71.1% | -2.9 (-5.8 to -0.1) |
| Within 0.5° | star tracker 5 deg out of line | 33.4% | 27.6% | -5.8 (-9.6 to -1.9) ★ |
| Within 0.5° | all but the gyro silent, after | 79.3% | 77.4% | -2.0 (-4.0 to -0.0) |
| Within 0.5° | gyro frozen, after | 79.1% | 72.7% | -6.5 (-10.7 to -2.7) ★ |
| Within 0.5° | gyro biased, after | 80.3% | 77.9% | -2.4 (-5.0 to -0.1) |
| Within 1° | gyro frozen, after | 82.4% | 78.8% | -3.6 (-7.3 to -0.3) |
| Answer off by over 1° | gyro frozen, after | 7.2% | 10.8% | +3.6 (+0.3 to +7.3) |
| Answer off by over 2° | star tracker only | 2.3% | 2.8% | +0.5 (+0.0 to +1.3) |
| Sure but wrong | no star tracker | 0.5% | 1.0% | +0.6 (+0.0 to +1.3) |
| Sure but wrong | star tracker 5 deg out of line | 24.5% | 35.8% | +11.4 (+5.9 to +17.4) ★ |
| Sure but wrong | gyro and star tracker silent, during | 0.6% | 0.8% | +0.2 (+0.0 to +0.5) |
| Sure but wrong | gyro frozen, during | 0.1% | 1.1% | +1.1 (+0.2 to +2.4) |
| Sure but wrong | gyro frozen, after | 0.0% | 2.1% | +2.1 (+0.1 to +4.6) |
| True error inside its own 3-sigma limit | everything | 99.9% | 98.8% | -1.2 (-2.1 to -0.4) ★ |
| True error inside its own 3-sigma limit | no star tracker | 99.3% | 98.5% | -0.9 (-1.9 to -0.0) |
| True error inside its own 3-sigma limit | no Sun sensors | 99.8% | 99.1% | -0.7 (-1.8 to -0.0) |
| True error inside its own 3-sigma limit | one magnetometer | 100.0% | 99.3% | -0.6 (-1.3 to -0.2) ★ |
| True error inside its own 3-sigma limit | star tracker 5 deg out of line | 72.5% | 59.7% | -12.8 (-19.4 to -6.8) ★ |
| True error inside its own 3-sigma limit | gyro frozen, after | 99.8% | 95.9% | -3.9 (-7.2 to -1.0) ★ |
| Root mean square error | star tracker only | 1.2° | 2.0° | 1.72× (1.01 to 2.85) |

<!-- end -->

</details>

<details>
<summary>Two AKD1500s against the filter with the same star tracker</summary>

<!-- table: losses two_same -->

| Measure | Window | Fair Kalman filter, star tracker of two AKD1500s | Spiking, two AKD1500s | Change (95% range) |
| --- | --- | --- | --- | --- |
| Within 0.1° | gyro frozen, after | 58.6% | 53.5% | -5.1 (-8.4 to -2.4) ★ |
| Within 0.1° | star tracker knocked by 5 deg, after | 57.8% | 54.5% | -3.3 (-6.5 to -0.5) |
| Within 0.25° | star tracker 5 deg out of line | 20.2% | 15.8% | -4.4 (-7.7 to -1.1) |
| Within 0.25° | gyro silent, after | 73.7% | 69.0% | -4.7 (-8.4 to -1.5) |
| Within 0.25° | gyro and star tracker silent, after | 71.9% | 68.1% | -3.8 (-7.3 to -0.7) |
| Within 0.25° | everything silent, after | 70.1% | 67.5% | -2.5 (-5.0 to -0.5) |
| Within 0.25° | gyro frozen, after | 72.1% | 64.6% | -7.6 (-11.8 to -4.1) ★ |
| Within 0.25° | gyro biased, after | 72.8% | 69.1% | -3.7 (-7.4 to -0.2) |
| Within 0.5° | star tracker 5 deg out of line | 32.7% | 27.3% | -5.4 (-9.5 to -1.6) |
| Within 0.5° | gyro frozen, during | 72.2% | 68.6% | -3.5 (-6.4 to -0.9) |
| Within 0.5° | gyro frozen, after | 80.4% | 72.8% | -7.6 (-12.4 to -3.3) ★ |
| Within 1° | gyro frozen, after | 84.4% | 78.8% | -5.5 (-9.6 to -2.1) ★ |
| Within 2° | star tracker 5 deg out of line | 49.9% | 42.9% | -7.0 (-13.0 to -1.1) |
| Answer off by over 1° | gyro frozen, after | 7.3% | 12.1% | +4.8 (+1.1 to +9.1) |
| Answer off by over 2° | star tracker 5 deg out of line | 40.1% | 47.2% | +7.1 (+1.2 to +13.1) |
| Sure but wrong | star tracker 5 deg out of line | 26.3% | 38.7% | +12.5 (+7.0 to +18.4) ★ |
| Sure but wrong | gyro frozen, during | 0.0% | 1.2% | +1.2 (+0.3 to +2.5) ★ |
| Sure but wrong | gyro frozen, after | 0.0% | 2.6% | +2.6 (+0.6 to +5.1) |
| True error inside its own 3-sigma limit | star tracker 5 deg out of line | 70.8% | 57.0% | -13.8 (-20.3 to -7.8) ★ |
| True error inside its own 3-sigma limit | all but the gyro silent, after | 99.7% | 99.1% | -0.6 (-1.6 to -0.0) |
| True error inside its own 3-sigma limit | gyro silent, after | 99.9% | 99.1% | -0.8 (-1.8 to -0.1) |
| True error inside its own 3-sigma limit | gyro and star tracker silent, after | 99.8% | 99.1% | -0.7 (-1.6 to -0.1) |
| True error inside its own 3-sigma limit | gyro frozen, during | 99.0% | 96.8% | -2.2 (-4.8 to -0.1) |
| True error inside its own 3-sigma limit | gyro frozen, after | 99.9% | 94.9% | -5.0 (-8.6 to -2.0) ★ |
| True error inside its own 3-sigma limit | gyro biased, after | 99.7% | 99.0% | -0.7 (-1.4 to -0.2) |

<!-- end -->

</details>

## Every measure in every window

### Against the fair Kalman filter with the star catalogue

<details>
<summary>Answers at all</summary>

<!-- table: case Answers at all -->

| Window | Filter | One AKD1500 | Change | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- |
| everything | 94.0% | 88.6% | -5.4 (-9.0 to -2.2) ▼ ★ | 90.5% | -3.6 (-6.5 to -1.0) ▼ ★ |
| no star tracker | 68.7% | 70.3% | **+1.6 (+0.3 to +3.4)** ★ | 70.3% | **+1.6 (+0.3 to +3.4)** ★ |
| no gyro | 91.8% | 88.6% | -3.2 (-7.4 to +0.9) | 90.5% | -1.3 (-4.8 to +2.3) |
| no Sun sensors | 76.6% | 61.8% | -14.8 (-20.4 to -9.5) ▼ ★ | 65.3% | -11.2 (-16.0 to -6.7) ▼ ★ |
| no magnetometers | 76.3% | 61.8% | -14.5 (-20.2 to -9.4) ▼ ★ | 65.3% | -11.0 (-15.7 to -6.6) ▼ ★ |
| one magnetometer | 94.0% | 88.6% | -5.4 (-9.0 to -2.1) ▼ ★ | 90.5% | -3.5 (-6.4 to -1.0) ▼ ★ |
| gyro and star tracker only | 75.7% | 61.8% | -13.9 (-19.4 to -8.9) ▼ ★ | 65.3% | -10.4 (-15.1 to -6.0) ▼ ★ |
| star tracker only | 72.0% | 60.3% | -11.6 (-17.0 to -6.9) ▼ ★ | 60.8% | -11.1 (-16.1 to -6.7) ▼ ★ |
| no gyro, no star tracker | 63.4% | 70.3% | **+7.0 (+3.8 to +10.5)** ★ | 70.3% | **+7.0 (+3.8 to +10.5)** ★ |
| star tracker 5 deg out of line | 94.3% | 88.9% | -5.4 (-8.9 to -2.4) ▼ ★ | 90.1% | -4.2 (-7.4 to -1.6) ▼ ★ |
| all but the gyro silent, during | 92.4% | 87.5% | -4.9 (-8.3 to -1.4) ▼ ★ | 88.9% | -3.5 (-6.2 to -0.7) ▼ |
| all but the gyro silent, after | 95.1% | 89.6% | -5.5 (-9.0 to -2.0) ▼ ★ | 91.0% | -4.1 (-7.6 to -1.2) ▼ ★ |
| gyro silent, during | 94.0% | 88.4% | -5.6 (-9.4 to -2.2) ▼ ★ | 90.2% | -3.8 (-6.9 to -1.1) ▼ ★ |
| gyro silent, after | 95.1% | 89.6% | -5.6 (-9.0 to -2.1) ▼ ★ | 91.7% | -3.5 (-6.9 to -0.7) ▼ |
| gyro and star tracker silent, during | 92.4% | 87.5% | -4.9 (-8.3 to -1.4) ▼ ★ | 88.9% | -3.5 (-6.2 to -0.7) ▼ |
| gyro and star tracker silent, after | 95.1% | 89.6% | -5.5 (-9.0 to -2.0) ▼ ★ | 91.0% | -4.1 (-7.6 to -1.3) ▼ ★ |
| everything silent, during | 92.4% | 87.5% | -4.9 (-8.3 to -1.4) ▼ ★ | 88.9% | -3.5 (-6.2 to -0.7) ▼ |
| everything silent, after | 93.7% | 89.6% | -4.1 (-7.6 to -1.2) ▼ ★ | 91.0% | -2.7 (-5.5 to -0.6) ▼ |
| gyro frozen, during | 94.0% | 88.4% | -5.6 (-9.4 to -2.2) ▼ ★ | 90.0% | -4.0 (-7.3 to -1.3) ▼ ★ |
| gyro frozen, after | 95.1% | 89.6% | -5.6 (-9.0 to -2.1) ▼ ★ | 91.0% | -4.2 (-7.6 to -1.4) ▼ ★ |
| gyro biased, during | 93.9% | 88.4% | -5.5 (-9.1 to -2.1) ▼ ★ | 90.2% | -3.6 (-6.7 to -1.0) ▼ ★ |
| gyro biased, after | 95.1% | 89.6% | -5.5 (-9.0 to -2.0) ▼ ★ | 91.7% | -3.4 (-6.8 to -0.6) ▼ |
| star tracker knocked by 2 deg, during | 93.3% | 88.4% | -4.9 (-8.4 to -1.7) ▼ ★ | 90.5% | -2.8 (-5.6 to -0.5) ▼ |
| star tracker knocked by 2 deg, after | 95.0% | 89.6% | -5.4 (-9.0 to -2.0) ▼ ★ | 93.1% | -1.9 (-4.6 to +0.1) |
| star tracker knocked by 5 deg, during | 94.0% | 89.2% | -4.9 (-8.3 to -1.8) ▼ ★ | 90.2% | -3.9 (-7.0 to -1.1) ▼ ★ |
| star tracker knocked by 5 deg, after | 95.1% | 91.0% | -4.1 (-7.6 to -1.3) ▼ ★ | 91.7% | -3.4 (-6.8 to -0.6) ▼ |
| one magnetometer lies, during | 94.0% | 88.4% | -5.6 (-9.4 to -2.2) ▼ ★ | 90.2% | -3.7 (-6.8 to -1.0) ▼ ★ |
| one magnetometer lies, after | 95.1% | 89.6% | -5.5 (-9.0 to -2.1) ▼ ★ | 91.7% | -3.5 (-6.9 to -0.7) ▼ |
| random faults | 77.2% | 76.3% | -0.8 (-5.3 to +3.6) | 77.0% | -0.1 (-4.3 to +4.1) |

<!-- end -->

</details>

<details>
<summary>Within 0.05°</summary>

<!-- table: case Within 0.05° -->

| Window | Filter | One AKD1500 | Change | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- |
| everything | 47.7% | 45.5% | -2.2 (-5.6 to +1.2) | 45.6% | -2.0 (-5.5 to +1.2) |
| no star tracker | 0.5% | 0.5% | -0.0 (-0.5 to +0.5) | 0.4% | -0.1 (-0.5 to +0.4) |
| no gyro | 45.2% | 44.3% | -1.0 (-3.8 to +1.7) | 44.9% | -0.4 (-3.2 to +2.3) |
| no Sun sensors | 47.1% | 44.0% | -3.1 (-6.5 to +0.3) | 44.3% | -2.8 (-6.1 to +0.6) |
| no magnetometers | 47.1% | 45.1% | -2.0 (-5.4 to +1.2) | 45.0% | -2.1 (-5.3 to +1.0) |
| one magnetometer | 47.8% | 44.9% | -2.9 (-6.5 to +0.5) | 45.1% | -2.8 (-6.3 to +0.6) |
| gyro and star tracker only | 47.0% | 43.9% | -3.1 (-6.4 to -0.0) ▼ | 44.3% | -2.8 (-6.0 to +0.2) |
| star tracker only | 42.7% | 42.5% | -0.2 (-2.1 to +1.9) | 42.9% | +0.2 (-1.8 to +2.3) |
| no gyro, no star tracker | 0.4% | 0.4% | +0.0 (-0.3 to +0.3) | 0.4% | +0.0 (-0.3 to +0.3) |
| star tracker 5 deg out of line | 0.3% | 0.3% | -0.1 (-0.5 to +0.4) | 0.4% | +0.0 (-0.4 to +0.6) |
| all but the gyro silent, during | 21.3% | 26.0% | **+4.6 (+0.5 to +9.0)** | 25.6% | **+4.2 (+0.0 to +8.5)** |
| all but the gyro silent, after | 49.2% | 44.8% | -4.3 (-9.0 to +0.3) | 44.9% | -4.3 (-9.0 to +0.3) |
| gyro silent, during | 47.1% | 44.5% | -2.6 (-6.0 to +0.8) | 45.3% | -1.8 (-5.1 to +1.5) |
| gyro silent, after | 47.8% | 45.4% | -2.4 (-7.0 to +2.0) | 46.4% | -1.4 (-5.8 to +2.9) |
| gyro and star tracker silent, during | 18.3% | 22.1% | +3.8 (-0.0 to +7.9) | 23.3% | **+5.0 (+1.1 to +8.9)** |
| gyro and star tracker silent, after | 48.9% | 44.7% | -4.3 (-8.7 to -0.1) ▼ | 45.1% | -3.8 (-8.2 to +0.3) |
| everything silent, during | 8.0% | 17.1% | **+9.1 (+5.7 to +12.6)** ★ | 16.8% | **+8.7 (+5.3 to +12.3)** ★ |
| everything silent, after | 48.5% | 44.3% | -4.2 (-8.5 to -0.2) ▼ | 44.9% | -3.6 (-7.8 to +0.3) |
| gyro frozen, during | 39.8% | 41.5% | +1.8 (-1.6 to +4.9) | 42.8% | +3.1 (-0.1 to +6.2) |
| gyro frozen, after | 45.5% | 43.8% | -1.7 (-7.1 to +3.5) | 44.3% | -1.2 (-6.5 to +3.9) |
| gyro biased, during | 45.1% | 43.5% | -1.6 (-5.2 to +1.8) | 44.6% | -0.6 (-4.0 to +2.8) |
| gyro biased, after | 45.8% | 45.1% | -0.6 (-5.0 to +3.5) | 45.9% | +0.1 (-3.8 to +3.9) |
| star tracker knocked by 2 deg, during | 25.9% | 30.6% | +4.7 (+0.1 to +9.3) | 30.3% | +4.4 (-0.4 to +9.1) |
| star tracker knocked by 2 deg, after | 42.7% | 43.9% | +1.2 (-5.0 to +7.6) | 44.0% | +1.3 (-4.9 to +7.8) |
| star tracker knocked by 5 deg, during | 28.8% | 31.1% | +2.2 (-2.4 to +6.7) | 30.5% | +1.7 (-2.9 to +6.2) |
| star tracker knocked by 5 deg, after | 48.5% | 44.0% | -4.5 (-9.6 to +0.3) | 44.1% | -4.5 (-9.5 to +0.3) |
| one magnetometer lies, during | 47.9% | 45.1% | -2.8 (-7.0 to +1.1) | 45.5% | -2.4 (-6.7 to +1.5) |
| one magnetometer lies, after | 48.2% | 46.3% | -1.9 (-6.6 to +2.8) | 46.8% | -1.4 (-6.0 to +3.2) |
| random faults | 34.6% | 35.5% | +1.0 (-2.4 to +4.2) | 35.2% | +0.7 (-2.6 to +3.9) |

<!-- end -->

</details>

<details>
<summary>Within 0.1°</summary>

<!-- table: case Within 0.1° -->

| Window | Filter | One AKD1500 | Change | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- |
| everything | 66.0% | 56.2% | -9.8 (-13.7 to -6.4) ▼ ★ | 57.2% | -8.8 (-12.7 to -5.5) ▼ ★ |
| no star tracker | 4.1% | 3.4% | -0.6 (-2.6 to +1.3) | 3.3% | -0.8 (-2.7 to +1.2) |
| no gyro | 59.7% | 53.5% | -6.1 (-9.2 to -3.5) ▼ ★ | 54.8% | -4.8 (-7.7 to -2.3) ▼ ★ |
| no Sun sensors | 64.7% | 54.2% | -10.6 (-14.7 to -7.0) ▼ ★ | 54.8% | -9.9 (-13.9 to -6.5) ▼ ★ |
| no magnetometers | 64.7% | 54.2% | -10.5 (-14.4 to -7.1) ▼ ★ | 55.2% | -9.5 (-13.3 to -6.1) ▼ ★ |
| one magnetometer | 65.7% | 54.6% | -11.2 (-15.2 to -7.5) ▼ ★ | 55.8% | -9.9 (-13.8 to -6.5) ▼ ★ |
| gyro and star tracker only | 64.1% | 53.4% | -10.6 (-14.6 to -7.2) ▼ ★ | 54.0% | -10.1 (-14.0 to -6.7) ▼ ★ |
| star tracker only | 55.3% | 51.1% | -4.2 (-6.4 to -2.3) ▼ ★ | 51.8% | -3.5 (-5.5 to -1.7) ▼ ★ |
| no gyro, no star tracker | 2.8% | 2.4% | -0.5 (-1.5 to +0.5) | 2.3% | -0.5 (-1.6 to +0.4) |
| star tracker 5 deg out of line | 3.8% | 2.7% | -1.2 (-3.0 to +0.4) | 2.6% | -1.2 (-3.0 to +0.4) |
| all but the gyro silent, during | 51.6% | 49.0% | -2.7 (-7.5 to +1.8) | 48.1% | -3.5 (-8.5 to +1.2) |
| all but the gyro silent, after | 66.1% | 55.9% | -10.2 (-14.8 to -6.0) ▼ ★ | 56.1% | -10.0 (-14.6 to -5.9) ▼ ★ |
| gyro silent, during | 60.4% | 54.8% | -5.6 (-9.2 to -2.2) ▼ ★ | 55.2% | -5.2 (-8.8 to -1.9) ▼ ★ |
| gyro silent, after | 66.0% | 55.3% | -10.7 (-15.5 to -6.4) ▼ ★ | 57.2% | -8.8 (-13.3 to -5.0) ▼ ★ |
| gyro and star tracker silent, during | 39.4% | 41.7% | +2.3 (-2.4 to +7.0) | 42.3% | +2.8 (-2.1 to +7.8) |
| gyro and star tracker silent, after | 65.1% | 53.9% | -11.2 (-16.0 to -6.6) ▼ ★ | 55.1% | -10.1 (-14.4 to -6.1) ▼ ★ |
| everything silent, during | 21.0% | 31.1% | **+10.0 (+6.5 to +13.7)** ★ | 30.3% | **+9.2 (+5.5 to +13.1)** ★ |
| everything silent, after | 65.1% | 54.3% | -10.8 (-15.4 to -6.7) ▼ ★ | 55.1% | -10.0 (-14.4 to -6.1) ▼ ★ |
| gyro frozen, during | 56.8% | 51.4% | -5.4 (-9.1 to -2.2) ▼ ★ | 52.7% | -4.1 (-7.7 to -0.9) ▼ |
| gyro frozen, after | 64.0% | 52.2% | -11.7 (-16.7 to -7.2) ▼ ★ | 53.5% | -10.5 (-15.3 to -6.3) ▼ ★ |
| gyro biased, during | 61.3% | 53.7% | -7.6 (-11.4 to -4.3) ▼ ★ | 55.0% | -6.3 (-10.1 to -3.0) ▼ ★ |
| gyro biased, after | 65.2% | 55.0% | -10.3 (-15.2 to -5.7) ▼ ★ | 56.8% | -8.5 (-12.8 to -4.5) ▼ ★ |
| star tracker knocked by 2 deg, during | 48.4% | 52.2% | +3.8 (-2.0 to +9.6) | 51.4% | +3.0 (-2.9 to +8.9) |
| star tracker knocked by 2 deg, after | 58.2% | 53.5% | -4.8 (-11.2 to +1.6) | 54.3% | -3.9 (-10.3 to +2.6) |
| star tracker knocked by 5 deg, during | 56.0% | 52.0% | -3.9 (-8.9 to +0.8) | 51.3% | -4.7 (-9.9 to +0.3) |
| star tracker knocked by 5 deg, after | 64.9% | 53.5% | -11.4 (-16.3 to -6.6) ▼ ★ | 54.5% | -10.4 (-15.3 to -5.6) ▼ ★ |
| one magnetometer lies, during | 65.7% | 56.4% | -9.3 (-13.8 to -5.5) ▼ ★ | 57.0% | -8.7 (-13.2 to -4.9) ▼ ★ |
| one magnetometer lies, after | 67.5% | 56.0% | -11.5 (-16.6 to -7.0) ▼ ★ | 57.7% | -9.8 (-14.7 to -5.4) ▼ ★ |
| random faults | 48.5% | 44.8% | -3.6 (-7.5 to +0.0) | 43.9% | -4.6 (-8.4 to -0.9) ▼ |

<!-- end -->

</details>

<details>
<summary>Within 0.25°</summary>

<!-- table: case Within 0.25° -->

| Window | Filter | One AKD1500 | Change | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- |
| everything | 77.4% | 67.6% | -9.8 (-14.1 to -6.0) ▼ ★ | 68.5% | -8.9 (-12.7 to -5.5) ▼ ★ |
| no star tracker | 21.1% | 20.4% | -0.7 (-3.2 to +2.0) | 20.2% | -0.9 (-3.5 to +1.9) |
| no gyro | 73.0% | 63.3% | -9.7 (-13.9 to -6.1) ▼ ★ | 65.0% | -8.0 (-11.6 to -4.8) ▼ ★ |
| no Sun sensors | 72.2% | 58.8% | -13.4 (-18.3 to -9.0) ▼ ★ | 60.0% | -12.2 (-16.8 to -8.1) ▼ ★ |
| no magnetometers | 72.2% | 58.7% | -13.5 (-18.7 to -8.9) ▼ ★ | 59.7% | -12.5 (-17.5 to -8.0) ▼ ★ |
| one magnetometer | 75.0% | 64.5% | -10.5 (-14.9 to -6.6) ▼ ★ | 66.2% | -8.8 (-12.9 to -5.2) ▼ ★ |
| gyro and star tracker only | 70.4% | 57.5% | -13.0 (-18.0 to -8.6) ▼ ★ | 58.3% | -12.1 (-17.1 to -7.7) ▼ ★ |
| star tracker only | 61.6% | 53.2% | -8.4 (-11.8 to -5.3) ▼ ★ | 54.3% | -7.3 (-10.6 to -4.4) ▼ ★ |
| no gyro, no star tracker | 16.7% | 16.7% | +0.0 (-2.2 to +2.4) | 16.6% | -0.1 (-2.3 to +2.4) |
| star tracker 5 deg out of line | 19.7% | 17.3% | -2.4 (-5.8 to +1.0) | 15.8% | -3.9 (-7.4 to -0.4) ▼ |
| all but the gyro silent, during | 71.2% | 63.6% | -7.6 (-12.5 to -3.0) ▼ ★ | 64.0% | -7.2 (-12.1 to -2.8) ▼ ★ |
| all but the gyro silent, after | 79.6% | 69.0% | -10.6 (-15.2 to -6.2) ▼ ★ | 70.0% | -9.6 (-14.2 to -5.1) ▼ ★ |
| gyro silent, during | 72.7% | 63.6% | -9.1 (-13.6 to -5.1) ▼ ★ | 65.3% | -7.4 (-11.5 to -3.9) ▼ ★ |
| gyro silent, after | 79.4% | 69.0% | -10.4 (-15.6 to -5.6) ▼ ★ | 69.0% | -10.5 (-15.7 to -5.7) ▼ ★ |
| gyro and star tracker silent, during | 64.2% | 59.0% | -5.2 (-9.1 to -1.6) ▼ ★ | 59.4% | -4.8 (-8.7 to -1.1) ▼ |
| gyro and star tracker silent, after | 78.8% | 68.1% | -10.7 (-15.7 to -6.3) ▼ ★ | 68.1% | -10.7 (-15.7 to -6.2) ▼ ★ |
| everything silent, during | 46.1% | 48.6% | +2.5 (-0.7 to +5.6) | 47.6% | +1.5 (-1.8 to +4.8) |
| everything silent, after | 77.2% | 67.5% | -9.7 (-14.4 to -5.4) ▼ ★ | 67.5% | -9.7 (-14.4 to -5.3) ▼ ★ |
| gyro frozen, during | 72.4% | 61.0% | -11.4 (-16.3 to -7.0) ▼ ★ | 61.6% | -10.8 (-15.5 to -6.7) ▼ ★ |
| gyro frozen, after | 79.2% | 65.2% | -14.0 (-19.9 to -8.6) ▼ ★ | 64.6% | -14.7 (-20.4 to -9.7) ▼ ★ |
| gyro biased, during | 73.1% | 63.2% | -9.9 (-14.6 to -5.8) ▼ ★ | 64.4% | -8.7 (-13.0 to -4.8) ▼ ★ |
| gyro biased, after | 77.5% | 67.3% | -10.2 (-15.7 to -5.0) ▼ ★ | 69.1% | -8.3 (-13.9 to -3.3) ▼ ★ |
| star tracker knocked by 2 deg, during | 61.2% | 64.3% | +3.1 (-3.3 to +9.4) | 65.0% | +3.9 (-2.3 to +9.9) |
| star tracker knocked by 2 deg, after | 71.3% | 68.9% | -2.4 (-9.5 to +4.3) | 69.2% | -2.1 (-9.2 to +4.6) |
| star tracker knocked by 5 deg, during | 70.2% | 64.5% | -5.7 (-10.7 to -1.1) ▼ | 65.1% | -5.1 (-9.8 to -0.6) ▼ |
| star tracker knocked by 5 deg, after | 78.8% | 68.8% | -10.0 (-15.6 to -4.8) ▼ ★ | 69.2% | -9.6 (-15.2 to -4.5) ▼ ★ |
| one magnetometer lies, during | 75.2% | 65.7% | -9.6 (-14.3 to -5.2) ▼ ★ | 67.0% | -8.2 (-12.6 to -4.0) ▼ ★ |
| one magnetometer lies, after | 82.1% | 71.1% | -11.1 (-16.5 to -6.1) ▼ ★ | 72.4% | -9.7 (-14.9 to -5.0) ▼ ★ |
| random faults | 57.0% | 54.5% | -2.5 (-7.0 to +2.0) | 54.6% | -2.4 (-6.8 to +2.0) |

<!-- end -->

</details>

<details>
<summary>Within 0.5°</summary>

<!-- table: case Within 0.5° -->

| Window | Filter | One AKD1500 | Change | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- |
| everything | 82.5% | 74.3% | -8.2 (-12.4 to -4.5) ▼ ★ | 76.7% | -5.8 (-9.4 to -2.6) ▼ ★ |
| no star tracker | 33.5% | 35.6% | +2.1 (-0.0 to +4.5) | 35.6% | +2.1 (-0.2 to +4.6) |
| no gyro | 79.4% | 71.2% | -8.2 (-11.9 to -4.9) ▼ ★ | 72.3% | -7.1 (-10.3 to -4.2) ▼ ★ |
| no Sun sensors | 75.8% | 60.4% | -15.3 (-21.0 to -10.2) ▼ ★ | 64.2% | -11.6 (-16.3 to -7.2) ▼ ★ |
| no magnetometers | 74.9% | 60.7% | -14.2 (-19.7 to -9.1) ▼ ★ | 61.6% | -13.3 (-18.4 to -8.5) ▼ ★ |
| one magnetometer | 79.5% | 70.7% | -8.7 (-12.7 to -5.2) ▼ ★ | 72.2% | -7.3 (-10.8 to -4.1) ▼ ★ |
| gyro and star tracker only | 73.1% | 59.3% | -13.8 (-19.1 to -9.0) ▼ ★ | 60.3% | -12.8 (-17.9 to -8.2) ▼ ★ |
| star tracker only | 64.5% | 54.7% | -9.8 (-13.7 to -6.4) ▼ ★ | 55.7% | -8.8 (-12.7 to -5.5) ▼ ★ |
| no gyro, no star tracker | 30.5% | 31.5% | +1.0 (-1.4 to +3.7) | 31.5% | +1.1 (-1.4 to +3.8) |
| star tracker 5 deg out of line | 32.7% | 27.6% | -5.1 (-9.2 to -1.0) ▼ | 27.3% | -5.4 (-9.8 to -1.1) ▼ |
| all but the gyro silent, during | 77.1% | 68.9% | -8.2 (-12.8 to -4.2) ▼ ★ | 69.2% | -7.8 (-12.7 to -3.6) ▼ ★ |
| all but the gyro silent, after | 87.4% | 77.4% | -10.0 (-14.7 to -5.5) ▼ ★ | 79.7% | -7.7 (-12.2 to -3.4) ▼ ★ |
| gyro silent, during | 79.0% | 71.8% | -7.2 (-11.0 to -3.9) ▼ ★ | 73.1% | -5.9 (-9.6 to -2.5) ▼ ★ |
| gyro silent, after | 87.4% | 78.5% | -8.9 (-13.4 to -4.7) ▼ ★ | 80.6% | -6.8 (-11.0 to -2.9) ▼ ★ |
| gyro and star tracker silent, during | 75.4% | 69.6% | -5.8 (-9.3 to -2.7) ▼ ★ | 70.1% | -5.3 (-9.1 to -1.9) ▼ ★ |
| gyro and star tracker silent, after | 86.7% | 77.7% | -9.0 (-13.6 to -4.8) ▼ ★ | 79.7% | -7.0 (-11.5 to -3.0) ▼ ★ |
| everything silent, during | 63.1% | 58.5% | -4.5 (-7.6 to -1.8) ▼ ★ | 58.5% | -4.6 (-8.3 to -1.3) ▼ ★ |
| everything silent, after | 84.9% | 76.9% | -8.0 (-12.3 to -4.1) ▼ ★ | 78.1% | -6.8 (-11.1 to -2.7) ▼ ★ |
| gyro frozen, during | 79.2% | 68.2% | -11.0 (-15.6 to -6.9) ▼ ★ | 68.6% | -10.6 (-14.9 to -6.6) ▼ ★ |
| gyro frozen, after | 87.6% | 72.7% | -14.9 (-20.9 to -9.2) ▼ ★ | 72.8% | -14.8 (-20.8 to -9.5) ▼ ★ |
| gyro biased, during | 78.7% | 71.8% | -6.9 (-11.0 to -3.3) ▼ ★ | 72.4% | -6.2 (-9.9 to -2.9) ▼ ★ |
| gyro biased, after | 86.5% | 77.9% | -8.6 (-13.3 to -4.3) ▼ ★ | 80.1% | -6.4 (-10.7 to -2.6) ▼ ★ |
| star tracker knocked by 2 deg, during | 68.0% | 71.7% | +3.7 (-2.4 to +9.6) | 72.8% | +4.8 (-1.2 to +11.0) |
| star tracker knocked by 2 deg, after | 78.4% | 76.5% | -1.9 (-8.7 to +4.7) | 78.9% | +0.5 (-6.4 to +7.3) |
| star tracker knocked by 5 deg, during | 76.9% | 71.7% | -5.2 (-9.7 to -1.0) ▼ | 72.8% | -4.1 (-8.6 to +0.4) |
| star tracker knocked by 5 deg, after | 85.8% | 76.5% | -9.3 (-14.7 to -4.0) ▼ ★ | 78.9% | -6.9 (-12.3 to -1.6) ▼ |
| one magnetometer lies, during | 81.2% | 72.4% | -8.9 (-13.3 to -5.0) ▼ ★ | 74.0% | -7.2 (-11.3 to -3.5) ▼ ★ |
| one magnetometer lies, after | 87.3% | 78.9% | -8.4 (-13.5 to -3.4) ▼ ★ | 81.2% | -6.1 (-10.5 to -1.9) ▼ ★ |
| random faults | 63.0% | 62.1% | -0.9 (-5.7 to +3.8) | 62.4% | -0.6 (-5.4 to +4.1) |

<!-- end -->

</details>

<details>
<summary>Within 1°</summary>

<!-- table: case Within 1° -->

| Window | Filter | One AKD1500 | Change | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- |
| everything | 85.8% | 81.6% | -4.2 (-8.6 to +0.1) | 83.2% | -2.6 (-6.2 to +1.0) |
| no star tracker | 41.0% | 50.9% | **+9.8 (+5.8 to +14.2)** ★ | 51.2% | **+10.2 (+6.1 to +14.7)** ★ |
| no gyro | 84.1% | 77.8% | -6.3 (-10.1 to -2.9) ▼ ★ | 79.0% | -5.1 (-8.6 to -1.9) ▼ ★ |
| no Sun sensors | 76.5% | 61.8% | -14.8 (-20.4 to -9.5) ▼ ★ | 65.1% | -11.5 (-16.2 to -7.0) ▼ ★ |
| no magnetometers | 75.8% | 60.8% | -15.0 (-20.6 to -9.8) ▼ ★ | 63.0% | -12.9 (-17.9 to -8.3) ▼ ★ |
| one magnetometer | 83.9% | 78.6% | -5.3 (-9.4 to -1.6) ▼ | 80.1% | -3.8 (-7.1 to -0.9) ▼ |
| gyro and star tracker only | 75.3% | 60.0% | -15.3 (-20.7 to -10.2) ▼ ★ | 62.1% | -13.2 (-18.3 to -8.6) ▼ ★ |
| star tracker only | 66.5% | 56.3% | -10.2 (-14.4 to -6.6) ▼ ★ | 57.3% | -9.2 (-13.3 to -5.6) ▼ ★ |
| no gyro, no star tracker | 39.4% | 45.1% | **+5.7 (+2.3 to +9.2)** ★ | 45.0% | **+5.6 (+2.1 to +9.2)** ★ |
| star tracker 5 deg out of line | 42.6% | 38.5% | -4.1 (-10.3 to +2.0) | 37.7% | -4.9 (-11.3 to +1.4) |
| all but the gyro silent, during | 82.2% | 78.2% | -4.0 (-8.5 to +0.4) | 77.8% | -4.3 (-8.7 to -0.0) ▼ |
| all but the gyro silent, after | 89.5% | 83.4% | -6.2 (-11.0 to -1.5) ▼ | 84.2% | -5.4 (-9.7 to -1.1) ▼ |
| gyro silent, during | 83.7% | 80.9% | -2.7 (-7.1 to +1.6) | 81.8% | -1.9 (-5.8 to +2.0) |
| gyro silent, after | 89.3% | 84.1% | -5.2 (-10.0 to -0.8) ▼ | 85.8% | -3.5 (-7.6 to +0.5) |
| gyro and star tracker silent, during | 80.7% | 79.3% | -1.5 (-5.8 to +2.7) | 79.4% | -1.3 (-5.4 to +2.8) |
| gyro and star tracker silent, after | 88.6% | 83.7% | -4.9 (-9.5 to -0.4) ▼ | 85.6% | -3.0 (-7.0 to +0.9) |
| everything silent, during | 74.1% | 71.3% | -2.8 (-6.6 to +1.0) | 70.9% | -3.2 (-6.8 to +0.4) |
| everything silent, after | 87.9% | 83.4% | -4.5 (-8.9 to -0.3) ▼ | 84.4% | -3.5 (-7.4 to +0.4) |
| gyro frozen, during | 83.8% | 76.9% | -6.9 (-11.6 to -2.8) ▼ ★ | 77.2% | -6.5 (-10.6 to -2.8) ▼ ★ |
| gyro frozen, after | 89.3% | 78.8% | -10.5 (-15.7 to -5.7) ▼ ★ | 78.8% | -10.5 (-15.6 to -5.8) ▼ ★ |
| gyro biased, during | 83.4% | 80.5% | -2.9 (-7.3 to +1.3) | 80.7% | -2.7 (-6.7 to +1.2) |
| gyro biased, after | 88.6% | 83.0% | -5.5 (-10.2 to -1.1) ▼ | 84.0% | -4.5 (-8.3 to -1.0) ▼ |
| star tracker knocked by 2 deg, during | 72.5% | 80.1% | **+7.6 (+1.7 to +13.9)** | 80.4% | **+7.9 (+2.1 to +14.0)** |
| star tracker knocked by 2 deg, after | 80.8% | 81.8% | +1.0 (-5.3 to +7.5) | 83.1% | +2.3 (-4.2 to +8.9) |
| star tracker knocked by 5 deg, during | 80.8% | 80.0% | -0.8 (-5.6 to +3.9) | 80.3% | -0.6 (-5.1 to +4.1) |
| star tracker knocked by 5 deg, after | 87.8% | 81.8% | -6.0 (-11.0 to -1.1) ▼ | 83.1% | -4.7 (-9.7 to +0.3) |
| one magnetometer lies, during | 85.1% | 81.3% | -3.8 (-8.6 to +0.9) | 82.4% | -2.7 (-6.6 to +1.2) |
| one magnetometer lies, after | 89.3% | 84.3% | -5.0 (-9.6 to -0.6) ▼ | 86.2% | -3.1 (-7.0 to +0.6) |
| random faults | 66.5% | 68.0% | +1.4 (-3.8 to +6.6) | 68.0% | +1.5 (-3.4 to +6.4) |

<!-- end -->

</details>

<details>
<summary>Within 2°</summary>

<!-- table: case Within 2° -->

| Window | Filter | One AKD1500 | Change | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- |
| everything | 87.1% | 84.4% | -2.6 (-7.0 to +1.7) | 85.5% | -1.6 (-5.3 to +2.1) |
| no star tracker | 49.6% | 59.3% | **+9.6 (+5.4 to +14.1)** ★ | 58.2% | **+8.6 (+4.6 to +12.8)** ★ |
| no gyro | 87.2% | 83.3% | -3.9 (-7.6 to -0.3) ▼ | 85.0% | -2.2 (-5.5 to +1.0) |
| no Sun sensors | 76.5% | 61.8% | -14.8 (-20.4 to -9.5) ▼ ★ | 65.1% | -11.4 (-16.1 to -6.8) ▼ ★ |
| no magnetometers | 76.2% | 61.0% | -15.2 (-20.8 to -10.0) ▼ ★ | 63.9% | -12.3 (-17.2 to -7.9) ▼ ★ |
| one magnetometer | 86.9% | 83.4% | -3.5 (-7.7 to +0.6) | 84.9% | -2.0 (-5.5 to +1.4) |
| gyro and star tracker only | 75.6% | 60.7% | -14.9 (-20.4 to -9.8) ▼ ★ | 63.5% | -12.1 (-16.9 to -7.7) ▼ ★ |
| star tracker only | 68.3% | 57.5% | -10.8 (-15.4 to -6.8) ▼ ★ | 58.2% | -10.0 (-14.5 to -6.1) ▼ ★ |
| no gyro, no star tracker | 48.8% | 56.0% | **+7.2 (+3.4 to +11.5)** ★ | 56.4% | **+7.6 (+3.7 to +11.9)** ★ |
| star tracker 5 deg out of line | 54.1% | 46.0% | -8.1 (-14.9 to -1.3) ▼ | 42.9% | -11.2 (-18.2 to -4.4) ▼ ★ |
| all but the gyro silent, during | 84.0% | 82.2% | -1.9 (-6.8 to +3.1) | 81.9% | -2.1 (-6.9 to +2.8) |
| all but the gyro silent, after | 90.4% | 86.5% | -3.9 (-8.6 to +0.7) | 87.7% | -2.7 (-6.9 to +1.6) |
| gyro silent, during | 85.3% | 83.5% | -1.8 (-6.0 to +2.3) | 84.4% | -1.0 (-4.5 to +2.7) |
| gyro silent, after | 90.2% | 86.3% | -4.0 (-8.6 to +0.4) | 88.1% | -2.2 (-6.2 to +1.7) |
| gyro and star tracker silent, during | 82.6% | 82.1% | -0.4 (-4.5 to +3.7) | 82.3% | -0.3 (-4.1 to +3.6) |
| gyro and star tracker silent, after | 89.6% | 85.9% | -3.7 (-8.2 to +0.6) | 87.4% | -2.2 (-6.3 to +1.7) |
| everything silent, during | 79.5% | 78.6% | -1.0 (-5.4 to +3.5) | 78.8% | -0.8 (-5.1 to +3.6) |
| everything silent, after | 88.9% | 86.2% | -2.7 (-6.9 to +1.6) | 87.4% | -1.4 (-5.2 to +2.3) |
| gyro frozen, during | 85.1% | 81.0% | -4.1 (-8.8 to +0.3) | 81.8% | -3.2 (-7.4 to +0.7) |
| gyro frozen, after | 90.2% | 83.6% | -6.5 (-11.3 to -2.1) ▼ ★ | 84.3% | -5.9 (-10.4 to -1.8) ▼ |
| gyro biased, during | 85.3% | 83.5% | -1.8 (-6.0 to +2.5) | 84.1% | -1.2 (-4.7 to +2.4) |
| gyro biased, after | 89.8% | 85.8% | -4.0 (-8.8 to +0.5) | 86.5% | -3.3 (-7.4 to +0.7) |
| star tracker knocked by 2 deg, during | 80.5% | 82.9% | +2.3 (-2.8 to +7.6) | 82.7% | +2.2 (-2.8 to +7.3) |
| star tracker knocked by 2 deg, after | 86.9% | 84.9% | -1.9 (-7.2 to +3.1) | 87.9% | +1.0 (-3.7 to +5.8) |
| star tracker knocked by 5 deg, during | 82.1% | 82.7% | +0.5 (-4.2 to +5.4) | 82.4% | +0.3 (-4.4 to +5.1) |
| star tracker knocked by 5 deg, after | 88.7% | 84.8% | -4.0 (-8.9 to +0.9) | 85.3% | -3.5 (-8.5 to +1.4) |
| one magnetometer lies, during | 86.2% | 84.1% | -2.1 (-6.9 to +2.5) | 84.4% | -1.8 (-5.7 to +2.3) |
| one magnetometer lies, after | 90.0% | 86.4% | -3.6 (-8.3 to +1.1) | 88.1% | -1.9 (-5.9 to +2.0) |
| random faults | 68.9% | 71.3% | +2.4 (-2.4 to +7.2) | 72.1% | +3.2 (-1.4 to +8.0) |

<!-- end -->

</details>

<details>
<summary>Within 5°</summary>

<!-- table: case Within 5° -->

| Window | Filter | One AKD1500 | Change | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- |
| everything | 89.2% | 86.6% | -2.6 (-7.1 to +1.6) | 88.3% | -1.0 (-4.8 to +2.8) |
| no star tracker | 57.3% | 64.4% | **+7.1 (+3.0 to +11.4)** ★ | 64.6% | **+7.3 (+3.3 to +11.6)** ★ |
| no gyro | 90.0% | 86.4% | -3.6 (-7.5 to -0.1) ▼ | 88.0% | -2.1 (-5.3 to +1.0) |
| no Sun sensors | 76.5% | 61.8% | -14.8 (-20.4 to -9.5) ▼ ★ | 65.3% | -11.2 (-16.0 to -6.7) ▼ ★ |
| no magnetometers | 76.2% | 61.7% | -14.5 (-20.1 to -9.4) ▼ ★ | 65.3% | -10.9 (-15.6 to -6.4) ▼ ★ |
| one magnetometer | 89.7% | 86.3% | -3.4 (-7.8 to +0.9) | 88.1% | -1.6 (-5.5 to +2.1) |
| gyro and star tracker only | 75.6% | 61.7% | -13.9 (-19.3 to -8.8) ▼ ★ | 65.3% | -10.3 (-14.9 to -5.9) ▼ ★ |
| star tracker only | 70.4% | 59.0% | -11.4 (-16.3 to -6.9) ▼ ★ | 59.5% | -10.9 (-15.6 to -6.6) ▼ ★ |
| no gyro, no star tracker | 56.5% | 63.5% | **+6.9 (+3.5 to +10.6)** ★ | 63.4% | **+6.8 (+3.3 to +10.6)** ★ |
| star tracker 5 deg out of line | 82.7% | 78.8% | -3.8 (-8.8 to +0.9) | 80.3% | -2.4 (-7.2 to +2.3) |
| all but the gyro silent, during | 86.2% | 84.7% | -1.5 (-6.4 to +4.0) | 86.1% | -0.1 (-4.9 to +4.8) |
| all but the gyro silent, after | 91.8% | 87.7% | -4.1 (-8.2 to -0.3) ▼ | 89.2% | -2.6 (-6.2 to +1.0) |
| gyro silent, during | 88.9% | 86.1% | -2.9 (-7.4 to +1.8) | 87.9% | -1.1 (-5.2 to +3.1) |
| gyro silent, after | 92.5% | 87.8% | -4.8 (-9.0 to -0.8) ▼ | 90.0% | -2.6 (-6.2 to +0.8) |
| gyro and star tracker silent, during | 87.2% | 85.1% | -2.1 (-6.5 to +2.4) | 86.5% | -0.7 (-4.9 to +3.5) |
| gyro and star tracker silent, after | 92.5% | 87.5% | -5.0 (-9.4 to -0.9) ▼ | 89.3% | -3.2 (-7.0 to +0.6) |
| everything silent, during | 83.5% | 83.3% | -0.3 (-5.0 to +4.8) | 84.6% | +1.1 (-3.3 to +5.8) |
| everything silent, after | 90.8% | 87.8% | -3.0 (-6.8 to +0.7) | 89.3% | -1.5 (-5.0 to +1.9) |
| gyro frozen, during | 88.7% | 85.1% | -3.6 (-7.9 to +0.6) | 86.4% | -2.3 (-6.0 to +1.4) |
| gyro frozen, after | 92.5% | 86.0% | -6.5 (-10.4 to -2.8) ▼ ★ | 87.8% | -4.7 (-8.3 to -1.3) ▼ |
| gyro biased, during | 88.8% | 86.1% | -2.8 (-7.5 to +1.9) | 87.8% | -1.1 (-5.3 to +3.0) |
| gyro biased, after | 92.7% | 87.9% | -4.8 (-9.0 to -0.6) ▼ | 89.3% | -3.4 (-7.2 to +0.2) |
| star tracker knocked by 2 deg, during | 87.7% | 86.2% | -1.5 (-6.2 to +3.1) | 88.1% | +0.4 (-3.7 to +4.5) |
| star tracker knocked by 2 deg, after | 92.2% | 87.9% | -4.3 (-8.6 to -0.1) ▼ | 91.4% | -0.8 (-4.2 to +2.3) |
| star tracker knocked by 5 deg, during | 86.2% | 86.3% | +0.1 (-4.2 to +4.8) | 87.2% | +1.0 (-3.5 to +5.6) |
| star tracker knocked by 5 deg, after | 90.8% | 88.0% | -2.8 (-7.1 to +1.4) | 88.6% | -2.2 (-6.7 to +2.3) |
| one magnetometer lies, during | 88.7% | 86.1% | -2.6 (-7.3 to +2.0) | 87.9% | -0.8 (-5.0 to +3.3) |
| one magnetometer lies, after | 91.8% | 87.9% | -3.9 (-8.1 to +0.1) | 90.0% | -1.9 (-5.6 to +1.6) |
| random faults | 71.7% | 74.8% | +3.1 (-2.0 to +8.3) | 75.5% | +3.8 (-1.2 to +8.8) |

<!-- end -->

</details>

<details>
<summary>Answer off by over 1°</summary>

<!-- table: case Answer off by over 1° -->

| Window | Filter | One AKD1500 | Change | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- |
| everything | 8.2% | 7.0% | -1.2 (-3.9 to +1.1) | 7.3% | -1.0 (-3.4 to +1.2) |
| no star tracker | 27.7% | 19.5% | **-8.2 (-12.6 to -3.8)** ★ | 19.1% | **-8.6 (-13.0 to -4.1)** ★ |
| no gyro | 7.7% | 10.8% | +3.1 (-0.6 to +7.1) | 11.5% | +3.8 (-0.0 to +7.6) |
| no Sun sensors | 0.0% | 0.0% | -0.0 (-0.1 to +0.0) | 0.3% | +0.2 (-0.1 to +0.8) |
| no magnetometers | 0.5% | 0.9% | +0.4 (-0.7 to +2.0) | 2.4% | +1.9 (+0.1 to +4.2) ▼ |
| one magnetometer | 10.1% | 10.0% | -0.0 (-1.9 to +1.8) | 10.4% | +0.3 (-1.2 to +1.8) |
| gyro and star tracker only | 0.4% | 1.8% | +1.3 (-0.2 to +3.3) | 3.2% | +2.8 (+0.6 to +5.4) ▼ |
| star tracker only | 5.5% | 4.1% | -1.4 (-4.1 to +1.2) | 3.6% | -1.9 (-4.4 to +0.4) |
| no gyro, no star tracker | 24.0% | 25.2% | +1.3 (-3.1 to +5.8) | 25.3% | +1.4 (-3.1 to +5.9) |
| star tracker 5 deg out of line | 51.7% | 50.4% | -1.3 (-8.2 to +5.9) | 52.3% | +0.6 (-6.0 to +7.8) |
| all but the gyro silent, during | 10.2% | 9.3% | -0.9 (-4.4 to +2.8) | 11.1% | +0.9 (-3.1 to +4.9) |
| all but the gyro silent, after | 5.5% | 6.2% | +0.7 (-2.3 to +3.7) | 6.8% | +1.3 (-1.6 to +4.2) |
| gyro silent, during | 10.3% | 7.5% | -2.9 (-6.3 to +0.3) | 8.5% | -1.8 (-5.3 to +1.4) |
| gyro silent, after | 5.8% | 5.5% | -0.3 (-3.1 to +2.3) | 5.8% | +0.0 (-2.9 to +2.8) |
| gyro and star tracker silent, during | 11.6% | 8.2% | -3.4 (-7.1 to +0.1) | 9.4% | -2.2 (-6.2 to +1.6) |
| gyro and star tracker silent, after | 6.5% | 5.9% | -0.6 (-3.9 to +2.5) | 5.4% | -1.1 (-4.1 to +1.6) |
| everything silent, during | 18.3% | 16.2% | -2.0 (-5.9 to +1.6) | 18.0% | -0.3 (-4.1 to +3.7) |
| everything silent, after | 5.8% | 6.2% | +0.4 (-2.4 to +3.2) | 6.6% | +0.8 (-2.1 to +3.6) |
| gyro frozen, during | 10.3% | 11.5% | +1.3 (-2.1 to +5.0) | 12.8% | +2.5 (-0.8 to +6.2) |
| gyro frozen, after | 5.8% | 10.8% | +5.0 (+1.4 to +9.0) ▼ | 12.1% | +6.3 (+2.7 to +10.7) ▼ ★ |
| gyro biased, during | 10.5% | 7.9% | -2.6 (-5.8 to +0.5) | 9.5% | -0.9 (-4.3 to +2.3) |
| gyro biased, after | 6.5% | 6.5% | +0.1 (-3.1 to +3.3) | 7.6% | +1.2 (-1.7 to +4.1) |
| star tracker knocked by 2 deg, during | 20.8% | 8.3% | **-12.5 (-17.9 to -7.5)** ★ | 10.1% | **-10.7 (-15.9 to -5.8)** ★ |
| star tracker knocked by 2 deg, after | 14.2% | 7.8% | **-6.5 (-12.3 to -0.9)** | 10.0% | -4.2 (-10.4 to +1.8) |
| star tracker knocked by 5 deg, during | 13.2% | 9.1% | **-4.0 (-8.1 to -0.4)** | 9.9% | -3.3 (-7.3 to +0.5) |
| star tracker knocked by 5 deg, after | 7.2% | 9.2% | +1.9 (-2.5 to +6.4) | 8.5% | +1.3 (-2.9 to +5.6) |
| one magnetometer lies, during | 8.9% | 7.1% | -1.8 (-4.7 to +1.0) | 7.9% | -1.0 (-3.7 to +1.5) |
| one magnetometer lies, after | 5.8% | 5.3% | -0.5 (-3.3 to +2.0) | 5.5% | -0.4 (-2.8 to +1.9) |
| random faults | 10.6% | 8.4% | -2.3 (-6.0 to +1.3) | 9.0% | -1.6 (-5.3 to +1.8) |

<!-- end -->

</details>

<details>
<summary>Answer off by over 2°</summary>

<!-- table: case Answer off by over 2° -->

| Window | Filter | One AKD1500 | Change | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- |
| everything | 7.0% | 4.2% | **-2.8 (-5.4 to -0.5)** | 5.0% | -2.0 (-4.5 to +0.2) |
| no star tracker | 19.1% | 11.0% | **-8.0 (-12.7 to -3.4)** ★ | 12.1% | **-7.0 (-11.4 to -2.6)** ★ |
| no gyro | 4.6% | 5.3% | +0.7 (-2.4 to +4.0) | 5.5% | +0.9 (-2.4 to +4.2) |
| no Sun sensors | 0.0% | 0.0% | -0.0 (-0.1 to +0.0) | 0.2% | +0.1 (-0.1 to +0.5) |
| no magnetometers | 0.1% | 0.8% | +0.7 (-0.2 to +1.9) | 1.4% | +1.3 (+0.1 to +2.9) ▼ |
| one magnetometer | 7.1% | 5.2% | -1.8 (-4.1 to +0.1) | 5.6% | -1.5 (-3.6 to +0.3) |
| gyro and star tracker only | 0.1% | 1.0% | +0.9 (-0.1 to +2.3) | 1.8% | +1.7 (+0.4 to +3.4) ▼ |
| star tracker only | 3.7% | 2.8% | -0.9 (-3.1 to +1.2) | 2.6% | -1.1 (-3.2 to +0.8) |
| no gyro, no star tracker | 14.6% | 14.3% | -0.3 (-4.8 to +4.3) | 13.9% | -0.7 (-5.2 to +3.9) |
| star tracker 5 deg out of line | 40.2% | 42.9% | +2.7 (-4.8 to +10.2) | 47.2% | +7.0 (-0.5 to +14.6) |
| all but the gyro silent, during | 8.3% | 5.3% | -3.0 (-6.7 to +0.4) | 6.9% | -1.4 (-5.6 to +2.1) |
| all but the gyro silent, after | 4.7% | 3.1% | -1.6 (-4.4 to +1.1) | 3.3% | -1.4 (-4.2 to +1.3) |
| gyro silent, during | 8.7% | 4.9% | **-3.8 (-6.8 to -1.3)** ★ | 5.9% | **-2.8 (-5.8 to -0.2)** |
| gyro silent, after | 4.9% | 3.3% | -1.6 (-4.3 to +0.9) | 3.6% | -1.3 (-3.9 to +1.1) |
| gyro and star tracker silent, during | 9.8% | 5.4% | **-4.4 (-7.7 to -1.6)** ★ | 6.6% | -3.2 (-6.6 to +0.1) |
| gyro and star tracker silent, after | 5.5% | 3.7% | -1.8 (-4.8 to +1.2) | 3.6% | -1.9 (-4.9 to +0.8) |
| everything silent, during | 12.8% | 8.9% | **-3.9 (-7.8 to -0.2)** | 10.1% | -2.7 (-6.9 to +1.4) |
| everything silent, after | 4.8% | 3.4% | -1.4 (-4.2 to +1.1) | 3.6% | -1.3 (-4.0 to +1.3) |
| gyro frozen, during | 8.9% | 7.4% | -1.5 (-4.8 to +1.8) | 8.1% | -0.8 (-4.0 to +2.5) |
| gyro frozen, after | 5.0% | 5.9% | +1.0 (-1.7 to +3.9) | 6.7% | +1.7 (-0.9 to +4.9) |
| gyro biased, during | 8.6% | 4.9% | **-3.7 (-6.7 to -1.1)** | 6.2% | **-2.4 (-5.3 to -0.0)** |
| gyro biased, after | 5.3% | 3.8% | -1.5 (-4.3 to +1.2) | 5.2% | -0.1 (-2.9 to +2.6) |
| star tracker knocked by 2 deg, during | 12.8% | 5.6% | **-7.2 (-11.3 to -3.6)** ★ | 7.7% | **-5.0 (-9.2 to -1.2)** |
| star tracker knocked by 2 deg, after | 8.1% | 4.6% | -3.5 (-7.7 to +0.6) | 5.1% | -3.0 (-7.2 to +1.1) |
| star tracker knocked by 5 deg, during | 11.9% | 6.5% | **-5.4 (-9.5 to -1.7)** | 7.7% | **-4.2 (-8.2 to -0.5)** |
| star tracker knocked by 5 deg, after | 6.3% | 6.2% | -0.1 (-4.4 to +4.1) | 6.4% | +0.1 (-4.1 to +4.4) |
| one magnetometer lies, during | 7.8% | 4.3% | **-3.5 (-6.5 to -0.9)** | 5.8% | -2.0 (-4.9 to +0.5) |
| one magnetometer lies, after | 5.2% | 3.2% | -2.0 (-4.9 to +0.7) | 3.6% | -1.6 (-4.3 to +0.9) |
| random faults | 8.3% | 5.1% | **-3.2 (-6.6 to -0.2)** | 4.9% | **-3.4 (-6.7 to -0.3)** |

<!-- end -->

</details>

<details>
<summary>Answer off by over 5°</summary>

<!-- table: case Answer off by over 5° -->

| Window | Filter | One AKD1500 | Change | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- |
| everything | 4.8% | 2.0% | **-2.8 (-5.5 to -0.4)** | 2.2% | **-2.6 (-5.3 to -0.2)** |
| no star tracker | 11.4% | 5.9% | **-5.5 (-9.6 to -1.5)** | 5.7% | **-5.7 (-9.8 to -1.7)** |
| no gyro | 1.7% | 2.2% | +0.5 (-1.9 to +3.2) | 2.5% | +0.8 (-1.8 to +3.7) |
| no Sun sensors | 0.0% | 0.0% | -0.0 (-0.1 to +0.0) | 0.0% | -0.0 (-0.1 to +0.0) |
| no magnetometers | 0.1% | 0.1% | -0.0 (-0.3 to +0.3) | 0.1% | -0.1 (-0.3 to +0.1) |
| one magnetometer | 4.2% | 2.3% | -2.0 (-4.7 to +0.6) | 2.4% | -1.9 (-4.5 to +0.6) |
| gyro and star tracker only | 0.1% | 0.1% | -0.0 (-0.3 to +0.3) | 0.1% | -0.1 (-0.3 to +0.1) |
| star tracker only | 1.6% | 1.3% | -0.3 (-2.1 to +1.3) | 1.3% | -0.3 (-1.9 to +1.1) |
| no gyro, no star tracker | 6.8% | 6.9% | +0.1 (-3.8 to +3.9) | 7.0% | +0.1 (-3.8 to +4.2) |
| star tracker 5 deg out of line | 11.6% | 10.1% | -1.6 (-5.8 to +2.8) | 9.8% | -1.8 (-6.2 to +2.4) |
| all but the gyro silent, during | 6.2% | 2.8% | -3.4 (-7.5 to +0.2) | 2.8% | -3.4 (-7.5 to +0.2) |
| all but the gyro silent, after | 3.3% | 1.9% | **-1.4 (-3.2 to -0.1)** | 1.8% | **-1.5 (-3.5 to -0.1)** |
| gyro silent, during | 5.1% | 2.3% | -2.8 (-6.0 to +0.3) | 2.4% | -2.7 (-6.0 to +0.3) |
| gyro silent, after | 2.6% | 1.8% | -0.8 (-2.8 to +0.9) | 1.7% | -0.9 (-3.3 to +0.9) |
| gyro and star tracker silent, during | 5.2% | 2.4% | -2.8 (-6.0 to +0.3) | 2.4% | -2.8 (-6.0 to +0.3) |
| gyro and star tracker silent, after | 2.6% | 2.1% | -0.5 (-2.6 to +1.5) | 1.7% | -0.9 (-3.3 to +0.9) |
| everything silent, during | 8.8% | 4.2% | **-4.6 (-8.9 to -0.7)** | 4.3% | **-4.6 (-8.9 to -0.6)** |
| everything silent, after | 2.9% | 1.8% | -1.1 (-3.2 to +0.8) | 1.7% | -1.2 (-3.5 to +0.8) |
| gyro frozen, during | 5.3% | 3.3% | -2.0 (-4.6 to +0.2) | 3.6% | -1.7 (-4.3 to +0.5) |
| gyro frozen, after | 2.6% | 3.6% | +0.9 (-0.3 to +2.4) | 3.1% | +0.5 (-0.9 to +2.1) |
| gyro biased, during | 5.1% | 2.3% | -2.7 (-6.1 to +0.3) | 2.5% | -2.6 (-5.7 to +0.4) |
| gyro biased, after | 2.3% | 1.6% | -0.7 (-3.5 to +1.4) | 2.4% | +0.0 (-2.4 to +2.4) |
| star tracker knocked by 2 deg, during | 5.6% | 2.2% | **-3.4 (-6.7 to -0.5)** | 2.3% | **-3.2 (-6.5 to -0.4)** |
| star tracker knocked by 2 deg, after | 2.8% | 1.7% | -1.2 (-3.5 to +0.9) | 1.7% | -1.2 (-3.6 to +0.9) |
| star tracker knocked by 5 deg, during | 7.8% | 2.8% | **-5.0 (-8.7 to -1.7)** ★ | 3.0% | **-4.8 (-8.5 to -1.5)** ★ |
| star tracker knocked by 5 deg, after | 4.2% | 2.9% | -1.3 (-4.8 to +2.0) | 3.1% | -1.2 (-4.8 to +2.3) |
| one magnetometer lies, during | 5.3% | 2.3% | **-3.0 (-6.2 to -0.2)** | 2.3% | **-2.9 (-6.1 to -0.2)** |
| one magnetometer lies, after | 3.3% | 1.7% | **-1.6 (-3.7 to -0.1)** | 1.7% | **-1.6 (-3.7 to -0.0)** |
| random faults | 5.5% | 1.5% | **-3.9 (-7.6 to -0.7)** | 1.5% | **-4.0 (-7.6 to -0.8)** |

<!-- end -->

</details>

<details>
<summary>Answer off by over 10°</summary>

<!-- table: case Answer off by over 10° -->

| Window | Filter | One AKD1500 | Change | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- |
| everything | 3.0% | 1.6% | -1.3 (-4.2 to +1.4) | 1.5% | -1.5 (-4.3 to +1.2) |
| no star tracker | 7.0% | 2.1% | **-4.8 (-8.9 to -1.1)** | 2.0% | **-5.0 (-9.0 to -1.3)** |
| no gyro | 0.3% | 1.4% | +1.1 (-0.1 to +3.0) | 1.4% | +1.1 (-0.1 to +3.0) |
| no Sun sensors | 0.0% | 0.0% | -0.0 (-0.1 to +0.0) | 0.0% | -0.0 (-0.1 to +0.0) |
| no magnetometers | 0.1% | 0.0% | -0.1 (-0.3 to +0.0) | 0.0% | -0.1 (-0.3 to +0.0) |
| one magnetometer | 3.1% | 0.4% | **-2.7 (-5.2 to -0.6)** ★ | 0.0% | **-3.1 (-5.9 to -0.7)** ★ |
| gyro and star tracker only | 0.1% | 0.0% | -0.1 (-0.3 to +0.0) | 0.0% | -0.1 (-0.3 to +0.0) |
| star tracker only | 0.5% | 0.4% | -0.1 (-1.0 to +0.7) | 0.5% | -0.0 (-0.9 to +0.7) |
| no gyro, no star tracker | 2.8% | 1.9% | -0.8 (-3.7 to +1.9) | 1.9% | -0.8 (-3.7 to +1.9) |
| star tracker 5 deg out of line | 3.0% | 1.6% | -1.4 (-4.2 to +1.4) | 1.5% | -1.5 (-4.4 to +1.2) |
| all but the gyro silent, during | 3.5% | 2.0% | -1.5 (-4.9 to +1.7) | 1.4% | -2.1 (-4.9 to +0.7) |
| all but the gyro silent, after | 1.6% | 1.4% | -0.3 (-3.0 to +2.5) | 1.4% | -0.3 (-3.0 to +2.5) |
| gyro silent, during | 2.7% | 1.6% | -1.0 (-4.3 to +2.0) | 0.9% | -1.8 (-4.7 to +0.8) |
| gyro silent, after | 1.1% | 1.3% | +0.2 (-2.0 to +2.5) | 0.5% | -0.6 (-2.3 to +1.0) |
| gyro and star tracker silent, during | 2.7% | 1.6% | -1.0 (-4.3 to +2.0) | 0.9% | -1.8 (-4.7 to +0.8) |
| gyro and star tracker silent, after | 1.1% | 1.3% | +0.2 (-2.0 to +2.5) | 0.5% | -0.6 (-2.3 to +1.0) |
| everything silent, during | 4.6% | 2.5% | -2.1 (-5.5 to +1.2) | 1.9% | -2.7 (-5.9 to +0.3) |
| everything silent, after | 1.5% | 1.4% | -0.2 (-2.8 to +2.5) | 0.9% | -0.6 (-3.0 to +1.7) |
| gyro frozen, during | 2.0% | 1.7% | -0.2 (-2.9 to +2.4) | 1.5% | -0.5 (-3.1 to +2.1) |
| gyro frozen, after | 2.1% | 1.2% | -0.9 (-3.2 to +1.4) | 0.8% | -1.3 (-3.9 to +1.2) |
| gyro biased, during | 2.6% | 1.6% | -0.9 (-4.0 to +2.1) | 0.8% | -1.7 (-4.5 to +0.7) |
| gyro biased, after | 0.7% | 1.3% | +0.6 (-0.5 to +2.2) | 0.4% | -0.3 (-1.5 to +0.8) |
| star tracker knocked by 2 deg, during | 3.1% | 1.6% | -1.4 (-4.9 to +1.6) | 1.5% | -1.6 (-4.9 to +1.5) |
| star tracker knocked by 2 deg, after | 2.3% | 1.4% | -1.0 (-3.5 to +1.4) | 1.0% | -1.3 (-3.9 to +1.1) |
| star tracker knocked by 5 deg, during | 3.1% | 1.6% | -1.4 (-4.9 to +1.6) | 1.5% | -1.6 (-4.9 to +1.5) |
| star tracker knocked by 5 deg, after | 2.3% | 1.4% | -1.0 (-3.5 to +1.4) | 1.0% | -1.3 (-3.9 to +1.1) |
| one magnetometer lies, during | 2.9% | 1.6% | -1.3 (-4.8 to +1.9) | 1.6% | -1.4 (-4.8 to +1.8) |
| one magnetometer lies, after | 2.3% | 1.4% | -1.0 (-3.5 to +1.4) | 1.3% | -1.1 (-3.6 to +1.3) |
| random faults | 4.1% | 0.3% | **-3.7 (-7.0 to -1.0)** | 0.1% | **-4.0 (-7.2 to -1.4)** |

<!-- end -->

</details>

<details>
<summary>Answer off by over 20°</summary>

<!-- table: case Answer off by over 20° -->

| Window | Filter | One AKD1500 | Change | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- |
| everything | 0.3% | 0.0% | -0.3 (-0.7 to +0.0) | 0.0% | -0.3 (-0.7 to +0.0) |
| no star tracker | 1.3% | 0.2% | -1.1 (-2.9 to +0.1) | 0.2% | -1.1 (-2.9 to +0.1) |
| no gyro | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | +0.0 (+0.0 to +0.0) |
| no Sun sensors | 0.0% | 0.0% | -0.0 (-0.1 to +0.0) | 0.0% | -0.0 (-0.1 to +0.0) |
| no magnetometers | 0.1% | 0.0% | -0.1 (-0.3 to +0.0) | 0.0% | -0.1 (-0.3 to +0.0) |
| one magnetometer | 0.3% | 0.0% | -0.3 (-0.7 to +0.0) | 0.0% | -0.3 (-0.7 to +0.0) |
| gyro and star tracker only | 0.1% | 0.0% | -0.1 (-0.3 to +0.0) | 0.0% | -0.1 (-0.3 to +0.0) |
| star tracker only | 0.1% | 0.2% | +0.0 (-0.3 to +0.4) | 0.2% | +0.0 (-0.3 to +0.4) |
| no gyro, no star tracker | 0.9% | 0.3% | -0.6 (-2.2 to +0.4) | 0.3% | -0.6 (-2.2 to +0.4) |
| star tracker 5 deg out of line | 0.3% | 0.0% | -0.3 (-0.7 to +0.0) | 0.0% | -0.3 (-0.7 to +0.0) |
| all but the gyro silent, during | 1.1% | 0.0% | -1.1 (-2.8 to +0.0) | 0.0% | -1.1 (-2.8 to +0.0) |
| all but the gyro silent, after | 0.1% | 0.0% | -0.1 (-0.3 to +0.0) | 0.0% | -0.1 (-0.3 to +0.0) |
| gyro silent, during | 0.3% | 0.0% | -0.3 (-1.0 to +0.0) | 0.0% | -0.3 (-1.0 to +0.0) |
| gyro silent, after | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | +0.0 (+0.0 to +0.0) |
| gyro and star tracker silent, during | 0.3% | 0.0% | -0.3 (-1.0 to +0.0) | 0.0% | -0.3 (-1.0 to +0.0) |
| gyro and star tracker silent, after | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | +0.0 (+0.0 to +0.0) |
| everything silent, during | 1.4% | 0.0% | **-1.3 (-3.2 to -0.0)** | 0.0% | **-1.3 (-3.2 to -0.0)** |
| everything silent, after | 0.2% | 0.0% | -0.2 (-0.7 to +0.0) | 0.0% | -0.2 (-0.7 to +0.0) |
| gyro frozen, during | 0.4% | 0.0% | -0.4 (-1.3 to +0.0) | 0.0% | -0.4 (-1.3 to +0.0) |
| gyro frozen, after | 0.0% | 0.0% | +0.0 (+0.0 to +0.1) | 0.0% | +0.0 (+0.0 to +0.1) |
| gyro biased, during | 0.4% | 0.0% | -0.4 (-1.3 to +0.0) | 0.0% | -0.4 (-1.3 to +0.0) |
| gyro biased, after | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | +0.0 (+0.0 to +0.0) |
| star tracker knocked by 2 deg, during | 0.2% | 0.0% | -0.2 (-0.5 to +0.0) | 0.0% | -0.2 (-0.5 to +0.0) |
| star tracker knocked by 2 deg, after | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | +0.0 (+0.0 to +0.0) |
| star tracker knocked by 5 deg, during | 0.2% | 0.0% | -0.2 (-0.5 to +0.0) | 0.0% | -0.2 (-0.5 to +0.0) |
| star tracker knocked by 5 deg, after | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | +0.0 (+0.0 to +0.0) |
| one magnetometer lies, during | 0.2% | 0.0% | -0.2 (-0.5 to +0.0) | 0.0% | -0.2 (-0.5 to +0.0) |
| one magnetometer lies, after | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | +0.0 (+0.0 to +0.0) |
| random faults | 1.3% | 0.0% | **-1.3 (-3.3 to -0.0)** | 0.0% | **-1.3 (-3.3 to -0.0)** |

<!-- end -->

</details>

<details>
<summary>Sure but wrong</summary>

<!-- table: case Sure but wrong -->

| Window | Filter | One AKD1500 | Change | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- |
| everything | 0.0% | 0.4% | +0.4 (+0.0 to +0.9) | 0.2% | +0.2 (+0.0 to +0.5) |
| no star tracker | 0.5% | 1.0% | +0.6 (+0.0 to +1.3) ▼ | 0.7% | +0.2 (-0.3 to +0.9) |
| no gyro | 0.9% | 0.4% | -0.5 (-1.4 to +0.2) | 0.2% | **-0.7 (-1.6 to -0.1)** |
| no Sun sensors | 0.0% | 0.0% | -0.0 (-0.1 to +0.0) | 0.0% | -0.0 (-0.1 to +0.0) |
| no magnetometers | 0.2% | 0.0% | -0.2 (-0.5 to +0.0) | 0.0% | -0.2 (-0.5 to +0.0) |
| one magnetometer | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | +0.0 (+0.0 to +0.1) |
| gyro and star tracker only | 0.2% | 0.0% | -0.2 (-0.5 to +0.0) | 0.0% | -0.2 (-0.5 to +0.0) |
| star tracker only | 0.5% | 0.8% | +0.3 (-0.7 to +1.4) | 0.8% | +0.3 (-0.7 to +1.1) |
| no gyro, no star tracker | 1.2% | 0.3% | -0.9 (-2.6 to +0.3) | 0.3% | -0.9 (-2.6 to +0.3) |
| star tracker 5 deg out of line | 25.6% | 35.8% | +10.2 (+2.5 to +18.3) ▼ | 38.7% | +13.1 (+5.6 to +21.3) ▼ ★ |
| all but the gyro silent, during | 0.0% | 0.0% | -0.0 (-0.0 to +0.0) | 0.0% | -0.0 (-0.0 to +0.0) |
| all but the gyro silent, after | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | +0.0 (+0.0 to +0.0) |
| gyro silent, during | 0.5% | 0.2% | -0.3 (-1.4 to +0.4) | 0.1% | -0.4 (-1.4 to +0.2) |
| gyro silent, after | 0.0% | 0.0% | +0.0 (+0.0 to +0.1) | 0.0% | +0.0 (+0.0 to +0.0) |
| gyro and star tracker silent, during | 1.1% | 0.8% | -0.2 (-1.3 to +0.5) | 0.7% | -0.3 (-1.3 to +0.3) |
| gyro and star tracker silent, after | 0.0% | 0.0% | +0.0 (+0.0 to +0.1) | 0.0% | +0.0 (+0.0 to +0.0) |
| everything silent, during | 3.3% | 1.9% | **-1.5 (-3.3 to -0.0)** | 1.4% | **-1.9 (-3.8 to -0.4)** |
| everything silent, after | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | +0.0 (+0.0 to +0.0) |
| gyro frozen, during | 0.7% | 1.1% | +0.5 (-0.9 to +2.0) | 1.2% | +0.5 (-0.9 to +2.1) |
| gyro frozen, after | 0.0% | 2.1% | +2.1 (+0.1 to +4.6) ▼ | 2.6% | +2.6 (+0.6 to +5.1) ▼ |
| gyro biased, during | 1.3% | 0.1% | -1.2 (-3.0 to +0.1) | 0.1% | -1.2 (-2.9 to +0.1) |
| gyro biased, after | 0.0% | 0.2% | +0.2 (+0.0 to +0.7) | 0.3% | +0.3 (+0.0 to +0.7) |
| star tracker knocked by 2 deg, during | 11.3% | 1.3% | **-10.1 (-14.6 to -6.0)** ★ | 1.2% | **-10.1 (-14.6 to -6.1)** ★ |
| star tracker knocked by 2 deg, after | 8.4% | 2.0% | **-6.3 (-11.6 to -1.3)** | 2.1% | **-6.3 (-11.6 to -1.3)** |
| star tracker knocked by 5 deg, during | 4.1% | 1.4% | **-2.7 (-5.3 to -0.6)** | 1.1% | **-3.0 (-5.5 to -0.9)** ★ |
| star tracker knocked by 5 deg, after | 1.4% | 2.1% | +0.7 (-2.1 to +3.5) | 1.3% | -0.1 (-2.8 to +2.7) |
| one magnetometer lies, during | 0.0% | 0.0% | +0.0 (+0.0 to +0.1) | 0.1% | +0.1 (+0.0 to +0.2) |
| one magnetometer lies, after | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | +0.0 (+0.0 to +0.0) |
| random faults | 2.4% | 0.3% | **-2.1 (-3.9 to -0.6)** ★ | 0.2% | **-2.2 (-4.0 to -0.7)** ★ |

<!-- end -->

</details>

<details>
<summary>Sure but wrong by over 5°</summary>

<!-- table: case Sure but wrong by over 5° -->

| Window | Filter | One AKD1500 | Change | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- |
| everything | 0.0% | 0.2% | +0.2 (+0.0 to +0.7) | 0.0% | +0.0 (+0.0 to +0.0) |
| no star tracker | 0.0% | 0.4% | +0.4 (+0.0 to +1.1) | 0.2% | +0.2 (+0.0 to +0.6) |
| no gyro | 0.7% | 0.1% | **-0.6 (-1.4 to -0.0)** | 0.0% | **-0.7 (-1.4 to -0.1)** |
| no Sun sensors | 0.0% | 0.0% | -0.0 (-0.1 to +0.0) | 0.0% | -0.0 (-0.1 to +0.0) |
| no magnetometers | 0.1% | 0.0% | -0.1 (-0.3 to +0.0) | 0.0% | -0.1 (-0.3 to +0.0) |
| one magnetometer | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | +0.0 (+0.0 to +0.0) |
| gyro and star tracker only | 0.1% | 0.0% | -0.1 (-0.3 to +0.0) | 0.0% | -0.1 (-0.3 to +0.0) |
| star tracker only | 0.4% | 0.5% | +0.1 (-0.6 to +1.0) | 0.5% | +0.1 (-0.5 to +0.8) |
| no gyro, no star tracker | 1.1% | 0.1% | -1.0 (-2.8 to +0.2) | 0.1% | -1.0 (-2.8 to +0.2) |
| star tracker 5 deg out of line | 6.1% | 7.6% | +1.5 (-1.5 to +4.5) | 6.8% | +0.7 (-2.2 to +3.7) |
| all but the gyro silent, during | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | +0.0 (+0.0 to +0.0) |
| all but the gyro silent, after | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | +0.0 (+0.0 to +0.0) |
| gyro silent, during | 0.3% | 0.1% | -0.1 (-0.8 to +0.4) | 0.0% | -0.3 (-0.8 to +0.0) |
| gyro silent, after | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | +0.0 (+0.0 to +0.0) |
| gyro and star tracker silent, during | 0.3% | 0.1% | -0.1 (-0.8 to +0.4) | 0.0% | -0.2 (-0.8 to +0.1) |
| gyro and star tracker silent, after | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | +0.0 (+0.0 to +0.0) |
| everything silent, during | 2.2% | 1.0% | **-1.1 (-2.4 to -0.2)** | 0.8% | **-1.4 (-2.8 to -0.3)** |
| everything silent, after | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | +0.0 (+0.0 to +0.0) |
| gyro frozen, during | 0.2% | 0.3% | +0.0 (-0.6 to +0.6) | 0.2% | -0.0 (-0.7 to +0.6) |
| gyro frozen, after | 0.0% | 0.7% | +0.7 (+0.0 to +2.1) | 0.2% | +0.2 (+0.0 to +0.8) |
| gyro biased, during | 0.1% | 0.0% | -0.1 (-0.2 to +0.1) | 0.0% | -0.1 (-0.2 to +0.0) |
| gyro biased, after | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.2% | +0.2 (+0.0 to +0.5) |
| star tracker knocked by 2 deg, during | 0.0% | 0.2% | +0.2 (+0.0 to +0.7) | 0.0% | +0.0 (+0.0 to +0.0) |
| star tracker knocked by 2 deg, after | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | +0.0 (+0.0 to +0.0) |
| star tracker knocked by 5 deg, during | 2.3% | 0.9% | -1.4 (-3.3 to +0.1) | 0.6% | **-1.6 (-3.5 to -0.2)** |
| star tracker knocked by 5 deg, after | 1.4% | 1.2% | -0.1 (-2.8 to +2.5) | 1.3% | -0.1 (-2.8 to +2.7) |
| one magnetometer lies, during | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | +0.0 (+0.0 to +0.0) |
| one magnetometer lies, after | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | +0.0 (+0.0 to +0.0) |
| random faults | 1.1% | 0.0% | **-1.1 (-2.5 to -0.1)** | 0.0% | **-1.1 (-2.5 to -0.1)** |

<!-- end -->

</details>

<details>
<summary>True error inside its own 3-sigma limit</summary>

<!-- table: case True error inside its own 3-sigma limit -->

| Window | Filter | One AKD1500 | Change | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- |
| everything | 99.2% | 98.8% | -0.4 (-1.6 to +0.8) | 99.1% | -0.0 (-1.1 to +0.9) |
| no star tracker | 99.3% | 98.5% | -0.9 (-1.9 to -0.0) ▼ | 99.0% | -0.4 (-1.3 to +0.4) |
| no gyro | 98.8% | 99.4% | +0.6 (-0.4 to +1.6) | 99.7% | **+0.9 (+0.1 to +1.9)** |
| no Sun sensors | 98.7% | 99.1% | +0.3 (-1.1 to +1.8) | 99.0% | +0.3 (-1.6 to +1.9) |
| no magnetometers | 98.4% | 99.5% | **+1.1 (+0.1 to +2.3)** | 98.4% | +0.0 (-2.2 to +1.9) |
| one magnetometer | 98.7% | 99.3% | +0.7 (-0.5 to +1.9) | 99.3% | +0.6 (-0.5 to +1.9) |
| gyro and star tracker only | 98.7% | 99.7% | **+1.0 (+0.1 to +2.1)** | 98.7% | -0.0 (-2.1 to +1.7) |
| star tracker only | 99.1% | 98.6% | -0.5 (-2.4 to +1.2) | 98.7% | -0.3 (-1.8 to +1.1) |
| no gyro, no star tracker | 98.1% | 99.5% | +1.4 (-0.5 to +4.1) | 99.6% | +1.5 (-0.4 to +4.2) |
| star tracker 5 deg out of line | 72.8% | 59.7% | -13.1 (-21.5 to -5.5) ▼ | 57.0% | -15.8 (-24.3 to -8.2) ▼ ★ |
| all but the gyro silent, during | 100.0% | 99.9% | -0.1 (-0.2 to +0.0) | 99.5% | -0.4 (-1.3 to +0.0) |
| all but the gyro silent, after | 98.9% | 98.7% | -0.2 (-2.3 to +1.8) | 99.1% | +0.2 (-1.7 to +1.9) |
| gyro silent, during | 98.8% | 99.5% | +0.8 (-0.4 to +2.3) | 99.8% | +1.0 (-0.1 to +2.6) |
| gyro silent, after | 98.9% | 99.4% | +0.6 (-0.9 to +2.1) | 99.1% | +0.3 (-1.4 to +1.9) |
| gyro and star tracker silent, during | 98.3% | 98.5% | +0.2 (-1.0 to +1.9) | 98.7% | +0.4 (-0.7 to +2.1) |
| gyro and star tracker silent, after | 99.0% | 99.5% | +0.4 (-0.8 to +1.7) | 99.1% | +0.1 (-1.4 to +1.4) |
| everything silent, during | 96.3% | 97.5% | +1.3 (-0.3 to +3.3) | 98.3% | **+2.0 (+0.4 to +4.1)** |
| everything silent, after | 99.1% | 99.4% | +0.3 (-0.9 to +1.5) | 99.2% | +0.0 (-1.4 to +1.3) |
| gyro frozen, during | 98.4% | 96.7% | -1.7 (-4.7 to +1.0) | 96.8% | -1.6 (-4.4 to +1.0) |
| gyro frozen, after | 99.1% | 95.9% | -3.2 (-6.8 to -0.1) ▼ | 94.9% | -4.2 (-7.9 to -0.9) ▼ |
| gyro biased, during | 98.1% | 99.8% | **+1.7 (+0.3 to +3.6)** | 99.8% | **+1.7 (+0.1 to +3.8)** |
| gyro biased, after | 98.8% | 99.6% | +0.8 (-0.5 to +2.3) | 99.0% | +0.2 (-1.1 to +1.7) |
| star tracker knocked by 2 deg, during | 87.9% | 98.4% | **+10.5 (+6.1 to +15.3)** ★ | 98.5% | **+10.7 (+6.4 to +15.5)** ★ |
| star tracker knocked by 2 deg, after | 89.9% | 96.6% | **+6.6 (+0.9 to +12.5)** | 96.8% | **+6.8 (+1.2 to +12.7)** |
| star tracker knocked by 5 deg, during | 95.7% | 98.2% | **+2.5 (+0.3 to +5.3)** | 98.6% | **+3.0 (+0.7 to +5.7)** |
| star tracker knocked by 5 deg, after | 97.3% | 96.6% | -0.7 (-4.5 to +3.0) | 97.5% | +0.3 (-3.2 to +3.6) |
| one magnetometer lies, during | 99.0% | 98.9% | -0.1 (-1.9 to +1.5) | 99.7% | +0.6 (-0.4 to +1.8) |
| one magnetometer lies, after | 99.2% | 98.9% | -0.3 (-2.1 to +1.4) | 99.0% | -0.2 (-1.9 to +1.4) |
| random faults | 95.7% | 99.4% | **+3.7 (+1.6 to +6.3)** ★ | 99.0% | **+3.3 (+1.0 to +6.0)** |

<!-- end -->

</details>

<details>
<summary>Median error</summary>

<!-- table: case Median error -->

| Window | Filter | One AKD1500 | Change | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- |
| everything | 0.049° | 0.048° | 0.98× (0.87 to 1.10) | 0.049° | 1.00× (0.89 to 1.16) |
| no star tracker | 0.540° | 0.488° | 0.90× (0.66 to 1.12) | 0.490° | 0.91× (0.65 to 1.12) |
| no gyro | 0.051° | 0.050° | 0.99× (0.89 to 1.22) | 0.050° | 1.00× (0.90 to 1.22) |
| no Sun sensors | 0.042° | 0.035° | **0.82× (0.75 to 0.89)** ★ | 0.036° | **0.85× (0.78 to 0.94)** |
| no magnetometers | 0.042° | 0.035° | **0.82× (0.74 to 0.90)** ★ | 0.036° | **0.85× (0.78 to 0.94)** ★ |
| one magnetometer | 0.049° | 0.049° | 1.00× (0.87 to 1.17) | 0.050° | 1.02× (0.89 to 1.24) |
| gyro and star tracker only | 0.042° | 0.035° | **0.82× (0.75 to 0.91)** ★ | 0.036° | **0.86× (0.79 to 0.96)** |
| star tracker only | 0.040° | 0.034° | **0.86× (0.75 to 0.94)** ★ | 0.035° | **0.87× (0.76 to 0.95)** ★ |
| no gyro, no star tracker | 0.543° | 0.617° | 1.13× (0.90 to 1.37) | 0.615° | 1.13× (0.90 to 1.37) |
| star tracker 5 deg out of line | 1.4° | 1.6° | 1.15× (0.75 to 2.95) | 2.8° | 2.01× (0.88 to 3.62) |
| all but the gyro silent, during | 0.088° | 0.082° | 0.93× (0.80 to 1.12) | 0.087° | 0.99× (0.85 to 1.19) |
| all but the gyro silent, after | 0.049° | 0.050° | 1.03× (0.91 to 1.21) | 0.051° | 1.04× (0.92 to 1.30) |
| gyro silent, during | 0.050° | 0.050° | 0.99× (0.88 to 1.13) | 0.050° | 1.00× (0.89 to 1.19) |
| gyro silent, after | 0.050° | 0.049° | 0.99× (0.87 to 1.29) | 0.049° | 0.99× (0.89 to 1.20) |
| gyro and star tracker silent, during | 0.128° | 0.109° | 0.85× (0.71 to 1.06) | 0.109° | 0.85× (0.70 to 1.08) |
| gyro and star tracker silent, after | 0.049° | 0.050° | 1.03× (0.92 to 1.43) | 0.051° | 1.03× (0.92 to 1.43) |
| everything silent, during | 0.251° | 0.194° | **0.77× (0.66 to 0.95)** | 0.217° | 0.87× (0.72 to 1.07) |
| everything silent, after | 0.049° | 0.051° | 1.04× (0.92 to 1.47) | 0.051° | 1.04× (0.92 to 1.47) |
| gyro frozen, during | 0.059° | 0.053° | 0.89× (0.78 to 1.23) | 0.052° | 0.88× (0.76 to 1.18) |
| gyro frozen, after | 0.052° | 0.051° | 0.99× (0.86 to 1.69) | 0.052° | 0.99× (0.87 to 1.60) |
| gyro biased, during | 0.052° | 0.051° | 0.98× (0.86 to 1.20) | 0.051° | 0.97× (0.87 to 1.20) |
| gyro biased, after | 0.052° | 0.049° | 0.96× (0.86 to 1.36) | 0.050° | 0.97× (0.88 to 1.27) |
| star tracker knocked by 2 deg, during | 0.093° | 0.071° | **0.76× (0.58 to 0.95)** | 0.074° | 0.80× (0.62 to 1.04) |
| star tracker knocked by 2 deg, after | 0.056° | 0.051° | 0.91× (0.69 to 1.33) | 0.053° | 0.95× (0.74 to 1.45) |
| star tracker knocked by 5 deg, during | 0.075° | 0.072° | 0.96× (0.82 to 1.17) | 0.074° | 0.99× (0.83 to 1.27) |
| star tracker knocked by 5 deg, after | 0.049° | 0.052° | 1.06× (0.92 to 1.71) | 0.052° | 1.06× (0.93 to 1.59) |
| one magnetometer lies, during | 0.049° | 0.049° | 1.00× (0.88 to 1.17) | 0.050° | 1.01× (0.90 to 1.24) |
| one magnetometer lies, after | 0.050° | 0.048° | 0.98× (0.87 to 1.19) | 0.049° | 0.99× (0.88 to 1.27) |
| random faults | 0.057° | 0.053° | 0.94× (0.84 to 1.41) | 0.054° | 0.96× (0.86 to 1.63) |

<!-- end -->

</details>

<details>
<summary>90% error</summary>

<!-- table: case 90% error -->

| Window | Filter | One AKD1500 | Change | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- |
| everything | 0.690° | 0.807° | 1.17× (0.33 to 2.04) | 0.782° | 1.13× (0.35 to 1.94) |
| no star tracker | 10.1° | 4.5° | **0.44× (0.22 to 0.80)** | 4.3° | **0.42× (0.23 to 0.78)** |
| no gyro | 0.760° | 1.3° | 1.74× (0.97 to 2.80) | 1.4° | 1.88× (1.02 to 2.99) ▼ |
| no Sun sensors | 0.161° | 0.128° | 0.80× (0.41 to 1.47) | 0.186° | 1.16× (0.63 to 2.19) |
| no magnetometers | 0.154° | 0.132° | 0.86× (0.44 to 1.50) | 0.186° | 1.20× (0.69 to 3.07) |
| one magnetometer | 1.1° | 1.2° | 1.03× (0.46 to 1.61) | 1.2° | 1.04× (0.46 to 1.61) |
| gyro and star tracker only | 0.160° | 0.164° | 1.03× (0.44 to 2.00) | 0.290° | 1.82× (0.72 to 5.04) |
| star tracker only | 0.540° | 0.410° | 0.76× (0.19 to 1.97) | 0.313° | 0.58× (0.18 to 1.47) |
| no gyro, no star tracker | 5.4° | 4.9° | 0.92× (0.48 to 1.42) | 5.0° | 0.93× (0.47 to 1.42) |
| star tracker 5 deg out of line | 5.0° | 5.0° | 1.00× (0.96 to 1.00) | 5.0° | 1.00× (0.96 to 1.00) |
| all but the gyro silent, during | 1.7° | 1.0° | 0.59× (0.23 to 1.71) | 1.3° | 0.76× (0.27 to 2.18) |
| all but the gyro silent, after | 0.373° | 0.666° | 1.79× (0.94 to 2.73) | 0.663° | 1.78× (0.94 to 2.85) |
| gyro silent, during | 1.8° | 0.896° | 0.50× (0.23 to 1.44) | 0.934° | 0.52× (0.26 to 1.62) |
| gyro silent, after | 0.386° | 0.571° | 1.48× (0.72 to 2.30) | 0.593° | 1.53× (0.77 to 2.38) |
| gyro and star tracker silent, during | 2.2° | 0.953° | 0.42× (0.23 to 1.30) | 1.1° | 0.51× (0.25 to 1.50) |
| gyro and star tracker silent, after | 0.400° | 0.598° | 1.50× (0.45 to 2.45) | 0.590° | 1.48× (0.43 to 2.24) |
| everything silent, during | 4.3° | 2.0° | **0.47× (0.26 to 0.98)** | 2.3° | 0.53× (0.29 to 1.11) |
| everything silent, after | 0.423° | 0.660° | 1.56× (0.83 to 2.43) | 0.753° | 1.78× (0.84 to 2.69) |
| gyro frozen, during | 1.8° | 1.5° | 0.83× (0.41 to 2.74) | 1.6° | 0.88× (0.45 to 3.02) |
| gyro frozen, after | 0.347° | 1.3° | 3.64× (1.32 to 6.12) ▼ | 1.5° | 4.21× (1.48 to 6.84) ▼ |
| gyro biased, during | 1.8° | 0.946° | 0.52× (0.28 to 1.45) | 1.1° | 0.58× (0.33 to 1.66) |
| gyro biased, after | 0.459° | 0.645° | 1.40× (0.53 to 2.48) | 0.660° | 1.44× (0.72 to 2.82) |
| star tracker knocked by 2 deg, during | 2.0° | 0.967° | **0.48× (0.26 to 0.81)** ★ | 1.4° | 0.67× (0.30 to 1.02) |
| star tracker knocked by 2 deg, after | 2.0° | 0.809° | 0.41× (0.24 to 1.02) | 1.4° | 0.72× (0.25 to 1.26) |
| star tracker knocked by 5 deg, during | 4.7° | 1.0° | 0.22× (0.16 to 1.17) | 1.3° | 0.27× (0.16 to 1.24) |
| star tracker knocked by 5 deg, after | 0.491° | 1.0° | 2.06× (0.43 to 5.97) | 0.874° | 1.78× (0.40 to 5.83) |
| one magnetometer lies, during | 0.734° | 0.825° | 1.12× (0.23 to 1.84) | 0.889° | 1.21× (0.25 to 1.93) |
| one magnetometer lies, after | 0.353° | 0.618° | 1.75× (0.57 to 2.75) | 0.576° | 1.63× (0.65 to 2.46) |
| random faults | 2.5° | 1.2° | 0.50× (0.15 to 1.21) | 1.4° | 0.54× (0.15 to 1.29) |

<!-- end -->

</details>

<details>
<summary>95% error</summary>

<!-- table: case 95% error -->

| Window | Filter | One AKD1500 | Change | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- |
| everything | 5.1° | 1.8° | 0.35× (0.17 to 1.21) | 2.2° | 0.43× (0.19 to 1.25) |
| no star tracker | 14.4° | 6.5° | **0.45× (0.30 to 0.86)** | 6.7° | **0.46× (0.31 to 0.78)** |
| no gyro | 2.0° | 2.3° | 1.17× (0.68 to 2.83) | 2.4° | 1.22× (0.68 to 2.91) |
| no Sun sensors | 0.275° | 0.237° | 0.86× (0.48 to 1.93) | 0.376° | 1.36× (0.75 to 2.01) |
| no magnetometers | 0.265° | 0.250° | 0.94× (0.49 to 1.68) | 0.651° | 2.45× (0.77 to 7.38) |
| one magnetometer | 4.7° | 2.3° | 0.50× (0.25 to 1.14) | 2.6° | 0.54× (0.26 to 1.12) |
| gyro and star tracker only | 0.381° | 0.346° | 0.91× (0.43 to 4.53) | 0.991° | 2.60× (0.89 to 7.46) |
| star tracker only | 2.1° | 1.8° | 0.87× (0.26 to 2.16) | 1.4° | 0.68× (0.23 to 1.82) |
| no gyro, no star tracker | 9.1° | 6.8° | 0.74× (0.49 to 1.32) | 6.7° | 0.74× (0.49 to 1.33) |
| star tracker 5 deg out of line | 5.9° | 5.0° | 0.86× (0.45 to 1.00) | 5.0° | 0.86× (0.45 to 1.05) |
| all but the gyro silent, during | 7.3° | 2.8° | 0.38× (0.17 to 1.28) | 3.3° | 0.46× (0.21 to 1.48) |
| all but the gyro silent, after | 1.8° | 1.3° | 0.74× (0.20 to 2.82) | 1.3° | 0.76× (0.20 to 2.93) |
| gyro silent, during | 5.4° | 2.2° | **0.40× (0.17 to 0.94)** | 2.6° | 0.49× (0.21 to 1.05) |
| gyro silent, after | 2.5° | 1.5° | 0.60× (0.26 to 2.53) | 1.6° | 0.64× (0.26 to 2.89) |
| gyro and star tracker silent, during | 5.7° | 2.3° | **0.40× (0.20 to 0.92)** | 2.9° | 0.51× (0.24 to 1.05) |
| gyro and star tracker silent, after | 3.0° | 1.6° | 0.53× (0.27 to 2.64) | 1.6° | 0.51× (0.25 to 2.24) |
| everything silent, during | 9.8° | 4.5° | 0.46× (0.25 to 1.17) | 4.6° | 0.47× (0.28 to 1.07) |
| everything silent, after | 2.5° | 1.3° | 0.54× (0.23 to 2.49) | 1.4° | 0.56× (0.24 to 2.58) |
| gyro frozen, during | 5.9° | 3.7° | 0.63× (0.39 to 1.41) | 4.3° | 0.74× (0.41 to 1.45) |
| gyro frozen, after | 2.2° | 3.5° | 1.59× (0.68 to 7.45) | 3.5° | 1.57× (0.70 to 6.93) |
| gyro biased, during | 5.3° | 2.2° | 0.41× (0.19 to 1.07) | 2.7° | 0.51× (0.25 to 1.14) |
| gyro biased, after | 2.8° | 1.4° | 0.51× (0.32 to 2.50) | 2.5° | 0.89× (0.44 to 4.14) |
| star tracker knocked by 2 deg, during | 5.5° | 2.1° | **0.38× (0.18 to 0.96)** | 2.5° | 0.44× (0.21 to 1.04) |
| star tracker knocked by 2 deg, after | 2.2° | 2.0° | 0.92× (0.27 to 1.14) | 2.0° | 0.93× (0.32 to 1.08) |
| star tracker knocked by 5 deg, during | 5.7° | 4.1° | **0.71× (0.20 to 0.95)** | 3.0° | **0.53× (0.23 to 0.96)** |
| star tracker knocked by 5 deg, after | 4.5° | 4.1° | 0.91× (0.31 to 6.58) | 3.6° | 0.80× (0.32 to 6.42) |
| one magnetometer lies, during | 5.4° | 2.0° | 0.37× (0.16 to 1.18) | 2.2° | 0.41× (0.19 to 1.19) |
| one magnetometer lies, after | 2.5° | 1.4° | 0.59× (0.20 to 2.64) | 1.5° | 0.61× (0.21 to 2.69) |
| random faults | 10.6° | 2.7° | **0.26× (0.13 to 0.76)** | 2.7° | **0.25× (0.13 to 0.73)** |

<!-- end -->

</details>

<details>
<summary>99% error</summary>

<!-- table: case 99% error -->

| Window | Filter | One AKD1500 | Change | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- |
| everything | 16.5° | 11.6° | 0.71× (0.19 to 1.17) | 10.5° | 0.64× (0.22 to 1.06) |
| no star tracker | 23.8° | 12.8° | **0.54× (0.32 to 0.82)** | 11.5° | **0.48× (0.32 to 0.78)** |
| no gyro | 7.3° | 12.5° | 1.72× (0.50 to 3.69) | 12.4° | 1.70× (0.54 to 3.67) |
| no Sun sensors | 0.497° | 0.662° | 1.33× (0.67 to 1.99) | 0.612° | 1.23× (0.89 to 4.00) |
| no magnetometers | 0.709° | 2.7° | 3.77× (0.35 to 7.88) | 2.7° | 3.85× (1.23 to 6.87) ▼ |
| one magnetometer | 14.7° | 9.2° | **0.63× (0.26 to 0.97)** | 7.9° | **0.54× (0.28 to 0.87)** |
| gyro and star tracker only | 0.864° | 2.7° | 3.10× (0.54 to 5.01) | 2.7° | 3.18× (1.85 to 4.08) ▼ |
| star tracker only | 9.0° | 9.1° | 1.01× (0.40 to 2.72) | 8.4° | 0.92× (0.46 to 2.23) |
| no gyro, no star tracker | 38.9° | 14.0° | 0.36× (0.10 to 1.35) | 14.0° | 0.36× (0.09 to 1.36) |
| star tracker 5 deg out of line | 16.4° | 11.6° | 0.71× (0.29 to 1.17) | 10.5° | 0.64× (0.31 to 1.06) |
| all but the gyro silent, during | 20.2° | 11.7° | 0.58× (0.22 to 1.24) | 10.6° | 0.52× (0.22 to 1.11) |
| all but the gyro silent, after | 13.9° | 11.9° | 0.85× (0.17 to 1.49) | 10.7° | 0.77× (0.22 to 1.37) |
| gyro silent, during | 18.3° | 11.2° | 0.61× (0.20 to 1.22) | 10.0° | 0.55× (0.23 to 1.10) |
| gyro silent, after | 10.2° | 10.6° | 1.04× (0.28 to 1.83) | 9.6° | 0.95× (0.36 to 1.66) |
| gyro and star tracker silent, during | 18.4° | 11.2° | 0.61× (0.23 to 1.22) | 10.0° | 0.54× (0.24 to 1.10) |
| gyro and star tracker silent, after | 10.2° | 10.6° | 1.04× (0.33 to 1.83) | 9.6° | 0.95× (0.36 to 1.65) |
| everything silent, during | 22.2° | 13.0° | 0.58× (0.34 to 1.03) | 11.6° | **0.52× (0.34 to 0.93)** |
| everything silent, after | 11.2° | 11.2° | 1.00× (0.26 to 1.95) | 10.0° | 0.90× (0.30 to 1.73) |
| gyro frozen, during | 12.3° | 11.8° | 0.96× (0.33 to 1.39) | 10.8° | 0.88× (0.32 to 1.38) |
| gyro frozen, after | 12.0° | 10.7° | 0.90× (0.59 to 3.35) | 10.0° | 0.83× (0.53 to 3.12) |
| gyro biased, during | 18.1° | 11.2° | 0.62× (0.22 to 1.27) | 10.0° | 0.55× (0.25 to 1.12) |
| gyro biased, after | 9.0° | 10.5° | 1.16× (0.35 to 2.91) | 9.3° | 1.04× (0.53 to 2.87) |
| star tracker knocked by 2 deg, during | 18.1° | 11.6° | 0.64× (0.17 to 1.21) | 10.5° | 0.58× (0.20 to 1.09) |
| star tracker knocked by 2 deg, after | 14.0° | 11.4° | 0.82× (0.21 to 1.92) | 10.4° | 0.74× (0.26 to 1.76) |
| star tracker knocked by 5 deg, during | 18.1° | 11.6° | 0.64× (0.27 to 1.21) | 10.5° | 0.58× (0.29 to 1.10) |
| star tracker knocked by 5 deg, after | 14.0° | 11.4° | 0.82× (0.35 to 1.93) | 10.4° | 0.74× (0.37 to 1.77) |
| one magnetometer lies, during | 18.0° | 11.5° | 0.64× (0.16 to 1.26) | 10.6° | 0.59× (0.20 to 1.13) |
| one magnetometer lies, after | 12.3° | 11.8° | 0.95× (0.20 to 1.94) | 10.6° | 0.86× (0.27 to 1.78) |
| random faults | 24.1° | 9.1° | **0.38× (0.12 to 0.77)** | 8.6° | **0.36× (0.11 to 0.70)** |

<!-- end -->

</details>

<details>
<summary>Mean error</summary>

<!-- table: case Mean error -->

| Window | Filter | One AKD1500 | Change | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- |
| everything | 0.799° | 0.497° | 0.62× (0.37 to 1.04) | 0.486° | **0.61× (0.38 to 0.99)** |
| no star tracker | 2.8° | 1.4° | **0.51× (0.37 to 0.69)** ★ | 1.4° | **0.50× (0.38 to 0.67)** ★ |
| no gyro | 0.402° | 0.580° | 1.44× (0.82 to 2.51) | 0.595° | 1.48× (0.84 to 2.54) |
| no Sun sensors | 0.135° | 0.066° | 0.49× (0.22 to 1.19) | 0.083° | 0.62× (0.27 to 1.46) |
| no magnetometers | 0.328° | 0.103° | 0.31× (0.09 to 2.09) | 0.148° | 0.45× (0.13 to 2.79) |
| one magnetometer | 0.800° | 0.528° | **0.66× (0.46 to 0.99)** | 0.517° | **0.65× (0.47 to 0.94)** |
| gyro and star tracker only | 0.339° | 0.128° | 0.38× (0.11 to 2.27) | 0.176° | 0.52× (0.16 to 2.88) |
| star tracker only | 0.493° | 0.408° | 0.83× (0.34 to 1.87) | 0.418° | 0.85× (0.38 to 1.68) |
| no gyro, no star tracker | 2.8° | 1.7° | 0.59× (0.30 to 1.16) | 1.6° | 0.59× (0.30 to 1.16) |
| star tracker 5 deg out of line | 2.6° | 2.7° | 1.05× (0.87 to 1.25) | 2.8° | 1.09× (0.91 to 1.30) |
| all but the gyro silent, during | 1.0° | 0.634° | 0.61× (0.35 to 1.08) | 0.647° | 0.63× (0.39 to 1.09) |
| all but the gyro silent, after | 0.566° | 0.435° | 0.77× (0.42 to 1.33) | 0.423° | 0.75× (0.42 to 1.29) |
| gyro silent, during | 0.898° | 0.528° | 0.59× (0.35 to 1.02) | 0.533° | 0.59× (0.38 to 1.00) |
| gyro silent, after | 0.463° | 0.414° | 0.89× (0.54 to 1.43) | 0.409° | 0.88× (0.54 to 1.42) |
| gyro and star tracker silent, during | 1.0° | 0.585° | **0.58× (0.37 to 0.96)** | 0.601° | **0.60× (0.39 to 0.96)** |
| gyro and star tracker silent, after | 0.479° | 0.442° | 0.92× (0.56 to 1.49) | 0.410° | 0.85× (0.53 to 1.36) |
| everything silent, during | 1.6° | 0.967° | **0.61× (0.41 to 0.92)** | 0.980° | **0.62× (0.43 to 0.91)** |
| everything silent, after | 0.507° | 0.439° | 0.87× (0.50 to 1.47) | 0.431° | 0.85× (0.51 to 1.44) |
| gyro frozen, during | 0.840° | 0.712° | 0.85× (0.57 to 1.32) | 0.717° | 0.85× (0.58 to 1.34) |
| gyro frozen, after | 0.511° | 0.676° | 1.32× (0.90 to 2.31) | 0.664° | 1.30× (0.87 to 2.28) |
| gyro biased, during | 0.884° | 0.538° | 0.61× (0.37 to 1.06) | 0.550° | 0.62× (0.41 to 1.03) |
| gyro biased, after | 0.449° | 0.419° | 0.93× (0.60 to 1.49) | 0.491° | 1.09× (0.72 to 1.76) |
| star tracker knocked by 2 deg, during | 1.1° | 0.552° | **0.48× (0.29 to 0.76)** ★ | 0.570° | **0.50× (0.32 to 0.76)** ★ |
| star tracker knocked by 2 deg, after | 0.725° | 0.464° | **0.64× (0.39 to 0.98)** | 0.481° | 0.66× (0.43 to 1.01) |
| star tracker knocked by 5 deg, during | 1.1° | 0.617° | **0.56× (0.35 to 0.88)** | 0.612° | **0.55× (0.36 to 0.86)** |
| star tracker knocked by 5 deg, after | 0.627° | 0.569° | 0.91× (0.55 to 1.60) | 0.542° | 0.86× (0.53 to 1.52) |
| one magnetometer lies, during | 0.869° | 0.520° | 0.60× (0.35 to 1.04) | 0.514° | 0.59× (0.36 to 1.00) |
| one magnetometer lies, after | 0.533° | 0.416° | 0.78× (0.45 to 1.30) | 0.404° | 0.76× (0.46 to 1.25) |
| random faults | 1.4° | 0.526° | **0.38× (0.22 to 0.69)** | 0.519° | **0.37× (0.22 to 0.66)** ★ |

<!-- end -->

</details>

<details>
<summary>Root mean square error</summary>

<!-- table: case Root mean square error -->

| Window | Filter | One AKD1500 | Change | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- |
| everything | 2.9° | 1.8° | 0.60× (0.27 to 1.02) | 1.6° | **0.56× (0.29 to 0.92)** |
| no star tracker | 5.9° | 3.0° | **0.51× (0.37 to 0.71)** ★ | 2.9° | **0.49× (0.36 to 0.67)** ★ |
| no gyro | 1.3° | 1.9° | 1.43× (0.67 to 2.62) | 1.9° | 1.44× (0.70 to 2.64) |
| no Sun sensors | 3.3° | 0.129° | 0.04× (0.02 to 1.49) | 0.199° | 0.06× (0.02 to 2.49) |
| no magnetometers | 6.6° | 0.431° | 0.07× (0.01 to 4.57) | 0.481° | 0.07× (0.03 to 4.68) |
| one magnetometer | 2.8° | 1.6° | **0.56× (0.34 to 0.89)** | 1.5° | **0.52× (0.35 to 0.80)** |
| gyro and star tracker only | 6.7° | 0.477° | 0.07× (0.02 to 4.11) | 0.533° | 0.08× (0.04 to 4.18) |
| star tracker only | 4.1° | 2.0° | 0.49× (0.17 to 2.34) | 2.4° | 0.58× (0.20 to 2.36) |
| no gyro, no star tracker | 11.6° | 3.3° | 0.28× (0.15 to 1.17) | 3.2° | 0.28× (0.14 to 1.17) |
| star tracker 5 deg out of line | 4.0° | 3.7° | 0.91× (0.74 to 1.14) | 3.7° | 0.92× (0.76 to 1.15) |
| all but the gyro silent, during | 3.5° | 2.0° | 0.58× (0.26 to 1.07) | 1.9° | **0.55× (0.29 to 0.98)** |
| all but the gyro silent, after | 2.3° | 1.6° | 0.70× (0.25 to 1.35) | 1.5° | 0.64× (0.27 to 1.23) |
| gyro silent, during | 3.1° | 1.8° | 0.57× (0.26 to 1.06) | 1.7° | **0.54× (0.30 to 0.97)** |
| gyro silent, after | 1.8° | 1.5° | 0.85× (0.36 to 1.50) | 1.4° | 0.79× (0.38 to 1.36) |
| gyro and star tracker silent, during | 3.1° | 1.8° | 0.57× (0.27 to 1.04) | 1.7° | **0.54× (0.31 to 0.96)** |
| gyro and star tracker silent, after | 1.8° | 1.6° | 0.87× (0.39 to 1.51) | 1.4° | 0.79× (0.38 to 1.34) |
| everything silent, during | 4.4° | 2.5° | **0.57× (0.35 to 0.91)** | 2.4° | **0.54× (0.35 to 0.86)** |
| everything silent, after | 2.0° | 1.6° | 0.79× (0.32 to 1.48) | 1.5° | 0.73× (0.34 to 1.34) |
| gyro frozen, during | 2.8° | 2.1° | 0.76× (0.45 to 1.30) | 2.0° | 0.74× (0.45 to 1.26) |
| gyro frozen, after | 2.1° | 2.2° | 1.09× (0.68 to 2.21) | 2.1° | 1.03× (0.62 to 2.12) |
| gyro biased, during | 3.0° | 1.8° | 0.58× (0.27 to 1.09) | 1.7° | **0.55× (0.31 to 0.98)** |
| gyro biased, after | 1.7° | 1.5° | 0.88× (0.41 to 1.57) | 1.7° | 0.99× (0.56 to 1.85) |
| star tracker knocked by 2 deg, during | 3.2° | 1.8° | **0.57× (0.26 to 0.99)** | 1.7° | **0.53× (0.29 to 0.90)** |
| star tracker knocked by 2 deg, after | 2.4° | 1.6° | 0.68× (0.32 to 1.16) | 1.5° | 0.63× (0.35 to 1.08) |
| star tracker knocked by 5 deg, during | 3.3° | 1.9° | **0.58× (0.31 to 0.97)** | 1.8° | **0.55× (0.32 to 0.89)** |
| star tracker knocked by 5 deg, after | 2.4° | 1.8° | 0.75× (0.45 to 1.29) | 1.7° | 0.70× (0.44 to 1.19) |
| one magnetometer lies, during | 3.1° | 1.8° | 0.59× (0.26 to 1.08) | 1.7° | **0.55× (0.28 to 0.98)** |
| one magnetometer lies, after | 2.2° | 1.6° | 0.75× (0.30 to 1.28) | 1.5° | 0.69× (0.32 to 1.19) |
| random faults | 5.3° | 1.5° | **0.29× (0.15 to 0.54)** ★ | 1.5° | **0.28× (0.15 to 0.49)** ★ |

<!-- end -->

</details>

<details>
<summary>Median error, when both answer</summary>

<!-- table: case Median error, when both answer -->

| Window | Filter | One AKD1500 | Change | Filter | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- | --- |
| everything | 0.048° | 0.048° | 1.01× (0.90 to 1.13) | 0.048° | 0.049° | 1.03× (0.91 to 1.19) |
| no star tracker | 0.540° | 0.470° | 0.87× (0.64 to 1.08) | 0.540° | 0.471° | 0.87× (0.63 to 1.07) |
| no gyro | 0.048° | 0.049° | 1.00× (0.92 to 1.14) | 0.049° | 0.049° | 1.00× (0.92 to 1.13) |
| no Sun sensors | 0.038° | 0.035° | **0.91× (0.85 to 0.99)** | 0.039° | 0.036° | 0.93× (0.86 to 1.01) |
| no magnetometers | 0.038° | 0.035° | **0.90× (0.83 to 0.99)** | 0.039° | 0.036° | 0.93× (0.85 to 1.02) |
| one magnetometer | 0.048° | 0.049° | 1.02× (0.89 to 1.19) | 0.048° | 0.050° | 1.04× (0.91 to 1.26) |
| gyro and star tracker only | 0.038° | 0.034° | **0.90× (0.83 to 0.99)** | 0.039° | 0.036° | 0.92× (0.85 to 1.02) |
| star tracker only | 0.035° | 0.034° | 0.96× (0.90 to 1.03) | 0.035° | 0.035° | 0.98× (0.91 to 1.03) |
| no gyro, no star tracker | 0.543° | 0.510° | 0.94× (0.77 to 1.10) | 0.543° | 0.511° | 0.94× (0.77 to 1.11) |
| star tracker 5 deg out of line | 1.2° | 1.6° | 1.40× (0.90 to 3.57) | 1.2° | 2.8° | 2.36× (1.02 to 4.17) ▼ |
| all but the gyro silent, during | 0.086° | 0.082° | 0.95× (0.82 to 1.14) | 0.086° | 0.087° | 1.01× (0.88 to 1.21) |
| all but the gyro silent, after | 0.047° | 0.050° | 1.05× (0.94 to 1.24) | 0.048° | 0.051° | 1.06× (0.95 to 1.34) |
| gyro silent, during | 0.048° | 0.050° | 1.04× (0.93 to 1.20) | 0.048° | 0.050° | 1.03× (0.93 to 1.27) |
| gyro silent, after | 0.048° | 0.049° | 1.02× (0.90 to 1.33) | 0.049° | 0.049° | 1.01× (0.91 to 1.24) |
| gyro and star tracker silent, during | 0.121° | 0.109° | 0.90× (0.76 to 1.12) | 0.121° | 0.109° | 0.90× (0.75 to 1.14) |
| gyro and star tracker silent, after | 0.048° | 0.050° | 1.06× (0.95 to 1.49) | 0.048° | 0.051° | 1.06× (0.94 to 1.47) |
| everything silent, during | 0.235° | 0.194° | **0.83× (0.71 to 1.00)** | 0.237° | 0.217° | 0.92× (0.77 to 1.12) |
| everything silent, after | 0.048° | 0.050° | 1.05× (0.93 to 1.50) | 0.048° | 0.051° | 1.05× (0.93 to 1.48) |
| gyro frozen, during | 0.056° | 0.053° | 0.94× (0.86 to 1.37) | 0.057° | 0.052° | 0.92× (0.83 to 1.28) |
| gyro frozen, after | 0.050° | 0.051° | 1.02× (0.89 to 1.76) | 0.050° | 0.052° | 1.03× (0.89 to 1.67) |
| gyro biased, during | 0.049° | 0.051° | 1.03× (0.91 to 1.27) | 0.050° | 0.051° | 1.01× (0.91 to 1.26) |
| gyro biased, after | 0.050° | 0.049° | 0.99× (0.90 to 1.41) | 0.051° | 0.050° | 0.99× (0.90 to 1.29) |
| star tracker knocked by 2 deg, during | 0.086° | 0.071° | 0.83× (0.65 to 1.01) | 0.088° | 0.075° | 0.85× (0.66 to 1.09) |
| star tracker knocked by 2 deg, after | 0.053° | 0.051° | 0.96× (0.77 to 1.40) | 0.056° | 0.053° | 0.95× (0.75 to 1.46) |
| star tracker knocked by 5 deg, during | 0.073° | 0.072° | 0.99× (0.86 to 1.21) | 0.073° | 0.074° | 1.02× (0.87 to 1.32) |
| star tracker knocked by 5 deg, after | 0.048° | 0.052° | 1.08× (0.94 to 1.77) | 0.048° | 0.052° | 1.08× (0.94 to 1.63) |
| one magnetometer lies, during | 0.047° | 0.049° | 1.03× (0.92 to 1.20) | 0.048° | 0.050° | 1.04× (0.92 to 1.28) |
| one magnetometer lies, after | 0.048° | 0.048° | 1.00× (0.90 to 1.22) | 0.049° | 0.049° | 1.00× (0.90 to 1.31) |
| random faults | 0.053° | 0.051° | 0.97× (0.86 to 1.30) | 0.053° | 0.052° | 0.98× (0.89 to 1.50) |

<!-- end -->

</details>

<details>
<summary>90% error, when both answer</summary>

<!-- table: case 90% error, when both answer -->

| Window | Filter | One AKD1500 | Change | Filter | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- | --- |
| everything | 0.728° | 0.807° | 1.11× (0.28 to 2.19) | 0.711° | 0.782° | 1.10× (0.30 to 2.07) |
| no star tracker | 10.1° | 4.1° | **0.40× (0.19 to 0.73)** ★ | 10.1° | 3.7° | **0.37× (0.21 to 0.71)** ★ |
| no gyro | 0.646° | 1.0° | 1.56× (1.06 to 2.65) ▼ | 0.660° | 1.1° | 1.63× (1.10 to 2.81) ▼ |
| no Sun sensors | 0.069° | 0.128° | 1.84× (1.08 to 2.72) ▼ | 0.078° | 0.187° | 2.40× (1.50 to 3.60) ▼ ★ |
| no magnetometers | 0.072° | 0.132° | 1.84× (1.06 to 2.69) ▼ | 0.082° | 0.184° | 2.24× (1.40 to 5.29) ▼ ★ |
| one magnetometer | 1.4° | 1.2° | 0.83× (0.40 to 1.59) | 1.3° | 1.2° | 0.88× (0.42 to 1.73) |
| gyro and star tracker only | 0.072° | 0.159° | 2.22× (1.13 to 3.53) ▼ | 0.082° | 0.265° | 3.23× (1.61 to 8.98) ▼ ★ |
| star tracker only | 0.133° | 0.400° | 3.02× (1.16 to 5.96) ▼ | 0.140° | 0.307° | 2.19× (1.06 to 4.33) ▼ |
| no gyro, no star tracker | 5.4° | 2.9° | **0.55× (0.34 to 0.91)** | 5.4° | 2.9° | **0.54× (0.33 to 0.91)** |
| star tracker 5 deg out of line | 5.0° | 5.0° | 1.00× (0.97 to 1.00) | 5.0° | 5.0° | 1.00× (0.98 to 1.00) |
| all but the gyro silent, during | 1.7° | 1.0° | 0.58× (0.19 to 2.11) | 1.7° | 1.3° | 0.76× (0.24 to 2.65) |
| all but the gyro silent, after | 0.399° | 0.667° | 1.67× (0.72 to 2.72) | 0.388° | 0.664° | 1.71× (0.78 to 2.80) |
| gyro silent, during | 1.5° | 0.896° | 0.61× (0.23 to 1.78) | 1.2° | 0.934° | 0.75× (0.27 to 2.02) |
| gyro silent, after | 0.365° | 0.571° | 1.57× (0.48 to 2.42) | 0.364° | 0.593° | 1.63× (0.57 to 2.45) |
| gyro and star tracker silent, during | 2.0° | 0.953° | 0.48× (0.23 to 1.50) | 1.9° | 1.1° | 0.60× (0.27 to 1.92) |
| gyro and star tracker silent, after | 0.374° | 0.598° | 1.60× (0.51 to 2.59) | 0.377° | 0.590° | 1.57× (0.52 to 2.34) |
| everything silent, during | 3.9° | 2.0° | 0.53× (0.28 to 1.12) | 3.5° | 2.3° | 0.65× (0.32 to 1.30) |
| everything silent, after | 0.441° | 0.660° | 1.50× (0.65 to 2.43) | 0.447° | 0.754° | 1.69× (0.78 to 2.72) |
| gyro frozen, during | 1.8° | 1.5° | 0.87× (0.39 to 3.26) | 1.7° | 1.6° | 0.94× (0.45 to 3.67) |
| gyro frozen, after | 0.344° | 1.3° | 3.67× (0.92 to 5.88) | 0.338° | 1.5° | 4.33× (1.21 to 6.86) ▼ |
| gyro biased, during | 1.8° | 0.946° | 0.54× (0.25 to 2.03) | 1.7° | 1.1° | 0.62× (0.32 to 2.30) |
| gyro biased, after | 0.449° | 0.645° | 1.44× (0.48 to 2.57) | 0.436° | 0.660° | 1.51× (0.72 to 2.99) |
| star tracker knocked by 2 deg, during | 2.0° | 0.969° | **0.48× (0.22 to 0.80)** ★ | 2.0° | 1.4° | 0.67× (0.29 to 1.01) |
| star tracker knocked by 2 deg, after | 2.0° | 0.809° | 0.41× (0.24 to 1.04) | 2.0° | 1.4° | 0.72× (0.25 to 1.11) |
| star tracker knocked by 5 deg, during | 4.2° | 1.1° | 0.25× (0.17 to 1.37) | 4.5° | 1.3° | 0.29× (0.16 to 1.38) |
| star tracker knocked by 5 deg, after | 0.451° | 1.0° | 2.25× (0.53 to 6.36) | 0.507° | 0.876° | 1.73× (0.34 to 5.69) |
| one magnetometer lies, during | 1.6° | 0.825° | 0.52× (0.20 to 2.17) | 0.849° | 0.890° | 1.05× (0.23 to 2.15) |
| one magnetometer lies, after | 0.385° | 0.618° | 1.61× (0.42 to 2.74) | 0.369° | 0.576° | 1.56× (0.44 to 2.47) |
| random faults | 2.7° | 1.1° | 0.40× (0.12 to 1.10) | 2.6° | 1.2° | 0.49× (0.14 to 1.14) |

<!-- end -->

</details>

<details>
<summary>95% error, when both answer</summary>

<!-- table: case 95% error, when both answer -->

| Window | Filter | One AKD1500 | Change | Filter | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- | --- |
| everything | 5.3° | 1.8° | 0.34× (0.15 to 1.11) | 5.2° | 2.2° | 0.41× (0.18 to 1.16) |
| no star tracker | 14.4° | 6.4° | **0.44× (0.28 to 0.83)** | 14.4° | 6.6° | **0.46× (0.28 to 0.75)** |
| no gyro | 1.6° | 1.8° | 1.10× (0.71 to 2.02) | 1.6° | 1.8° | 1.12× (0.74 to 2.13) |
| no Sun sensors | 0.096° | 0.237° | 2.46× (1.69 to 4.40) ▼ ★ | 0.120° | 0.376° | 3.13× (1.93 to 3.82) ▼ ★ |
| no magnetometers | 0.096° | 0.250° | 2.59× (1.71 to 3.72) ▼ ★ | 0.123° | 0.632° | 5.16× (1.89 to 15.22) ▼ ★ |
| one magnetometer | 4.9° | 2.3° | **0.48× (0.22 to 0.99)** | 4.8° | 2.6° | 0.53× (0.25 to 1.00) |
| gyro and star tracker only | 0.101° | 0.344° | 3.39× (1.98 to 12.03) ▼ ★ | 0.132° | 0.984° | 7.45× (2.46 to 16.32) ▼ ★ |
| star tracker only | 0.416° | 1.8° | 4.26× (1.94 to 9.72) ▼ ★ | 0.389° | 1.4° | 3.49× (1.71 to 9.41) ▼ ★ |
| no gyro, no star tracker | 9.1° | 5.1° | **0.56× (0.33 to 0.78)** | 9.1° | 5.2° | **0.57× (0.32 to 0.78)** |
| star tracker 5 deg out of line | 6.0° | 5.0° | 0.84× (0.43 to 1.01) | 5.9° | 5.0° | 0.85× (0.45 to 1.05) |
| all but the gyro silent, during | 7.6° | 2.8° | 0.36× (0.17 to 1.37) | 7.5° | 3.3° | 0.44× (0.21 to 1.63) |
| all but the gyro silent, after | 3.2° | 1.3° | 0.42× (0.18 to 2.64) | 2.7° | 1.3° | 0.49× (0.19 to 2.79) |
| gyro silent, during | 5.5° | 2.2° | 0.39× (0.17 to 1.09) | 5.3° | 2.6° | 0.50× (0.20 to 1.23) |
| gyro silent, after | 3.1° | 1.5° | 0.50× (0.23 to 2.57) | 3.0° | 1.6° | 0.54× (0.24 to 3.08) |
| gyro and star tracker silent, during | 5.7° | 2.3° | 0.40× (0.19 to 1.02) | 5.5° | 2.9° | 0.53× (0.23 to 1.19) |
| gyro and star tracker silent, after | 3.1° | 1.6° | 0.53× (0.25 to 3.04) | 3.0° | 1.6° | 0.51× (0.23 to 2.49) |
| everything silent, during | 9.1° | 4.5° | 0.49× (0.26 to 1.29) | 9.0° | 4.6° | 0.51× (0.30 to 1.22) |
| everything silent, after | 3.2° | 1.3° | 0.42× (0.21 to 2.44) | 3.0° | 1.4° | 0.45× (0.23 to 2.47) |
| gyro frozen, during | 5.9° | 3.7° | 0.63× (0.37 to 1.54) | 5.9° | 4.3° | 0.74× (0.40 to 1.61) |
| gyro frozen, after | 2.4° | 3.5° | 1.46× (0.62 to 6.96) | 2.4° | 3.5° | 1.47× (0.63 to 6.74) |
| gyro biased, during | 5.7° | 2.2° | 0.38× (0.18 to 1.06) | 5.5° | 2.7° | 0.49× (0.24 to 1.20) |
| gyro biased, after | 2.9° | 1.4° | 0.48× (0.30 to 2.73) | 2.9° | 2.5° | 0.86× (0.42 to 4.60) |
| star tracker knocked by 2 deg, during | 6.1° | 2.1° | **0.35× (0.17 to 0.93)** | 5.9° | 2.5° | 0.42× (0.21 to 1.02) |
| star tracker knocked by 2 deg, after | 3.2° | 2.0° | 0.62× (0.24 to 1.08) | 2.3° | 2.0° | 0.89× (0.31 to 1.07) |
| star tracker knocked by 5 deg, during | 6.0° | 4.1° | **0.69× (0.20 to 0.95)** | 5.9° | 3.1° | **0.52× (0.22 to 0.95)** |
| star tracker knocked by 5 deg, after | 3.6° | 4.1° | 1.13× (0.33 to 6.97) | 4.7° | 3.6° | 0.77× (0.31 to 6.21) |
| one magnetometer lies, during | 5.9° | 2.0° | 0.34× (0.16 to 1.08) | 5.7° | 2.2° | 0.39× (0.18 to 1.13) |
| one magnetometer lies, after | 3.1° | 1.4° | 0.46× (0.17 to 2.34) | 2.6° | 1.5° | 0.57× (0.19 to 2.50) |
| random faults | 10.9° | 2.3° | **0.21× (0.12 to 0.60)** ★ | 10.9° | 2.3° | **0.21× (0.12 to 0.61)** ★ |

<!-- end -->

</details>

<details>
<summary>99% error, when both answer</summary>

<!-- table: case 99% error, when both answer -->

| Window | Filter | One AKD1500 | Change | Filter | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- | --- |
| everything | 16.8° | 11.6° | 0.69× (0.18 to 1.15) | 16.8° | 10.5° | 0.63× (0.22 to 1.05) |
| no star tracker | 23.8° | 12.3° | **0.52× (0.30 to 0.72)** ★ | 23.8° | 11.1° | **0.47× (0.30 to 0.65)** ★ |
| no gyro | 6.1° | 4.8° | 0.79× (0.35 to 1.66) | 6.0° | 5.0° | 0.84× (0.38 to 1.77) |
| no Sun sensors | 0.166° | 0.662° | 3.99× (2.20 to 5.09) ▼ ★ | 0.341° | 0.612° | 1.79× (1.28 to 7.18) ▼ ★ |
| no magnetometers | 0.211° | 2.7° | 12.58× (1.54 to 25.06) ▼ ★ | 0.328° | 2.7° | 8.29× (2.66 to 14.14) ▼ ★ |
| one magnetometer | 15.5° | 9.2° | **0.59× (0.25 to 0.93)** | 15.3° | 7.9° | **0.52× (0.27 to 0.84)** |
| gyro and star tracker only | 0.192° | 2.7° | 13.82× (2.44 to 23.89) ▼ ★ | 0.527° | 2.7° | 5.20× (2.93 to 14.92) ▼ ★ |
| star tracker only | 3.0° | 9.0° | 3.00× (1.45 to 7.96) ▼ ★ | 2.9° | 8.2° | 2.84× (1.35 to 8.73) ▼ ★ |
| no gyro, no star tracker | 38.9° | 7.8° | **0.20× (0.06 to 0.77)** ★ | 38.9° | 7.3° | **0.19× (0.06 to 0.76)** ★ |
| star tracker 5 deg out of line | 16.8° | 11.6° | 0.69× (0.28 to 1.15) | 16.8° | 10.5° | 0.63× (0.31 to 1.05) |
| all but the gyro silent, during | 20.2° | 11.7° | 0.58× (0.22 to 1.24) | 20.2° | 10.6° | 0.52× (0.22 to 1.11) |
| all but the gyro silent, after | 14.1° | 11.9° | 0.84× (0.17 to 1.46) | 14.1° | 10.7° | 0.76× (0.21 to 1.33) |
| gyro silent, during | 18.4° | 11.2° | 0.61× (0.20 to 1.21) | 18.4° | 10.0° | 0.54× (0.23 to 1.10) |
| gyro silent, after | 10.2° | 10.6° | 1.04× (0.28 to 1.82) | 10.2° | 9.6° | 0.95× (0.35 to 1.64) |
| gyro and star tracker silent, during | 18.4° | 11.2° | 0.61× (0.23 to 1.21) | 18.4° | 10.0° | 0.54× (0.24 to 1.10) |
| gyro and star tracker silent, after | 10.2° | 10.6° | 1.04× (0.30 to 1.82) | 10.2° | 9.6° | 0.95× (0.35 to 1.63) |
| everything silent, during | 20.5° | 13.0° | 0.64× (0.37 to 1.09) | 20.4° | 11.6° | **0.57× (0.37 to 0.99)** |
| everything silent, after | 11.2° | 11.2° | 1.00× (0.25 to 1.94) | 11.2° | 10.0° | 0.90× (0.30 to 1.71) |
| gyro frozen, during | 12.3° | 11.8° | 0.96× (0.33 to 1.38) | 12.3° | 10.8° | 0.88× (0.32 to 1.38) |
| gyro frozen, after | 12.1° | 10.7° | 0.89× (0.58 to 3.32) | 12.1° | 10.0° | 0.82× (0.52 to 3.09) |
| gyro biased, during | 18.1° | 11.2° | 0.62× (0.21 to 1.26) | 18.1° | 10.0° | 0.55× (0.24 to 1.11) |
| gyro biased, after | 9.2° | 10.5° | 1.14× (0.35 to 2.81) | 9.1° | 9.3° | 1.02× (0.52 to 2.84) |
| star tracker knocked by 2 deg, during | 18.2° | 11.6° | 0.64× (0.17 to 1.20) | 18.2° | 10.5° | 0.57× (0.20 to 1.09) |
| star tracker knocked by 2 deg, after | 14.2° | 11.4° | 0.81× (0.21 to 1.87) | 14.1° | 10.4° | 0.73× (0.26 to 1.75) |
| star tracker knocked by 5 deg, during | 18.2° | 11.6° | 0.64× (0.27 to 1.20) | 18.2° | 10.5° | 0.57× (0.29 to 1.09) |
| star tracker knocked by 5 deg, after | 14.1° | 11.4° | 0.81× (0.34 to 1.91) | 14.1° | 10.4° | 0.73× (0.37 to 1.74) |
| one magnetometer lies, during | 18.1° | 11.5° | 0.63× (0.16 to 1.25) | 18.1° | 10.6° | 0.59× (0.20 to 1.13) |
| one magnetometer lies, after | 12.5° | 11.8° | 0.94× (0.19 to 1.88) | 12.4° | 10.6° | 0.86× (0.26 to 1.76) |
| random faults | 24.3° | 7.3° | **0.30× (0.10 to 0.39)** ★ | 24.1° | 8.3° | **0.34× (0.09 to 0.41)** ★ |

<!-- end -->

</details>

<details>
<summary>Mean error, when both answer</summary>

<!-- table: case Mean error, when both answer -->

| Window | Filter | One AKD1500 | Change | Filter | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- | --- |
| everything | 0.836° | 0.497° | 0.60× (0.36 to 1.00) | 0.822° | 0.486° | **0.59× (0.37 to 0.97)** |
| no star tracker | 2.8° | 1.3° | **0.47× (0.35 to 0.64)** ★ | 2.8° | 1.3° | **0.46× (0.35 to 0.62)** ★ |
| no gyro | 0.342° | 0.368° | 1.08× (0.74 to 1.55) | 0.342° | 0.385° | 1.13× (0.77 to 1.63) |
| no Sun sensors | 0.044° | 0.066° | 1.52× (1.18 to 1.91) ▼ ★ | 0.051° | 0.083° | 1.64× (1.28 to 2.13) ▼ ★ |
| no magnetometers | 0.045° | 0.102° | 2.26× (1.14 to 3.85) ▼ ★ | 0.053° | 0.147° | 2.77× (1.60 to 4.34) ▼ ★ |
| one magnetometer | 0.836° | 0.524° | **0.63× (0.44 to 0.95)** | 0.821° | 0.513° | **0.62× (0.46 to 0.92)** |
| gyro and star tracker only | 0.045° | 0.127° | 2.83× (1.39 to 4.55) ▼ ★ | 0.057° | 0.174° | 3.07× (1.83 to 4.62) ▼ ★ |
| star tracker only | 0.148° | 0.401° | 2.71× (1.51 to 5.43) ▼ ★ | 0.148° | 0.407° | 2.74× (1.37 to 5.39) ▼ ★ |
| no gyro, no star tracker | 2.8° | 1.2° | **0.42× (0.22 to 0.78)** ★ | 2.8° | 1.2° | **0.42× (0.22 to 0.77)** ★ |
| star tracker 5 deg out of line | 2.5° | 2.7° | 1.09× (0.90 to 1.32) | 2.5° | 2.8° | 1.12× (0.93 to 1.36) |
| all but the gyro silent, during | 1.1° | 0.634° | 0.60× (0.35 to 1.08) | 1.0° | 0.647° | 0.62× (0.38 to 1.10) |
| all but the gyro silent, after | 0.591° | 0.435° | 0.74× (0.40 to 1.29) | 0.583° | 0.423° | 0.73× (0.41 to 1.27) |
| gyro silent, during | 0.895° | 0.528° | 0.59× (0.35 to 1.05) | 0.881° | 0.533° | 0.61× (0.38 to 1.05) |
| gyro silent, after | 0.478° | 0.414° | 0.87× (0.52 to 1.41) | 0.470° | 0.409° | 0.87× (0.54 to 1.40) |
| gyro and star tracker silent, during | 0.982° | 0.585° | 0.60× (0.37 to 1.01) | 0.970° | 0.601° | 0.62× (0.40 to 1.02) |
| gyro and star tracker silent, after | 0.480° | 0.441° | 0.92× (0.55 to 1.50) | 0.474° | 0.409° | 0.86× (0.53 to 1.39) |
| everything silent, during | 1.4° | 0.967° | 0.67× (0.46 to 1.01) | 1.4° | 0.980° | 0.69× (0.48 to 1.02) |
| everything silent, after | 0.522° | 0.439° | 0.84× (0.49 to 1.44) | 0.517° | 0.431° | 0.83× (0.50 to 1.42) |
| gyro frozen, during | 0.841° | 0.712° | 0.85× (0.56 to 1.37) | 0.831° | 0.717° | 0.86× (0.58 to 1.39) |
| gyro frozen, after | 0.531° | 0.676° | 1.27× (0.86 to 2.24) | 0.524° | 0.664° | 1.27× (0.85 to 2.25) |
| gyro biased, during | 0.891° | 0.539° | 0.60× (0.36 to 1.08) | 0.878° | 0.550° | 0.63× (0.41 to 1.06) |
| gyro biased, after | 0.456° | 0.419° | 0.92× (0.59 to 1.50) | 0.450° | 0.491° | 1.09× (0.72 to 1.80) |
| star tracker knocked by 2 deg, during | 1.2° | 0.554° | **0.48× (0.29 to 0.77)** ★ | 1.2° | 0.571° | **0.49× (0.32 to 0.75)** ★ |
| star tracker knocked by 2 deg, after | 0.741° | 0.465° | **0.63× (0.38 to 0.98)** | 0.739° | 0.482° | **0.65× (0.42 to 0.99)** |
| star tracker knocked by 5 deg, during | 1.1° | 0.617° | **0.57× (0.35 to 0.91)** | 1.1° | 0.612° | **0.56× (0.36 to 0.87)** |
| star tracker knocked by 5 deg, after | 0.610° | 0.569° | 0.93× (0.56 to 1.70) | 0.644° | 0.542° | 0.84× (0.51 to 1.49) |
| one magnetometer lies, during | 0.908° | 0.520° | 0.57× (0.33 to 1.01) | 0.892° | 0.514° | **0.58× (0.35 to 0.99)** |
| one magnetometer lies, after | 0.557° | 0.416° | 0.75× (0.43 to 1.26) | 0.547° | 0.404° | 0.74× (0.45 to 1.23) |
| random faults | 1.4° | 0.443° | **0.32× (0.19 to 0.54)** ★ | 1.4° | 0.445° | **0.32× (0.20 to 0.55)** ★ |

<!-- end -->

</details>

<details>
<summary>Root mean square error, when both answer</summary>

<!-- table: case Root mean square error, when both answer -->

| Window | Filter | One AKD1500 | Change | Filter | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- | --- |
| everything | 3.0° | 1.8° | **0.58× (0.26 to 0.99)** | 3.0° | 1.6° | **0.55× (0.28 to 0.90)** |
| no star tracker | 5.9° | 2.7° | **0.47× (0.33 to 0.65)** ★ | 5.9° | 2.6° | **0.45× (0.33 to 0.60)** ★ |
| no gyro | 1.2° | 0.999° | 0.83× (0.55 to 1.33) | 1.2° | 1.0° | 0.87× (0.58 to 1.45) |
| no Sun sensors | 0.052° | 0.129° | 2.48× (1.63 to 3.16) ▼ ★ | 0.076° | 0.199° | 2.63× (1.48 to 4.50) ▼ ★ |
| no magnetometers | 0.062° | 0.430° | 6.92× (1.26 to 11.70) ▼ | 0.093° | 0.480° | 5.17× (2.54 to 9.28) ▼ ★ |
| one magnetometer | 2.9° | 1.6° | **0.53× (0.32 to 0.85)** | 2.9° | 1.5° | **0.51× (0.34 to 0.78)** |
| gyro and star tracker only | 0.062° | 0.476° | 7.74× (2.05 to 12.37) ▼ ★ | 0.107° | 0.532° | 4.97× (2.90 to 8.89) ▼ ★ |
| star tracker only | 0.629° | 2.0° | 3.15× (1.42 to 7.70) ▼ ★ | 0.659° | 2.3° | 3.49× (1.35 to 8.03) ▼ ★ |
| no gyro, no star tracker | 11.6° | 2.2° | **0.19× (0.10 to 0.70)** ★ | 11.6° | 2.1° | **0.18× (0.10 to 0.68)** ★ |
| star tracker 5 deg out of line | 4.0° | 3.7° | 0.92× (0.74 to 1.17) | 4.0° | 3.7° | 0.92× (0.76 to 1.17) |
| all but the gyro silent, during | 3.6° | 2.0° | 0.57× (0.25 to 1.04) | 3.5° | 1.9° | **0.54× (0.28 to 0.96)** |
| all but the gyro silent, after | 2.4° | 1.6° | 0.68× (0.24 to 1.32) | 2.4° | 1.5° | 0.63× (0.26 to 1.21) |
| gyro silent, during | 3.1° | 1.8° | 0.56× (0.26 to 1.06) | 3.1° | 1.7° | **0.53× (0.29 to 0.98)** |
| gyro silent, after | 1.8° | 1.5° | 0.83× (0.35 to 1.46) | 1.8° | 1.4° | 0.78× (0.38 to 1.34) |
| gyro and star tracker silent, during | 3.2° | 1.8° | 0.56× (0.27 to 1.05) | 3.1° | 1.7° | **0.54× (0.30 to 0.98)** |
| gyro and star tracker silent, after | 1.8° | 1.6° | 0.85× (0.38 to 1.49) | 1.8° | 1.4° | 0.78× (0.37 to 1.34) |
| everything silent, during | 3.9° | 2.5° | 0.64× (0.41 to 1.01) | 3.9° | 2.4° | **0.62× (0.41 to 0.96)** |
| everything silent, after | 2.1° | 1.6° | 0.78× (0.31 to 1.44) | 2.0° | 1.5° | 0.72× (0.34 to 1.32) |
| gyro frozen, during | 2.8° | 2.1° | 0.75× (0.44 to 1.30) | 2.8° | 2.0° | 0.73× (0.45 to 1.26) |
| gyro frozen, after | 2.1° | 2.2° | 1.06× (0.66 to 2.16) | 2.1° | 2.1° | 1.01× (0.61 to 2.09) |
| gyro biased, during | 3.1° | 1.8° | 0.57× (0.27 to 1.07) | 3.1° | 1.7° | **0.54× (0.31 to 0.98)** |
| gyro biased, after | 1.7° | 1.5° | 0.86× (0.40 to 1.53) | 1.7° | 1.7° | 0.98× (0.55 to 1.83) |
| star tracker knocked by 2 deg, during | 3.3° | 1.8° | **0.56× (0.25 to 0.97)** | 3.2° | 1.7° | **0.53× (0.28 to 0.89)** |
| star tracker knocked by 2 deg, after | 2.4° | 1.6° | 0.66× (0.31 to 1.14) | 2.4° | 1.5° | 0.63× (0.35 to 1.07) |
| star tracker knocked by 5 deg, during | 3.3° | 1.9° | **0.58× (0.31 to 0.98)** | 3.3° | 1.8° | **0.54× (0.32 to 0.89)** |
| star tracker knocked by 5 deg, after | 2.4° | 1.8° | 0.75× (0.45 to 1.31) | 2.4° | 1.7° | 0.69× (0.43 to 1.17) |
| one magnetometer lies, during | 3.2° | 1.8° | 0.57× (0.25 to 1.05) | 3.1° | 1.7° | **0.54× (0.27 to 0.96)** |
| one magnetometer lies, after | 2.2° | 1.6° | 0.73× (0.29 to 1.24) | 2.2° | 1.5° | 0.68× (0.32 to 1.17) |
| random faults | 5.0° | 1.2° | **0.25× (0.14 to 0.45)** ★ | 4.9° | 1.2° | **0.25× (0.14 to 0.42)** ★ |

<!-- end -->

</details>

### Against the filter with the same star tracker

<details>
<summary>Answers at all</summary>

<!-- table: same Answers at all -->

| Window | Filter | One AKD1500 | Change | Filter | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- | --- |
| everything | 88.5% | 88.6% | +0.1 (+0.0 to +0.2) | 90.4% | 90.5% | +0.1 (+0.0 to +0.2) |
| no star tracker | 68.7% | 70.3% | **+1.6 (+0.3 to +3.4)** ★ | 68.7% | 70.3% | **+1.6 (+0.3 to +3.4)** ★ |
| no gyro | 86.3% | 88.6% | **+2.3 (+0.5 to +4.7)** ★ | 88.1% | 90.5% | **+2.3 (+0.5 to +4.7)** ★ |
| no Sun sensors | 61.8% | 61.8% | +0.0 (+0.0 to +0.0) | 65.3% | 65.3% | +0.0 (+0.0 to +0.0) |
| no magnetometers | 61.7% | 61.8% | +0.0 (+0.0 to +0.1) | 65.3% | 65.3% | +0.0 (+0.0 to +0.0) |
| one magnetometer | 88.5% | 88.6% | **+0.1 (+0.0 to +0.3)** | 90.3% | 90.5% | **+0.1 (+0.0 to +0.3)** |
| gyro and star tracker only | 61.7% | 61.8% | +0.1 (+0.0 to +0.2) | 65.3% | 65.3% | +0.0 (+0.0 to +0.0) |
| star tracker only | 59.4% | 60.3% | **+0.9 (+0.1 to +2.2)** ★ | 59.6% | 60.8% | **+1.3 (+0.1 to +2.8)** |
| no gyro, no star tracker | 63.4% | 70.3% | **+7.0 (+3.8 to +10.5)** ★ | 63.4% | 70.3% | **+7.0 (+3.8 to +10.5)** ★ |
| star tracker 5 deg out of line | 88.8% | 88.9% | **+0.1 (+0.0 to +0.2)** ★ | 89.9% | 90.1% | **+0.1 (+0.0 to +0.2)** ★ |
| all but the gyro silent, during | 87.5% | 87.5% | +0.0 (+0.0 to +0.0) | 88.9% | 88.9% | +0.0 (+0.0 to +0.0) |
| all but the gyro silent, after | 89.6% | 89.6% | +0.0 (+0.0 to +0.0) | 91.0% | 91.0% | +0.0 (+0.0 to +0.0) |
| gyro silent, during | 88.4% | 88.4% | +0.0 (+0.0 to +0.1) | 90.2% | 90.2% | +0.0 (+0.0 to +0.0) |
| gyro silent, after | 89.6% | 89.6% | +0.0 (+0.0 to +0.0) | 91.7% | 91.7% | +0.0 (+0.0 to +0.0) |
| gyro and star tracker silent, during | 87.5% | 87.5% | +0.0 (+0.0 to +0.0) | 88.9% | 88.9% | +0.0 (+0.0 to +0.0) |
| gyro and star tracker silent, after | 89.6% | 89.6% | +0.0 (+0.0 to +0.0) | 91.0% | 91.0% | +0.0 (+0.0 to +0.0) |
| everything silent, during | 87.5% | 87.5% | +0.0 (+0.0 to +0.0) | 88.9% | 88.9% | +0.0 (+0.0 to +0.0) |
| everything silent, after | 89.6% | 89.6% | +0.0 (+0.0 to +0.0) | 91.0% | 91.0% | +0.0 (+0.0 to +0.0) |
| gyro frozen, during | 88.2% | 88.4% | **+0.2 (+0.1 to +0.3)** ★ | 90.1% | 90.0% | -0.1 (-0.8 to +0.3) |
| gyro frozen, after | 89.6% | 89.6% | +0.0 (+0.0 to +0.0) | 91.7% | 91.0% | -0.7 (-2.1 to +0.0) |
| gyro biased, during | 88.3% | 88.4% | +0.1 (+0.0 to +0.2) | 90.2% | 90.2% | +0.1 (+0.0 to +0.2) |
| gyro biased, after | 89.6% | 89.6% | +0.0 (+0.0 to +0.0) | 91.7% | 91.7% | +0.0 (+0.0 to +0.0) |
| star tracker knocked by 2 deg, during | 88.1% | 88.4% | **+0.3 (+0.2 to +0.5)** ★ | 90.0% | 90.5% | **+0.4 (+0.2 to +0.7)** ★ |
| star tracker knocked by 2 deg, after | 89.6% | 89.6% | +0.0 (+0.0 to +0.1) | 93.0% | 93.1% | +0.0 (+0.0 to +0.1) |
| star tracker knocked by 5 deg, during | 89.1% | 89.2% | +0.1 (+0.0 to +0.2) | 90.1% | 90.2% | +0.1 (+0.0 to +0.2) |
| star tracker knocked by 5 deg, after | 91.0% | 91.0% | +0.0 (+0.0 to +0.0) | 91.7% | 91.7% | +0.0 (+0.0 to +0.0) |
| one magnetometer lies, during | 88.4% | 88.4% | +0.0 (+0.0 to +0.0) | 90.2% | 90.2% | +0.0 (+0.0 to +0.0) |
| one magnetometer lies, after | 89.6% | 89.6% | +0.0 (+0.0 to +0.0) | 91.7% | 91.7% | +0.0 (+0.0 to +0.0) |
| random faults | 70.1% | 76.3% | **+6.2 (+2.9 to +10.2)** ★ | 71.1% | 77.0% | **+6.0 (+2.8 to +9.9)** ★ |

<!-- end -->

</details>

<details>
<summary>Within 0.05°</summary>

<!-- table: same Within 0.05° -->

| Window | Filter | One AKD1500 | Change | Filter | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- | --- |
| everything | 45.6% | 45.5% | -0.1 (-2.0 to +1.7) | 46.0% | 45.6% | -0.4 (-2.2 to +1.4) |
| no star tracker | 0.5% | 0.5% | -0.0 (-0.5 to +0.5) | 0.5% | 0.4% | -0.1 (-0.5 to +0.4) |
| no gyro | 44.2% | 44.3% | +0.0 (-1.2 to +1.4) | 45.0% | 44.9% | -0.1 (-1.4 to +1.4) |
| no Sun sensors | 44.5% | 44.0% | -0.4 (-1.9 to +1.0) | 44.7% | 44.3% | -0.3 (-1.7 to +0.9) |
| no magnetometers | 44.9% | 45.1% | +0.1 (-1.3 to +1.5) | 45.2% | 45.0% | -0.2 (-1.6 to +1.2) |
| one magnetometer | 45.4% | 44.9% | -0.5 (-2.2 to +1.1) | 45.7% | 45.1% | -0.6 (-2.3 to +1.0) |
| gyro and star tracker only | 43.8% | 43.9% | +0.1 (-1.0 to +1.1) | 44.2% | 44.3% | +0.1 (-0.8 to +0.9) |
| star tracker only | 42.2% | 42.5% | +0.3 (-0.2 to +0.8) | 42.3% | 42.9% | +0.7 (-0.0 to +1.7) |
| no gyro, no star tracker | 0.4% | 0.4% | +0.0 (-0.3 to +0.3) | 0.4% | 0.4% | +0.0 (-0.3 to +0.3) |
| star tracker 5 deg out of line | 0.4% | 0.3% | -0.1 (-0.6 to +0.2) | 0.4% | 0.4% | -0.1 (-0.5 to +0.4) |
| all but the gyro silent, during | 22.3% | 26.0% | **+3.6 (+0.5 to +6.9)** | 22.0% | 25.6% | **+3.5 (+0.5 to +6.6)** |
| all but the gyro silent, after | 44.1% | 44.8% | +0.8 (-1.0 to +2.3) | 44.4% | 44.9% | +0.4 (-1.1 to +1.9) |
| gyro silent, during | 43.9% | 44.5% | +0.7 (-1.3 to +2.9) | 44.7% | 45.3% | +0.6 (-1.6 to +3.0) |
| gyro silent, after | 45.9% | 45.4% | -0.5 (-3.2 to +2.1) | 46.0% | 46.4% | +0.4 (-1.9 to +2.8) |
| gyro and star tracker silent, during | 18.3% | 22.1% | **+3.8 (+0.2 to +7.7)** | 18.4% | 23.3% | **+4.8 (+1.2 to +8.6)** |
| gyro and star tracker silent, after | 44.2% | 44.7% | +0.4 (-1.6 to +2.4) | 44.6% | 45.1% | +0.5 (-1.3 to +2.2) |
| everything silent, during | 9.3% | 17.1% | **+7.7 (+4.6 to +11.1)** ★ | 9.3% | 16.8% | **+7.4 (+4.2 to +10.7)** ★ |
| everything silent, after | 43.7% | 44.3% | +0.7 (-1.2 to +2.7) | 44.4% | 44.9% | +0.5 (-1.3 to +2.5) |
| gyro frozen, during | 40.8% | 41.5% | +0.7 (-1.5 to +2.9) | 41.6% | 42.8% | +1.3 (-1.0 to +3.5) |
| gyro frozen, after | 44.5% | 43.8% | -0.7 (-4.0 to +2.4) | 45.4% | 44.3% | -1.1 (-4.5 to +2.0) |
| gyro biased, during | 44.0% | 43.5% | -0.4 (-2.9 to +1.8) | 45.2% | 44.6% | -0.6 (-3.2 to +1.7) |
| gyro biased, after | 44.4% | 45.1% | +0.7 (-1.9 to +3.2) | 45.4% | 45.9% | +0.5 (-2.2 to +3.2) |
| star tracker knocked by 2 deg, during | 23.5% | 30.6% | **+7.1 (+2.6 to +11.6)** | 23.4% | 30.3% | **+6.9 (+2.6 to +11.3)** ★ |
| star tracker knocked by 2 deg, after | 37.7% | 43.9% | **+6.3 (+1.8 to +11.2)** | 38.4% | 44.0% | **+5.6 (+1.0 to +10.5)** |
| star tracker knocked by 5 deg, during | 26.5% | 31.1% | **+4.6 (+0.2 to +8.9)** | 26.4% | 30.5% | **+4.1 (+0.1 to +8.3)** |
| star tracker knocked by 5 deg, after | 43.5% | 44.0% | +0.5 (-2.4 to +3.2) | 43.6% | 44.1% | +0.5 (-2.2 to +3.1) |
| one magnetometer lies, during | 45.6% | 45.1% | -0.5 (-2.8 to +1.9) | 46.3% | 45.5% | -0.8 (-3.5 to +1.8) |
| one magnetometer lies, after | 45.7% | 46.3% | +0.6 (-2.0 to +3.2) | 45.4% | 46.8% | +1.5 (-1.0 to +4.0) |
| random faults | 33.5% | 35.5% | **+2.0 (+0.1 to +3.9)** | 33.3% | 35.2% | **+1.9 (+0.3 to +3.6)** |

<!-- end -->

</details>

<details>
<summary>Within 0.1°</summary>

<!-- table: same Within 0.1° -->

| Window | Filter | One AKD1500 | Change | Filter | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- | --- |
| everything | 57.7% | 56.2% | -1.4 (-3.2 to +0.3) | 58.1% | 57.2% | -0.9 (-2.4 to +0.6) |
| no star tracker | 4.1% | 3.4% | -0.6 (-2.6 to +1.3) | 4.1% | 3.3% | -0.8 (-2.7 to +1.2) |
| no gyro | 54.0% | 53.5% | -0.4 (-2.1 to +1.1) | 54.6% | 54.8% | +0.2 (-1.3 to +1.6) |
| no Sun sensors | 54.3% | 54.2% | -0.2 (-1.2 to +1.0) | 55.2% | 54.8% | -0.4 (-1.2 to +0.3) |
| no magnetometers | 54.4% | 54.2% | -0.2 (-1.3 to +0.8) | 55.1% | 55.2% | +0.0 (-1.1 to +1.0) |
| one magnetometer | 56.2% | 54.6% | -1.6 (-3.5 to +0.1) | 56.9% | 55.8% | -1.1 (-2.8 to +0.5) |
| gyro and star tracker only | 52.9% | 53.4% | +0.5 (-0.2 to +1.3) | 53.9% | 54.0% | +0.1 (-0.5 to +0.8) |
| star tracker only | 50.9% | 51.1% | +0.2 (-0.2 to +0.5) | 51.0% | 51.8% | +0.7 (-0.0 to +1.9) |
| no gyro, no star tracker | 2.8% | 2.4% | -0.5 (-1.5 to +0.5) | 2.8% | 2.3% | -0.5 (-1.6 to +0.4) |
| star tracker 5 deg out of line | 3.9% | 2.7% | -1.2 (-2.8 to +0.3) | 3.9% | 2.6% | -1.2 (-2.8 to +0.1) |
| all but the gyro silent, during | 47.7% | 49.0% | +1.2 (-2.3 to +4.7) | 48.1% | 48.1% | +0.0 (-3.2 to +3.2) |
| all but the gyro silent, after | 57.1% | 55.9% | -1.2 (-3.9 to +1.3) | 57.4% | 56.1% | -1.3 (-3.0 to +0.4) |
| gyro silent, during | 54.0% | 54.8% | +0.8 (-1.2 to +2.9) | 54.4% | 55.2% | +0.8 (-1.1 to +2.8) |
| gyro silent, after | 58.6% | 55.3% | -3.3 (-6.6 to -0.2) ▼ | 59.8% | 57.2% | -2.6 (-5.4 to +0.2) |
| gyro and star tracker silent, during | 38.2% | 41.7% | **+3.6 (+0.1 to +7.1)** | 37.8% | 42.3% | **+4.4 (+0.9 to +8.1)** |
| gyro and star tracker silent, after | 56.7% | 53.9% | -2.8 (-6.4 to +0.6) | 57.3% | 55.1% | -2.2 (-5.3 to +0.9) |
| everything silent, during | 22.4% | 31.1% | **+8.6 (+5.7 to +11.8)** ★ | 22.4% | 30.3% | **+7.9 (+5.0 to +10.8)** ★ |
| everything silent, after | 55.0% | 54.3% | -0.7 (-3.4 to +2.2) | 56.0% | 55.1% | -0.9 (-3.4 to +2.0) |
| gyro frozen, during | 51.0% | 51.4% | +0.4 (-1.8 to +2.4) | 51.6% | 52.7% | +1.1 (-0.9 to +3.1) |
| gyro frozen, after | 56.9% | 52.2% | -4.7 (-8.5 to -1.3) ▼ | 58.6% | 53.5% | -5.1 (-8.4 to -2.4) ▼ ★ |
| gyro biased, during | 55.4% | 53.7% | -1.7 (-3.8 to +0.4) | 56.1% | 55.0% | -1.0 (-3.3 to +1.2) |
| gyro biased, after | 58.7% | 55.0% | -3.8 (-7.2 to -0.2) ▼ | 59.0% | 56.8% | -2.3 (-5.0 to +0.6) |
| star tracker knocked by 2 deg, during | 43.8% | 52.2% | **+8.4 (+3.6 to +13.3)** ★ | 44.2% | 51.4% | **+7.2 (+2.3 to +12.2)** |
| star tracker knocked by 2 deg, after | 51.4% | 53.5% | +2.0 (-3.1 to +7.4) | 52.1% | 54.3% | +2.3 (-2.9 to +7.6) |
| star tracker knocked by 5 deg, during | 50.0% | 52.0% | +2.0 (-1.3 to +5.5) | 50.4% | 51.3% | +0.9 (-2.6 to +4.2) |
| star tracker knocked by 5 deg, after | 57.5% | 53.5% | -4.0 (-7.4 to -0.8) ▼ | 57.8% | 54.5% | -3.3 (-6.5 to -0.5) ▼ |
| one magnetometer lies, during | 56.9% | 56.4% | -0.4 (-2.4 to +1.4) | 57.8% | 57.0% | -0.8 (-2.6 to +0.8) |
| one magnetometer lies, after | 59.8% | 56.0% | -3.8 (-6.8 to -1.1) ▼ | 59.6% | 57.7% | -2.0 (-4.1 to +0.1) |
| random faults | 42.4% | 44.8% | **+2.4 (+0.2 to +4.7)** | 41.7% | 43.9% | **+2.2 (+0.3 to +4.2)** |

<!-- end -->

</details>

<details>
<summary>Within 0.25°</summary>

<!-- table: same Within 0.25° -->

| Window | Filter | One AKD1500 | Change | Filter | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- | --- |
| everything | 69.4% | 67.6% | -1.8 (-3.9 to +0.2) | 68.8% | 68.5% | -0.3 (-2.2 to +1.5) |
| no star tracker | 21.1% | 20.4% | -0.7 (-3.2 to +2.0) | 21.1% | 20.2% | -0.9 (-3.5 to +1.9) |
| no gyro | 65.2% | 63.3% | -1.9 (-3.7 to -0.3) ▼ | 65.8% | 65.0% | -0.8 (-2.3 to +0.6) |
| no Sun sensors | 59.2% | 58.8% | -0.4 (-1.8 to +0.9) | 60.5% | 60.0% | -0.5 (-1.4 to +0.3) |
| no magnetometers | 59.0% | 58.7% | -0.3 (-1.2 to +0.2) | 59.7% | 59.7% | -0.0 (-0.4 to +0.3) |
| one magnetometer | 67.1% | 64.5% | -2.6 (-4.3 to -1.1) ▼ ★ | 67.5% | 66.2% | -1.3 (-2.8 to +0.0) |
| gyro and star tracker only | 58.0% | 57.5% | -0.5 (-1.5 to +0.2) | 58.6% | 58.3% | -0.3 (-0.9 to +0.2) |
| star tracker only | 53.0% | 53.2% | +0.2 (-0.3 to +0.7) | 53.6% | 54.3% | +0.6 (-0.1 to +1.7) |
| no gyro, no star tracker | 16.7% | 16.7% | +0.0 (-2.2 to +2.4) | 16.7% | 16.6% | -0.1 (-2.3 to +2.4) |
| star tracker 5 deg out of line | 20.7% | 17.3% | -3.4 (-7.0 to +0.1) | 20.2% | 15.8% | -4.4 (-7.7 to -1.1) ▼ |
| all but the gyro silent, during | 64.7% | 63.6% | -1.1 (-4.6 to +2.3) | 64.0% | 64.0% | -0.0 (-2.7 to +2.7) |
| all but the gyro silent, after | 71.8% | 69.0% | -2.8 (-5.2 to -0.6) ▼ | 71.4% | 70.0% | -1.4 (-3.5 to +0.4) |
| gyro silent, during | 65.3% | 63.6% | -1.7 (-4.3 to +0.8) | 65.0% | 65.3% | +0.3 (-2.0 to +2.4) |
| gyro silent, after | 72.0% | 69.0% | -3.0 (-6.0 to -0.3) ▼ | 73.7% | 69.0% | -4.7 (-8.4 to -1.5) ▼ |
| gyro and star tracker silent, during | 61.3% | 59.0% | -2.3 (-5.3 to +0.5) | 60.4% | 59.4% | -0.9 (-3.7 to +1.7) |
| gyro and star tracker silent, after | 71.6% | 68.1% | -3.5 (-6.7 to -0.6) ▼ | 71.9% | 68.1% | -3.8 (-7.3 to -0.7) ▼ |
| everything silent, during | 44.7% | 48.6% | **+3.8 (+1.6 to +6.4)** ★ | 44.2% | 47.6% | **+3.4 (+1.5 to +5.6)** ★ |
| everything silent, after | 70.0% | 67.5% | -2.5 (-4.9 to -0.4) ▼ | 70.1% | 67.5% | -2.5 (-5.0 to -0.5) ▼ |
| gyro frozen, during | 63.0% | 61.0% | -2.0 (-5.4 to +1.2) | 63.0% | 61.6% | -1.4 (-4.3 to +1.3) |
| gyro frozen, after | 70.2% | 65.2% | -4.9 (-8.8 to -1.3) ▼ | 72.1% | 64.6% | -7.6 (-11.8 to -4.1) ▼ ★ |
| gyro biased, during | 66.8% | 63.2% | -3.5 (-6.6 to -0.6) ▼ | 65.9% | 64.4% | -1.4 (-4.3 to +1.2) |
| gyro biased, after | 71.8% | 67.3% | -4.5 (-8.0 to -1.3) ▼ | 72.8% | 69.1% | -3.7 (-7.4 to -0.2) ▼ |
| star tracker knocked by 2 deg, during | 57.8% | 64.3% | **+6.5 (+1.1 to +12.0)** | 55.8% | 65.0% | **+9.2 (+4.3 to +14.3)** ★ |
| star tracker knocked by 2 deg, after | 66.2% | 68.9% | +2.7 (-3.1 to +8.6) | 64.4% | 69.2% | +4.8 (-1.1 to +10.9) |
| star tracker knocked by 5 deg, during | 65.2% | 64.5% | -0.7 (-4.3 to +2.9) | 63.8% | 65.1% | +1.3 (-1.8 to +4.6) |
| star tracker knocked by 5 deg, after | 72.8% | 68.8% | -4.1 (-8.2 to -0.2) ▼ | 71.7% | 69.2% | -2.5 (-6.7 to +1.4) |
| one magnetometer lies, during | 68.1% | 65.7% | -2.4 (-5.6 to +0.5) | 67.3% | 67.0% | -0.2 (-2.7 to +2.1) |
| one magnetometer lies, after | 73.9% | 71.1% | -2.9 (-5.8 to -0.1) ▼ | 73.1% | 72.4% | -0.7 (-3.6 to +2.2) |
| random faults | 50.6% | 54.5% | **+3.9 (+1.0 to +7.1)** | 50.2% | 54.6% | **+4.4 (+1.5 to +7.6)** |

<!-- end -->

</details>

<details>
<summary>Within 0.5°</summary>

<!-- table: same Within 0.5° -->

| Window | Filter | One AKD1500 | Change | Filter | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- | --- |
| everything | 74.4% | 74.3% | -0.2 (-1.6 to +1.2) | 76.3% | 76.7% | +0.3 (-1.1 to +1.8) |
| no star tracker | 33.5% | 35.6% | +2.1 (-0.0 to +4.5) | 33.5% | 35.6% | +2.1 (-0.2 to +4.6) |
| no gyro | 72.3% | 71.2% | -1.1 (-2.7 to +0.3) | 73.1% | 72.3% | -0.8 (-2.3 to +0.7) |
| no Sun sensors | 60.7% | 60.4% | -0.3 (-0.9 to +0.5) | 64.5% | 64.2% | -0.3 (-0.9 to +0.1) |
| no magnetometers | 60.6% | 60.7% | +0.1 (-0.1 to +0.3) | 61.5% | 61.6% | +0.1 (-0.3 to +0.7) |
| one magnetometer | 71.9% | 70.7% | -1.2 (-2.7 to +0.2) | 72.7% | 72.2% | -0.5 (-2.1 to +0.9) |
| gyro and star tracker only | 59.3% | 59.3% | -0.0 (-0.6 to +0.3) | 60.2% | 60.3% | +0.1 (-0.5 to +1.0) |
| star tracker only | 54.4% | 54.7% | +0.3 (-0.4 to +1.0) | 55.1% | 55.7% | +0.6 (-0.2 to +1.7) |
| no gyro, no star tracker | 30.5% | 31.5% | +1.0 (-1.4 to +3.7) | 30.5% | 31.5% | +1.1 (-1.4 to +3.8) |
| star tracker 5 deg out of line | 33.4% | 27.6% | -5.8 (-9.6 to -1.9) ▼ ★ | 32.7% | 27.3% | -5.4 (-9.5 to -1.6) ▼ |
| all but the gyro silent, during | 69.4% | 68.9% | -0.6 (-2.9 to +1.7) | 70.1% | 69.2% | -0.9 (-3.3 to +1.2) |
| all but the gyro silent, after | 79.3% | 77.4% | -2.0 (-4.0 to -0.0) ▼ | 80.7% | 79.7% | -1.1 (-2.9 to +0.9) |
| gyro silent, during | 71.3% | 71.8% | +0.5 (-0.8 to +2.2) | 72.7% | 73.1% | +0.4 (-0.9 to +2.0) |
| gyro silent, after | 79.4% | 78.5% | -1.0 (-2.8 to +0.6) | 81.5% | 80.6% | -0.9 (-3.4 to +1.3) |
| gyro and star tracker silent, during | 69.3% | 69.6% | +0.3 (-1.1 to +2.2) | 69.9% | 70.1% | +0.2 (-1.1 to +1.8) |
| gyro and star tracker silent, after | 79.1% | 77.7% | -1.4 (-3.5 to +0.4) | 80.5% | 79.7% | -0.8 (-3.2 to +1.6) |
| everything silent, during | 58.9% | 58.5% | -0.4 (-2.2 to +1.6) | 59.0% | 58.5% | -0.5 (-2.7 to +1.8) |
| everything silent, after | 77.3% | 76.9% | -0.4 (-2.3 to +1.4) | 78.3% | 78.1% | -0.2 (-2.7 to +2.3) |
| gyro frozen, during | 70.8% | 68.2% | -2.6 (-5.5 to +0.2) | 72.2% | 68.6% | -3.5 (-6.4 to -0.9) ▼ |
| gyro frozen, after | 79.1% | 72.7% | -6.5 (-10.7 to -2.7) ▼ ★ | 80.4% | 72.8% | -7.6 (-12.4 to -3.3) ▼ ★ |
| gyro biased, during | 71.6% | 71.8% | +0.1 (-1.8 to +2.2) | 72.8% | 72.4% | -0.4 (-2.1 to +1.3) |
| gyro biased, after | 80.3% | 77.9% | -2.4 (-5.0 to -0.1) ▼ | 81.3% | 80.1% | -1.2 (-3.9 to +1.3) |
| star tracker knocked by 2 deg, during | 63.1% | 71.7% | **+8.6 (+4.0 to +13.4)** ★ | 63.7% | 72.8% | **+9.1 (+4.7 to +14.0)** ★ |
| star tracker knocked by 2 deg, after | 72.2% | 76.5% | +4.2 (-1.3 to +9.8) | 73.2% | 78.9% | **+5.6 (+0.3 to +11.2)** |
| star tracker knocked by 5 deg, during | 69.9% | 71.7% | +1.8 (-0.9 to +4.7) | 71.0% | 72.8% | +1.9 (-0.6 to +4.6) |
| star tracker knocked by 5 deg, after | 78.9% | 76.5% | -2.5 (-6.2 to +1.1) | 80.3% | 78.9% | -1.5 (-5.1 to +2.1) |
| one magnetometer lies, during | 72.7% | 72.4% | -0.3 (-2.2 to +1.5) | 74.1% | 74.0% | -0.0 (-1.8 to +1.6) |
| one magnetometer lies, after | 79.6% | 78.9% | -0.7 (-3.3 to +2.1) | 82.4% | 81.2% | -1.2 (-3.7 to +1.4) |
| random faults | 55.9% | 62.1% | **+6.2 (+3.0 to +9.8)** ★ | 56.9% | 62.4% | **+5.5 (+2.3 to +9.1)** ★ |

<!-- end -->

</details>

<details>
<summary>Within 1°</summary>

<!-- table: same Within 1° -->

| Window | Filter | One AKD1500 | Change | Filter | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- | --- |
| everything | 78.1% | 81.6% | **+3.5 (+1.2 to +6.1)** ★ | 79.9% | 83.2% | **+3.3 (+1.1 to +5.8)** ★ |
| no star tracker | 41.0% | 50.9% | **+9.8 (+5.8 to +14.2)** ★ | 41.0% | 51.2% | **+10.2 (+6.1 to +14.7)** ★ |
| no gyro | 76.8% | 77.8% | +1.0 (-0.8 to +3.0) | 77.9% | 79.0% | +1.1 (-0.8 to +3.1) |
| no Sun sensors | 61.7% | 61.8% | +0.1 (+0.0 to +0.3) | 65.0% | 65.1% | +0.1 (-0.0 to +0.3) |
| no magnetometers | 60.8% | 60.8% | +0.0 (-0.0 to +0.1) | 63.0% | 63.0% | -0.0 (-0.0 to +0.0) |
| one magnetometer | 76.5% | 78.6% | **+2.1 (+0.3 to +4.0)** | 78.3% | 80.1% | **+1.8 (+0.5 to +3.2)** ★ |
| gyro and star tracker only | 59.9% | 60.0% | +0.2 (-0.0 to +0.4) | 62.0% | 62.1% | +0.1 (-0.1 to +0.4) |
| star tracker only | 55.9% | 56.3% | +0.4 (-0.5 to +1.1) | 56.5% | 57.3% | +0.7 (-0.1 to +2.0) |
| no gyro, no star tracker | 39.4% | 45.1% | **+5.7 (+2.3 to +9.2)** ★ | 39.4% | 45.0% | **+5.6 (+2.1 to +9.2)** ★ |
| star tracker 5 deg out of line | 40.9% | 38.5% | -2.4 (-7.8 to +3.0) | 40.2% | 37.7% | -2.5 (-7.8 to +2.8) |
| all but the gyro silent, during | 74.9% | 78.2% | +3.2 (-0.2 to +6.8) | 75.5% | 77.8% | +2.3 (-0.9 to +5.8) |
| all but the gyro silent, after | 82.3% | 83.4% | +1.0 (-1.5 to +3.7) | 83.7% | 84.2% | +0.4 (-2.0 to +2.9) |
| gyro silent, during | 76.8% | 80.9% | **+4.1 (+1.3 to +7.3)** ★ | 78.0% | 81.8% | **+3.7 (+1.0 to +6.7)** |
| gyro silent, after | 81.9% | 84.1% | **+2.2 (+0.3 to +4.7)** | 83.9% | 85.8% | **+1.9 (+0.1 to +4.1)** |
| gyro and star tracker silent, during | 75.2% | 79.3% | **+4.1 (+1.3 to +7.3)** ★ | 75.6% | 79.4% | **+3.8 (+1.0 to +6.9)** |
| gyro and star tracker silent, after | 81.9% | 83.7% | +1.8 (-0.3 to +4.4) | 83.3% | 85.6% | **+2.3 (+0.4 to +4.6)** |
| everything silent, during | 68.8% | 71.3% | +2.5 (-0.3 to +5.6) | 69.1% | 70.9% | +1.7 (-0.8 to +4.4) |
| everything silent, after | 81.8% | 83.4% | +1.6 (-0.6 to +4.1) | 83.2% | 84.4% | +1.2 (-0.9 to +3.5) |
| gyro frozen, during | 75.9% | 76.9% | +1.0 (-1.8 to +4.0) | 77.2% | 77.2% | +0.0 (-2.8 to +2.8) |
| gyro frozen, after | 82.4% | 78.8% | -3.6 (-7.3 to -0.3) ▼ | 84.4% | 78.8% | -5.5 (-9.6 to -2.1) ▼ ★ |
| gyro biased, during | 76.8% | 80.5% | **+3.7 (+1.2 to +6.6)** ★ | 77.9% | 80.7% | **+2.9 (+0.2 to +5.7)** |
| gyro biased, after | 82.7% | 83.0% | +0.3 (-2.1 to +2.9) | 84.3% | 84.0% | -0.3 (-1.9 to +1.5) |
| star tracker knocked by 2 deg, during | 68.1% | 80.1% | **+12.1 (+7.5 to +17.1)** ★ | 68.7% | 80.4% | **+11.7 (+7.3 to +16.5)** ★ |
| star tracker knocked by 2 deg, after | 74.5% | 81.8% | **+7.4 (+2.2 to +12.8)** | 76.3% | 83.1% | **+6.8 (+1.6 to +12.3)** |
| star tracker knocked by 5 deg, during | 74.5% | 80.0% | **+5.5 (+2.4 to +9.1)** ★ | 75.1% | 80.3% | **+5.1 (+2.2 to +8.4)** ★ |
| star tracker knocked by 5 deg, after | 81.2% | 81.8% | +0.6 (-2.9 to +4.1) | 82.6% | 83.1% | +0.6 (-2.9 to +4.0) |
| one magnetometer lies, during | 77.1% | 81.3% | **+4.1 (+1.3 to +7.3)** ★ | 78.7% | 82.4% | **+3.7 (+1.1 to +6.7)** ★ |
| one magnetometer lies, after | 81.7% | 84.3% | **+2.6 (+0.6 to +5.1)** | 84.4% | 86.2% | +1.7 (-0.1 to +4.1) |
| random faults | 59.2% | 68.0% | **+8.7 (+5.0 to +12.9)** ★ | 60.2% | 68.0% | **+7.9 (+4.3 to +11.9)** ★ |

<!-- end -->

</details>

<details>
<summary>Within 2°</summary>

<!-- table: same Within 2° -->

| Window | Filter | One AKD1500 | Change | Filter | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- | --- |
| everything | 80.2% | 84.4% | **+4.2 (+1.7 to +7.1)** ★ | 82.0% | 85.5% | **+3.5 (+1.2 to +6.1)** ★ |
| no star tracker | 49.6% | 59.3% | **+9.6 (+5.4 to +14.1)** ★ | 49.6% | 58.2% | **+8.6 (+4.6 to +12.8)** ★ |
| no gyro | 81.3% | 83.3% | +2.0 (-0.4 to +4.6) | 82.4% | 85.0% | **+2.6 (+0.3 to +5.2)** |
| no Sun sensors | 61.8% | 61.8% | +0.0 (+0.0 to +0.0) | 65.1% | 65.1% | +0.0 (-0.0 to +0.0) |
| no magnetometers | 61.1% | 61.0% | -0.1 (-0.4 to +0.1) | 63.9% | 63.9% | +0.0 (-0.0 to +0.0) |
| one magnetometer | 80.1% | 83.4% | **+3.2 (+1.0 to +5.7)** ★ | 81.8% | 84.9% | **+3.1 (+1.0 to +5.4)** ★ |
| gyro and star tracker only | 61.0% | 60.7% | -0.3 (-0.8 to +0.1) | 63.7% | 63.5% | -0.2 (-0.6 to +0.1) |
| star tracker only | 57.1% | 57.5% | +0.4 (-0.6 to +1.6) | 57.7% | 58.2% | +0.5 (-0.1 to +1.6) |
| no gyro, no star tracker | 48.8% | 56.0% | **+7.2 (+3.4 to +11.5)** ★ | 48.8% | 56.4% | **+7.6 (+3.7 to +11.9)** ★ |
| star tracker 5 deg out of line | 50.7% | 46.0% | -4.7 (-10.4 to +0.9) | 49.9% | 42.9% | -7.0 (-13.0 to -1.1) ▼ |
| all but the gyro silent, during | 77.0% | 82.2% | **+5.2 (+1.5 to +9.1)** | 77.7% | 81.9% | **+4.3 (+0.8 to +8.3)** |
| all but the gyro silent, after | 83.6% | 86.5% | **+2.9 (+0.8 to +5.5)** ★ | 85.0% | 87.7% | **+2.7 (+0.6 to +5.3)** |
| gyro silent, during | 78.7% | 83.5% | **+4.8 (+1.9 to +8.0)** ★ | 80.4% | 84.4% | **+4.0 (+1.3 to +7.0)** ★ |
| gyro silent, after | 83.4% | 86.3% | **+2.8 (+0.7 to +5.4)** | 85.8% | 88.1% | **+2.3 (+0.4 to +4.7)** |
| gyro and star tracker silent, during | 77.3% | 82.1% | **+4.8 (+1.8 to +8.1)** ★ | 78.0% | 82.3% | **+4.2 (+1.4 to +7.5)** ★ |
| gyro and star tracker silent, after | 83.4% | 85.9% | **+2.4 (+0.2 to +5.1)** | 84.8% | 87.4% | **+2.6 (+0.6 to +5.1)** |
| everything silent, during | 74.2% | 78.6% | **+4.4 (+1.1 to +8.1)** | 74.8% | 78.8% | **+3.9 (+0.6 to +7.7)** |
| everything silent, after | 83.5% | 86.2% | **+2.7 (+0.6 to +5.2)** ★ | 84.9% | 87.4% | **+2.5 (+0.5 to +5.0)** |
| gyro frozen, during | 78.6% | 81.0% | +2.4 (-0.7 to +5.8) | 80.2% | 81.8% | +1.6 (-1.3 to +4.6) |
| gyro frozen, after | 83.7% | 83.6% | -0.1 (-2.8 to +2.5) | 85.8% | 84.3% | -1.5 (-4.6 to +1.2) |
| gyro biased, during | 79.0% | 83.5% | **+4.5 (+1.7 to +7.6)** ★ | 80.1% | 84.1% | **+3.9 (+1.5 to +6.8)** ★ |
| gyro biased, after | 83.6% | 85.8% | **+2.2 (+0.1 to +4.9)** | 85.5% | 86.5% | +1.0 (-1.0 to +3.5) |
| star tracker knocked by 2 deg, during | 74.1% | 82.9% | **+8.7 (+4.9 to +12.9)** ★ | 75.2% | 82.7% | **+7.5 (+3.8 to +11.6)** ★ |
| star tracker knocked by 2 deg, after | 81.2% | 84.9% | **+3.8 (+0.2 to +7.4)** | 84.6% | 87.9% | +3.3 (-0.3 to +6.9) |
| star tracker knocked by 5 deg, during | 76.5% | 82.7% | **+6.1 (+2.7 to +9.9)** ★ | 77.2% | 82.4% | **+5.2 (+2.1 to +8.7)** ★ |
| star tracker knocked by 5 deg, after | 82.9% | 84.8% | +1.8 (-2.0 to +5.5) | 84.3% | 85.3% | +0.9 (-2.6 to +4.4) |
| one magnetometer lies, during | 79.2% | 84.1% | **+4.8 (+1.9 to +8.1)** ★ | 80.8% | 84.4% | **+3.6 (+0.9 to +6.7)** |
| one magnetometer lies, after | 83.4% | 86.4% | **+3.0 (+0.7 to +5.9)** | 85.8% | 88.1% | **+2.3 (+0.3 to +4.8)** |
| random faults | 61.9% | 71.3% | **+9.3 (+5.3 to +13.8)** ★ | 62.9% | 72.1% | **+9.2 (+5.3 to +13.6)** ★ |

<!-- end -->

</details>

<details>
<summary>Within 5°</summary>

<!-- table: same Within 5° -->

| Window | Filter | One AKD1500 | Change | Filter | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- | --- |
| everything | 83.2% | 86.6% | **+3.3 (+0.7 to +6.3)** | 85.1% | 88.3% | **+3.2 (+0.6 to +6.1)** |
| no star tracker | 57.3% | 64.4% | **+7.1 (+3.0 to +11.4)** ★ | 57.3% | 64.6% | **+7.3 (+3.3 to +11.6)** ★ |
| no gyro | 84.5% | 86.4% | +1.9 (-0.1 to +4.3) | 86.1% | 88.0% | +1.8 (-0.3 to +4.3) |
| no Sun sensors | 61.8% | 61.8% | +0.0 (+0.0 to +0.0) | 65.3% | 65.3% | +0.0 (+0.0 to +0.0) |
| no magnetometers | 61.7% | 61.7% | -0.1 (-0.3 to +0.1) | 65.3% | 65.3% | +0.0 (+0.0 to +0.0) |
| one magnetometer | 84.0% | 86.3% | +2.4 (-0.3 to +5.3) | 85.8% | 88.1% | +2.3 (-0.3 to +5.1) |
| gyro and star tracker only | 61.7% | 61.7% | -0.0 (-0.3 to +0.1) | 65.3% | 65.3% | +0.0 (+0.0 to +0.0) |
| star tracker only | 58.4% | 59.0% | +0.7 (-0.3 to +2.0) | 58.7% | 59.5% | **+0.8 (+0.1 to +2.0)** |
| no gyro, no star tracker | 56.5% | 63.5% | **+6.9 (+3.5 to +10.6)** ★ | 56.5% | 63.4% | **+6.8 (+3.3 to +10.6)** ★ |
| star tracker 5 deg out of line | 76.0% | 78.8% | +2.8 (-1.3 to +7.1) | 76.8% | 80.3% | +3.5 (-0.6 to +7.8) |
| all but the gyro silent, during | 80.7% | 84.7% | +4.1 (+0.0 to +8.2) | 82.0% | 86.1% | **+4.2 (+0.1 to +8.3)** |
| all but the gyro silent, after | 85.6% | 87.7% | **+2.1 (+0.3 to +4.4)** ★ | 87.0% | 89.2% | **+2.2 (+0.2 to +4.7)** |
| gyro silent, during | 83.5% | 86.1% | +2.6 (-0.4 to +5.8) | 85.3% | 87.9% | +2.6 (-0.5 to +5.8) |
| gyro silent, after | 86.4% | 87.8% | +1.3 (-0.8 to +3.8) | 88.5% | 90.0% | +1.5 (-0.7 to +4.0) |
| gyro and star tracker silent, during | 82.6% | 85.1% | +2.6 (-0.5 to +5.8) | 84.0% | 86.5% | +2.5 (-0.5 to +5.8) |
| gyro and star tracker silent, after | 86.4% | 87.5% | +1.0 (-1.2 to +3.5) | 87.8% | 89.3% | +1.5 (-0.7 to +4.0) |
| everything silent, during | 79.7% | 83.3% | +3.6 (-0.1 to +7.7) | 81.0% | 84.6% | +3.6 (-0.0 to +7.8) |
| everything silent, after | 86.0% | 87.8% | +1.8 (-0.5 to +4.4) | 87.4% | 89.3% | +1.9 (-0.4 to +4.7) |
| gyro frozen, during | 82.7% | 85.1% | **+2.4 (+0.1 to +5.0)** | 84.5% | 86.4% | +1.8 (-0.5 to +4.5) |
| gyro frozen, after | 86.5% | 86.0% | -0.5 (-2.1 to +0.8) | 88.6% | 87.8% | -0.7 (-3.0 to +1.2) |
| gyro biased, during | 83.3% | 86.1% | +2.7 (-0.3 to +6.0) | 85.2% | 87.8% | +2.6 (-0.4 to +5.8) |
| gyro biased, after | 86.5% | 87.9% | +1.4 (-1.4 to +4.2) | 88.6% | 89.3% | +0.7 (-2.1 to +3.5) |
| star tracker knocked by 2 deg, during | 82.3% | 86.2% | **+3.9 (+1.0 to +7.2)** | 84.1% | 88.1% | **+4.0 (+1.1 to +7.3)** |
| star tracker knocked by 2 deg, after | 86.3% | 87.9% | +1.6 (-0.6 to +4.0) | 89.8% | 91.4% | +1.6 (-0.6 to +4.1) |
| star tracker knocked by 5 deg, during | 81.3% | 86.3% | **+5.0 (+1.7 to +8.6)** ★ | 82.3% | 87.2% | **+4.8 (+1.6 to +8.5)** |
| star tracker knocked by 5 deg, after | 87.3% | 88.0% | +0.8 (-2.3 to +3.8) | 88.0% | 88.6% | +0.6 (-2.5 to +3.9) |
| one magnetometer lies, during | 82.9% | 86.1% | **+3.2 (+0.4 to +6.4)** | 84.8% | 87.9% | **+3.1 (+0.4 to +6.3)** |
| one magnetometer lies, after | 85.9% | 87.9% | **+2.0 (+0.3 to +4.1)** | 88.0% | 90.0% | **+2.0 (+0.2 to +4.2)** |
| random faults | 65.1% | 74.8% | **+9.7 (+5.5 to +14.3)** ★ | 66.2% | 75.5% | **+9.4 (+5.3 to +14.0)** ★ |

<!-- end -->

</details>

<details>
<summary>Answer off by over 1°</summary>

<!-- table: same Answer off by over 1° -->

| Window | Filter | One AKD1500 | Change | Filter | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- | --- |
| everything | 10.4% | 7.0% | **-3.4 (-6.0 to -1.2)** ★ | 10.5% | 7.3% | **-3.2 (-5.7 to -1.1)** ★ |
| no star tracker | 27.7% | 19.5% | **-8.2 (-12.6 to -3.8)** ★ | 27.7% | 19.1% | **-8.6 (-13.0 to -4.1)** ★ |
| no gyro | 9.5% | 10.8% | +1.4 (-1.4 to +4.2) | 10.2% | 11.5% | +1.3 (-1.4 to +4.1) |
| no Sun sensors | 0.1% | 0.0% | -0.1 (-0.3 to +0.0) | 0.4% | 0.3% | -0.1 (-0.3 to +0.0) |
| no magnetometers | 0.9% | 0.9% | +0.0 (+0.0 to +0.0) | 2.3% | 2.4% | +0.0 (-0.0 to +0.1) |
| one magnetometer | 12.0% | 10.0% | **-1.9 (-3.8 to -0.2)** | 12.0% | 10.4% | **-1.6 (-3.1 to -0.4)** |
| gyro and star tracker only | 1.8% | 1.8% | -0.1 (-0.3 to +0.0) | 3.3% | 3.2% | -0.1 (-0.4 to +0.1) |
| star tracker only | 3.5% | 4.1% | +0.6 (-0.3 to +1.6) | 3.0% | 3.6% | +0.5 (-0.6 to +1.9) |
| no gyro, no star tracker | 24.0% | 25.2% | +1.3 (-3.1 to +5.8) | 24.0% | 25.3% | +1.4 (-3.1 to +5.9) |
| star tracker 5 deg out of line | 47.9% | 50.4% | +2.5 (-2.9 to +7.9) | 49.7% | 52.3% | +2.6 (-2.6 to +7.9) |
| all but the gyro silent, during | 12.6% | 9.3% | -3.2 (-6.8 to +0.2) | 13.4% | 11.1% | -2.3 (-5.8 to +0.9) |
| all but the gyro silent, after | 7.2% | 6.2% | -1.0 (-3.7 to +1.5) | 7.2% | 6.8% | -0.4 (-2.9 to +2.0) |
| gyro silent, during | 11.6% | 7.5% | **-4.1 (-7.3 to -1.3)** ★ | 12.2% | 8.5% | **-3.7 (-6.7 to -1.0)** |
| gyro silent, after | 7.7% | 5.5% | **-2.2 (-4.7 to -0.3)** | 7.8% | 5.8% | **-1.9 (-4.1 to -0.1)** |
| gyro and star tracker silent, during | 12.3% | 8.2% | **-4.1 (-7.3 to -1.3)** ★ | 13.3% | 9.4% | **-3.8 (-6.9 to -1.0)** |
| gyro and star tracker silent, after | 7.7% | 5.9% | -1.8 (-4.4 to +0.3) | 7.7% | 5.4% | **-2.3 (-4.6 to -0.4)** |
| everything silent, during | 18.7% | 16.2% | -2.5 (-5.6 to +0.3) | 19.7% | 18.0% | -1.7 (-4.4 to +0.8) |
| everything silent, after | 7.8% | 6.2% | -1.6 (-4.1 to +0.6) | 7.8% | 6.6% | -1.2 (-3.5 to +0.9) |
| gyro frozen, during | 12.3% | 11.5% | -0.8 (-3.8 to +2.0) | 12.9% | 12.8% | -0.1 (-2.9 to +2.7) |
| gyro frozen, after | 7.2% | 10.8% | +3.6 (+0.3 to +7.3) ▼ | 7.3% | 12.1% | +4.8 (+1.1 to +9.1) ▼ |
| gyro biased, during | 11.6% | 7.9% | **-3.7 (-6.5 to -1.2)** | 12.3% | 9.5% | **-2.8 (-5.6 to -0.2)** |
| gyro biased, after | 6.9% | 6.5% | -0.3 (-2.9 to +2.1) | 7.3% | 7.6% | +0.3 (-1.5 to +1.9) |
| star tracker knocked by 2 deg, during | 20.0% | 8.3% | **-11.7 (-16.7 to -7.3)** ★ | 21.3% | 10.1% | **-11.2 (-15.9 to -7.0)** ★ |
| star tracker knocked by 2 deg, after | 15.1% | 7.8% | **-7.3 (-12.8 to -2.2)** | 16.8% | 10.0% | **-6.8 (-12.3 to -1.6)** |
| star tracker knocked by 5 deg, during | 14.6% | 9.1% | **-5.5 (-8.9 to -2.4)** ★ | 15.0% | 9.9% | **-5.1 (-8.3 to -2.2)** ★ |
| star tracker knocked by 5 deg, after | 9.8% | 9.2% | -0.6 (-4.1 to +2.9) | 9.1% | 8.5% | -0.6 (-4.0 to +2.9) |
| one magnetometer lies, during | 11.3% | 7.1% | **-4.1 (-7.3 to -1.3)** ★ | 11.6% | 7.9% | **-3.7 (-6.7 to -1.1)** ★ |
| one magnetometer lies, after | 7.9% | 5.3% | **-2.6 (-5.1 to -0.6)** | 7.2% | 5.5% | -1.8 (-4.1 to +0.1) |
| random faults | 10.9% | 8.4% | -2.5 (-6.0 to +0.7) | 10.9% | 9.0% | -1.9 (-5.3 to +1.3) |

<!-- end -->

</details>

<details>
<summary>Answer off by over 2°</summary>

<!-- table: same Answer off by over 2° -->

| Window | Filter | One AKD1500 | Change | Filter | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- | --- |
| everything | 8.3% | 4.2% | **-4.2 (-7.0 to -1.7)** ★ | 8.4% | 5.0% | **-3.4 (-6.0 to -1.2)** ★ |
| no star tracker | 19.1% | 11.0% | **-8.0 (-12.7 to -3.4)** ★ | 19.1% | 12.1% | **-7.0 (-11.4 to -2.6)** ★ |
| no gyro | 4.9% | 5.3% | +0.4 (-2.6 to +3.4) | 5.7% | 5.5% | -0.2 (-3.1 to +2.7) |
| no Sun sensors | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.2% | 0.2% | +0.0 (+0.0 to +0.0) |
| no magnetometers | 0.6% | 0.8% | +0.1 (+0.0 to +0.4) | 1.4% | 1.4% | -0.0 (-0.0 to +0.0) |
| one magnetometer | 8.3% | 5.2% | **-3.1 (-5.6 to -0.9)** | 8.5% | 5.6% | **-2.9 (-5.2 to -1.0)** ★ |
| gyro and star tracker only | 0.7% | 1.0% | +0.3 (+0.0 to +0.9) | 1.6% | 1.8% | +0.2 (-0.1 to +0.6) |
| star tracker only | 2.3% | 2.8% | +0.5 (+0.0 to +1.3) ▼ | 1.8% | 2.6% | +0.8 (-0.1 to +1.9) |
| no gyro, no star tracker | 14.6% | 14.3% | -0.3 (-4.8 to +4.3) | 14.6% | 13.9% | -0.7 (-5.2 to +3.9) |
| star tracker 5 deg out of line | 38.1% | 42.9% | +4.8 (-0.7 to +10.5) | 40.1% | 47.2% | +7.1 (+1.2 to +13.1) ▼ |
| all but the gyro silent, during | 10.5% | 5.3% | **-5.2 (-9.1 to -1.5)** | 11.2% | 6.9% | **-4.3 (-8.3 to -0.8)** |
| all but the gyro silent, after | 6.0% | 3.1% | **-2.9 (-5.5 to -0.8)** ★ | 6.0% | 3.3% | **-2.7 (-5.3 to -0.6)** |
| gyro silent, during | 9.6% | 4.9% | **-4.8 (-8.0 to -1.9)** ★ | 9.9% | 5.9% | **-4.0 (-7.0 to -1.3)** ★ |
| gyro silent, after | 6.1% | 3.3% | **-2.8 (-5.4 to -0.7)** | 5.8% | 3.6% | **-2.3 (-4.7 to -0.4)** |
| gyro and star tracker silent, during | 10.2% | 5.4% | **-4.8 (-8.1 to -1.8)** ★ | 10.9% | 6.6% | **-4.2 (-7.5 to -1.4)** ★ |
| gyro and star tracker silent, after | 6.1% | 3.7% | **-2.4 (-5.1 to -0.2)** | 6.1% | 3.6% | **-2.6 (-5.1 to -0.6)** |
| everything silent, during | 13.3% | 8.9% | **-4.4 (-8.1 to -1.1)** | 14.1% | 10.1% | **-3.9 (-7.7 to -0.6)** |
| everything silent, after | 6.1% | 3.4% | **-2.7 (-5.2 to -0.6)** ★ | 6.1% | 3.6% | **-2.5 (-5.0 to -0.5)** |
| gyro frozen, during | 9.6% | 7.4% | -2.2 (-5.6 to +0.9) | 9.9% | 8.1% | -1.7 (-4.8 to +1.1) |
| gyro frozen, after | 5.8% | 5.9% | +0.1 (-2.5 to +2.8) | 5.9% | 6.7% | +0.8 (-1.8 to +3.8) |
| gyro biased, during | 9.3% | 4.9% | **-4.4 (-7.5 to -1.7)** ★ | 10.1% | 6.2% | **-3.9 (-6.7 to -1.5)** ★ |
| gyro biased, after | 6.0% | 3.8% | **-2.2 (-4.9 to -0.1)** | 6.2% | 5.2% | -1.0 (-3.5 to +1.0) |
| star tracker knocked by 2 deg, during | 13.9% | 5.6% | **-8.4 (-12.5 to -4.6)** ★ | 14.8% | 7.7% | **-7.1 (-11.1 to -3.3)** ★ |
| star tracker knocked by 2 deg, after | 8.4% | 4.6% | **-3.7 (-7.4 to -0.2)** | 8.4% | 5.1% | -3.2 (-6.8 to +0.3) |
| star tracker knocked by 5 deg, during | 12.5% | 6.5% | **-6.1 (-9.8 to -2.7)** ★ | 12.9% | 7.7% | **-5.1 (-8.6 to -2.0)** ★ |
| star tracker knocked by 5 deg, after | 8.0% | 6.2% | -1.8 (-5.5 to +2.0) | 7.3% | 6.4% | -0.9 (-4.4 to +2.6) |
| one magnetometer lies, during | 9.2% | 4.3% | **-4.8 (-8.1 to -1.9)** ★ | 9.4% | 5.8% | **-3.6 (-6.7 to -0.9)** |
| one magnetometer lies, after | 6.2% | 3.2% | **-3.0 (-5.9 to -0.7)** | 5.9% | 3.6% | **-2.3 (-4.8 to -0.3)** |
| random faults | 8.2% | 5.1% | **-3.1 (-6.4 to -0.2)** | 8.1% | 4.9% | **-3.3 (-6.5 to -0.3)** |

<!-- end -->

</details>

<details>
<summary>Answer off by over 5°</summary>

<!-- table: same Answer off by over 5° -->

| Window | Filter | One AKD1500 | Change | Filter | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- | --- |
| everything | 5.3% | 2.0% | **-3.3 (-6.2 to -0.7)** | 5.3% | 2.2% | **-3.1 (-6.0 to -0.5)** |
| no star tracker | 11.4% | 5.9% | **-5.5 (-9.6 to -1.5)** | 11.4% | 5.7% | **-5.7 (-9.8 to -1.7)** |
| no gyro | 1.8% | 2.2% | +0.4 (-2.1 to +3.3) | 2.0% | 2.5% | +0.5 (-2.2 to +3.5) |
| no Sun sensors | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) |
| no magnetometers | 0.0% | 0.1% | +0.1 (+0.0 to +0.3) | 0.1% | 0.1% | -0.0 (-0.0 to +0.0) |
| one magnetometer | 4.5% | 2.3% | -2.2 (-5.0 to +0.4) | 4.5% | 2.4% | -2.2 (-4.9 to +0.4) |
| gyro and star tracker only | 0.0% | 0.1% | +0.1 (+0.0 to +0.3) | 0.1% | 0.1% | -0.0 (-0.0 to +0.0) |
| star tracker only | 1.0% | 1.3% | +0.3 (-0.1 to +1.0) | 0.9% | 1.3% | +0.4 (-0.3 to +1.3) |
| no gyro, no star tracker | 6.8% | 6.9% | +0.1 (-3.8 to +3.9) | 6.8% | 7.0% | +0.1 (-3.8 to +4.2) |
| star tracker 5 deg out of line | 12.8% | 10.1% | -2.7 (-6.9 to +1.4) | 13.2% | 9.8% | -3.4 (-7.6 to +0.7) |
| all but the gyro silent, during | 6.8% | 2.8% | -4.1 (-8.2 to +0.0) | 6.9% | 2.8% | **-4.2 (-8.3 to -0.1)** |
| all but the gyro silent, after | 4.0% | 1.9% | **-2.1 (-4.4 to -0.3)** ★ | 4.0% | 1.8% | **-2.2 (-4.7 to -0.2)** |
| gyro silent, during | 4.9% | 2.3% | -2.6 (-5.8 to +0.5) | 5.0% | 2.4% | -2.6 (-5.8 to +0.5) |
| gyro silent, after | 3.2% | 1.8% | -1.3 (-3.8 to +0.8) | 3.2% | 1.7% | -1.5 (-4.0 to +0.7) |
| gyro and star tracker silent, during | 4.9% | 2.4% | -2.6 (-5.8 to +0.5) | 4.9% | 2.4% | -2.5 (-5.8 to +0.5) |
| gyro and star tracker silent, after | 3.2% | 2.1% | -1.0 (-3.5 to +1.2) | 3.2% | 1.7% | -1.5 (-4.0 to +0.7) |
| everything silent, during | 7.8% | 4.2% | -3.6 (-7.7 to +0.1) | 7.9% | 4.3% | -3.6 (-7.8 to +0.0) |
| everything silent, after | 3.6% | 1.8% | -1.8 (-4.4 to +0.5) | 3.6% | 1.7% | -1.9 (-4.7 to +0.4) |
| gyro frozen, during | 5.5% | 3.3% | -2.2 (-4.8 to +0.1) | 5.6% | 3.6% | -1.9 (-4.6 to +0.4) |
| gyro frozen, after | 3.1% | 3.6% | +0.5 (-0.8 to +2.1) | 3.1% | 3.1% | +0.1 (-1.6 to +1.7) |
| gyro biased, during | 5.0% | 2.3% | -2.7 (-6.0 to +0.4) | 5.0% | 2.5% | -2.5 (-5.7 to +0.4) |
| gyro biased, after | 3.0% | 1.6% | -1.4 (-4.2 to +1.4) | 3.0% | 2.4% | -0.7 (-3.5 to +2.1) |
| star tracker knocked by 2 deg, during | 5.7% | 2.2% | **-3.5 (-6.9 to -0.7)** | 5.9% | 2.3% | **-3.5 (-6.9 to -0.7)** |
| star tracker knocked by 2 deg, after | 3.2% | 1.7% | -1.6 (-4.0 to +0.6) | 3.2% | 1.7% | -1.6 (-4.1 to +0.7) |
| star tracker knocked by 5 deg, during | 7.8% | 2.8% | **-4.9 (-8.5 to -1.6)** ★ | 7.8% | 3.0% | **-4.8 (-8.4 to -1.5)** |
| star tracker knocked by 5 deg, after | 3.7% | 2.9% | -0.8 (-3.8 to +2.3) | 3.7% | 3.1% | -0.6 (-3.9 to +2.5) |
| one magnetometer lies, during | 5.5% | 2.3% | **-3.2 (-6.4 to -0.4)** | 5.5% | 2.3% | **-3.1 (-6.3 to -0.4)** |
| one magnetometer lies, after | 3.7% | 1.7% | **-2.0 (-4.1 to -0.3)** | 3.7% | 1.7% | **-2.0 (-4.2 to -0.2)** |
| random faults | 5.0% | 1.5% | **-3.5 (-7.0 to -0.4)** | 4.9% | 1.5% | **-3.4 (-6.9 to -0.3)** |

<!-- end -->

</details>

<details>
<summary>Answer off by over 10°</summary>

<!-- table: same Answer off by over 10° -->

| Window | Filter | One AKD1500 | Change | Filter | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- | --- |
| everything | 3.0% | 1.6% | -1.4 (-4.2 to +1.4) | 3.0% | 1.5% | -1.5 (-4.4 to +1.2) |
| no star tracker | 7.0% | 2.1% | **-4.8 (-8.9 to -1.1)** | 7.0% | 2.0% | **-5.0 (-9.0 to -1.3)** |
| no gyro | 0.4% | 1.4% | +1.0 (-0.3 to +2.9) | 0.4% | 1.4% | +1.0 (-0.3 to +3.0) |
| no Sun sensors | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) |
| no magnetometers | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) |
| one magnetometer | 3.1% | 0.4% | **-2.7 (-5.2 to -0.6)** ★ | 3.1% | 0.0% | **-3.1 (-5.9 to -0.7)** ★ |
| gyro and star tracker only | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) |
| star tracker only | 0.1% | 0.4% | +0.3 (+0.0 to +0.9) | 0.1% | 0.5% | +0.4 (-0.1 to +1.0) |
| no gyro, no star tracker | 2.8% | 1.9% | -0.8 (-3.7 to +1.9) | 2.8% | 1.9% | -0.8 (-3.7 to +1.9) |
| star tracker 5 deg out of line | 3.0% | 1.6% | -1.3 (-4.2 to +1.4) | 3.0% | 1.5% | -1.5 (-4.3 to +1.2) |
| all but the gyro silent, during | 3.5% | 2.0% | -1.5 (-4.9 to +1.7) | 3.5% | 1.4% | -2.1 (-4.9 to +0.7) |
| all but the gyro silent, after | 1.9% | 1.4% | -0.5 (-3.3 to +2.3) | 1.9% | 1.4% | -0.5 (-3.3 to +2.3) |
| gyro silent, during | 2.7% | 1.6% | -1.0 (-4.3 to +2.0) | 2.7% | 0.9% | -1.8 (-4.7 to +0.8) |
| gyro silent, after | 1.3% | 1.3% | +0.0 (-2.1 to +2.4) | 1.3% | 0.5% | -0.8 (-2.4 to +0.9) |
| gyro and star tracker silent, during | 2.7% | 1.6% | -1.0 (-4.3 to +2.0) | 2.7% | 0.9% | -1.8 (-4.7 to +0.8) |
| gyro and star tracker silent, after | 1.3% | 1.3% | +0.0 (-2.1 to +2.4) | 1.3% | 0.5% | -0.8 (-2.4 to +0.9) |
| everything silent, during | 3.9% | 2.5% | -1.4 (-4.9 to +1.8) | 3.9% | 1.9% | -2.0 (-4.9 to +0.8) |
| everything silent, after | 1.9% | 1.4% | -0.6 (-3.4 to +2.3) | 1.9% | 0.9% | -1.0 (-3.5 to +1.4) |
| gyro frozen, during | 2.0% | 1.7% | -0.2 (-2.9 to +2.4) | 2.0% | 1.5% | -0.5 (-3.1 to +2.1) |
| gyro frozen, after | 2.1% | 1.2% | -0.9 (-3.2 to +1.4) | 2.1% | 0.8% | -1.3 (-3.9 to +1.2) |
| gyro biased, during | 2.6% | 1.6% | -0.9 (-4.0 to +2.1) | 2.6% | 0.8% | -1.7 (-4.5 to +0.7) |
| gyro biased, after | 1.4% | 1.3% | -0.1 (-2.1 to +1.9) | 1.4% | 0.4% | -1.0 (-3.0 to +0.6) |
| star tracker knocked by 2 deg, during | 3.1% | 1.6% | -1.4 (-4.9 to +1.6) | 3.1% | 1.5% | -1.6 (-4.9 to +1.5) |
| star tracker knocked by 2 deg, after | 2.3% | 1.4% | -1.0 (-3.5 to +1.4) | 2.3% | 1.0% | -1.3 (-3.9 to +1.1) |
| star tracker knocked by 5 deg, during | 3.1% | 1.6% | -1.4 (-4.9 to +1.6) | 3.1% | 1.5% | -1.6 (-4.9 to +1.5) |
| star tracker knocked by 5 deg, after | 2.3% | 1.4% | -1.0 (-3.5 to +1.4) | 2.3% | 1.0% | -1.3 (-3.9 to +1.1) |
| one magnetometer lies, during | 2.9% | 1.6% | -1.3 (-4.8 to +1.9) | 2.9% | 1.6% | -1.4 (-4.8 to +1.8) |
| one magnetometer lies, after | 2.3% | 1.4% | -1.0 (-3.5 to +1.4) | 2.3% | 1.3% | -1.1 (-3.6 to +1.3) |
| random faults | 3.7% | 0.3% | **-3.4 (-6.6 to -0.9)** | 3.7% | 0.1% | **-3.6 (-6.7 to -1.1)** |

<!-- end -->

</details>

<details>
<summary>Answer off by over 20°</summary>

<!-- table: same Answer off by over 20° -->

| Window | Filter | One AKD1500 | Change | Filter | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- | --- |
| everything | 0.3% | 0.0% | -0.3 (-0.7 to +0.0) | 0.3% | 0.0% | -0.3 (-0.7 to +0.0) |
| no star tracker | 1.3% | 0.2% | -1.1 (-2.9 to +0.1) | 1.3% | 0.2% | -1.1 (-2.9 to +0.1) |
| no gyro | 0.0% | 0.0% | -0.0 (-0.0 to +0.0) | 0.0% | 0.0% | -0.0 (-0.0 to +0.0) |
| no Sun sensors | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) |
| no magnetometers | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) |
| one magnetometer | 0.3% | 0.0% | -0.3 (-0.7 to +0.0) | 0.3% | 0.0% | -0.3 (-0.7 to +0.0) |
| gyro and star tracker only | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) |
| star tracker only | 0.0% | 0.2% | +0.2 (+0.0 to +0.5) | 0.0% | 0.2% | +0.2 (+0.0 to +0.4) |
| no gyro, no star tracker | 0.9% | 0.3% | -0.6 (-2.2 to +0.4) | 0.9% | 0.3% | -0.6 (-2.2 to +0.4) |
| star tracker 5 deg out of line | 0.3% | 0.0% | -0.3 (-0.7 to +0.0) | 0.3% | 0.0% | -0.3 (-0.7 to +0.0) |
| all but the gyro silent, during | 1.1% | 0.0% | -1.1 (-2.8 to +0.0) | 1.1% | 0.0% | -1.1 (-2.8 to +0.0) |
| all but the gyro silent, after | 0.1% | 0.0% | -0.1 (-0.3 to +0.0) | 0.1% | 0.0% | -0.1 (-0.3 to +0.0) |
| gyro silent, during | 0.3% | 0.0% | -0.3 (-1.0 to +0.0) | 0.3% | 0.0% | -0.3 (-1.0 to +0.0) |
| gyro silent, after | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) |
| gyro and star tracker silent, during | 0.3% | 0.0% | -0.3 (-1.0 to +0.0) | 0.3% | 0.0% | -0.3 (-1.0 to +0.0) |
| gyro and star tracker silent, after | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) |
| everything silent, during | 1.1% | 0.0% | -1.1 (-2.9 to +0.0) | 1.1% | 0.0% | -1.1 (-2.9 to +0.0) |
| everything silent, after | 0.2% | 0.0% | -0.2 (-0.7 to +0.0) | 0.2% | 0.0% | -0.2 (-0.7 to +0.0) |
| gyro frozen, during | 0.4% | 0.0% | -0.4 (-1.3 to +0.0) | 0.4% | 0.0% | -0.4 (-1.3 to +0.0) |
| gyro frozen, after | 0.0% | 0.0% | +0.0 (+0.0 to +0.1) | 0.0% | 0.0% | +0.0 (+0.0 to +0.1) |
| gyro biased, during | 0.4% | 0.0% | -0.4 (-1.3 to +0.0) | 0.4% | 0.0% | -0.4 (-1.3 to +0.0) |
| gyro biased, after | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) |
| star tracker knocked by 2 deg, during | 0.2% | 0.0% | -0.2 (-0.5 to +0.0) | 0.2% | 0.0% | -0.2 (-0.5 to +0.0) |
| star tracker knocked by 2 deg, after | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) |
| star tracker knocked by 5 deg, during | 0.2% | 0.0% | -0.2 (-0.5 to +0.0) | 0.2% | 0.0% | -0.2 (-0.5 to +0.0) |
| star tracker knocked by 5 deg, after | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) |
| one magnetometer lies, during | 0.2% | 0.0% | -0.2 (-0.5 to +0.0) | 0.2% | 0.0% | -0.2 (-0.5 to +0.0) |
| one magnetometer lies, after | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) |
| random faults | 0.9% | 0.0% | **-0.9 (-2.5 to -0.0)** | 0.9% | 0.0% | **-0.9 (-2.5 to -0.0)** |

<!-- end -->

</details>

<details>
<summary>Sure but wrong</summary>

<!-- table: same Sure but wrong -->

| Window | Filter | One AKD1500 | Change | Filter | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- | --- |
| everything | 0.0% | 0.4% | +0.4 (+0.0 to +0.9) | 0.0% | 0.2% | +0.2 (+0.0 to +0.5) |
| no star tracker | 0.5% | 1.0% | +0.6 (+0.0 to +1.3) ▼ | 0.5% | 0.7% | +0.2 (-0.3 to +0.9) |
| no gyro | 0.7% | 0.4% | -0.3 (-1.3 to +0.4) | 0.7% | 0.2% | -0.5 (-1.6 to +0.2) |
| no Sun sensors | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) |
| no magnetometers | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) |
| one magnetometer | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | 0.0% | +0.0 (+0.0 to +0.1) |
| gyro and star tracker only | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) |
| star tracker only | 0.2% | 0.8% | +0.6 (+0.0 to +1.4) | 0.1% | 0.8% | +0.6 (+0.0 to +1.5) |
| no gyro, no star tracker | 1.2% | 0.3% | -0.9 (-2.6 to +0.3) | 1.2% | 0.3% | -0.9 (-2.6 to +0.3) |
| star tracker 5 deg out of line | 24.5% | 35.8% | +11.4 (+5.9 to +17.4) ▼ ★ | 26.3% | 38.7% | +12.5 (+7.0 to +18.4) ▼ ★ |
| all but the gyro silent, during | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) |
| all but the gyro silent, after | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) |
| gyro silent, during | 0.1% | 0.2% | +0.1 (-0.1 to +0.5) | 0.0% | 0.1% | +0.1 (-0.1 to +0.3) |
| gyro silent, after | 0.0% | 0.0% | +0.0 (+0.0 to +0.1) | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) |
| gyro and star tracker silent, during | 0.6% | 0.8% | +0.2 (+0.0 to +0.5) ▼ | 0.6% | 0.7% | +0.1 (+0.0 to +0.4) |
| gyro and star tracker silent, after | 0.0% | 0.0% | +0.0 (+0.0 to +0.1) | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) |
| everything silent, during | 1.9% | 1.9% | -0.1 (-1.3 to +0.9) | 2.0% | 1.4% | -0.5 (-1.5 to +0.0) |
| everything silent, after | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) |
| gyro frozen, during | 0.1% | 1.1% | +1.1 (+0.2 to +2.4) ▼ | 0.0% | 1.2% | +1.2 (+0.3 to +2.5) ▼ ★ |
| gyro frozen, after | 0.0% | 2.1% | +2.1 (+0.1 to +4.6) ▼ | 0.0% | 2.6% | +2.6 (+0.6 to +5.1) ▼ |
| gyro biased, during | 0.7% | 0.1% | -0.6 (-1.7 to +0.1) | 1.1% | 0.1% | -1.0 (-2.4 to +0.1) |
| gyro biased, after | 0.0% | 0.2% | +0.2 (+0.0 to +0.7) | 0.2% | 0.3% | +0.1 (+0.0 to +0.3) |
| star tracker knocked by 2 deg, during | 8.5% | 1.3% | **-7.2 (-11.3 to -3.5)** ★ | 9.4% | 1.2% | **-8.2 (-12.5 to -4.4)** ★ |
| star tracker knocked by 2 deg, after | 7.4% | 2.0% | **-5.3 (-10.3 to -0.5)** | 8.1% | 2.1% | **-6.1 (-11.5 to -1.1)** |
| star tracker knocked by 5 deg, during | 3.4% | 1.4% | **-2.0 (-4.2 to -0.2)** | 3.0% | 1.1% | **-1.9 (-4.0 to -0.2)** |
| star tracker knocked by 5 deg, after | 2.1% | 2.1% | +0.0 (-3.5 to +3.5) | 1.4% | 1.3% | -0.1 (-2.8 to +2.7) |
| one magnetometer lies, during | 0.0% | 0.0% | +0.0 (+0.0 to +0.1) | 0.0% | 0.1% | +0.1 (+0.0 to +0.2) |
| one magnetometer lies, after | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) |
| random faults | 2.1% | 0.3% | **-1.8 (-3.3 to -0.5)** ★ | 2.1% | 0.2% | **-1.8 (-3.3 to -0.6)** ★ |

<!-- end -->

</details>

<details>
<summary>Sure but wrong by over 5°</summary>

<!-- table: same Sure but wrong by over 5° -->

| Window | Filter | One AKD1500 | Change | Filter | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- | --- |
| everything | 0.0% | 0.2% | +0.2 (+0.0 to +0.7) | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) |
| no star tracker | 0.0% | 0.4% | +0.4 (+0.0 to +1.1) | 0.0% | 0.2% | +0.2 (+0.0 to +0.6) |
| no gyro | 0.5% | 0.1% | -0.4 (-1.5 to +0.1) | 0.5% | 0.0% | -0.5 (-1.5 to +0.0) |
| no Sun sensors | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) |
| no magnetometers | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) |
| one magnetometer | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) |
| gyro and star tracker only | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) |
| star tracker only | 0.2% | 0.5% | +0.3 (+0.0 to +0.9) | 0.1% | 0.5% | +0.4 (+0.0 to +1.0) |
| no gyro, no star tracker | 1.1% | 0.1% | -1.0 (-2.8 to +0.2) | 1.1% | 0.1% | -1.0 (-2.8 to +0.2) |
| star tracker 5 deg out of line | 7.4% | 7.6% | +0.2 (-2.6 to +2.9) | 7.5% | 6.8% | -0.7 (-3.7 to +2.1) |
| all but the gyro silent, during | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) |
| all but the gyro silent, after | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) |
| gyro silent, during | 0.0% | 0.1% | +0.1 (+0.0 to +0.4) | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) |
| gyro silent, after | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) |
| gyro and star tracker silent, during | 0.0% | 0.1% | +0.1 (+0.0 to +0.4) | 0.0% | 0.0% | +0.0 (+0.0 to +0.1) |
| gyro and star tracker silent, after | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) |
| everything silent, during | 1.1% | 1.0% | -0.0 (-0.7 to +0.7) | 1.1% | 0.8% | -0.2 (-0.7 to +0.0) |
| everything silent, after | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) |
| gyro frozen, during | 0.0% | 0.3% | +0.3 (+0.0 to +0.7) | 0.0% | 0.2% | +0.2 (+0.0 to +0.6) |
| gyro frozen, after | 0.0% | 0.7% | +0.7 (+0.0 to +2.1) | 0.0% | 0.2% | +0.2 (+0.0 to +0.8) |
| gyro biased, during | 0.0% | 0.0% | +0.0 (+0.0 to +0.1) | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) |
| gyro biased, after | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | 0.2% | +0.2 (+0.0 to +0.5) |
| star tracker knocked by 2 deg, during | 0.0% | 0.2% | +0.2 (+0.0 to +0.7) | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) |
| star tracker knocked by 2 deg, after | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) |
| star tracker knocked by 5 deg, during | 2.0% | 0.9% | -1.2 (-3.1 to +0.3) | 2.0% | 0.6% | **-1.4 (-3.2 to -0.0)** |
| star tracker knocked by 5 deg, after | 0.5% | 1.2% | +0.8 (-0.9 to +3.0) | 0.5% | 1.3% | +0.9 (-0.9 to +3.2) |
| one magnetometer lies, during | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) |
| one magnetometer lies, after | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) | 0.0% | 0.0% | +0.0 (+0.0 to +0.0) |
| random faults | 0.7% | 0.0% | **-0.7 (-1.9 to -0.0)** | 0.6% | 0.0% | -0.6 (-1.8 to +0.0) |

<!-- end -->

</details>

<details>
<summary>True error inside its own 3-sigma limit</summary>

<!-- table: same True error inside its own 3-sigma limit -->

| Window | Filter | One AKD1500 | Change | Filter | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- | --- |
| everything | 99.9% | 98.8% | -1.2 (-2.1 to -0.4) ▼ ★ | 99.3% | 99.1% | -0.2 (-1.0 to +0.7) |
| no star tracker | 99.3% | 98.5% | -0.9 (-1.9 to -0.0) ▼ | 99.3% | 99.0% | -0.4 (-1.3 to +0.4) |
| no gyro | 99.1% | 99.4% | +0.3 (-0.5 to +1.5) | 99.1% | 99.7% | +0.6 (-0.2 to +1.9) |
| no Sun sensors | 99.8% | 99.1% | -0.7 (-1.8 to -0.0) ▼ | 99.1% | 99.0% | -0.1 (-0.4 to +0.1) |
| no magnetometers | 99.9% | 99.5% | -0.3 (-0.8 to +0.0) | 99.1% | 98.4% | -0.7 (-2.2 to +0.3) |
| one magnetometer | 100.0% | 99.3% | -0.6 (-1.3 to -0.2) ▼ ★ | 99.5% | 99.3% | -0.2 (-0.7 to +0.5) |
| gyro and star tracker only | 99.8% | 99.7% | -0.0 (-0.5 to +0.3) | 99.1% | 98.7% | -0.4 (-2.0 to +0.6) |
| star tracker only | 99.4% | 98.6% | -0.8 (-2.3 to +0.2) | 99.7% | 98.7% | -0.9 (-2.2 to +0.1) |
| no gyro, no star tracker | 98.1% | 99.5% | +1.4 (-0.5 to +4.1) | 98.1% | 99.6% | +1.5 (-0.4 to +4.2) |
| star tracker 5 deg out of line | 72.5% | 59.7% | -12.8 (-19.4 to -6.8) ▼ ★ | 70.8% | 57.0% | -13.8 (-20.3 to -7.8) ▼ ★ |
| all but the gyro silent, during | 100.0% | 99.9% | -0.1 (-0.2 to +0.0) | 99.9% | 99.5% | -0.4 (-1.3 to +0.2) |
| all but the gyro silent, after | 99.8% | 98.7% | -1.1 (-2.6 to +0.0) | 99.7% | 99.1% | -0.6 (-1.6 to -0.0) ▼ |
| gyro silent, during | 99.6% | 99.5% | -0.1 (-0.7 to +0.5) | 99.6% | 99.8% | +0.2 (-0.4 to +1.0) |
| gyro silent, after | 99.8% | 99.4% | -0.3 (-1.1 to +0.2) | 99.9% | 99.1% | -0.8 (-1.8 to -0.1) ▼ |
| gyro and star tracker silent, during | 99.0% | 98.5% | -0.5 (-1.2 to +0.2) | 99.0% | 98.7% | -0.3 (-0.9 to +0.3) |
| gyro and star tracker silent, after | 99.8% | 99.5% | -0.4 (-1.0 to +0.0) | 99.8% | 99.1% | -0.7 (-1.6 to -0.1) ▼ |
| everything silent, during | 97.7% | 97.5% | -0.2 (-1.3 to +1.2) | 97.7% | 98.3% | +0.7 (-0.0 to +1.8) |
| everything silent, after | 99.8% | 99.4% | -0.3 (-1.1 to +0.1) | 99.8% | 99.2% | -0.6 (-1.5 to +0.0) |
| gyro frozen, during | 98.9% | 96.7% | -2.2 (-5.0 to +0.1) | 99.0% | 96.8% | -2.2 (-4.8 to -0.1) ▼ |
| gyro frozen, after | 99.8% | 95.9% | -3.9 (-7.2 to -1.0) ▼ ★ | 99.9% | 94.9% | -5.0 (-8.6 to -2.0) ▼ ★ |
| gyro biased, during | 99.1% | 99.8% | +0.7 (-0.1 to +2.0) | 98.4% | 99.8% | +1.4 (-0.0 to +3.1) |
| gyro biased, after | 99.8% | 99.6% | -0.2 (-0.8 to +0.2) | 99.7% | 99.0% | -0.7 (-1.4 to -0.2) ▼ |
| star tracker knocked by 2 deg, during | 90.2% | 98.4% | **+8.2 (+4.0 to +12.9)** ★ | 89.2% | 98.5% | **+9.3 (+5.1 to +14.0)** ★ |
| star tracker knocked by 2 deg, after | 91.6% | 96.6% | +5.0 (-0.5 to +10.6) | 90.7% | 96.8% | **+6.1 (+0.6 to +11.8)** |
| star tracker knocked by 5 deg, during | 96.0% | 98.2% | +2.2 (-0.0 to +4.9) | 96.4% | 98.6% | **+2.2 (+0.3 to +4.6)** |
| star tracker knocked by 5 deg, after | 97.5% | 96.6% | -1.0 (-4.9 to +3.0) | 97.9% | 97.5% | -0.4 (-3.6 to +2.7) |
| one magnetometer lies, during | 99.9% | 98.9% | -1.0 (-2.6 to +0.0) | 99.6% | 99.7% | +0.1 (-0.5 to +0.8) |
| one magnetometer lies, after | 100.0% | 98.9% | -1.0 (-2.5 to +0.0) | 98.8% | 99.0% | +0.2 (-1.7 to +2.4) |
| random faults | 95.6% | 99.4% | **+3.8 (+1.5 to +6.4)** ★ | 95.4% | 99.0% | **+3.7 (+1.4 to +6.3)** ★ |

<!-- end -->

</details>

<details>
<summary>Median error</summary>

<!-- table: same Median error -->

| Window | Filter | One AKD1500 | Change | Filter | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- | --- |
| everything | 0.048° | 0.048° | 1.01× (0.94 to 1.06) | 0.049° | 0.049° | 1.01× (0.95 to 1.07) |
| no star tracker | 0.540° | 0.488° | 0.90× (0.66 to 1.12) | 0.540° | 0.490° | 0.91× (0.65 to 1.12) |
| no gyro | 0.049° | 0.050° | 1.03× (0.99 to 1.17) | 0.049° | 0.050° | 1.03× (0.99 to 1.16) |
| no Sun sensors | 0.036° | 0.035° | 0.97× (0.94 to 1.00) | 0.037° | 0.036° | 0.97× (0.94 to 1.01) |
| no magnetometers | 0.035° | 0.035° | 0.97× (0.94 to 1.01) | 0.037° | 0.036° | 0.98× (0.94 to 1.02) |
| one magnetometer | 0.048° | 0.049° | 1.01× (0.95 to 1.07) | 0.049° | 0.050° | 1.02× (0.96 to 1.09) |
| gyro and star tracker only | 0.036° | 0.035° | **0.97× (0.94 to 1.00)** | 0.037° | 0.036° | 0.97× (0.95 to 1.01) |
| star tracker only | 0.034° | 0.034° | 1.00× (0.98 to 1.03) | 0.034° | 0.035° | 1.02× (0.99 to 1.04) |
| no gyro, no star tracker | 0.543° | 0.617° | 1.13× (0.90 to 1.37) | 0.543° | 0.615° | 1.13× (0.90 to 1.37) |
| star tracker 5 deg out of line | 1.3° | 1.6° | 1.29× (0.86 to 2.92) | 1.4° | 2.8° | 2.07× (0.94 to 3.34) |
| all but the gyro silent, during | 0.089° | 0.082° | 0.92× (0.82 to 1.05) | 0.091° | 0.087° | 0.96× (0.87 to 1.09) |
| all but the gyro silent, after | 0.051° | 0.050° | 0.98× (0.91 to 1.02) | 0.052° | 0.051° | 0.98× (0.91 to 1.02) |
| gyro silent, during | 0.050° | 0.050° | 0.98× (0.87 to 1.03) | 0.051° | 0.050° | 0.99× (0.87 to 1.05) |
| gyro silent, after | 0.049° | 0.049° | 1.01× (0.94 to 1.20) | 0.050° | 0.049° | 0.99× (0.93 to 1.08) |
| gyro and star tracker silent, during | 0.126° | 0.109° | 0.87× (0.76 to 1.03) | 0.129° | 0.109° | 0.84× (0.73 to 1.00) |
| gyro and star tracker silent, after | 0.051° | 0.050° | 0.99× (0.93 to 1.16) | 0.051° | 0.051° | 0.99× (0.92 to 1.10) |
| everything silent, during | 0.241° | 0.194° | **0.80× (0.71 to 0.93)** | 0.252° | 0.217° | **0.86× (0.75 to 0.96)** |
| everything silent, after | 0.052° | 0.051° | 0.98× (0.88 to 1.05) | 0.052° | 0.051° | 0.98× (0.88 to 1.05) |
| gyro frozen, during | 0.055° | 0.053° | 0.97× (0.82 to 1.07) | 0.055° | 0.052° | 0.95× (0.75 to 1.02) |
| gyro frozen, after | 0.050° | 0.051° | 1.02× (0.93 to 1.54) | 0.051° | 0.052° | 1.02× (0.93 to 1.44) |
| gyro biased, during | 0.050° | 0.051° | 1.01× (0.92 to 1.11) | 0.050° | 0.051° | 1.02× (0.94 to 1.12) |
| gyro biased, after | 0.050° | 0.049° | 0.98× (0.92 to 1.24) | 0.050° | 0.050° | 0.99× (0.92 to 1.17) |
| star tracker knocked by 2 deg, during | 0.101° | 0.071° | **0.70× (0.49 to 0.86)** ★ | 0.105° | 0.074° | **0.71× (0.47 to 0.90)** |
| star tracker knocked by 2 deg, after | 0.064° | 0.051° | 0.80× (0.57 to 1.01) | 0.069° | 0.053° | 0.76× (0.55 to 1.04) |
| star tracker knocked by 5 deg, during | 0.080° | 0.072° | 0.90× (0.79 to 1.02) | 0.081° | 0.074° | 0.92× (0.80 to 1.09) |
| star tracker knocked by 5 deg, after | 0.053° | 0.052° | 0.98× (0.90 to 1.37) | 0.053° | 0.052° | 0.98× (0.90 to 1.23) |
| one magnetometer lies, during | 0.048° | 0.049° | 1.02× (0.93 to 1.09) | 0.048° | 0.050° | 1.02× (0.95 to 1.13) |
| one magnetometer lies, after | 0.049° | 0.048° | 0.99× (0.92 to 1.08) | 0.051° | 0.049° | 0.96× (0.90 to 1.05) |
| random faults | 0.052° | 0.053° | 1.02× (0.94 to 1.37) | 0.054° | 0.054° | 1.01× (0.93 to 1.40) |

<!-- end -->

</details>

<details>
<summary>90% error</summary>

<!-- table: same 90% error -->

| Window | Filter | One AKD1500 | Change | Filter | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- | --- |
| everything | 1.8° | 0.807° | 0.44× (0.21 to 1.02) | 1.8° | 0.782° | 0.44× (0.21 to 1.01) |
| no star tracker | 10.1° | 4.5° | **0.44× (0.22 to 0.80)** | 10.1° | 4.3° | **0.42× (0.23 to 0.78)** |
| no gyro | 1.2° | 1.3° | 1.08× (0.74 to 1.88) | 1.3° | 1.4° | 1.08× (0.73 to 1.78) |
| no Sun sensors | 0.116° | 0.128° | 1.10× (0.86 to 1.33) | 0.163° | 0.186° | 1.14× (0.91 to 1.40) |
| no magnetometers | 0.122° | 0.132° | 1.09× (0.88 to 1.34) | 0.186° | 0.186° | 1.00× (0.88 to 1.20) |
| one magnetometer | 1.7° | 1.2° | **0.68× (0.31 to 0.97)** | 1.7° | 1.2° | **0.69× (0.33 to 0.97)** |
| gyro and star tracker only | 0.150° | 0.164° | 1.09× (0.84 to 1.37) | 0.270° | 0.290° | 1.07× (0.81 to 1.36) |
| star tracker only | 0.318° | 0.410° | 1.29× (0.89 to 2.31) | 0.248° | 0.313° | 1.26× (0.83 to 2.40) |
| no gyro, no star tracker | 5.4° | 4.9° | 0.92× (0.48 to 1.42) | 5.4° | 5.0° | 0.93× (0.47 to 1.42) |
| star tracker 5 deg out of line | 5.0° | 5.0° | 1.00× (0.97 to 1.00) | 5.0° | 5.0° | 1.00× (0.97 to 1.00) |
| all but the gyro silent, during | 3.8° | 1.0° | 0.27× (0.17 to 1.02) | 3.8° | 1.3° | 0.35× (0.20 to 1.03) |
| all but the gyro silent, after | 0.697° | 0.666° | 0.96× (0.33 to 1.45) | 0.693° | 0.663° | 0.96× (0.34 to 1.37) |
| gyro silent, during | 2.5° | 0.896° | **0.36× (0.21 to 0.95)** | 2.5° | 0.934° | **0.37× (0.22 to 0.94)** |
| gyro silent, after | 0.690° | 0.571° | 0.83× (0.29 to 1.36) | 0.677° | 0.593° | 0.88× (0.33 to 1.43) |
| gyro and star tracker silent, during | 2.7° | 0.953° | **0.35× (0.22 to 0.92)** | 2.9° | 1.1° | **0.40× (0.24 to 0.90)** |
| gyro and star tracker silent, after | 0.690° | 0.598° | 0.87× (0.31 to 1.38) | 0.679° | 0.590° | 0.87× (0.31 to 1.37) |
| everything silent, during | 4.2° | 2.0° | **0.48× (0.28 to 0.88)** | 4.3° | 2.3° | **0.53× (0.32 to 0.89)** |
| everything silent, after | 0.818° | 0.660° | 0.81× (0.33 to 1.18) | 0.824° | 0.753° | 0.91× (0.36 to 1.23) |
| gyro frozen, during | 2.4° | 1.5° | 0.64× (0.32 to 1.38) | 2.4° | 1.6° | 0.67× (0.38 to 1.37) |
| gyro frozen, after | 0.690° | 1.3° | 1.83× (0.74 to 3.38) | 0.690° | 1.5° | 2.12× (0.79 to 3.77) |
| gyro biased, during | 2.2° | 0.946° | **0.44× (0.23 to 0.98)** | 2.3° | 1.1° | 0.46× (0.26 to 1.03) |
| gyro biased, after | 0.574° | 0.645° | 1.12× (0.35 to 1.77) | 0.671° | 0.660° | 0.98× (0.47 to 1.58) |
| star tracker knocked by 2 deg, during | 2.4° | 0.967° | **0.40× (0.21 to 0.74)** ★ | 2.6° | 1.4° | **0.52× (0.24 to 0.90)** |
| star tracker knocked by 2 deg, after | 2.0° | 0.809° | **0.41× (0.24 to 0.94)** | 2.0° | 1.4° | **0.71× (0.25 to 0.96)** |
| star tracker knocked by 5 deg, during | 4.7° | 1.0° | **0.22× (0.16 to 0.69)** ★ | 4.6° | 1.3° | **0.28× (0.16 to 0.69)** ★ |
| star tracker knocked by 5 deg, after | 1.7° | 1.0° | 0.59× (0.28 to 2.59) | 0.979° | 0.874° | 0.89× (0.31 to 3.02) |
| one magnetometer lies, during | 2.2° | 0.825° | **0.37× (0.19 to 0.99)** | 2.3° | 0.889° | 0.39× (0.20 to 1.00) |
| one magnetometer lies, after | 0.701° | 0.618° | 0.88× (0.30 to 1.63) | 0.507° | 0.576° | 1.14× (0.34 to 1.49) |
| random faults | 3.1° | 1.2° | **0.40× (0.14 to 0.86)** | 3.0° | 1.4° | **0.45× (0.16 to 0.90)** |

<!-- end -->

</details>

<details>
<summary>95% error</summary>

<!-- table: same 95% error -->

| Window | Filter | One AKD1500 | Change | Filter | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- | --- |
| everything | 5.8° | 1.8° | **0.31× (0.15 to 0.77)** | 5.7° | 2.2° | **0.38× (0.18 to 0.76)** |
| no star tracker | 14.4° | 6.5° | **0.45× (0.30 to 0.86)** | 14.4° | 6.7° | **0.46× (0.31 to 0.78)** |
| no gyro | 2.2° | 2.3° | 1.08× (0.61 to 2.36) | 2.3° | 2.4° | 1.04× (0.56 to 2.27) |
| no Sun sensors | 0.218° | 0.237° | 1.09× (0.79 to 1.67) | 0.329° | 0.376° | 1.14× (0.96 to 1.36) |
| no magnetometers | 0.217° | 0.250° | 1.15× (0.90 to 1.43) | 0.569° | 0.651° | 1.14× (0.85 to 1.46) |
| one magnetometer | 5.1° | 2.3° | **0.46× (0.22 to 0.89)** | 5.0° | 2.6° | **0.51× (0.25 to 0.88)** |
| gyro and star tracker only | 0.304° | 0.346° | 1.14× (0.83 to 1.53) | 1.0° | 0.991° | 0.96× (0.80 to 1.41) |
| star tracker only | 1.3° | 1.8° | 1.43× (0.86 to 2.20) | 1.0° | 1.4° | 1.36× (0.82 to 3.15) |
| no gyro, no star tracker | 9.1° | 6.8° | 0.74× (0.49 to 1.32) | 9.1° | 6.7° | 0.74× (0.49 to 1.33) |
| star tracker 5 deg out of line | 5.7° | 5.0° | 0.89× (0.43 to 1.02) | 5.7° | 5.0° | 0.88× (0.45 to 1.07) |
| all but the gyro silent, during | 7.6° | 2.8° | 0.36× (0.16 to 1.08) | 7.5° | 3.3° | 0.44× (0.21 to 1.03) |
| all but the gyro silent, after | 4.4° | 1.3° | 0.30× (0.16 to 1.19) | 4.3° | 1.3° | 0.31× (0.17 to 1.25) |
| gyro silent, during | 5.7° | 2.2° | **0.38× (0.17 to 0.86)** | 5.5° | 2.6° | **0.48× (0.20 to 0.91)** |
| gyro silent, after | 3.4° | 1.5° | 0.45× (0.20 to 1.06) | 3.4° | 1.6° | 0.49× (0.21 to 1.08) |
| gyro and star tracker silent, during | 5.8° | 2.3° | **0.40× (0.19 to 0.88)** | 5.6° | 2.9° | **0.52× (0.23 to 0.95)** |
| gyro and star tracker silent, after | 3.4° | 1.6° | 0.48× (0.22 to 1.26) | 3.4° | 1.6° | 0.46× (0.21 to 1.06) |
| everything silent, during | 9.0° | 4.5° | 0.50× (0.27 to 1.28) | 8.8° | 4.6° | 0.52× (0.30 to 1.18) |
| everything silent, after | 4.1° | 1.3° | **0.32× (0.17 to 0.99)** | 4.1° | 1.4° | 0.34× (0.18 to 1.07) |
| gyro frozen, during | 5.9° | 3.7° | 0.63× (0.36 to 1.18) | 5.9° | 4.3° | 0.74× (0.39 to 1.20) |
| gyro frozen, after | 3.7° | 3.5° | 0.96× (0.60 to 3.58) | 3.6° | 3.5° | 0.97× (0.59 to 3.67) |
| gyro biased, during | 5.8° | 2.2° | **0.38× (0.18 to 0.88)** | 5.6° | 2.7° | **0.48× (0.24 to 0.92)** |
| gyro biased, after | 3.1° | 1.4° | 0.44× (0.23 to 1.44) | 3.1° | 2.5° | 0.79× (0.40 to 1.73) |
| star tracker knocked by 2 deg, during | 6.1° | 2.1° | **0.35× (0.17 to 0.78)** | 6.2° | 2.5° | **0.40× (0.21 to 0.80)** |
| star tracker knocked by 2 deg, after | 3.7° | 2.0° | **0.55× (0.24 to 1.00)** | 3.5° | 2.0° | 0.57× (0.30 to 1.00) |
| star tracker knocked by 5 deg, during | 6.0° | 4.1° | **0.68× (0.19 to 0.93)** | 5.9° | 3.0° | **0.51× (0.22 to 0.94)** |
| star tracker knocked by 5 deg, after | 4.5° | 4.1° | 0.91× (0.30 to 2.06) | 4.5° | 3.6° | 0.81× (0.32 to 2.39) |
| one magnetometer lies, during | 5.9° | 2.0° | **0.34× (0.16 to 0.79)** | 5.8° | 2.2° | **0.38× (0.18 to 0.77)** |
| one magnetometer lies, after | 3.7° | 1.4° | 0.39× (0.17 to 1.06) | 3.6° | 1.5° | 0.41× (0.18 to 1.17) |
| random faults | 10.6° | 2.7° | **0.26× (0.13 to 0.73)** | 10.5° | 2.7° | **0.26× (0.13 to 0.71)** |

<!-- end -->

</details>

<details>
<summary>99% error</summary>

<!-- table: same 99% error -->

| Window | Filter | One AKD1500 | Change | Filter | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- | --- |
| everything | 16.8° | 11.6° | 0.69× (0.18 to 1.15) | 16.8° | 10.5° | 0.63× (0.22 to 1.04) |
| no star tracker | 23.8° | 12.8° | **0.54× (0.32 to 0.82)** | 23.8° | 11.5° | **0.48× (0.32 to 0.78)** |
| no gyro | 8.0° | 12.5° | 1.57× (0.44 to 3.99) | 8.0° | 12.4° | 1.55× (0.50 to 3.42) |
| no Sun sensors | 0.777° | 0.662° | 0.85× (0.69 to 1.76) | 0.598° | 0.612° | 1.02× (0.77 to 1.25) |
| no magnetometers | 2.1° | 2.7° | 1.28× (0.80 to 1.89) | 2.7° | 2.7° | 1.01× (0.97 to 1.04) |
| one magnetometer | 15.5° | 9.2° | **0.59× (0.25 to 0.93)** | 15.3° | 7.9° | **0.52× (0.27 to 0.83)** |
| gyro and star tracker only | 2.1° | 2.7° | 1.28× (0.81 to 1.86) | 2.7° | 2.7° | 1.01× (0.99 to 1.04) |
| star tracker only | 6.8° | 9.1° | 1.35× (0.92 to 2.75) | 6.1° | 8.4° | 1.37× (0.83 to 3.88) |
| no gyro, no star tracker | 38.9° | 14.0° | 0.36× (0.10 to 1.35) | 38.9° | 14.0° | 0.36× (0.09 to 1.36) |
| star tracker 5 deg out of line | 16.8° | 11.6° | 0.69× (0.28 to 1.15) | 16.8° | 10.5° | 0.63× (0.31 to 1.05) |
| all but the gyro silent, during | 20.2° | 11.7° | 0.58× (0.22 to 1.24) | 20.2° | 10.6° | 0.52× (0.22 to 1.11) |
| all but the gyro silent, after | 14.3° | 11.9° | 0.83× (0.17 to 1.42) | 14.2° | 10.7° | 0.75× (0.21 to 1.28) |
| gyro silent, during | 18.4° | 11.2° | 0.61× (0.20 to 1.21) | 18.4° | 10.0° | 0.54× (0.23 to 1.10) |
| gyro silent, after | 10.3° | 10.6° | 1.03× (0.27 to 1.44) | 10.3° | 9.6° | 0.94× (0.33 to 1.37) |
| gyro and star tracker silent, during | 18.4° | 11.2° | 0.61× (0.23 to 1.21) | 18.4° | 10.0° | 0.54× (0.24 to 1.10) |
| gyro and star tracker silent, after | 10.3° | 10.6° | 1.03× (0.29 to 1.48) | 10.3° | 9.6° | 0.94× (0.33 to 1.36) |
| everything silent, during | 20.5° | 13.0° | 0.64× (0.37 to 1.12) | 20.4° | 11.6° | 0.57× (0.37 to 1.05) |
| everything silent, after | 11.4° | 11.2° | 0.99× (0.21 to 1.46) | 11.4° | 10.0° | 0.89× (0.25 to 1.31) |
| gyro frozen, during | 12.3° | 11.8° | 0.96× (0.33 to 1.38) | 12.3° | 10.8° | 0.88× (0.32 to 1.37) |
| gyro frozen, after | 12.1° | 10.7° | 0.89× (0.58 to 2.92) | 12.1° | 10.0° | 0.83× (0.52 to 2.74) |
| gyro biased, during | 18.1° | 11.2° | 0.62× (0.21 to 1.26) | 18.1° | 10.0° | 0.55× (0.24 to 1.11) |
| gyro biased, after | 12.9° | 10.5° | 0.81× (0.22 to 1.43) | 12.9° | 9.3° | 0.72× (0.34 to 2.39) |
| star tracker knocked by 2 deg, during | 18.2° | 11.6° | 0.64× (0.17 to 1.20) | 18.2° | 10.5° | 0.57× (0.20 to 1.09) |
| star tracker knocked by 2 deg, after | 14.2° | 11.4° | 0.81× (0.21 to 1.79) | 14.1° | 10.4° | 0.73× (0.26 to 1.65) |
| star tracker knocked by 5 deg, during | 18.2° | 11.6° | 0.64× (0.27 to 1.20) | 18.2° | 10.5° | 0.57× (0.29 to 1.09) |
| star tracker knocked by 5 deg, after | 14.1° | 11.4° | 0.81× (0.34 to 1.80) | 14.1° | 10.4° | 0.73× (0.37 to 1.65) |
| one magnetometer lies, during | 18.1° | 11.5° | 0.63× (0.16 to 1.25) | 18.1° | 10.6° | 0.59× (0.19 to 1.13) |
| one magnetometer lies, after | 12.5° | 11.8° | 0.94× (0.19 to 1.75) | 12.4° | 10.6° | 0.86× (0.26 to 1.63) |
| random faults | 22.0° | 9.1° | **0.42× (0.22 to 0.79)** | 21.9° | 8.6° | **0.39× (0.21 to 0.71)** |

<!-- end -->

</details>

<details>
<summary>Mean error</summary>

<!-- table: same Mean error -->

| Window | Filter | One AKD1500 | Change | Filter | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- | --- |
| everything | 0.928° | 0.497° | **0.54× (0.32 to 0.87)** | 0.918° | 0.486° | **0.53× (0.34 to 0.83)** |
| no star tracker | 2.8° | 1.4° | **0.51× (0.37 to 0.69)** ★ | 2.8° | 1.4° | **0.50× (0.38 to 0.67)** ★ |
| no gyro | 0.473° | 0.580° | 1.23× (0.71 to 2.13) | 0.504° | 0.595° | 1.18× (0.70 to 2.02) |
| no Sun sensors | 0.064° | 0.066° | 1.04× (0.89 to 1.17) | 0.080° | 0.083° | 1.04× (0.98 to 1.11) |
| no magnetometers | 0.090° | 0.103° | 1.14× (0.98 to 1.38) | 0.146° | 0.148° | 1.01× (0.98 to 1.06) |
| one magnetometer | 0.923° | 0.528° | **0.57× (0.40 to 0.84)** | 0.916° | 0.517° | **0.56× (0.41 to 0.80)** ★ |
| gyro and star tracker only | 0.116° | 0.128° | 1.10× (0.96 to 1.31) | 0.174° | 0.176° | 1.01× (0.96 to 1.06) |
| star tracker only | 0.289° | 0.408° | 1.41× (0.99 to 2.26) | 0.258° | 0.418° | 1.62× (0.89 to 2.96) |
| no gyro, no star tracker | 2.8° | 1.7° | 0.59× (0.30 to 1.16) | 2.8° | 1.6° | 0.59× (0.30 to 1.16) |
| star tracker 5 deg out of line | 2.6° | 2.7° | 1.03× (0.86 to 1.22) | 2.7° | 2.8° | 1.04× (0.88 to 1.23) |
| all but the gyro silent, during | 1.2° | 0.634° | **0.53× (0.31 to 0.89)** | 1.2° | 0.647° | **0.53× (0.34 to 0.86)** |
| all but the gyro silent, after | 0.704° | 0.435° | 0.62× (0.35 to 1.02) | 0.699° | 0.423° | **0.60× (0.36 to 0.97)** |
| gyro silent, during | 0.994° | 0.528° | **0.53× (0.32 to 0.90)** | 0.993° | 0.533° | **0.54× (0.35 to 0.86)** |
| gyro silent, after | 0.569° | 0.414° | 0.73× (0.44 to 1.12) | 0.557° | 0.409° | 0.73× (0.47 to 1.09) |
| gyro and star tracker silent, during | 1.1° | 0.585° | **0.55× (0.35 to 0.90)** | 1.1° | 0.601° | **0.56× (0.37 to 0.86)** |
| gyro and star tracker silent, after | 0.575° | 0.442° | 0.77× (0.47 to 1.20) | 0.570° | 0.410° | 0.72× (0.46 to 1.07) |
| everything silent, during | 1.5° | 0.967° | **0.64× (0.44 to 0.94)** | 1.5° | 0.980° | **0.64× (0.46 to 0.91)** |
| everything silent, after | 0.664° | 0.439° | 0.66× (0.39 to 1.09) | 0.660° | 0.431° | 0.65× (0.41 to 1.04) |
| gyro frozen, during | 0.944° | 0.712° | 0.75× (0.51 to 1.14) | 0.941° | 0.717° | 0.76× (0.53 to 1.13) |
| gyro frozen, after | 0.603° | 0.676° | 1.12× (0.80 to 1.82) | 0.595° | 0.664° | 1.11× (0.77 to 1.83) |
| gyro biased, during | 0.979° | 0.538° | **0.55× (0.34 to 0.93)** | 0.985° | 0.550° | **0.56× (0.38 to 0.88)** |
| gyro biased, after | 0.573° | 0.419° | 0.73× (0.45 to 1.21) | 0.575° | 0.491° | 0.85× (0.56 to 1.39) |
| star tracker knocked by 2 deg, during | 1.2° | 0.552° | **0.45× (0.28 to 0.70)** ★ | 1.2° | 0.570° | **0.46× (0.30 to 0.68)** ★ |
| star tracker knocked by 2 deg, after | 0.806° | 0.464° | **0.58× (0.36 to 0.87)** | 0.813° | 0.481° | **0.59× (0.39 to 0.86)** |
| star tracker knocked by 5 deg, during | 1.2° | 0.617° | **0.52× (0.33 to 0.79)** | 1.2° | 0.612° | **0.51× (0.34 to 0.77)** ★ |
| star tracker knocked by 5 deg, after | 0.738° | 0.569° | 0.77× (0.49 to 1.24) | 0.706° | 0.542° | 0.77× (0.49 to 1.26) |
| one magnetometer lies, during | 0.993° | 0.520° | **0.52× (0.31 to 0.89)** | 0.988° | 0.514° | **0.52× (0.32 to 0.85)** |
| one magnetometer lies, after | 0.624° | 0.416° | 0.67× (0.40 to 1.04) | 0.609° | 0.404° | 0.66× (0.42 to 1.03) |
| random faults | 1.3° | 0.526° | **0.41× (0.26 to 0.70)** | 1.3° | 0.519° | **0.41× (0.27 to 0.68)** |

<!-- end -->

</details>

<details>
<summary>Root mean square error</summary>

<!-- table: same Root mean square error -->

| Window | Filter | One AKD1500 | Change | Filter | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- | --- |
| everything | 3.1° | 1.8° | **0.57× (0.26 to 0.95)** | 3.1° | 1.6° | **0.53× (0.27 to 0.87)** |
| no star tracker | 5.9° | 3.0° | **0.51× (0.37 to 0.71)** ★ | 5.9° | 2.9° | **0.49× (0.36 to 0.67)** ★ |
| no gyro | 1.5° | 1.9° | 1.24× (0.57 to 2.30) | 1.6° | 1.9° | 1.22× (0.59 to 2.14) |
| no Sun sensors | 0.129° | 0.129° | 1.00× (0.80 to 1.31) | 0.199° | 0.199° | 1.00× (0.94 to 1.14) |
| no magnetometers | 0.328° | 0.431° | 1.31× (0.96 to 1.82) | 0.476° | 0.481° | 1.01× (0.99 to 1.04) |
| one magnetometer | 3.0° | 1.6° | **0.53× (0.32 to 0.84)** | 2.9° | 1.5° | **0.50× (0.34 to 0.76)** |
| gyro and star tracker only | 0.386° | 0.477° | 1.23× (0.94 to 1.74) | 0.529° | 0.533° | 1.01× (0.97 to 1.04) |
| star tracker only | 1.2° | 2.0° | 1.72× (1.01 to 2.85) ▼ | 1.1° | 2.4° | 2.08× (0.93 to 3.79) |
| no gyro, no star tracker | 11.6° | 3.3° | 0.28× (0.15 to 1.17) | 11.6° | 3.2° | 0.28× (0.14 to 1.17) |
| star tracker 5 deg out of line | 4.1° | 3.7° | 0.89× (0.73 to 1.12) | 4.2° | 3.7° | 0.89× (0.74 to 1.10) |
| all but the gyro silent, during | 3.6° | 2.0° | **0.55× (0.24 to 0.99)** | 3.6° | 1.9° | **0.52× (0.28 to 0.89)** |
| all but the gyro silent, after | 2.6° | 1.6° | 0.63× (0.23 to 1.14) | 2.6° | 1.5° | 0.58× (0.25 to 1.03) |
| gyro silent, during | 3.2° | 1.8° | 0.55× (0.26 to 1.02) | 3.2° | 1.7° | **0.52× (0.29 to 0.93)** |
| gyro silent, after | 2.0° | 1.5° | 0.77× (0.32 to 1.28) | 1.9° | 1.4° | 0.73× (0.36 to 1.17) |
| gyro and star tracker silent, during | 3.2° | 1.8° | 0.56× (0.27 to 1.02) | 3.2° | 1.7° | **0.53× (0.30 to 0.93)** |
| gyro and star tracker silent, after | 2.0° | 1.6° | 0.79× (0.36 to 1.31) | 2.0° | 1.4° | 0.72× (0.35 to 1.16) |
| everything silent, during | 3.9° | 2.5° | 0.64× (0.40 to 1.00) | 3.9° | 2.4° | **0.62× (0.41 to 0.94)** |
| everything silent, after | 2.4° | 1.6° | 0.68× (0.27 to 1.23) | 2.3° | 1.5° | 0.63× (0.30 to 1.11) |
| gyro frozen, during | 2.9° | 2.1° | 0.73× (0.43 to 1.23) | 2.9° | 2.0° | 0.71× (0.44 to 1.19) |
| gyro frozen, after | 2.2° | 2.2° | 1.03× (0.64 to 1.97) | 2.2° | 2.1° | 0.98× (0.60 to 1.89) |
| gyro biased, during | 3.2° | 1.8° | 0.56× (0.26 to 1.03) | 3.1° | 1.7° | **0.53× (0.30 to 0.93)** |
| gyro biased, after | 2.1° | 1.5° | 0.71× (0.30 to 1.25) | 2.1° | 1.7° | 0.81× (0.42 to 1.46) |
| star tracker knocked by 2 deg, during | 3.3° | 1.8° | **0.55× (0.25 to 0.95)** | 3.3° | 1.7° | **0.52× (0.28 to 0.86)** |
| star tracker knocked by 2 deg, after | 2.5° | 1.6° | 0.65× (0.31 to 1.07) | 2.4° | 1.5° | 0.61× (0.34 to 1.00) |
| star tracker knocked by 5 deg, during | 3.4° | 1.9° | **0.57× (0.30 to 0.94)** | 3.3° | 1.8° | **0.54× (0.31 to 0.87)** |
| star tracker knocked by 5 deg, after | 2.5° | 1.8° | 0.71× (0.42 to 1.16) | 2.4° | 1.7° | 0.68× (0.43 to 1.12) |
| one magnetometer lies, during | 3.2° | 1.8° | 0.56× (0.25 to 1.02) | 3.2° | 1.7° | **0.53× (0.27 to 0.93)** |
| one magnetometer lies, after | 2.3° | 1.6° | 0.71× (0.28 to 1.18) | 2.2° | 1.5° | 0.66× (0.31 to 1.10) |
| random faults | 4.1° | 1.5° | **0.38× (0.23 to 0.64)** | 4.0° | 1.5° | **0.37× (0.22 to 0.58)** |

<!-- end -->

</details>

<details>
<summary>Median error, when both answer</summary>

<!-- table: same Median error, when both answer -->

| Window | Filter | One AKD1500 | Change | Filter | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- | --- |
| everything | 0.048° | 0.048° | 1.00× (0.94 to 1.06) | 0.049° | 0.049° | 1.01× (0.95 to 1.06) |
| no star tracker | 0.540° | 0.470° | 0.87× (0.64 to 1.08) | 0.540° | 0.471° | 0.87× (0.63 to 1.07) |
| no gyro | 0.049° | 0.048° | 1.00× (0.96 to 1.04) | 0.049° | 0.049° | 1.00× (0.96 to 1.04) |
| no Sun sensors | 0.036° | 0.035° | 0.97× (0.94 to 1.00) | 0.037° | 0.036° | 0.97× (0.94 to 1.01) |
| no magnetometers | 0.035° | 0.035° | 0.97× (0.94 to 1.01) | 0.037° | 0.036° | 0.98× (0.94 to 1.02) |
| one magnetometer | 0.048° | 0.049° | 1.01× (0.94 to 1.07) | 0.049° | 0.050° | 1.02× (0.96 to 1.08) |
| gyro and star tracker only | 0.036° | 0.034° | **0.97× (0.94 to 0.99)** | 0.037° | 0.036° | 0.97× (0.95 to 1.01) |
| star tracker only | 0.034° | 0.034° | 0.98× (0.97 to 1.01) | 0.034° | 0.034° | 0.99× (0.98 to 1.01) |
| no gyro, no star tracker | 0.543° | 0.510° | 0.94× (0.77 to 1.10) | 0.543° | 0.511° | 0.94× (0.77 to 1.11) |
| star tracker 5 deg out of line | 1.3° | 1.6° | 1.29× (0.87 to 2.91) | 1.4° | 2.8° | 2.07× (0.94 to 3.34) |
| all but the gyro silent, during | 0.089° | 0.082° | 0.92× (0.82 to 1.05) | 0.091° | 0.087° | 0.96× (0.87 to 1.09) |
| all but the gyro silent, after | 0.051° | 0.050° | 0.98× (0.91 to 1.02) | 0.052° | 0.051° | 0.98× (0.91 to 1.02) |
| gyro silent, during | 0.050° | 0.050° | 0.98× (0.87 to 1.03) | 0.051° | 0.050° | 0.99× (0.87 to 1.05) |
| gyro silent, after | 0.049° | 0.049° | 1.01× (0.94 to 1.20) | 0.050° | 0.049° | 0.99× (0.93 to 1.08) |
| gyro and star tracker silent, during | 0.126° | 0.109° | 0.87× (0.76 to 1.03) | 0.129° | 0.109° | 0.84× (0.73 to 1.00) |
| gyro and star tracker silent, after | 0.051° | 0.050° | 0.99× (0.93 to 1.16) | 0.051° | 0.051° | 0.99× (0.92 to 1.10) |
| everything silent, during | 0.241° | 0.194° | **0.80× (0.71 to 0.93)** | 0.252° | 0.217° | **0.86× (0.75 to 0.96)** |
| everything silent, after | 0.052° | 0.051° | 0.98× (0.88 to 1.05) | 0.052° | 0.051° | 0.98× (0.88 to 1.05) |
| gyro frozen, during | 0.055° | 0.053° | 0.97× (0.83 to 1.07) | 0.055° | 0.052° | 0.95× (0.78 to 1.04) |
| gyro frozen, after | 0.050° | 0.051° | 1.02× (0.93 to 1.54) | 0.050° | 0.052° | 1.03× (0.94 to 1.48) |
| gyro biased, during | 0.050° | 0.051° | 1.01× (0.92 to 1.11) | 0.050° | 0.051° | 1.02× (0.94 to 1.12) |
| gyro biased, after | 0.050° | 0.049° | 0.98× (0.92 to 1.24) | 0.050° | 0.050° | 0.99× (0.92 to 1.17) |
| star tracker knocked by 2 deg, during | 0.101° | 0.071° | **0.70× (0.49 to 0.86)** ★ | 0.105° | 0.075° | **0.71× (0.47 to 0.90)** |
| star tracker knocked by 2 deg, after | 0.064° | 0.051° | 0.80× (0.57 to 1.01) | 0.069° | 0.053° | 0.76× (0.55 to 1.04) |
| star tracker knocked by 5 deg, during | 0.080° | 0.072° | 0.90× (0.79 to 1.02) | 0.081° | 0.074° | 0.92× (0.81 to 1.09) |
| star tracker knocked by 5 deg, after | 0.053° | 0.052° | 0.98× (0.90 to 1.37) | 0.053° | 0.052° | 0.98× (0.90 to 1.23) |
| one magnetometer lies, during | 0.048° | 0.049° | 1.02× (0.93 to 1.09) | 0.048° | 0.050° | 1.02× (0.95 to 1.13) |
| one magnetometer lies, after | 0.049° | 0.048° | 0.99× (0.92 to 1.08) | 0.051° | 0.049° | 0.96× (0.90 to 1.05) |
| random faults | 0.052° | 0.050° | 0.95× (0.78 to 1.00) | 0.054° | 0.051° | **0.95× (0.76 to 0.99)** |

<!-- end -->

</details>

<details>
<summary>90% error, when both answer</summary>

<!-- table: same 90% error, when both answer -->

| Window | Filter | One AKD1500 | Change | Filter | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- | --- |
| everything | 1.8° | 0.807° | 0.44× (0.21 to 1.01) | 1.8° | 0.782° | 0.44× (0.21 to 1.00) |
| no star tracker | 10.1° | 4.1° | **0.40× (0.19 to 0.73)** ★ | 10.1° | 3.7° | **0.37× (0.21 to 0.71)** ★ |
| no gyro | 1.2° | 1.0° | 0.82× (0.61 to 1.23) | 1.3° | 1.1° | 0.81× (0.61 to 1.18) |
| no Sun sensors | 0.116° | 0.128° | 1.10× (0.86 to 1.33) | 0.163° | 0.186° | 1.14× (0.91 to 1.40) |
| no magnetometers | 0.122° | 0.131° | 1.08× (0.87 to 1.33) | 0.186° | 0.185° | 1.00× (0.88 to 1.20) |
| one magnetometer | 1.7° | 1.2° | **0.67× (0.31 to 0.96)** | 1.7° | 1.2° | **0.69× (0.33 to 0.96)** |
| gyro and star tracker only | 0.150° | 0.162° | 1.08× (0.83 to 1.36) | 0.270° | 0.290° | 1.07× (0.81 to 1.36) |
| star tracker only | 0.318° | 0.301° | 0.95× (0.80 to 1.23) | 0.235° | 0.221° | 0.94× (0.83 to 1.08) |
| no gyro, no star tracker | 5.4° | 2.9° | **0.55× (0.34 to 0.91)** | 5.4° | 2.9° | **0.54× (0.33 to 0.91)** |
| star tracker 5 deg out of line | 5.0° | 5.0° | 1.00× (0.97 to 1.00) | 5.0° | 5.0° | 1.00× (0.97 to 1.00) |
| all but the gyro silent, during | 3.8° | 1.0° | 0.27× (0.17 to 1.02) | 3.8° | 1.3° | 0.35× (0.20 to 1.03) |
| all but the gyro silent, after | 0.697° | 0.666° | 0.96× (0.33 to 1.45) | 0.693° | 0.663° | 0.96× (0.34 to 1.37) |
| gyro silent, during | 2.5° | 0.896° | **0.36× (0.21 to 0.94)** | 2.5° | 0.934° | **0.37× (0.22 to 0.94)** |
| gyro silent, after | 0.690° | 0.571° | 0.83× (0.29 to 1.36) | 0.677° | 0.593° | 0.88× (0.33 to 1.43) |
| gyro and star tracker silent, during | 2.7° | 0.953° | **0.35× (0.22 to 0.92)** | 2.9° | 1.1° | **0.40× (0.24 to 0.90)** |
| gyro and star tracker silent, after | 0.690° | 0.598° | 0.87× (0.31 to 1.38) | 0.679° | 0.590° | 0.87× (0.31 to 1.37) |
| everything silent, during | 4.2° | 2.0° | **0.48× (0.28 to 0.88)** | 4.3° | 2.3° | **0.53× (0.32 to 0.89)** |
| everything silent, after | 0.818° | 0.660° | 0.81× (0.33 to 1.18) | 0.824° | 0.753° | 0.91× (0.36 to 1.23) |
| gyro frozen, during | 2.4° | 1.5° | 0.64× (0.32 to 1.38) | 2.3° | 1.6° | 0.71× (0.39 to 1.45) |
| gyro frozen, after | 0.690° | 1.3° | 1.83× (0.74 to 3.38) | 0.622° | 1.5° | 2.35× (0.81 to 4.02) |
| gyro biased, during | 2.2° | 0.946° | **0.44× (0.23 to 0.98)** | 2.3° | 1.1° | 0.46× (0.26 to 1.03) |
| gyro biased, after | 0.574° | 0.645° | 1.12× (0.35 to 1.77) | 0.671° | 0.660° | 0.98× (0.47 to 1.58) |
| star tracker knocked by 2 deg, during | 2.4° | 0.968° | **0.40× (0.21 to 0.74)** ★ | 2.6° | 1.4° | **0.53× (0.24 to 0.90)** |
| star tracker knocked by 2 deg, after | 2.0° | 0.809° | **0.41× (0.24 to 0.94)** | 2.0° | 1.4° | **0.71× (0.25 to 0.96)** |
| star tracker knocked by 5 deg, during | 4.7° | 1.1° | **0.22× (0.16 to 0.69)** ★ | 4.6° | 1.3° | **0.28× (0.16 to 0.69)** ★ |
| star tracker knocked by 5 deg, after | 1.7° | 1.0° | 0.59× (0.28 to 2.59) | 0.979° | 0.874° | 0.89× (0.31 to 3.02) |
| one magnetometer lies, during | 2.2° | 0.825° | **0.37× (0.19 to 0.99)** | 2.3° | 0.889° | 0.39× (0.20 to 1.00) |
| one magnetometer lies, after | 0.701° | 0.618° | 0.88× (0.30 to 1.63) | 0.507° | 0.576° | 1.14× (0.34 to 1.49) |
| random faults | 3.1° | 0.948° | **0.31× (0.13 to 0.72)** ★ | 3.0° | 1.0° | **0.35× (0.14 to 0.74)** ★ |

<!-- end -->

</details>

<details>
<summary>95% error, when both answer</summary>

<!-- table: same 95% error, when both answer -->

| Window | Filter | One AKD1500 | Change | Filter | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- | --- |
| everything | 5.8° | 1.8° | **0.31× (0.15 to 0.77)** | 5.7° | 2.2° | **0.38× (0.18 to 0.77)** |
| no star tracker | 14.4° | 6.4° | **0.44× (0.28 to 0.83)** | 14.4° | 6.6° | **0.46× (0.28 to 0.75)** |
| no gyro | 2.2° | 1.8° | 0.82× (0.47 to 1.17) | 2.3° | 1.8° | 0.76× (0.45 to 1.11) |
| no Sun sensors | 0.218° | 0.237° | 1.09× (0.79 to 1.67) | 0.329° | 0.376° | 1.14× (0.95 to 1.36) |
| no magnetometers | 0.217° | 0.248° | 1.14× (0.90 to 1.42) | 0.569° | 0.651° | 1.14× (0.85 to 1.46) |
| one magnetometer | 5.1° | 2.3° | **0.46× (0.22 to 0.88)** | 5.0° | 2.6° | **0.51× (0.25 to 0.86)** |
| gyro and star tracker only | 0.304° | 0.345° | 1.13× (0.82 to 1.52) | 1.0° | 0.991° | 0.96× (0.80 to 1.41) |
| star tracker only | 1.3° | 1.5° | 1.16× (0.72 to 1.53) | 0.962° | 0.898° | 0.93× (0.80 to 1.20) |
| no gyro, no star tracker | 9.1° | 5.1° | **0.56× (0.33 to 0.78)** | 9.1° | 5.2° | **0.57× (0.32 to 0.78)** |
| star tracker 5 deg out of line | 5.7° | 5.0° | 0.89× (0.43 to 1.02) | 5.7° | 5.0° | 0.88× (0.45 to 1.07) |
| all but the gyro silent, during | 7.6° | 2.8° | 0.36× (0.16 to 1.08) | 7.5° | 3.3° | 0.44× (0.21 to 1.03) |
| all but the gyro silent, after | 4.4° | 1.3° | 0.30× (0.16 to 1.19) | 4.3° | 1.3° | 0.31× (0.17 to 1.25) |
| gyro silent, during | 5.7° | 2.2° | **0.38× (0.17 to 0.86)** | 5.5° | 2.6° | **0.48× (0.20 to 0.91)** |
| gyro silent, after | 3.4° | 1.5° | 0.45× (0.20 to 1.06) | 3.4° | 1.6° | 0.49× (0.21 to 1.08) |
| gyro and star tracker silent, during | 5.8° | 2.3° | **0.40× (0.19 to 0.88)** | 5.6° | 2.9° | **0.52× (0.23 to 0.95)** |
| gyro and star tracker silent, after | 3.4° | 1.6° | 0.48× (0.22 to 1.26) | 3.4° | 1.6° | 0.46× (0.21 to 1.06) |
| everything silent, during | 9.0° | 4.5° | 0.50× (0.27 to 1.28) | 8.8° | 4.6° | 0.52× (0.30 to 1.18) |
| everything silent, after | 4.1° | 1.3° | **0.32× (0.17 to 0.99)** | 4.1° | 1.4° | 0.34× (0.18 to 1.07) |
| gyro frozen, during | 5.9° | 3.7° | 0.63× (0.36 to 1.18) | 5.9° | 4.3° | 0.74× (0.39 to 1.22) |
| gyro frozen, after | 3.7° | 3.5° | 0.96× (0.60 to 3.58) | 3.6° | 3.5° | 0.96× (0.58 to 3.98) |
| gyro biased, during | 5.8° | 2.2° | **0.38× (0.18 to 0.88)** | 5.6° | 2.7° | **0.49× (0.24 to 0.92)** |
| gyro biased, after | 3.1° | 1.4° | 0.44× (0.23 to 1.44) | 3.1° | 2.5° | 0.79× (0.40 to 1.73) |
| star tracker knocked by 2 deg, during | 6.1° | 2.1° | **0.35× (0.17 to 0.78)** | 6.2° | 2.5° | **0.40× (0.21 to 0.80)** |
| star tracker knocked by 2 deg, after | 3.7° | 2.0° | **0.55× (0.24 to 1.00)** | 3.5° | 2.0° | 0.57× (0.30 to 1.00) |
| star tracker knocked by 5 deg, during | 6.0° | 4.1° | **0.68× (0.19 to 0.93)** | 5.9° | 3.0° | **0.51× (0.22 to 0.94)** |
| star tracker knocked by 5 deg, after | 4.5° | 4.1° | 0.91× (0.30 to 2.06) | 4.5° | 3.6° | 0.81× (0.32 to 2.39) |
| one magnetometer lies, during | 5.9° | 2.0° | **0.34× (0.16 to 0.79)** | 5.8° | 2.2° | **0.38× (0.18 to 0.77)** |
| one magnetometer lies, after | 3.7° | 1.4° | 0.39× (0.17 to 1.06) | 3.6° | 1.5° | 0.41× (0.18 to 1.17) |
| random faults | 10.6° | 2.5° | **0.23× (0.11 to 0.57)** ★ | 10.5° | 2.4° | **0.23× (0.12 to 0.60)** ★ |

<!-- end -->

</details>

<details>
<summary>99% error, when both answer</summary>

<!-- table: same 99% error, when both answer -->

| Window | Filter | One AKD1500 | Change | Filter | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- | --- |
| everything | 16.8° | 11.6° | 0.69× (0.18 to 1.15) | 16.8° | 10.5° | 0.63× (0.22 to 1.04) |
| no star tracker | 23.8° | 12.3° | **0.52× (0.30 to 0.72)** ★ | 23.8° | 11.1° | **0.47× (0.30 to 0.65)** ★ |
| no gyro | 8.0° | 4.8° | 0.60× (0.33 to 1.46) | 8.0° | 5.0° | 0.63× (0.34 to 1.31) |
| no Sun sensors | 0.777° | 0.662° | 0.85× (0.69 to 1.76) | 0.598° | 0.612° | 1.02× (0.77 to 1.25) |
| no magnetometers | 2.1° | 2.7° | 1.28× (0.80 to 1.90) | 2.7° | 2.7° | 1.01× (0.97 to 1.04) |
| one magnetometer | 15.5° | 9.2° | **0.59× (0.25 to 0.93)** | 15.3° | 7.9° | **0.52× (0.27 to 0.82)** |
| gyro and star tracker only | 2.1° | 2.7° | 1.28× (0.81 to 1.86) | 2.7° | 2.7° | 1.01× (0.99 to 1.04) |
| star tracker only | 6.8° | 7.9° | 1.17× (0.91 to 1.71) | 5.3° | 5.8° | 1.10× (0.93 to 1.63) |
| no gyro, no star tracker | 38.9° | 7.8° | **0.20× (0.06 to 0.77)** ★ | 38.9° | 7.3° | **0.19× (0.06 to 0.76)** ★ |
| star tracker 5 deg out of line | 16.8° | 11.6° | 0.69× (0.28 to 1.15) | 16.8° | 10.5° | 0.63× (0.31 to 1.05) |
| all but the gyro silent, during | 20.2° | 11.7° | 0.58× (0.22 to 1.24) | 20.2° | 10.6° | 0.52× (0.22 to 1.11) |
| all but the gyro silent, after | 14.3° | 11.9° | 0.83× (0.17 to 1.42) | 14.2° | 10.7° | 0.75× (0.21 to 1.28) |
| gyro silent, during | 18.4° | 11.2° | 0.61× (0.20 to 1.21) | 18.4° | 10.0° | 0.54× (0.23 to 1.10) |
| gyro silent, after | 10.3° | 10.6° | 1.03× (0.27 to 1.44) | 10.3° | 9.6° | 0.94× (0.33 to 1.37) |
| gyro and star tracker silent, during | 18.4° | 11.2° | 0.61× (0.23 to 1.21) | 18.4° | 10.0° | 0.54× (0.24 to 1.10) |
| gyro and star tracker silent, after | 10.3° | 10.6° | 1.03× (0.29 to 1.48) | 10.3° | 9.6° | 0.94× (0.33 to 1.36) |
| everything silent, during | 20.5° | 13.0° | 0.64× (0.37 to 1.12) | 20.4° | 11.6° | 0.57× (0.37 to 1.05) |
| everything silent, after | 11.4° | 11.2° | 0.99× (0.21 to 1.46) | 11.4° | 10.0° | 0.89× (0.25 to 1.31) |
| gyro frozen, during | 12.3° | 11.8° | 0.96× (0.33 to 1.38) | 12.3° | 10.8° | 0.88× (0.32 to 1.37) |
| gyro frozen, after | 12.1° | 10.7° | 0.89× (0.58 to 2.92) | 12.1° | 10.0° | 0.82× (0.52 to 2.73) |
| gyro biased, during | 18.1° | 11.2° | 0.62× (0.21 to 1.26) | 18.1° | 10.0° | 0.55× (0.24 to 1.11) |
| gyro biased, after | 12.9° | 10.5° | 0.81× (0.22 to 1.43) | 12.9° | 9.3° | 0.72× (0.34 to 2.39) |
| star tracker knocked by 2 deg, during | 18.2° | 11.6° | 0.64× (0.17 to 1.20) | 18.2° | 10.5° | 0.57× (0.20 to 1.09) |
| star tracker knocked by 2 deg, after | 14.2° | 11.4° | 0.81× (0.21 to 1.79) | 14.1° | 10.4° | 0.73× (0.26 to 1.65) |
| star tracker knocked by 5 deg, during | 18.2° | 11.6° | 0.64× (0.27 to 1.20) | 18.2° | 10.5° | 0.57× (0.29 to 1.09) |
| star tracker knocked by 5 deg, after | 14.1° | 11.4° | 0.81× (0.34 to 1.80) | 14.1° | 10.4° | 0.73× (0.37 to 1.65) |
| one magnetometer lies, during | 18.1° | 11.5° | 0.63× (0.16 to 1.25) | 18.1° | 10.6° | 0.59× (0.19 to 1.13) |
| one magnetometer lies, after | 12.5° | 11.8° | 0.94× (0.19 to 1.75) | 12.4° | 10.6° | 0.86× (0.26 to 1.63) |
| random faults | 22.0° | 7.4° | **0.33× (0.21 to 0.38)** ★ | 21.9° | 8.3° | **0.38× (0.20 to 0.40)** ★ |

<!-- end -->

</details>

<details>
<summary>Mean error, when both answer</summary>

<!-- table: same Mean error, when both answer -->

| Window | Filter | One AKD1500 | Change | Filter | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- | --- |
| everything | 0.928° | 0.497° | **0.54× (0.32 to 0.87)** | 0.918° | 0.486° | **0.53× (0.34 to 0.83)** |
| no star tracker | 2.8° | 1.3° | **0.47× (0.35 to 0.64)** ★ | 2.8° | 1.3° | **0.46× (0.35 to 0.62)** ★ |
| no gyro | 0.473° | 0.368° | 0.78× (0.56 to 1.10) | 0.504° | 0.385° | 0.76× (0.56 to 1.05) |
| no Sun sensors | 0.064° | 0.066° | 1.04× (0.89 to 1.17) | 0.080° | 0.083° | 1.04× (0.98 to 1.11) |
| no magnetometers | 0.090° | 0.103° | 1.14× (0.98 to 1.38) | 0.146° | 0.148° | 1.01× (0.98 to 1.06) |
| one magnetometer | 0.923° | 0.524° | **0.57× (0.40 to 0.84)** | 0.916° | 0.513° | **0.56× (0.41 to 0.79)** ★ |
| gyro and star tracker only | 0.116° | 0.128° | 1.10× (0.96 to 1.31) | 0.174° | 0.176° | 1.01× (0.96 to 1.06) |
| star tracker only | 0.289° | 0.353° | 1.22× (0.93 to 1.83) | 0.236° | 0.258° | 1.09× (0.94 to 1.48) |
| no gyro, no star tracker | 2.8° | 1.2° | **0.42× (0.22 to 0.78)** ★ | 2.8° | 1.2° | **0.42× (0.22 to 0.77)** ★ |
| star tracker 5 deg out of line | 2.6° | 2.7° | 1.03× (0.86 to 1.22) | 2.7° | 2.8° | 1.04× (0.88 to 1.23) |
| all but the gyro silent, during | 1.2° | 0.634° | **0.53× (0.31 to 0.89)** | 1.2° | 0.647° | **0.53× (0.34 to 0.86)** |
| all but the gyro silent, after | 0.704° | 0.435° | 0.62× (0.35 to 1.02) | 0.699° | 0.423° | **0.60× (0.36 to 0.97)** |
| gyro silent, during | 0.994° | 0.528° | **0.53× (0.32 to 0.90)** | 0.993° | 0.533° | **0.54× (0.35 to 0.86)** |
| gyro silent, after | 0.569° | 0.414° | 0.73× (0.44 to 1.12) | 0.557° | 0.409° | 0.73× (0.47 to 1.09) |
| gyro and star tracker silent, during | 1.1° | 0.585° | **0.55× (0.35 to 0.90)** | 1.1° | 0.601° | **0.56× (0.37 to 0.86)** |
| gyro and star tracker silent, after | 0.575° | 0.442° | 0.77× (0.47 to 1.20) | 0.570° | 0.410° | 0.72× (0.46 to 1.07) |
| everything silent, during | 1.5° | 0.967° | **0.64× (0.44 to 0.94)** | 1.5° | 0.980° | **0.64× (0.46 to 0.91)** |
| everything silent, after | 0.664° | 0.439° | 0.66× (0.39 to 1.09) | 0.660° | 0.431° | 0.65× (0.41 to 1.04) |
| gyro frozen, during | 0.944° | 0.713° | 0.76× (0.51 to 1.14) | 0.934° | 0.718° | 0.77× (0.53 to 1.15) |
| gyro frozen, after | 0.603° | 0.676° | 1.12× (0.80 to 1.82) | 0.585° | 0.664° | 1.13× (0.79 to 1.89) |
| gyro biased, during | 0.979° | 0.539° | **0.55× (0.34 to 0.93)** | 0.985° | 0.551° | **0.56× (0.38 to 0.88)** |
| gyro biased, after | 0.573° | 0.419° | 0.73× (0.45 to 1.21) | 0.575° | 0.491° | 0.85× (0.56 to 1.39) |
| star tracker knocked by 2 deg, during | 1.2° | 0.554° | **0.45× (0.28 to 0.71)** ★ | 1.2° | 0.571° | **0.46× (0.30 to 0.68)** ★ |
| star tracker knocked by 2 deg, after | 0.806° | 0.465° | **0.58× (0.36 to 0.87)** | 0.813° | 0.482° | **0.59× (0.39 to 0.86)** |
| star tracker knocked by 5 deg, during | 1.2° | 0.617° | **0.52× (0.33 to 0.79)** ★ | 1.2° | 0.612° | **0.51× (0.34 to 0.77)** ★ |
| star tracker knocked by 5 deg, after | 0.738° | 0.569° | 0.77× (0.49 to 1.24) | 0.706° | 0.542° | 0.77× (0.49 to 1.26) |
| one magnetometer lies, during | 0.993° | 0.520° | **0.52× (0.31 to 0.89)** | 0.988° | 0.514° | **0.52× (0.32 to 0.85)** |
| one magnetometer lies, after | 0.624° | 0.416° | 0.67× (0.40 to 1.04) | 0.609° | 0.404° | 0.66× (0.42 to 1.03) |
| random faults | 1.3° | 0.432° | **0.34× (0.23 to 0.50)** ★ | 1.3° | 0.434° | **0.34× (0.24 to 0.49)** ★ |

<!-- end -->

</details>

<details>
<summary>Root mean square error, when both answer</summary>

<!-- table: same Root mean square error, when both answer -->

| Window | Filter | One AKD1500 | Change | Filter | Two AKD1500s | Change |
| --- | --- | --- | --- | --- | --- | --- |
| everything | 3.1° | 1.8° | **0.57× (0.26 to 0.95)** | 3.1° | 1.6° | **0.53× (0.27 to 0.87)** |
| no star tracker | 5.9° | 2.7° | **0.47× (0.33 to 0.65)** ★ | 5.9° | 2.6° | **0.45× (0.33 to 0.60)** ★ |
| no gyro | 1.5° | 0.999° | 0.65× (0.42 to 1.01) | 1.6° | 1.0° | **0.66× (0.44 to 0.98)** |
| no Sun sensors | 0.129° | 0.129° | 1.00× (0.80 to 1.31) | 0.199° | 0.199° | 1.00× (0.94 to 1.14) |
| no magnetometers | 0.328° | 0.431° | 1.31× (0.96 to 1.82) | 0.476° | 0.481° | 1.01× (0.99 to 1.04) |
| one magnetometer | 3.0° | 1.6° | **0.52× (0.32 to 0.82)** | 2.9° | 1.5° | **0.50× (0.34 to 0.75)** |
| gyro and star tracker only | 0.386° | 0.477° | 1.23× (0.93 to 1.74) | 0.529° | 0.533° | 1.01× (0.97 to 1.04) |
| star tracker only | 1.2° | 1.8° | 1.55× (0.96 to 2.54) | 1.0° | 1.2° | 1.19× (0.95 to 1.82) |
| no gyro, no star tracker | 11.6° | 2.2° | **0.19× (0.10 to 0.70)** ★ | 11.6° | 2.1° | **0.18× (0.10 to 0.68)** ★ |
| star tracker 5 deg out of line | 4.1° | 3.7° | 0.89× (0.73 to 1.12) | 4.2° | 3.7° | 0.89× (0.74 to 1.10) |
| all but the gyro silent, during | 3.6° | 2.0° | **0.55× (0.24 to 0.99)** | 3.6° | 1.9° | **0.52× (0.28 to 0.89)** |
| all but the gyro silent, after | 2.6° | 1.6° | 0.63× (0.23 to 1.14) | 2.6° | 1.5° | 0.58× (0.25 to 1.03) |
| gyro silent, during | 3.2° | 1.8° | 0.55× (0.26 to 1.02) | 3.2° | 1.7° | **0.52× (0.29 to 0.93)** |
| gyro silent, after | 2.0° | 1.5° | 0.77× (0.32 to 1.28) | 1.9° | 1.4° | 0.73× (0.36 to 1.17) |
| gyro and star tracker silent, during | 3.2° | 1.8° | 0.56× (0.27 to 1.02) | 3.2° | 1.7° | **0.53× (0.30 to 0.93)** |
| gyro and star tracker silent, after | 2.0° | 1.6° | 0.79× (0.36 to 1.31) | 2.0° | 1.4° | 0.72× (0.35 to 1.16) |
| everything silent, during | 3.9° | 2.5° | 0.64× (0.40 to 1.00) | 3.9° | 2.4° | **0.62× (0.41 to 0.94)** |
| everything silent, after | 2.4° | 1.6° | 0.68× (0.27 to 1.23) | 2.3° | 1.5° | 0.63× (0.30 to 1.11) |
| gyro frozen, during | 2.9° | 2.1° | 0.73× (0.43 to 1.23) | 2.9° | 2.0° | 0.71× (0.44 to 1.20) |
| gyro frozen, after | 2.2° | 2.2° | 1.03× (0.64 to 1.97) | 2.2° | 2.1° | 0.98× (0.60 to 1.90) |
| gyro biased, during | 3.2° | 1.8° | 0.56× (0.26 to 1.03) | 3.1° | 1.7° | **0.53× (0.30 to 0.93)** |
| gyro biased, after | 2.1° | 1.5° | 0.71× (0.30 to 1.25) | 2.1° | 1.7° | 0.81× (0.42 to 1.46) |
| star tracker knocked by 2 deg, during | 3.3° | 1.8° | **0.55× (0.25 to 0.95)** | 3.3° | 1.7° | **0.52× (0.28 to 0.86)** |
| star tracker knocked by 2 deg, after | 2.5° | 1.6° | 0.65× (0.31 to 1.07) | 2.4° | 1.5° | 0.61× (0.34 to 1.00) |
| star tracker knocked by 5 deg, during | 3.4° | 1.9° | **0.57× (0.30 to 0.94)** | 3.3° | 1.8° | **0.54× (0.31 to 0.87)** |
| star tracker knocked by 5 deg, after | 2.5° | 1.8° | 0.71× (0.42 to 1.16) | 2.4° | 1.7° | 0.68× (0.43 to 1.12) |
| one magnetometer lies, during | 3.2° | 1.8° | 0.56× (0.25 to 1.02) | 3.2° | 1.7° | **0.53× (0.27 to 0.93)** |
| one magnetometer lies, after | 2.3° | 1.6° | 0.71× (0.28 to 1.18) | 2.2° | 1.5° | 0.66× (0.31 to 1.10) |
| random faults | 4.1° | 1.3° | **0.31× (0.20 to 0.44)** ★ | 4.0° | 1.2° | **0.31× (0.19 to 0.41)** ★ |

<!-- end -->

</details>

## The corrected filter

- **The fault.** The star catalogue counts only photon noise. In flights it stated a median error of 1 arcsec across the view, but on
  normal images it is off by about 20. The filter used that number and was too sure of itself. The spiking star
  trackers state realistic errors, so the chips did not have this problem.
- **The fix.** The filter now assumes at least 0.001 rad (0.06°) for every catalogue attitude. I tried 0 to 0.004 rad on 640 development flights,
  and chose 0.001 there. The final flights were then flown once with it.
- **What did not change.** The networks, the flights, the images and every other setting of the filter.
- **With the chips' star trackers** the floor is off. On the development flights it made the typical error worse and the share within 1° no better.

<details>
<summary>The comparison before the fix, for the record</summary>

<!-- table: total first -->

| Measure | First fair filter, trusts the catalogue too much | Spiking, one AKD1500 | Change (95% range) | Verdict | Spiking, two AKD1500s | Change (95% range) | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Answers at all | 85.8% | 80.9% | -5.0 (-7.8 to -2.3) | filter better | 82.6% | -3.3 (-5.7 to -1.1) | filter better |
| Within 0.05° | 35.3% | 34.9% | -0.4 (-1.9 to +0.9) | tie | 35.1% | -0.2 (-1.6 to +1.1) | tie |
| Within 0.1° | 45.9% | 44.7% | -1.2 (-2.6 to +0.0) | tie | 45.3% | -0.6 (-2.1 to +0.7) | tie |
| Within 0.25° | 58.5% | 55.6% | -2.9 (-5.0 to -1.2) | filter better | 56.2% | -2.3 (-4.4 to -0.5) | filter better |
| Within 0.5° | 66.9% | 63.1% | -3.8 (-6.1 to -1.7) | filter better | 64.3% | -2.6 (-4.7 to -0.6) | filter better |
| Within 1° | 72.0% | 70.1% | -1.9 (-4.4 to +0.7) | tie | 71.1% | -0.9 (-3.0 to +1.3) | tie |
| Within 2° | 76.3% | 73.9% | -2.4 (-5.4 to +0.6) | tie | 74.8% | -1.5 (-4.0 to +1.1) | tie |
| Within 5° | 81.1% | 78.1% | -3.0 (-6.2 to +0.2) | tie | 79.8% | -1.3 (-4.1 to +1.4) | tie |
| Answer off by over 1° | 13.8% | 10.7% | -3.1 (-5.2 to -1.2) | **AKD better** | 11.5% | -2.4 (-4.3 to -0.5) | **AKD better** |
| Answer off by over 2° | 9.5% | 7.0% | -2.6 (-4.5 to -0.9) | **AKD better** | 7.8% | -1.8 (-3.6 to -0.1) | **AKD better** |
| Answer off by over 5° | 4.7% | 2.7% | -2.0 (-3.9 to -0.2) | **AKD better** | 2.8% | -2.0 (-3.8 to -0.2) | **AKD better** |
| Answer off by over 10° | 2.3% | 1.2% | -1.1 (-2.9 to +0.7) | tie | 1.0% | -1.3 (-3.0 to +0.2) | tie |
| Answer off by over 20° | 0.4% | 0.0% | -0.4 (-0.7 to -0.1) | **AKD better** | 0.0% | -0.3 (-0.7 to -0.1) | **AKD better** |
| Sure but wrong | 4.2% | 2.3% | -1.9 (-3.0 to -0.8) | **AKD better** | 2.4% | -1.8 (-2.9 to -0.8) | **AKD better** |
| Sure but wrong by over 5° | 0.9% | 0.6% | -0.3 (-0.6 to -0.1) | **AKD better** | 0.5% | -0.4 (-0.7 to -0.2) | **AKD better** |
| True error inside its own 3-sigma limit | 91.0% | 96.9% | +5.9 (+3.9 to +8.2) | **AKD better** | 96.8% | +5.8 (+3.8 to +8.0) | **AKD better** |
| Mean error | 0.979° | 0.523° | 0.53× (0.38 to 0.77) | **AKD better** | 0.550° | 0.56× (0.41 to 0.79) | **AKD better** |
| Root mean square error | 4.0° | 1.5° | 0.39× (0.25 to 0.76) | **AKD better** | 1.5° | 0.39× (0.27 to 0.76) | **AKD better** |
| Median error | 0.093° | 0.083° | 0.90× (0.81 to 0.97) | **AKD better** | 0.088° | 0.94× (0.86 to 1.01) | tie |
| 90% error | 1.8° | 0.957° | 0.52× (0.36 to 0.73) | **AKD better** | 1.1° | 0.59× (0.41 to 0.83) | **AKD better** |
| 95% error | 4.5° | 2.1° | 0.46× (0.30 to 0.76) | **AKD better** | 2.5° | 0.55× (0.36 to 0.86) | **AKD better** |
| 99% error | 13.0° | 8.5° | 0.66× (0.32 to 0.95) | **AKD better** | 7.9° | 0.61× (0.36 to 0.89) | **AKD better** |
| Median error, when both answer | 0.085° | 0.082° | 0.96× (0.92 to 1.03) | tie | 0.086° | 0.99× (0.93 to 1.05) | tie |
| 90% error, when both answer | 1.3° | 0.894° | 0.68× (0.45 to 1.03) | tie | 1.0° | 0.71× (0.47 to 1.05) | tie |
| 95% error, when both answer | 3.6° | 1.9° | 0.53× (0.36 to 0.90) | **AKD better** | 2.3° | 0.60× (0.41 to 0.95) | **AKD better** |
| 99% error, when both answer | 10.7° | 7.8° | 0.72× (0.38 to 1.00) | tie | 7.2° | 0.65× (0.40 to 0.91) | **AKD better** |
| Mean error, when both answer | 0.716° | 0.492° | 0.69× (0.52 to 0.91) | **AKD better** | 0.516° | 0.69× (0.53 to 0.90) | **AKD better** |
| Root mean square error, when both answer | 2.2° | 1.4° | 0.65× (0.43 to 0.91) | **AKD better** | 1.4° | 0.62× (0.45 to 0.86) | **AKD better** |

<!-- end -->

</details>

## How far to trust this

- **Simulated only.** The physics is Basilisk's, and the camera and sensors have typical values.
- **Fixed before the test:** the networks, the cases, the number of spacecraft, and the measures within 1°, within 5° and sure but wrong.
- **Chosen after seeing results:** all other measures here, and the corrected filter. Treat single wins without ★ as hints.
- **The same 144 spacecraft fly in every case**, so the cases are not independent. The ranges allow for that by drawing whole spacecraft.
- **Training contained the same kinds of faults**, on other spacecraft.
- **A star tracker that is 5° out of line from the start fools everything here.**
- **Speed, power and the time to swap networks on a chip** are not measured.

## Make this again

```
python -m cubesat_adcs.evaluation.robust docs/benchmarks/chips --first 50000000 --batches 3
python -m cubesat_adcs.evaluation.results docs/benchmarks/chips results.md
```

Every number of the tables by window is also in [all_stats.csv](docs/benchmarks/chips/all_stats.csv). How the systems work, and whether they fit the chip:
[systems for one and two AKD1500 chips](docs/akd1500_systems.md).
