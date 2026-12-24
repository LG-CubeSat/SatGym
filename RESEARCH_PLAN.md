# SNN Star Tracker — Research Plan

*Draft, 2026-12-23*

## 1. Goal

Train a convolutional spiking neural network (CSNN) that estimates spacecraft attitude (and optionally angular rate) from a continuous stream of star-camera frames. Training data comes from a simulator that renders the sky from a real star catalog along simulated attitude trajectories (episodes). The network carries state across frames, so it should get better over the course of an episode: lost-in-space at the start, then tracking.

### Working hypotheses
- **H1:** A recurrent CSNN trained on simulated episodes can do lost-in-space identification and then hold tracking accuracy within a target factor of a classical pipeline.
- **H2:** Temporal state (membrane potentials / recurrence) improves accuracy and robustness over a per-frame model of the same size, especially at high angular rates (smear) and when stars are dropped or false.
- **H3:** The SNN does this with much less energy per estimate (SynOps or measured on neuromorphic hardware) than an equivalent ANN (CNN+GRU).

---

## 2. System overview

```
 Star catalog ──► Sky model (unit vectors + magnitudes, epoch-corrected)
                        │
 Attitude dynamics ──► q(t), ω(t)  (episode generator)
                        │
                  Camera renderer  (projection, PSF, smear, noise, distortion, stray light)
                        │   frames @ f Hz   (or events)
                        ▼
                  Input encoding  (direct current / rate / event / delta)
                        │
                  CSNN backbone (stateful LIF, persists across frames)
                        │
                  Readout head ──► R̂(t) (+ ω̂(t), uncertainty)
                        │
                  Loss vs ground truth, truncated BPTT over the episode window
```

The "environment" is a vectorized, GPU-batched simulator with a gym-style `reset()` / `step()` interface. Each `step()` returns the next frame and the ground-truth attitude. Training reads from an endless stream of fresh episodes, so every episode is new data.

---

## 3. Work packages

### WP1: Sky model and catalog
- Source: **Hipparcos** (~118k stars, good astrometry) or **Tycho-2** (~2.5M) cut at the sensor's limiting magnitude. Yale BSC (~9k, V<6.5) is enough for a quick prototype. Gaia DR3 is overkill unless you go below mag ~9.
- Apply proper motion to the mission epoch. Aberration and parallax are second order and can be ignored at first.
- Convert V-magnitude to sensor-band flux (a simple color correction from B−V is enough).
- Precompute a spatial index (HEALPix or a k-d tree on unit vectors) so per-frame FOV queries are fast.
- Optional: planets, Moon, and Sun/Earth as stray-light sources or exclusion zones.

### WP2: Camera / render model
You don't need a 3D engine for stars. They sit at infinity, so rendering is just rotation, pinhole projection, then drawing a PSF. That is far faster than Blender or Unreal and easy to batch on GPU. Use a full engine only if you want Earth limb, spacecraft structure in the FOV, or realistic glare.
- Pinhole plus radial distortion; parameters: FOV, resolution, focal length, pixel pitch.
- Gaussian (or defocused) PSF with sub-pixel placement. Defocus to ~2–3 px FWHM, as real trackers do.
- **Motion smear:** integrate the PSF along the path traced during the exposure (critical for the temporal story).
- Noise: photon shot noise, read noise, dark current, hot pixels, cosmic-ray hits, background level.
- Nuisances: false stars, missing stars, stray light gradients, Sun/Moon in or near the FOV.
- Domain randomization ranges for every parameter, so sim-to-real is possible later.

### WP3: Episode / dynamics generator
- Ground truth: attitude quaternion q(t) and body rate ω(t) from rigid-body kinematics, integrated at a rate higher than the frame rate (for smear).
- Mix of trajectory types:
  - inertial hold with jitter
  - LEO nadir-pointing (~0.06 °/s)
  - slews (bang-bang or eigen-axis, 0.5–3 °/s)
  - tumbling or detumble (up to ~5–10 °/s, where trackers fail)
- Initial attitudes sampled uniformly on SO(3), so every episode starts lost-in-space.
- Episode length: e.g. 10–60 s at frame rate f, giving 100–600 frames.
- Curriculum: start with slow rates, low noise, and many stars, then widen the ranges.

### WP4: Input encoding
See Decision D3. Options:
- **Direct (analog) input:** the frame drives the first conv layer as an input current. Simplest and works well.
- **Rate / Poisson coding:** spikes proportional to intensity, with T sub-steps per frame. Expensive and noisy.
- **Event (DVS) simulation:** log-intensity change events between rendered sub-frames (v2e-style). Fits SNNs best, but a static star field produces **no events** at zero angular rate, which matters for inertial hold.
- **Hybrid:** low-rate frames plus events.

