# Spiking star tracker for the AKD1500

One star camera image in, one attitude out, with no star catalogue on board and no starting guess. All neurons
are integrate-and-fire (IF), without a leak, and the network fits on one BrainChip AKD1500.

**This is a first version.** It works on the camera it learned from, with a typical error of 11°. It fails on a noisier
camera, and it has not run on a real chip.

```
cubesat-adcs app                                    # scenario star_camera: its guess and spikes, live
cubesat-adcs train tracker --spiking --minutes 60   # train another one
python -m cubesat_adcs.evaluation.star_snn docs/benchmarks/star_snn    # the figure and tables
cubesat-adcs akida runs/akida                       # pack it for the chip and compare every spike
```

## Results

![Learning curve, share of images below each error, and spikes in each layer](benchmarks/star_snn/star_snn.png)

**1,165 new images that show stars.** They come from 2,048 images facing anywhere in the sky. The other 43% are flooded with
light from the Earth or the Sun. Error in degrees:

| Star tracker | Median | Within 5° | Within 20° | Gives an answer | Median when it answers |
|---|---|---|---|---|---|
| Catalogue | 0.002 | 85% | 85% | 85% | 0.001 |
| CNN, 7 million weights | 3.2 | 69% | 80% | 78% | 2.5 |
| **Spiking, 1.7 million** | **11** | 11% | 74% | 17% | 8.5 |

**The same skies through other cameras**, median error of all 295 images with stars:

| Star tracker | Normal | Noisier | Much noisier | Defects never trained on |
|---|---|---|---|---|
| Catalogue | 0.002 | 0.002 | 0.005 | 0.003 |
| CNN | 3.2 | 13 | 135 | 96 |
| **Spiking** | 11 | **132** | **134** | **93** |

- **It does recognise the sky.** A random guess is about 130° off, and it gets 74% of images to within 20°.
- **It cannot handle more noise.** It trained with one level of noise only. With a noisier camera it is no better than guessing.
  It then says "not sure" for at least 97% of the images, but the few answers it still gives are mostly wrong.
- **It is not useful for pointing yet.** Use the catalogue star tracker.
- **What would help most:** training with many noise levels, and training longer. The error was still falling
  slowly in the last stage, on fully rendered images.

## The network

- The camera image of 512 x 512 pixels is added up in squares of 4 x 4 pixels and stored with 8 bits. The flight computer does this.
- Seven convolution layers follow, then 512 neurons that see everything, then 12 outputs that never fire.
- It has 150,016 neurons and 1.7 million weights of 4 bits. The first layer has 8-bit weights, as the chip wants.
- A neuron adds up its input for one image. While its potential is above the threshold, it fires and the
  threshold is subtracted. It fires at most 15 times. It starts from zero for every image.
- 23% of the neurons fire for an image.
- The outputs form a 3 x 3 matrix. The flight computer takes the nearest rotation. Three more outputs say how
  sure it is, and above 0.1 rad it counts as no answer.

It trained for 60 minutes on an RTX 5090, on 92 million skies, nearly all made up quickly on the GPU, with fully rendered images mixed in for the last 15 minutes.

## On the chip

| Check in BrainChip's software (Akida 2.19.3) | Result |
|---|---|
| Spikes and outputs equal to PyTorch | All 4,800,896 compared |
| Passes through the chip per image | 1 |
| Cores used | 32 of 32 |
| Program size | 1,633 KB |

Speed and power are unknown until it runs on a real AKD1500. On the computer with the chip, `deploy/akd1500.py` needs only
Akida, NumPy and Pillow:

```
python deploy/akd1500.py run runs/akida/star_snn.npz image.png              # on the chip
python deploy/akd1500.py run runs/akida/star_snn.npz image.png --simulate   # without one
```
