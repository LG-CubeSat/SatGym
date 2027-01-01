# Spiking star tracker

One star camera image in, one attitude out, with integrate-and-fire (IF) neurons only and no leak. It works from any
direction, without a starting guess. On a normal camera it is as exact as a star catalogue. On a bad camera
it keeps working where the catalogue fails.

**It has only seen simulated images**, of one camera design: 512 x 512 pixels, 20° field.

```
satgym app                                    # scenario star_camera: what it picks, names and answers
satgym train picker                           # then: satgym train namer
python -m satgym.evaluation.star_spiking docs/benchmarks/star_spiking
python -m satgym.evaluation.defects docs/benchmarks/defects --before FOLDER --after FOLDER
satgym akida runs/akida                       # pack the picker for the chip and compare every number
```

## How it works

1. **Clean-up**, ordinary code: takes glow and stripes out of the image and cuts it into four tiles.
2. **Star picker**, spiking, 97,000 weights of 4 bits (8 in the first layer): says for each pixel whether a star is centred
   there. It learned to leave out hot pixels, radiation, trails and noise. Fits on one AKD1500.
3. **Star namer**, spiking, 26.7 million weights of 8 bits: gives each spot its name among 8,192 stars from the pattern of
   spots around it, or says that it is no star. **Too large for one AKD1500**, but there are [two small ones that fit](akd1500.md).
4. **Attitude**, ordinary code: the rotation that most names agree on. Too few that agree means no answer.

A neuron adds up its input for one image, fires up to 15 times, and starts from zero for the next image.

## Results

The images come from craft turning at up to 1.7°/s. For what happens at higher rates, see the
[plan for the next training](training-plan.md).

**New images that show stars**, 296 for each camera, from 128 new cameras. Each cell gives the share solved to better
than 1° and the median error of those:

| Method | Normal | Noisier | Much noisier | Other defects |
|---|---|---|---|---|
| Star catalogue | 99.7%, 19" | 87%, 59" | 13%, 171", **0.3% wrong** | 74%, 55" |
| Star catalogue, limits doubled | 99.7%, 20" | 98%, 59" | 24%, 172", **1.4% wrong** | 86%, 54", **0.3% wrong** |
| Spiking picker + star catalogue | 100%, 20" | 88%, 58", **0.3% wrong** | 35%, 168", **1.0% wrong** | 91%, 54" |
| Usual star finder + spiking namer | 99.7%, 20" | 100%, 59" | 32%, 221", **0.7% wrong** | 99.7%, 53" |
| **Spiking picker + spiking namer** | **100%**, 20" | **100%**, 56" | **100%**, 190" | **100%**, 53" |

- **Both networks are needed.** With much noise, either one alone solves a third of the images. Together they solve nearly all.
- **It was never sure of a wrong attitude** in this test. With 296 images for each camera, a rate below about 1% could go unseen.
- **The error on bad cameras comes from the lens**, which has moved since its calibration. No star tracker can see that in one image.

**When the Earth, Moon or Sun blocks the view**, normal camera, share solved:

| View lost | Images | Catalogue | Spiking |
|---|---|---|---|
| None | 266 | 100% | 100% |
| Up to 20% | 30 | 97% | 100% |
| 20 to 60% | 34 | 79% | 100% |
| Over 60% | 182 | 15% | 16% |

**In flight, with a gyro and a Kalman filter**, 32 spacecraft for 60 s. "Sure but wrong" is the share of time with an error above
1° that the filter did not expect:

| Camera | Catalogue: median, 95%, sure but wrong | Spiking: median, 95%, sure but wrong |
|---|---|---|
| Normal | 0.032°, 0.10°, 0% | 0.033°, 0.08°, 0% |
| Noisier | 0.041°, 0.14°, 0.2% | 0.039°, 0.10°, 0% |
| Much noisier | 0.28°, 160°, 13% | **0.081°, 0.69°, 0%** |
| Other defects | 0.045°, 0.51°, 0% | 0.040°, 0.21°, 0% |

With the normal camera, the spiking tracker gave a first attitude on 24 of the 32 craft and the catalogue on 25. The rest looked at
the Earth or into glare.

