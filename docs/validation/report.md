# Validation report

Written by `cubesat-adcs validate`. Every reference is independent of the simulator.

| Check | Measured | Limit | Result | Reference |
|---|---|---|---|---|
| LG body rate left after 3000 s of B-dot, worst of 8 | 8.4 % | 20 % | pass | start 6.3 deg/s; 6.3 deg/s uncontrolled |
| J2 nodal regression rate | 0.2 % | 1 % | pass | first-order secular theory |
| Torque-free angular momentum drift, one orbit | 6.5e-14  | 1e-08  | pass | conservation law |
| Torque-free rotational energy drift, one orbit | 8.5e-14  | 1e-08  | pass | conservation law |
| Gyro Allan deviation, 0.01-200 s | 3.8 % | 10 % | pass | configured values |
| Eclipse penumbra entry and exit | 0.13 s | 1 s | pass | conical shadow |
| Eclipse umbra entry and exit | 0.15 s | 1 s | pass | conical shadow |
| Sun direction, 40 dates in 2025-2029 | 2.1e-06 deg | 0.01 deg | pass | astropy |
| Moon direction, 40 dates in 2025-2029 | 0.0019 deg | 0.01 deg | pass | astropy |
| Earth orientation, 40 dates in 2025-2029 | 0.0026 deg | 0.01 deg | pass | ERFA IAU 2006 |
| Magnetic field vector, polar orbit | 0.089 % | 1 % | pass | IGRF-14, ppigrf |
| Air density over one orbit | 0.23 % | 1 % | pass | NRLMSISE-00, pymsis |
| Gravity gradient force and torque | 0.00065 % | 1 % | pass | hand formula |
| Residual dipole force and torque | 9.7e-09 % | 1 % | pass | hand formula |
| Drag force and torque | 0.017 % | 1 % | pass | hand formula |
| Solar pressure force and torque | 0.51 % | 1 % | pass | hand formula |
| Start position from a TLE | 0.61 m | 20 m | pass | sgp4 and astropy frames |
| Star image position, worst of 606 | 0.0013 px | 0.05 px | pass | astropy WCS |
| Camera gain | 0.049 % | 5 % | pass | photon transfer curve |
| Camera read noise | 0.097 % | 5 % | pass | photon transfer curve |
| Moon radius in the image | 0.37 % | 1 % | pass | geometry |
| Full Moon brightness | 0.017 mag | 0.15 mag | pass | Allen's tables |
| Earth horizon, equator and pole | 0.006 px | 0.5 px | pass | tangent to an ellipse |
| Sunlight in the camera's band | 2.7 % | 10 % | pass | solar constant |
| CPU and GPU frames without noise | 1 counts | 1 counts | pass | each other |
| Time per 512x512 frame on the GPU | 0.17 ms | 0.2 ms | pass | target 5,000 frames/s; got 5,751 |
| Injected noise | 0.0013 % | 3 % | pass | configured size |
| Injected offset at half severity | 0.37 % | 3 % | pass | configured size |
| Drift half way through its ramp | 0.23 % | 3 % | pass | configured ramp |
| Lost samples at 30% severity | 0.058 points | 3 points | pass | configured rate |
| Same seed, episode differs by | 0  | 0  | pass | alone, and other processes |
| Trajectories found in two splits | 0  | 0  | pass | contents of each split |
| Filter errors beyond its 3 sigma, 3U with all sensors | 0.076 % | 1 % | pass | truth, 128 new spacecraft for 60 s, answering 89% of the time and 95% at the end (0.27% outside if perfectly normal) |
| Filter errors beyond its 3 sigma, LG | 0.25 % | 1 % | pass | truth, 64 new spacecraft for 240 s, answering 59% of the time and 83% at the end (0.27% outside if perfectly normal) |
| Filter errors beyond its 3 sigma, LG while its coils steer | 0.041 % | 1 % | pass | truth, 32 new spacecraft for 480 s, answering 76% of the time and 100% at the end (0.27% outside if perfectly normal) |
| Star images not solved | 0 % | 1 % | pass | 256 random views over 25 deg from the Sun |
| Star images solved wrongly | 0  | 0  | pass | truth |
| Star tracker error, median | 6.1 arcsec | 10 arcsec | pass | truth |
| GPU physics on cuda, train_demo: position | 0.0086 mm | 0.1 mm | pass | Basilisk, 60 s |
| GPU physics on cuda, train_demo: attitude | 1.6e-05 deg | 0.001 deg | pass | Basilisk, 60 s |
| GPU physics on cuda, train_demo: field | 0.032 nT | 0.1 nT | pass | Basilisk, 60 s |
| GPU physics on cuda, train_demo: density | 0.25 % | 0.5 % | pass | Basilisk, 60 s |
| GPU physics on cuda, train_lg: position | 0.0087 mm | 0.1 mm | pass | Basilisk, 60 s |
| GPU physics on cuda, train_lg: attitude | 4.5e-05 deg | 0.001 deg | pass | Basilisk, 60 s |
| GPU physics on cuda, train_lg: field | 0.032 nT | 0.1 nT | pass | Basilisk, 60 s |
| GPU physics on cuda, train_lg: density | 0.25 % | 0.5 % | pass | Basilisk, 60 s |

![gyro allan](gyro_allan.png)

![kalman train 3u](kalman_train_3u.png)

![kalman train lg](kalman_train_lg.png)

![kalman train lg flying](kalman_train_lg_flying.png)

![lg detumble](lg_detumble.png)

![magnetic field](magnetic_field.png)

![nodal regression](nodal_regression.png)

![photon transfer](photon_transfer.png)

![star positions](star_positions.png)
