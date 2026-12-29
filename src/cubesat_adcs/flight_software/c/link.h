/* What the simulator and the flight software send each other: little endian, no padding.
 * One pair is exchanged for every sensor sample. Python mirrors these in link.py. */
#ifndef CUBESAT_LINK_H
#define CUBESAT_LINK_H

#include <stdint.h>

#define CS_SENSORS_MAGIC 0x31535343U /* "CSS1" */
#define CS_COMMAND_MAGIC 0x31435343U /* "CSC1" */

#pragma pack(push, 1)
typedef struct {
    uint32_t magic;
    uint32_t valid; /* 1 gyro, 2 accelerometer, 4 magnetometer, 8 Sun, 16 orbit */
    uint64_t time_us;
    uint64_t unix_time_us;
    float rate_rad_s[3]; /* all vectors in body axes, except the orbit */
    float acceleration_m_s2[3];
    float field_t[3];
    float sun[3];
    float irradiance_w_m2;
    float position_eci_m[3];
    float velocity_eci_m_s[3];
} cs_sensors_t;

typedef struct {
    uint32_t magic;
    uint32_t enabled;
    float dt_s;
    float dipole_a_m2[3];
    uint32_t mode;
    uint32_t faults;
    uint32_t attitude_valid;
    float quaternion_xyzw[4]; /* inertial to body, as the flight software writes it */
    float rate_rad_s[3];
} cs_command_t;
#pragma pack(pop)

/* Sends the command in force and returns the sensors after dt_s. Returns 0 on success. */
int cs_exchange(const cs_command_t *command, cs_sensors_t *sensors);

#endif
