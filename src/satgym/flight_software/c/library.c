/* Runs the flight software's own ADCS tasks, unchanged, inside another program.
 *
 * Every task is an endless loop that ends each pass by waiting, and keeps nothing on its stack
 * between passes. So a wait can jump back here, and the next pass can start the task afresh.
 * Time only moves when cs_tick() is called, once for each 10 ms sensor sample. */
#include <setjmp.h>
#include <stdio.h>
#include <string.h>

#include "FreeRTOS.h"
#include "board_reset.h"
#include "imu.h"
#include "link.h"
#include "magnetometer.h"
#include "magnetorquer.h"
#include "manager/adcs_manager.h"
#include "manager/fault_manager.h"
#include "simulation/adcs_simulator.h"
#include "sun_sensor.h"
#include "tasks/control_task.h"
#include "tasks/estimation_task.h"
#include "tasks/housekeeping_task.h"
#include "tasks/sensor_task.h"

#ifdef _WIN32
#define EXPORT __declspec(dllexport)
/* Without a frame, longjmp() restores the registers and does not try to unwind the stack. */
#define MARK(place) _setjmp(place, NULL)
#else
#define MARK(place) _setjmp(place)
#define EXPORT __attribute__((visibility("default")))
#endif

#define TICKS_PER_SAMPLE 10U /* the sensor task runs every 10 ms */
#define MAX_TASKS 8

struct cs_task {
    TaskFunction_t code;
    void *argument;
    UBaseType_t priority;
    TickType_t wake;
    QueueHandle_t waiting; /* for something in this queue */
};

static struct cs_task tasks[MAX_TASKS];
static int task_count;
static struct cs_task *running;
static TickType_t tick;
static jmp_buf back; /* where a waiting task returns to */
static int reset_wanted;
static uint32_t resets;
static const cs_sensors_t *incoming;
static cs_command_t outgoing;

/* Tasks that are left out: they only talk to the rest of the satellite. */
TaskHandle_t xCommandHandle, xTelemetryHandle;

static void leave(void) { longjmp(back, 1); }

TaskHandle_t xTaskCreateStatic(TaskFunction_t code, const char *name, uint32_t depth, void *argument,
                               UBaseType_t priority, StackType_t *stack, StaticTask_t *task) {
    struct cs_task *t = &tasks[task_count];
    (void)name; (void)depth; (void)stack; (void)task;
    if (task_count == MAX_TASKS) {
        return NULL;
    }
    ++task_count;
    *t = (struct cs_task){code, argument, priority, tick, NULL};
    return t;
}

TickType_t xTaskGetTickCount(void) { return tick; }

BaseType_t xTaskDelayUntil(TickType_t *previous, TickType_t increment) {
    running->wake = *previous + increment;
    leave();
    return pdTRUE;
}

BaseType_t xTaskNotifyWait(uint32_t in, uint32_t out, uint32_t *value, TickType_t wait) {
    (void)in; (void)out; (void)value; (void)wait;
    return pdFALSE;
}

UBaseType_t uxTaskGetStackHighWaterMark(TaskHandle_t task) { (void)task; return 1000U; }

QueueHandle_t xQueueCreateStatic(UBaseType_t length, UBaseType_t size, uint8_t *storage,
                                 StaticQueue_t *queue) {
    if (length != 1U) {
        return NULL;
    }
    *queue = (StaticQueue_t){storage, size, 0};
    return queue;
}

BaseType_t xQueueReceive(QueueHandle_t queue, void *item, TickType_t wait) {
    if (!queue->full) {
        if (wait == 0U) {
            return pdFALSE;
        }
        running->waiting = queue;
        leave();
    }
    memcpy(item, queue->storage, queue->size);
    queue->full = 0;
    return pdPASS;
}

BaseType_t xQueueOverwrite(QueueHandle_t queue, const void *item) {
    memcpy(queue->storage, item, queue->size);
    queue->full = 1;
    return pdPASS;
}

UBaseType_t uxQueueMessagesWaiting(QueueHandle_t queue) { return queue->full ? 1U : 0U; }

void board_reset(void) {
    reset_wanted = 1;
    leave();
}

int cs_exchange(const cs_command_t *command, cs_sensors_t *sensors) {
    outgoing = *command;
    *sensors = *incoming;
    return 0;
}

/* The same steps as main() in sim_main.c, without the satellite's bus. */
static int boot(void) {
    task_count = 0;
    adcs_manager_init();
    if (adcs_simulator_init(NULL) != ADCS_RESULT_OK || imu_initialize() != IMU_OK ||
        magnetometer_initialize() != MAGNETOMETER_OK || sun_sensor_initialize() != SUN_SENSOR_OK ||
        magnetorquer_initialize() != MAGNETORQUER_OK) {
        return -1;
    }
    fault_management_set_transport_enabled(0U);
    fault_management_init();
    sensor_task_init();
    estimation_task_init();
    control_task_init();
    housekeeping_task_init();
    return 0;
}

static struct cs_task *next_task(void) {
    struct cs_task *best = NULL;
    for (int i = 0; i < task_count; ++i) {
        struct cs_task *t = &tasks[i];
        int ready = t->waiting != NULL ? t->waiting->full : t->wake <= tick;
        if (ready && (best == NULL || t->priority > best->priority)) {
            best = t;
        }
    }
    return best;
}

EXPORT int cs_start(const cs_sensors_t *sensors) {
    incoming = sensors;
    tick = 0U;
    resets = 0U;
    reset_wanted = 0;
    return boot();
}

/* Give one sensor sample, run every task that is due, and get the command that results. */
EXPORT int cs_tick(const cs_sensors_t *sensors, cs_command_t *command) {
    incoming = sensors;
    for (uint32_t i = 0U; i < TICKS_PER_SAMPLE; ++i, ++tick) {
        while ((running = next_task()) != NULL) {
            running->waiting = NULL;
            if (MARK(back) == 0) {
                running->code(running->argument);
            }
            if (reset_wanted) {
                reset_wanted = 0;
                ++resets;
                if (boot() != 0) {
                    return -1;
                }
            }
        }
    }
    /* The command and state after this pass, through the same path as the socket link. */
    if (adcs_simulator_step(0.01F) != ADCS_RESULT_OK) {
        return -1;
    }
    *command = outgoing;
    return 0;
}

EXPORT void cs_request_mode(int mode) { adcs_manager_request_mode(mode); }
EXPORT uint32_t cs_resets(void) { return resets; }
