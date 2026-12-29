/* The few FreeRTOS calls that the ADCS tasks use, run one after another in a single thread.
 * See ../library.c. */
#ifndef CS_FREERTOS_H
#define CS_FREERTOS_H

#include <stddef.h>
#include <stdint.h>

typedef uint32_t TickType_t;
typedef int32_t BaseType_t;
typedef uint32_t UBaseType_t;
typedef uint32_t StackType_t;
typedef struct { int unused; } StaticTask_t;
typedef struct cs_task *TaskHandle_t;
typedef void (*TaskFunction_t)(void *);
typedef struct {
    uint8_t *storage;
    UBaseType_t size;
    int full;
} StaticQueue_t;
typedef StaticQueue_t *QueueHandle_t;

#define pdTRUE 1
#define pdFALSE 0
#define pdPASS 1
#define portMAX_DELAY 0xFFFFFFFFU
#define pdMS_TO_TICKS(ms) ((TickType_t)(ms))

TaskHandle_t xTaskCreateStatic(TaskFunction_t code, const char *name, uint32_t depth, void *argument,
                               UBaseType_t priority, StackType_t *stack, StaticTask_t *task);
TickType_t xTaskGetTickCount(void);
BaseType_t xTaskDelayUntil(TickType_t *previous, TickType_t increment);
BaseType_t xTaskNotifyWait(uint32_t clear_in, uint32_t clear_out, uint32_t *value, TickType_t wait);
UBaseType_t uxTaskGetStackHighWaterMark(TaskHandle_t task);
QueueHandle_t xQueueCreateStatic(UBaseType_t length, UBaseType_t size, uint8_t *storage,
                                 StaticQueue_t *queue);
BaseType_t xQueueReceive(QueueHandle_t queue, void *item, TickType_t wait);
BaseType_t xQueueOverwrite(QueueHandle_t queue, const void *item);
UBaseType_t uxQueueMessagesWaiting(QueueHandle_t queue);

#endif
