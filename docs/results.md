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

![Every case: time within 1 degree, and the size of the large errors](benchmarks/chips/chips.png)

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

![Error of the median spacecraft while sensors fail](benchmarks/chips/outages.png)

## The star trackers alone

> **Too little motion blur, found 2026-12-31.** The images in this section come from craft turning at up to 1.7°/s, but their streaks
> were several times too short. The generator is fixed and the tables are not yet all re-run. The parts done moved the chip trackers
> by at most 1.2 points and the catalogue tracker by up to 9. The flight results on this page were not affected.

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
Windows and measures overlap a lot, so these are not independent. [Every win, loss and measure](results-tables.md) is listed on its own page.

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

## The corrected filter

- **The fault.** The star catalogue counts only photon noise. In flights it stated a median error of 1 arcsec across the view, but on
  normal images it is off by about 20. The filter used that number and was too sure of itself. The spiking star
  trackers state realistic errors, so the chips did not have this problem.
- **The fix.** The filter now assumes at least 0.001 rad (0.06°) for every catalogue attitude. We tried 0 to 0.004 rad on 640 development flights,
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
python -m satgym.evaluation.robust docs/benchmarks/chips --first 50000000 --batches 3
python -m satgym.evaluation.results docs/benchmarks/chips docs/results.md docs/results-tables.md
```

Every number of the tables by window is also in [all_stats.csv](benchmarks/chips/all_stats.csv). How the systems work, and whether they fit the chip:
[systems for one and two AKD1500 chips](akd1500.md).
