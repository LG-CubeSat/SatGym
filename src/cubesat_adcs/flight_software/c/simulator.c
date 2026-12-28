/* Stands in for the flight software's own adcs_simulator.c. Same functions, but the spacecraft
 * lives in cubesat_adcs at the other end of cs_exchange(). */
#include "simulation/adcs_simulator.h"

#include <string.h>

#include "link.h"
#include "manager/adcs_manager.h"

static cs_sensors_t now;
static adcs_magnetorquer_command_t coils;
static uint32_t faults;
static int64_t clock_correction_us;

adcs_result_t adcs_simulator_init(const adcs_simulator_config_t *config) {
    (void)config; /* the scenario decides */
    memset(&coils, 0, sizeof(coils));
    faults = 0U;
    clock_correction_us = 0;
    return adcs_simulator_step(0.0F);
}

adcs_result_t adcs_simulator_step(float dt_s) {
    static adcs_manager_state_t state; /* large, and task stacks are small */
    cs_command_t command;
    cs_sensors_t next;

    adcs_manager_get_state(&state);
    memset(&command, 0, sizeof(command));
    command.magic = CS_COMMAND_MAGIC;
    command.dt_s = dt_s;
    command.enabled = coils.enabled;
    memcpy(command.dipole_a_m2, coils.dipole_a_m2, sizeof(command.dipole_a_m2));
    command.mode = (uint32_t)state.mode;
    command.faults = state.health.active_faults;
    command.attitude_valid = state.latest_attitude.valid;
    memcpy(command.quaternion_xyzw, state.latest_attitude.quaternion, sizeof(command.quaternion_xyzw));
    memcpy(command.rate_rad_s, state.latest_attitude.angular_rate_rad_s, sizeof(command.rate_rad_s));
    if (cs_exchange(&command, &next) != 0 || next.magic != CS_SENSORS_MAGIC) {
        return ADCS_RESULT_UNAVAILABLE;
    }
    now = next;
    return ADCS_RESULT_OK;
}

static adcs_result_t read_sensor(uint32_t bit, uint32_t fault, uint64_t *time_us) {
    *time_us = now.time_us;
    return (now.valid & bit) != 0U && (faults & fault) == 0U ? ADCS_RESULT_OK
                                                             : ADCS_RESULT_UNAVAILABLE;
}

adcs_result_t adcs_simulator_read_imu(
    uint64_t *timestamp_us, float rate[ADCS_VECTOR_LENGTH], float acceleration[ADCS_VECTOR_LENGTH]) {
    memcpy(rate, now.rate_rad_s, sizeof(now.rate_rad_s));
    memcpy(acceleration, now.acceleration_m_s2, sizeof(now.acceleration_m_s2));
    return read_sensor(1U, ADCS_SIM_FAULT_IMU, timestamp_us);
}

adcs_result_t adcs_simulator_read_magnetometer(
    uint64_t *timestamp_us, float field[ADCS_VECTOR_LENGTH]) {
    memcpy(field, now.field_t, sizeof(now.field_t));
    return read_sensor(4U, ADCS_SIM_FAULT_MAGNETOMETER, timestamp_us);
}

adcs_result_t adcs_simulator_read_sun_sensor(
    uint64_t *timestamp_us, float sun[ADCS_VECTOR_LENGTH], float *irradiance) {
    memcpy(sun, now.sun, sizeof(now.sun));
    *irradiance = now.irradiance_w_m2;
    return read_sensor(8U, ADCS_SIM_FAULT_SUN_SENSOR, timestamp_us);
}

adcs_result_t adcs_simulator_set_magnetorquer(const adcs_magnetorquer_command_t *command) {
    if (command == NULL) {
        return ADCS_RESULT_INVALID_ARGUMENT;
    }
    if ((faults & ADCS_SIM_FAULT_ACTUATOR) != 0U) {
        return ADCS_RESULT_UNAVAILABLE;
    }
    coils = *command;
    return ADCS_RESULT_OK;
}

/* The drivers only ask whether a truth exists. There is none to give them. */
adcs_result_t adcs_simulator_get_truth(adcs_simulator_truth_t *truth) {
    memset(truth, 0, sizeof(*truth));
    return now.magic == CS_SENSORS_MAGIC ? ADCS_RESULT_OK : ADCS_RESULT_NOT_INITIALIZED;
}

adcs_result_t adcs_simulator_get_orbit(adcs_orbit_state_t *orbit) {
    memset(orbit, 0, sizeof(*orbit));
    orbit->unix_time_us = adcs_simulator_get_unix_time_us();
    memcpy(orbit->position_eci_m, now.position_eci_m, sizeof(now.position_eci_m));
    memcpy(orbit->velocity_eci_m_s, now.velocity_eci_m_s, sizeof(now.velocity_eci_m_s));
    orbit->valid = (now.valid & 16U) != 0U;
    return orbit->valid ? ADCS_RESULT_OK : ADCS_RESULT_UNAVAILABLE;
}

uint64_t adcs_simulator_get_time_us(void) { return now.time_us; }

uint64_t adcs_simulator_get_unix_time_us(void) {
    return now.unix_time_us + (uint64_t)clock_correction_us;
}

adcs_result_t adcs_simulator_set_unix_time(uint64_t unix_time_us) {
    clock_correction_us = (int64_t)(unix_time_us - now.unix_time_us);
    return ADCS_RESULT_OK;
}

void adcs_simulator_set_faults(uint32_t fault_mask) { faults = fault_mask; }
uint32_t adcs_simulator_get_faults(void) { return faults; }
