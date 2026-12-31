# Attitude on one or two AKD1500 chips

Two complete spiking systems, star tracker and attitude estimator together, that fit BrainChip's AKD1500. Both were compared
with a Kalman filter that knows the same physics and was tuned on the same kind of flights.

**The spiking systems are as good as the fair Kalman filter most of the time, and their large errors are about half as large.
They answer less often when the star tracker has to work almost alone.** All results are simulated. Nothing has run on a real chip.

```
cubesat-adcs app                                  # scenario failing_sensors, "Spiking, one AKD1500"
cubesat-adcs akida runs/akida                     # pack for the chip and compare every number
cubesat-adcs train chips --out runs/models        # train both systems
python -m cubesat_adcs.evaluation.robust docs/benchmarks/chips --first 50000000 --batches 3
```

## The two systems

| | One AKD1500 | Two AKD1500s |
|---|---|---|
| Star picker: which pixels are stars | 96,560 | 96,560 |
| Star namer: which stars they are | 697,500 | 1,390,500 |
| Estimator: how far to trust each sensor | 693,600 | 1,498,120 |
| **Weights in total** | **1,487,660** | **2,985,180** |

All neurons are integrate-and-fire, without a leak, and start from zero for every input. On two chips, the star tracker has one
(1,487,060 weights) and the estimator the other.

## Main result

20 cases of missing, failing and lying sensors, 144 new spacecraft in each, 60 s, with Basilisk physics and rendered star images. The
ranges hold 95% of repeats with other spacecraft.

![Every case: time within 1 degree, and the size of the large errors](benchmarks/chips/chips.png)

**Against the whole conventional system**, which is the fair Kalman filter with a star catalogue:

| Mean over the 20 cases | Fair Kalman filter | One AKD1500 | Two AKD1500s |
|---|---|---|---|
| Answer within 1° | 72.0% of the time | 70.1% (-4.4 to +0.7 points) | 71.1% (-3.0 to +1.3) |
| Answer within 5° | 81.1% | 78.1% (-6.2 to +0.2) | 79.8% (-4.1 to +1.4) |
| Sure of a wrong answer | 4.2% | **2.3%** (-3.0 to -0.8) | **2.4%** (-2.9 to -0.8) |
| Median error, when both answer | 1 | 0.96 (0.92 to 1.02) | 0.99 (0.93 to 1.04) |
| 95% error, when both answer | 1 | **0.53** (0.37 to 0.85) | **0.60** (0.41 to 0.93) |

**Against the same filter with the same star tracker**, which tests the estimator alone:

| | One AKD1500 | Two AKD1500s |
|---|---|---|
| Answer within 1° | **+2.8 points** (+1.3 to +4.5) | **+2.5** (+1.2 to +4.0) |
| Answer within 5° | **+2.8** (+1.0 to +4.8) | **+2.8** (+1.0 to +4.8) |
| Sure of a wrong answer | +0.2 (-0.3 to +0.6) | +0.1 (-0.3 to +0.6) |

- **The network is what helps.** Without it, the same filter loses 3 points within 1° and is sure of a wrong answer twice as often.
- **It is best when a sensor lies or little is on board.** Without a star tracker it is within 1° for 51% of the time, against 41%.
  With a star tracker knocked by 2°, 80% against 70%.
- **It loses where the star tracker must start nearly alone.** Without magnetometers it is within 1° for 61 to 63% of the time, against
  73%. The small star trackers stay silent on images with few stars, where the catalogue still answers, sometimes wrongly.
- **Two chips are hardly better than one**: +1.0 point within 1° (-0.1 to +2.3), and the same size of errors. The larger estimator learned
  nothing that the small one had not.
- **A star tracker that is 5° out of line from the start fools every method.** They are sure of a wrong answer for 24 to 39% of the time,
  the two-chip system most of all.
- **After a long lie, the network takes longer to trust the star tracker again** than the filter does.

![Error of the median spacecraft while sensors fail](benchmarks/chips/outages.png)

The typical spacecraft hardly notices the difference, because it lies in the rare large errors. The
[whole table](benchmarks/chips/table.md) has every case and method.

## The star trackers

