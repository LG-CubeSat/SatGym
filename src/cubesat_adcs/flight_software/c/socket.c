/* The link over TCP, for the complete flight software running in its own process with FreeRTOS.
 * It listens on this computer only, at the port in CUBESAT_ADCS_PORT (9170 by default). */
#include <arpa/inet.h>
#include <errno.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/socket.h>
#include <unistd.h>

#include "link.h"

static int peer = -1;

static int wait_for_simulator(void) {
    const char *text = getenv("CUBESAT_ADCS_PORT");
    struct sockaddr_in address = {0};
    int yes = 1;
    int door = socket(AF_INET, SOCK_STREAM, 0);

    address.sin_family = AF_INET;
    address.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    address.sin_port = htons((uint16_t)(text != NULL ? atoi(text) : 9170));
    (void)setsockopt(door, SOL_SOCKET, SO_REUSEADDR, &yes, sizeof(yes));
    if (door < 0 || bind(door, (struct sockaddr *)&address, sizeof(address)) != 0 ||
        listen(door, 1) != 0) {
        perror("[LINK] cannot listen");
        return -1;
    }
    printf("[LINK] Waiting for cubesat_adcs on port %d\n", ntohs(address.sin_port));
    fflush(stdout);
    peer = accept(door, NULL, NULL);
    (void)close(door);
    if (peer < 0) {
        return -1;
    }
    (void)setsockopt(peer, IPPROTO_TCP, TCP_NODELAY, &yes, sizeof(yes));
    return 0;
}

int cs_exchange(const cs_command_t *command, cs_sensors_t *sensors) {
    sigset_t all, before;
    size_t done = 0;
    int ok = 1;

    /* With its signals held back, FreeRTOS cannot tick, so its clock waits for the simulator. */
    (void)sigfillset(&all);
    (void)pthread_sigmask(SIG_BLOCK, &all, &before);
    if (peer < 0 && wait_for_simulator() != 0) {
        exit(1);
    }
    while (ok && done < sizeof(*command)) {
        ssize_t n = send(peer, (const char *)command + done, sizeof(*command) - done, MSG_NOSIGNAL);
        ok = n > 0;
        done += ok ? (size_t)n : 0U;
    }
    for (done = 0; ok && done < sizeof(*sensors);) {
        ssize_t n = recv(peer, (char *)sensors + done, sizeof(*sensors) - done, 0);
        ok = n > 0;
        done += ok ? (size_t)n : 0U;
    }
    if (!ok) {
        printf("[LINK] The simulator has gone. Stopping.\n");
        fflush(stdout);
        _exit(0);
    }
    (void)pthread_sigmask(SIG_SETMASK, &before, NULL);
    return 0;
}