## One defect at a time

> **Rolling shutter, afterimages and the random mix** turn the craft, and their streaks were several times too short when this
> table was made. The generator is fixed, and this table has not been run again.

![Twelve pictures from the simulated star camera, ten of them with a defect](benchmarks/defects/gallery.png)

The camera can have 14 more defects than before, all off by default: stretched stars in the corners, haze, dust, streaks of
sunlight, rolling shutter, blooming, smear, charge trails, afterimages, bad columns, electrical bands, readout glow, satellite
trails and flakes near the lens. The pictures are brightened. Haze, smear, afterimages and rolling shutter are too faint to show.

Each defect was tested near the worst that training contains, on 247 images. The first networks trained without the 14 new
defects, and the second went on for 110 minutes with all of them:

![Share of images solved for each defect](benchmarks/defects/defects.png)

| | Star catalogue | Trained without them | Trained with them |
|---|---|---|---|
| Mean over the 22 cameras | 86.9% | 95.2% | 95.0% |
| Random mix of all defects | 39% | 91.5% | 91.1% |
| Sure but wrong, all images | 0 | 1 of 5,434 | 0 of 5,434 |

- **Training on the new defects changed nothing that this test can measure.** Networks that had learned from noise, hot pixels,
  radiation, false stars and blur already coped with defects that they had never seen. Green dots are mostly hidden under blue ones.
- **A lens that moved by 1.5 pixels** stops the catalogue most often: 30% solved, against 96%.
- **Strong glare is the one case where the catalogue is better**: 87% against 82%.
- About 4% of the images show no usable stars even without a defect, because of glare from the Sun.

The shipped networks are the second ones. The [whole table](benchmarks/defects/table.md) has every number.

## On the AKD1500

| Star picker in BrainChip's software (Akida 2.19.3) | Result |
|---|---|
| Numbers equal to PyTorch | All 48,234,496 compared |
| Passes through the chip for each tile | 1, and an image has 4 tiles |
| Cores used | 22 of 32 |
| Program size | 353 KB |

It has not run on a real chip, so its speed and power there are unknown. This namer needs a larger chip or an ordinary processor. The [small ones](akd1500.md) fit.

```
python deploy/akd1500.py run runs/akida/star_picker.npz image.png --simulate
```

## What this does not show

- **Fast turns.** The camera draws the stars of a turning craft as streaks, but these networks were trained on craft turning at
  up to 1.7°/s. `satgym train picker --moving`, then `satgym train namer --moving`, trains up to 11°/s. That has not been run.
- **Real images.** Simulated defects are models with chosen sizes, not measurements of a real camera.
- **Other lenses.** The namer learned the star patterns of a 20° field.
- **Defects that nobody listed.** All defects here are now in training, so the shipped networks have no unseen ones left to be
  tested on. The "without them" networks are the test of unseen defects.
- **Energy.** The picker fires 0.13 spikes per neuron and tile, but nothing was measured on neuromorphic hardware.

## Where the defects come from

| Defect | Source |
|---|---|
| Stray light, dust and false stars on CubeSats | [Star detection with a CNN](https://arxiv.org/abs/2404.19108) |
| Earth's glow near the view | [Pandora SmallSat](https://arxiv.org/abs/2610.30372) |
| Proton hits | [NASA, 1993](https://ntrs.nasa.gov/citations/19930015510) |
| Hot and blinking pixels | [Warm pixels](https://ntrs.nasa.gov/citations/20110007815), [random telegraph signal](https://ntrs.nasa.gov/citations/20210026062) |
| Rolling shutter | [Remote Sensing, 2022](https://doi.org/10.3390/rs14225772) |
| Lens contamination and haze | [Droplets and films](https://doi.org/10.1117/1.JATIS.4.3.036001), [Euclid](https://arxiv.org/abs/2611.16548) |
| Afterimages and blooming | [Persistence](https://arxiv.org/abs/2502.00101) |
| Satellite trails | [Streaks in images](https://arxiv.org/abs/2305.00412) |

The other defects are well-known faults of image sensors, modelled without a particular source.
