# Phase 2: star camera and app

The simulator now produces raw star camera images, and an app shows a run while it happens.

![Twelve random views from the star_camera scenario, brightened](images/star_camera_frames.jpg)

*Twelve spacecraft with random orbits and attitudes. Two look at the sunlit Earth and are fully
saturated, two see its edge, and eight see stars. The black dots on white are dead pixels.*

## The app

Double-click `start_app.bat`, or run `cubesat-adcs app`. It opens http://127.0.0.1:8050 and
accepts connections from this computer only.

![The app running the star camera scenario](images/app.jpg)

- **Simulate:** choose a scenario, press Play, and watch attitude, orbit, camera images, sensor
  errors and charts. "Mark known stars" circles where catalogue stars should be. "Edit scenario"
  changes any value for this run.
- **Progress:** the state of each phase and the latest validation results, with a button to run
  the checks again.

With the camera on, one spacecraft runs at about 3 times real time, whatever speed is selected.
The app shows the actual speed.

## Use

```
cubesat-adcs simulate configs/scenarios/star_camera.yaml --duration 10 --frames
```

`--frames` saves 16-bit PNG files in `runs/.../frames/camera/<spacecraft>/<time in ms>.png`. In
Python, `obs["camera"].value` is a `uint16` tensor [spacecraft, height, width]. Its timestamp is
the middle of the exposure.

`preset:camera_mock` stands in for the real camera until one is chosen: 20° field, 512x512 pixels,
typical values, not a real product. Three ways to change it:

- **For one run:** press "Camera settings" in the app, edit, and press Apply.
- **For one scenario:** override any value in the scenario file.
- **For every scenario:** edit `src/cubesat_adcs/presets/camera_mock.yaml`, which lists every setting
  with its unit.

## What is modelled

| Part | Model |
|---|---|
| Stars | Hipparcos stars down to magnitude 8.5 by default (about 60,000), with proper motion and aberration. Brightness follows star colour and the camera's wavelength band |
| Lens | Pinhole with radial and tangential distortion, Gaussian blur integrated over each pixel, defocus, vignetting |
| Motion | Stars and bodies smear along the true attitude during the exposure |
| Bodies | Ellipsoidal Earth with day, night and a glowing edge; Moon with phase; Sun. All hide stars |
| Unwanted light | Glare from the Sun, Moon and sunlit ground; ghost reflections; obstructions; sky background |
| Detector, always in the same place | Hot and dead pixels, pixels noisier than others, column stripes, pixel-to-pixel sensitivity and dark current |
| Detector, new in every image | Shot and read noise, row stripes, radiation tracks, saturation, bit depth. Blinking pixels stay at one of two levels for about a second |
| Star errors | Catalogue stars that a given camera never sees, and false stars such as planets, satellites and debris. False stars have a place in the sky and stay there or drift slowly |
| Calibration | The lens has moved a little since it was calibrated, and star trackers only know the calibration |

Setting a value to zero or false switches that effect off. `Renderer(layers=...)` replaces how
Earth, Moon and Sun are drawn, for example with a textured Earth.

## Results

All 26 checks in the [validation report](validation/report.md) pass, 9 of them new:

| Check | Result | Limit |
|---|---|---|
| Star position against astropy, worst of 606 | 0.0013 px | 0.05 px |
| Gain from a photon transfer curve | 0.05% off | 5% |
| Read noise from the same curve | 0.1% off | 5% |
| CPU and GPU images without noise | at most 1 count apart | 1 count |
| Earth's edge against geometry | 0.006 px | 0.5 px |
| Moon's radius | 0.4% off | 1% |
| Full Moon brightness | 0.02 mag off | 0.15 mag |
| Sunlight in the camera's band | 2.7% off | 10% |
| Time per 512x512 frame on the GPU | 0.18 ms (5,500 frames/s) | 0.2 ms (5,000 frames/s) |

**Speed depends on the cameras.** The 5,500 frames/s is for 256 cameras with the same lens and no
rotation. With a different lens offset for each camera and slow rotation it is about 4,900, just
under the target. Drawing 256 frames at a time instead of 512 gives 4,000 to 4,700. All were
measured on an RTX 5090 that another program was also using. A batch of 512 needs about 6 GB of
GPU memory.

## Limits

- The Earth has one brightness everywhere: no clouds, oceans or city lights.
- Planets, the Milky Way and lunar eclipses are missing. Planets matter most, because a tracker can
  mistake one for a star.
- Glare strength is a plausible guess. It depends on the real baffle and needs a measurement.
- Blur is the same across the image and does not apply to the edges of the Earth, Moon and Sun.
- All pixels are exposed at once. A rolling shutter is not modelled.
- Bright pixels do not spill into their neighbours.
- No comparison with real images has been made yet.
