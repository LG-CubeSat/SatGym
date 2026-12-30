# First spiking star tracker: one network for the AKD1500

**A [newer spiking star tracker](star_spiking.md) is thousands of times more exact.** This page describes the one before it, which does
everything on one chip in a single step.

One star camera image in, one attitude out, with no star catalogue on board and no starting guess. All neurons
are integrate-and-fire (IF), without a leak, and the network fits on one BrainChip AKD1500.

**This is a second version, trained for noisy cameras.** Its typical error is 16° on the normal camera and 17° on a noisier
one, where the first version was only guessing. It is far too coarse for pointing, almost never sure enough to answer,
and has not run on a real chip.

```
cubesat-adcs train tracker --spiking --minutes 150  # train another one
python -m cubesat_adcs.evaluation.star_snn docs/benchmarks/star_snn    # the figure and tables
python -m cubesat_adcs.evaluation.artefacts docs/benchmarks/artefacts  # one kind of noise at a time
cubesat-adcs akida runs/akida                       # pack it for the chip and compare every spike
```

## Results

![Learning curve, share of images below each error, and spikes in each layer](benchmarks/star_snn/star_snn.png)

**1,127 new images that show stars**, from 2,048 facing anywhere in the sky. In the other 45%, the Earth, Moon or Sun hides or
outshines more than a fifth of the view. Error in degrees:

| Star tracker | Median | Within 5° | Within 20° | Gives an answer | Median when it answers |
|---|---|---|---|---|---|
| Catalogue | 0.006 | 99.5% | 99.5% | 99.5% | 0.006 |
| **Spiking, 1.7 million weights** | **16** | 4% | 63% | 0.6% | 11 |
| CNN, 14 million, trained on a cleaner camera | 133 | 0.3% | 3% | 2% | 18 |

**The same skies through worse cameras.** Median error of the images with stars, 1,127 for the normal camera and 280 for the others.
For the catalogue, the share it solves:

| Star tracker | Normal | Noisier | Much noisier | Held-out defects |
|---|---|---|---|---|
| Catalogue, solved | 99.5% | 80% | 10% | 63% |
| **Spiking** | 16 | **17** | 69 | 50 |

**When the Earth, Moon or Sun blocks the view**, normal camera:

| View lost | Images | Catalogue answers | Spiking, median | Spiking within 20° | Spiking answers | Spiking answers, over 20° off |
|---|---|---|---|---|---|---|
| None | 1,002 | 100% | 16° | 63% | 0.6% | 0% |
| Up to 20% | 125 | 95% | 16° | 62% | 0.8% | 0% |
| 20 to 60% | 170 | 92% | 31° | 34% | 1.2% | 0.6% (1 image) |
| Over 60% | 751 | 17% | 128° | 2% | 0% | 0% |

The catalogue never gave an answer more than 1° off in this table.

**One kind of noise at a time**, 280 images each or slightly more. The [whole table](benchmarks/artefacts/table.md) has 37 cameras.

| Camera | Catalogue solves | Its error | Spiking, median | Spiking within 20° |
|---|---|---|---|---|
| Normal camera | 100% | 22 arcsec | 16° | 65% |
| The camera until 29 December 2026, with little noise | 100% | 5 arcsec | 18° | 56% |
| Read noise 10 times higher | 100% | 31 arcsec | 27° | 35% |
| Strong column stripes | 100% | 30 arcsec | 15° | 66% |
| 3% hot pixels | 93% | 29 arcsec | 19° | 55% |
| 10% hot pixels | 38% | 47 arcsec | 129° | 1% |
| 10 false stars in view | 94% | 22 arcsec | 23° | 42% |
| 30 false stars in view | 55% | 22 arcsec | 115° | 9% |
| 30% of the stars missing | 100% | 22 arcsec | 44° | 26% |
| Radiation storm | 75% | 23 arcsec | 22° | 46% |
| Badly out of focus | 97% | 44 arcsec | 14° | 68% |
| Lens calibration off by 1 pixel | 40% | 227 arcsec | 16° | 65% |
| Lens so dirty that 20% of the light is left | 99% | 28 arcsec | 118° | 9% |
| Turning at 12°/s | 100% | 23 arcsec | 17° | 62% |

- **It now copes with noise.** The first version was 132° off, which is guessing, on a noisier camera that was milder than this one. On the
  normal camera it is less exact than the first version was on its cleaner one: 16° against 11°.
- **It says "not sure" nearly always.** It must expect less than 0.1 rad (6°) of error to answer, and it knows
  that it is worse than that. So a blocked view rarely leads to a wrong answer, but the network rarely helps either.
- **The catalogue wins almost everywhere.** The network does better only where the catalogue often fails: a wrong
  lens calibration does not disturb it, but 16° is no replacement.
- **Too many false stars, missing stars or hot pixels, or too little light, still break it.**
- **The CNN was not trained again.** It learned on the cleaner camera, where its error is 3°, and fails on this one.
- **More of the same training is unlikely to fix it.** In the last half hour the error hardly fell. A more promising job for the chip is to pick out
  the real stars in the image, and leave the attitude to the catalogue.

## The network

- **Clean-up on the flight computer.** It subtracts glow and stripes, removes hot pixels, and blanks what the Earth, Moon or Sun
  fills. Then it adds up squares of 4 x 4 pixels and stores them with 8 bits.
- Seven convolution layers follow, then 512 neurons that see everything, then 83 outputs that never fire.
- It has 150,016 neurons and 1.7 million weights of 4 bits. The first layer has 8-bit weights, as the chip wants.
- A neuron adds up its input for one image. While its potential is above the threshold, it fires and the
  threshold is subtracted. It fires at most 15 times. It starts from zero for every image.
- 14% of the neurons fire for an image with stars.
- The outputs hold eight guesses with a score each. The flight computer takes the best one and
  turns its 3 x 3 matrix into the nearest rotation. Three more outputs say how sure it is, and above 0.1 rad it counts as no answer.

It trained for 150 minutes on an RTX 5090, on 305 million skies. It began with a clean sky. Then the made-up cameras got worse, with noise,
false and missing stars, blur, and the Earth covering one side. In the last 37 minutes, fully rendered images from recorded flights
with new to badly worn cameras were mixed in.

## On the chip

| Check in BrainChip's software (Akida 2.19.3) | Result |
|---|---|
| Spikes and outputs equal to PyTorch | All 4,803,168 compared |
| Passes through the chip per image | 1 |
| Cores used | 32 of 32 |
| Program size | 1,662 KB |

Speed and power are unknown until it runs on a real AKD1500. On the computer with the chip, `deploy/akd1500.py` needs only
Akida, NumPy and Pillow:

```
python deploy/akd1500.py run runs/akida/star_snn.npz image.png              # on the chip
python deploy/akd1500.py run runs/akida/star_snn.npz image.png --simulate   # without one
```
