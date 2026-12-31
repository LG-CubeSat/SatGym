/* One thread runs everything here, so locks do nothing and no watchdog thread starts. */
#ifndef CS_PTHREAD_H
#define CS_PTHREAD_H

#include <time.h>

typedef int cs_mutex_t;
typedef int cs_thread_t;
#define pthread_mutex_t cs_mutex_t
#define pthread_t cs_thread_t
#define pthread_attr_t cs_thread_t
#define PTHREAD_MUTEX_INITIALIZER 0
#define PTHREAD_CREATE_DETACHED 1

static inline int cs_nothing(void *x) { (void)x; return 0; }
#define pthread_mutex_lock cs_nothing
#define pthread_mutex_unlock cs_nothing
#define pthread_attr_init cs_nothing
#define pthread_attr_destroy cs_nothing
#define pthread_attr_setdetachstate(attr, state) cs_nothing(attr)
#define pthread_create(thread, attr, code, argument) ((void)(code), cs_nothing(thread))

#ifndef CLOCK_MONOTONIC
#define CLOCK_MONOTONIC 1
#endif
#define clock_gettime(clock, time) cs_nothing(time)
#define sleep(seconds) ((void)(seconds))

#endif
