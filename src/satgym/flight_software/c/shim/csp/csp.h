/* The satellite's bus, unplugged. The flight software only uses it to announce a reset. */
#ifndef CS_CSP_H
#define CS_CSP_H

#include <stddef.h>
#include <stdint.h>

typedef struct { int unused; } csp_conn_t;
typedef struct { uint16_t length; uint8_t data[256]; } csp_packet_t;
#define CSP_PRIO_NORM 2
#define CSP_O_NONE 0
static inline csp_conn_t *csp_connect(int prio, int to, int port, int timeout, int options) {
    (void)prio; (void)to; (void)port; (void)timeout; (void)options;
    return NULL;
}
static inline csp_packet_t *csp_buffer_get(size_t size) { (void)size; return NULL; }
static inline void csp_send(csp_conn_t *conn, csp_packet_t *packet) { (void)conn; (void)packet; }
static inline void csp_close(csp_conn_t *conn) { (void)conn; }

#endif
