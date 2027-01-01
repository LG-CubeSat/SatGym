# Next training run for the AKD1500 systems

Written 2026-12-31 and updated the same day with the turn-rate measurement. **Nothing has been retrained yet.** The run waits for a
free GPU and two [decisions](#two-decisions).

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
The tables give images solved to within 1°, from about 165 usable images at each speed ([all numbers](benchmarks/turns/table.md)).

Normal camera:

| Tracker | 0.5°/s | 1.7°/s | 4°/s | 8°/s | 11°/s |
|---|---|---|---|---|---|
| Star catalogue | 96% | 96% | 86% | 45% | 30% |
| Star catalogue, second try with looser limits | 96% | 96% | 95% | 70% | 46% |
| One chip, as shipped | 96% | 96% | 66% | 30% | 13% |
| One chip's namer after the usual star finder | 96% | 96% | 95% | 92% | 89% |
| **One chip, usual finder if the picker gets no fix** | 97% | 96% | 95% | 92% | 89% |

Very noisy camera:

| Tracker | 0.5°/s | 1.7°/s | 4°/s | 8°/s | 11°/s |
|---|---|---|---|---|---|
| Star catalogue | 9% | 7% | 4% | 0% | 1% |
| Star catalogue, second try with looser limits | 20% | 18% | 10% | 2% | 1% |
| One chip, as shipped | 91% | 91% | 59% | 20% | 8% |
| One chip's namer after the usual star finder | 20% | 16% | 5% | 2% | 1% |
| **One chip, usual finder if the picker gets no fix** | 91% | 91% | 59% | 20% | 8% |

- **The picker is what fails in turns.** At 8°/s on a normal camera it finds 22% of the ten brightest stars, and the usual finder
  (ordinary code, no network) finds 92%. The picker learned from streaks of at most 4 pixels, and at 11°/s they reach about 29.
- **The picker is what works in noise.** The usual finder returns about 35 false spots per very noisy image, and the namer cannot
  sort them out.
- **The namer copes much better than the picker.** Fed by the usual finder it names 71% of stars rightly at 8°/s and 47% at
  11°/s, which is still enough to solve most images.
- **Two chips behave like one** here ([all numbers](benchmarks/turns/table.md)).
- **No wrong answers** from either chip tracker, with or without the usual finder. The catalogue tracker's second try is wrong on
  1.8 and 3.0% of normal images at 8 and 11°/s, and on 2.5 to 13% of very noisy ones.

## The design: try the usual finder when the picker gets no fix

The tracker first names the picker's spots. If no attitude fits them, it finds the spots again with the usual finder and names
those. It needs no gyro and no threshold, and on these images it is as good as the better of the two finders at every speed.

It is built and **off by default**: `satgym train chips --usual-finder` marks the namers, and the shipped ones are not marked.

It has a price, and the paper has to say so. For an image the picker fails on, the flight computer runs the usual finder (the
code the catalogue tracker runs on every image) and the chip runs the namer a second time.

Not chosen:

- **Usual finder when the gyro reads fast.** Needs a threshold and a working gyro.
- **Both finders' spots at once.** Fails in noise, like the usual finder alone.
- **Only training the picker again.** Untried, and the fall-back needs no training for the normal camera.

## Two decisions

1. **Use the fall-back in the chip systems?** Recommended: yes.
2. **What does the baseline get?** A second try with looser limits helps the catalogue tracker too, from 45 to 70% at 8°/s, with
   some wrong answers. Recommended: report the fair filter both ways.

A reviewer may also ask for a better classical tracker. The catalogue tracker's finder sees 91% of the bright stars at 8°/s and
the tracker still solves only 45% of images, so its matching is the limit there, and better matching might close much of the gap.

## The GPU run

### 1. Fly the shipped networks with the fall-back

No training. This shows how much of the gap in [results](results.md) the fall-back closes, on development flights.

```
mkdir -p runs/models_fallback
cp -r src/satgym/models/one_chip src/satgym/models/two_chips runs/models_fallback/
satgym train chips --usual-finder --out runs/models_fallback
python -m satgym.evaluation.robust runs/dev_shipped --first 20000000 --flights runs/flights_dev_shipped
python -m satgym.evaluation.robust runs/dev_fallback --models runs/models_fallback --first 20000000 --flights runs/flights_dev
```

The third command trains nothing, because every network is already in the folder. It only marks the namers. The two evaluations
are estimated at half an hour each and have not been timed.

### 2. Train the star networks on streaks

```
satgym train chips --moving --usual-finder --stars-only --out runs/models_next
python -m satgym.evaluation.turns runs/turns_next --models runs/models_next
```

**Keep the new networks only if**, with the fall-back, they are no more than a few points below the shipped ones
([table](benchmarks/turns/table.md)) at any speed with either camera, and better somewhere. Where there is room is the very noisy
camera above 1.7°/s: 59, 20 and 8% now.

### 3. Train the estimators

```
satgym train chips --moving --usual-finder --out runs/models_next
```

If the new star networks are not kept, copy only `star_picker.pt` and `star_namer.pt` of each shipped system into
`one_chip` and `two_chips` inside a new folder, and run `satgym train chips --usual-finder --out` on it. That trains the two
estimators alone.

| Step | About |
|---|---|
| Star picker | 30 min |
| Two star namers | 34 min each |
| Training flights, recorded once for each system's own tracker | 45 min each |
| Two estimators | 40 min each |
| **Steps 2 and 3** | **4 to 4½ hours on the RTX 5090** |

On the training computer, the recordings of fast-turning craft that the star networks learn from (`runs/training/moving_camera`)
are already made.

The namers have not learned from the usual finder's spots. Mixing them into `PictureSpots` is a later option.

## Estimator changes

Done:

- **Each estimator learns from its own star tracker.** Both shipped ones learned from flights whose images the large tracker had
  solved.
- **Old flights are no longer reused by mistake.** Flights are now stored by the star networks that took part in them, and a
  namer's mark is part of that.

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

## What has been tried on the CPU

- The whole of `satgym train chips --moving` at tiny size, picker to both estimators, ran without errors.
- Step 1 ran at tiny size: the marked folder flies and is scored beside the fair filter.
- The catalogue tracker's plain setting moves by one or two images of 165 between runs. The chip trackers did not move.