New images that show stars, about 290 for each camera. Share solved to better than 1°, and wrong answers:

| | Weights | Normal | Noisier | Much noisier | Other defects | Wrong |
|---|---|---|---|---|---|---|
| Star catalogue | none | 99.3% | 86.1% | 11.1% | 70.0% | 0 |
| [Large spiking](star_spiking.md) | 26.8 million | 100% | 100% | 99.7% | 100% | 0 |
| **Spiking, two chips** | 1.49 million | 100% | 100% | 99.0% | 99.7% | 0 |
| **Spiking, one chip** | 0.79 million | 100% | 100% | 97.6% | 98.6% | 0 |

With [one defect at a time](benchmarks/chips/star_tracker/defects.json), the mean over 22 cameras is 94% for both, against 87% for the
catalogue. Strong glare is the exception: 79 to 80%, against 87%.

## Does it fit the chip?

Checked with BrainChip's own software, Akida 2.19.3, which simulates the chip exactly:

| Network | Numbers equal to PyTorch | Cores of 32 | Program |
|---|---|---|---|
| Star picker | All 48,234,496 | 22 | 353 KB |
| Star namer, one chip | All 620,000 | 1 | 584 KB |
| Estimator, one chip | All 495,200 | 2 | 545 KB |
| Star namer, two chips | All 1,236,000 | 1 | 1,163 KB |
| Estimator, two chips | All 551,200 | 2 | 1,155 KB |

Every network runs in one pass, with inputs, weights and spikes of 4 bits (8-bit weights in the picker's first layer). Three things are open until a real chip runs them:

- **The networks on a chip take turns.** The AKD1500 has one core for a layer this large, and namer and estimator both need it. How long
  swapping takes is unknown.
- **Memory.** The largest programs are above 1 MB, so they probably need the external flash or a host with PCIe. See the
  [datasheet](https://brainchip.com/wp-content/uploads/2025/10/AKD1500-Datasheet-1.2.pdf).
- **Speed and power** have not been measured.

**The flight computer still has work to do:** cleaning the image, looking up star names from the spikes (about 50,000 additions for each spot),
solving for the attitude, and the Kalman filter's own equations. The chip decides what is a star, which star it is, and which sensor to
trust.

## How it works

1. **Star namer.** For each spot, its distances to the other spots go in. One layer of neurons turns them into a pattern of spikes, and every star
   has its own fixed pattern (a row of a Hadamard matrix). The closest patterns are the likely names. It knows 2,048 stars on one chip and
   3,072 on two.
2. **Attitude.** Names that agree give a rotation, which is then checked against the whole catalogue. Few agreeing names need a better
   match, or there is no answer.
3. **Estimator.** A Kalman filter with free-body physics. Ten times a second, the network sees how well each sensor fits the filter and
   says how much noisier than designed each one is now. It cannot invent an attitude.

## Is the comparison fair?

- **The Kalman filter has the same physics**: free-body rotation, the rate as a state, refusal of readings that cannot be right. An
  [earlier comparison](robust_estimator.md) used a filter without them, which made the networks look much better than they are.
- **Tuning helped it a lot**, on 640 development flights. Noise that adapts did harm, so it is off.
- **Everything was frozen before the test**: networks, filter, cases, measures and the number of spacecraft. Seeds start at 50,000,000 and were never used before.
  Added after seeing the results: the rows "when both answer" and the direct comparison of the two systems.
- **The design had seen an older test.** This design was made after the older system failed on other seeds of 18 of these cases. The kinds of fault are
  therefore not a surprise to it, and training contains the same kinds.
- **Several designs and trainings were tried** on the development flights, and the shipped ones chosen there.

## Training

- 6,144 one-minute flights with failing sensors, with new faults on top in every batch.
- **One chip:** 25 minutes from scratch, then 18 with small steps. **Two chips:** grown from the small one, then 38 minutes. One RTX 5090.
- **Both converged.** Errors on held-out flights did not change during the last half of either training.
- **Large steps made the spikes run away**, from 2 to 8 for each neuron. Small steps, a running mean of the weights and a cost for neurons stuck at
  their limit fixed it.