### WP5: Model
- Backbone: a small CSNN (e.g. 4–6 conv LIF layers, stride/pool down to a coarse grid) with **stateful neurons that are not reset between frames**. Add explicit recurrent spiking layers (RSNN / adaptive LIF) before the readout for longer memory.
- Readout: non-spiking leaky integrator (membrane potential) feeding a continuous regression head.
- **Rotation output:** do not regress raw quaternions (q ≡ −q discontinuity). Use the 6D representation (Zhou et al. 2019) or 9D + SVD orthogonalization (Levinson et al. 2020).
  - Loss: geodesic angle on SO(3).
  - Optional uncertainty: matrix-Fisher or Bingham NLL, which is useful for filtering.
- Auxiliary heads: angular rate ω̂ and a "confidence / lost" flag.
- Architectural concern: a single network that maps the entire sky to attitude has to **memorize the catalog in its weights**. Expect degree-level accuracy from pure regression unless capacity is large. See D2 for the hybrid option.

### WP6: Training
- Supervised: the sim provides labels at every step, so the "environment" is a data generator, not an RL environment (see D5).
- Surrogate-gradient BPTT, truncated to K frames (e.g. 16–64), with state carried across windows (TBPTT, detaching between windows).
- Batched: N parallel environments (e.g. 64–512), each in a different episode, stepping in lockstep.
- Loss weighted over time, with a lower weight in the first frames (acquisition) and the full weight once tracking.
- Regularizers: spike-rate penalty (energy), firing-rate targets per layer.
- Frameworks: snnTorch / SpikingJelly / Norse (research), with export to Lava (Loihi 2) or Sinabs (SynSense) if hardware is targeted (D7).

### WP7: Baselines
1. **Classical pipeline:** threshold + centroiding → star ID (Tetra3 / pyramid) → QUEST/ESOQ → MEKF tracking. This sets the accuracy ceiling.
2. **ANN, same topology:** CNN + GRU/LSTM, trained identically. Isolates the cost and benefit of spiking.
3. **SNN without temporal state** (reset every frame). Isolates H2.
4. Optional: SNN front end (detection/centroid heat map) + classical back end (D2 hybrid).

### WP8: Evaluation
- Accuracy: cross-boresight and roll error (arcsec), reported separately, since roll is typically 5–10× worse. Report median, 95th percentile, and max.
- Lost-in-space: success rate and **time-to-first-valid-attitude**.
- Robustness sweeps: angular rate, noise level, false/missing stars, stray light, star count in FOV.
- Temporal: error vs. frame index within an episode, recovery after occlusion (e.g., Sun in FOV for 2 s).
- Efficiency: SynOps/estimate, spike sparsity, latency; energy on hardware if available.
- Generalization: unseen trajectory types, unseen noise/optics parameters, and later real images (night-sky captures or a lab star simulator). **Note:** sky regions cannot be held out the way images are in normal vision tasks. The network must see the whole sky, so tests target conditions, not locations.

### WP9: Sim-to-real (later phase)
- Real night-sky frames from a ground camera with astrometric ground truth (plate solving via astrometry.net or Tetra3).
- A public star-tracker image set if one exists for your sensor class (D1).
- Optional: a monitor- or collimator-based star simulator for hardware in the loop.

---

## 4. Phasing

| Phase | Deliverable | Exit criterion |
|---|---|---|
| 0 | Decisions below locked; sensor spec sheet | Signed-off spec |
| 1 | Catalog + renderer + dynamics, vectorized env, visual sanity checks | Renders match plate-solved real images within ~1 px; ≥1k frames/s batched |
| 2 | Classical baseline running in env | Arcsec-level tracking in nominal conditions |
| 3 | ANN (CNN+GRU) baseline | Converges; establishes learned-model accuracy |
| 4 | CSNN with temporal state | Matches ANN within target; H2 ablation |
| 5 | Robustness, curriculum, energy measurement | Full eval sweep |
| 6 | Sim-to-real + (optional) hardware deployment | Real-image results |

Do the ANN baseline before the SNN. If the ANN cannot learn the task in your env, the problem is the task formulation or the sim, not spiking.

---

## 5. Decisions to make BEFORE building the env/training pipeline

Each item has a recommended default.

