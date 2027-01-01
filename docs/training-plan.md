# Next training run for the AKD1500 systems

Written 2026-12-31. **Nothing has been retrained yet.** The run waits for a free GPU, and one design choice is still open.

## Where things stand

Share of time within 1°, mean of the 20 cases in [results](results.md):

| Fair Kalman filter | One AKD1500 | Two AKD1500s |
|---|---|---|
| 74.6% | 70.1% | 71.1% |

The chip systems have smaller large errors and lose on how often they are within 1°. Much of that comes from fast turns. In seven
weak cases checked, 77 to 92% of the gap between the chip star tracker and the catalogue tracker came from spacecraft turning
faster than 4°/s. Without magnetometers, for example, the same filter was within 1° for 29% and 38% of the time with the two chip
trackers above that rate, and 92% with the catalogue tracker.

## Why the chip trackers fail in fast turns

A star tracker finds spots in the image and then names them. `satgym.evaluation.turns` swaps these two steps between trackers.
Images solved to within 1°, from about 165 usable images at each speed with a normal camera
([all numbers](benchmarks/turns/table.md)):

| Tracker | 0.5°/s | 1.7°/s | 4°/s | 8°/s | 11°/s |
|---|---|---|---|---|---|
| Star catalogue | 96% | 96% | 87% | 43% | 29% |
| One chip, as shipped | 96% | 96% | 66% | 30% | 13% |
| One chip's namer after the usual star finder | 96% | 96% | 95% | 92% | 89% |

- **The picker is what fails.** At 8°/s it finds 22% of the ten brightest stars, and the usual finder (ordinary code, no network)
  finds 92%. The picker learned from streaks of at most 4 pixels, and at 11°/s they reach about 29.
- **The namer copes much better.** It gets 71% of the names right at 8°/s and 47% at 11°/s, which is still enough to solve most
  images. Training it on streaks should add margin.
- **The catalogue tracker also struggles** above 4°/s, although its finder sees the stars.

A first look with very noisy cameras, from only 9 images at each speed, is not safe to quote but changes the design question:

- Giving the namer the spots of both finders at once fails in noise, because the usual finder returns about 35 false spots per image.
  There the picker is far better than the usual finder.
- Loosening the catalogue tracker's limits helps it in fast turns, at the price of some wrong answers in noise.
- Nothing solves very noisy images at 8°/s.

## To decide before using the GPU

All of this runs on the CPU.

1. **Measure both cameras properly:** `python -m satgym.evaluation.turns docs/benchmarks/turns`.
2. **Choose how the chip tracker finds stars.** Candidates, tried on development images:
   - the usual finder when the gyro reads more than about 3°/s, and the picker otherwise (also when the gyro has failed);
   - both finders, with the usual finder's spots dropped when it returns too many;
   - the picker alone, trained again on streaks.

   Take the simplest one that matches the shipped picker in noise and solves at least 85% of normal images at 8°/s.
3. **Give the catalogue tracker the same chance.** If the chips use the turn rate, the baseline may too, with limits chosen on the
   same development images. Otherwise the comparison stops being fair.

If the usual finder is part of the design, two code changes come with it: the tracker in the library has to switch finders, so that
flights are recorded and tested with it, and the namer has to learn from the spots of that finder (`PictureSpots` uses the picker).

## The GPU run

```
satgym train chips --moving --stars-only --out runs/models_next
python -m satgym.evaluation.turns runs/turns_next --models runs/models_next
satgym train chips --moving --out runs/models_next
```

To keep the shipped picker, copy `src/satgym/models/star_picker.pt` into `runs/models_next` first.

| Step | About |
|---|---|
| Star picker, if trained again | 30 min |
| Two star namers | 34 min each |
| Training flights, recorded once for each system's own tracker | 45 min each |
| Two estimators | 40 min each |
| **In all** | **4 to 4½ hours on the RTX 5090** |

On the training computer, the recordings of fast-turning craft that the star networks learn from (`runs/training/moving_camera`)
are already made.

**Go on to the estimators only if** the new star networks, on normal images, solve at least as many at 0.5 and 1.7°/s as now and at
least 85% at 8°/s, and do no worse than now on very noisy images.

## Estimator changes

Done:

- **Each estimator learns from its own star tracker.** Both shipped ones learned from flights whose images the large tracker had
  solved.
- **Old flights are no longer reused by mistake.** Flights are now stored by the star networks that took part in them.

To try, one at a time, judged on development flights:

- More flights with the star tracker out of line from the start.
- Faults that end during a flight, with more weight on the seconds afterwards. The filter recovers better than the networks now.

Not planned: a larger network (two chips beat one by only 1.0 point) and training with magnetorquer interference, which
[made no clear difference](coil-interference.md).

## Testing, once

The choices above come from looking at how the shipped systems failed, so the old test cannot serve as an unseen one.

- Tune on development seeds (20,000,000 onwards) only.
- Freeze networks, finder design, filter settings, cases and measures.
- Then test once on seeds that nothing has used, with a new folder for the flights, because saved flights are reused by case name:

```
python -m satgym.evaluation.robust runs/final_next --models runs/models_next --first 70000000 --batches 3 --flights runs/flights_70M
```

- Image tests start at seed 80,000,000.
- Report results by turn rate as well as overall, and say in the paper that training changed after a first test.

## What is ready

- `--stars-only`, per-tracker flights, and the evaluation of a folder that holds only new chip systems.
- A tiny rehearsal on the CPU got through the picker, the one-chip namer and the start of its training flights. It was stopped to
  free the computer, so the estimator stages and the two-chip system still have to be rehearsed.
