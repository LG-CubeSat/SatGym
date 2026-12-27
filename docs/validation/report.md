# Validation report

Written by `cubesat-adcs validate`. Every reference is independent of the simulator.

| Check | Measured | Limit | Result | Reference |
|---|---|---|---|---|
| LG body rate left after 3000 s of B-dot, worst of 8 | 7.2 % | 20 % | pass | start 6.3 deg/s; 6.3 deg/s uncontrolled |
| J2 nodal regression rate | 0.2 % | 1 % | pass | first-order secular theory |
| Torque-free angular momentum drift, one orbit | 6.5e-14  | 1e-08  | pass | conservation law |
| Torque-free rotational energy drift, one orbit | 8.5e-14  | 1e-08  | pass | conservation law |
| Gyro Allan deviation, 0.01-200 s | 3.3 % | 10 % | pass | configured values |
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

![gyro allan](gyro_allan.png)

![lg detumble](lg_detumble.png)

![magnetic field](magnetic_field.png)

![nodal regression](nodal_regression.png)