| # | Decision | Why it blocks the env | Recommended default |
|---|---|---|---|
| **D1** | **What "online star-tracking dataset" means.** A star *catalog* (Hipparcos/Tycho), or an existing *image* dataset of real tracker frames? | Sets whether the sim is the only data source or a real-data loader is needed too | Hipparcos catalog → own renderer; real images only for eval later |
| **D2** | **End-to-end vs. hybrid.** Does the SNN output attitude directly, or does it do detection/ID and hand off to a classical solver? | Changes labels (attitude vs. centroid heat maps / star IDs), loss, and achievable accuracy (degrees vs. arcsec) | Start end-to-end for the research question; keep hybrid as a planned comparison |
| **D3** | **Sensor modality: frame camera vs. event camera (vs. both).** | Completely different renderer and input encoding; event input gives no signal at zero rate | Frame renderer with direct input first; event simulation as an extension (render sub-frames so events can be added later) |
| **D4** | **Temporal structure.** One SNN timestep per frame, or T inner timesteps per frame? Is state ever reset? | Determines compute per step, BPTT memory, and the env/model step contract | 1–4 inner steps per frame, state persistent across the episode, TBPTT window 32 frames |
| **D5** | **"Training continuously":** (a) an endless stream of fresh sim episodes during training, or (b) on-orbit online learning without ground truth? Or RL? | (a) is standard supervised training. (b) needs a self-supervised signal (gyro consistency, reprojection) and a different design. RL only makes sense if the agent takes actions | (a) now; design the env so (b) can be added (e.g., expose gyro measurements) |
| **D6** | **Sensor spec:** FOV, resolution, limiting magnitude, frame rate, exposure time | Sets catalog cut, stars-per-frame (need ≥3–4 reliably), smear, and network input size | FOV 15–20°, 256–512 px, mag ≤ 6.0–6.5, **10 Hz** (configurable 1–30 Hz), 50–100 ms exposure |
| **D7** | **Hardware target** (none / Loihi 2 / Akida / SynSense / FPGA) | Constrains neuron model, weight precision, layer types, and framework | Hardware-agnostic in snnTorch/SpikingJelly; avoid ops that don't map to neuromorphic chips (no batch-norm at inference, use quantization-aware training later) |
| **D8** | **Accuracy target and scope:** lost-in-space + tracking, or tracking only (given an initial attitude)? | Tracking-only is much easier and changes episode init and loss | Both, reported separately; tracking-only as a fallback if LIS doesn't converge |
| **D9** | **Output representation and uncertainty** | Sets the head and loss | 6D or 9D+SVD rotation, geodesic loss, + ω̂ head; matrix-Fisher uncertainty as phase-5 add-on |
| **D10** | **Rate envelope and trajectory mix** | Sets dynamics generator and smear model | 0–3 °/s nominal, up to 10 °/s stress |
| **D11** | **Renderer tech:** custom GPU tensor renderer vs. game engine (Blender/Unreal/Isaac) | Throughput: online training needs ~10³–10⁴ frames/s | Custom PyTorch renderer on GPU; game engine only if Earth/structure/glare become important |
| **D12** | **Compute budget** | Number of parallel envs, model size, run length | Define GPU type/hours up front |

### The two to settle first
1. **D2 (end-to-end vs. hybrid)** and **D8 (accuracy target).** Pure regression networks for star trackers usually land at tenths of a degree to degrees, while classical trackers reach arcseconds. Decide whether the paper's claim is energy-efficient robust tracking at moderate accuracy, or competitive accuracy (which almost certainly needs a hybrid or a centroid-level output).
2. **D3 (frames vs. events).** It changes the renderer, the encoding, and the story for why an SNN is the right choice. Even if you start with frames, render at a sub-frame rate so event simulation can be added without rewriting the env.

---

## 6. Risks

| Risk | Mitigation |
|---|---|
| Network can't memorize the whole-sky mapping at useful accuracy | Hybrid output (D2); larger readout; tracking-only fallback; per-region heads |
| Downsampling destroys sub-pixel centroid info | Keep early layers at full resolution; heat-map / soft-argmax heads |
| Surrogate BPTT over long episodes is unstable or memory-heavy | TBPTT, adaptive LIF, gradient clipping, curriculum on episode length |
| Sparse input (few bright pixels) → dead neurons | Per-layer firing-rate regularization, input normalization, threshold init |
| Sim-to-real gap (PSF, noise, stray light) | Heavy domain randomization; early check against real night-sky frames |
| Renderer is the bottleneck for online training | GPU-vectorized rendering; render only stars in the FOV with local PSF patches |

---

## 7. Proposed repo layout

```
SNN_Star_Tracker/
  data/catalogs/          # Hipparcos/Tycho cuts (not committed)
  startrack/
    sky/                  # catalog loading, epoch propagation, FOV index
    render/               # camera model, PSF, smear, noise, events
    dynamics/             # attitude trajectories, episode sampler
    env/                  # vectorized StarTrackerEnv (reset/step), configs
    models/               # csnn.py, ann_baselines.py, heads (6D/SVD)
    classical/            # centroiding, star ID, QUEST, MEKF baseline
    train/                # TBPTT loop, losses, curriculum
    eval/                 # metrics, sweeps, plots
  configs/                # sensor + training YAMLs (D6, D4, D10)
  notebooks/              # sanity checks / visualizations
```
