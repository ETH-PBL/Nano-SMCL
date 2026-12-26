/* Host stand-in for the PMSIS API of the GAP9 SDK, written for this replication:
 * no code of the vendor's SDK. GPL-3.0, like this repository. The eight cluster
 * cores are POSIX threads, see host_main.c. Camera, SPI and GPIO calls exist only
 * so that smcl.c links; the offline mode never reaches them. */
#ifndef HOST_PMSIS_H
#define HOST_PMSIS_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>

#define PI_L2
#define PI_CL_L1

#define Max(a, b) (((a) > (b)) ? (a) : (b))
#define Min(a, b) (((a) < (b)) ? (a) : (b))

typedef int pi_err_t;
#define PI_OK 0

typedef struct pi_device { int unused; } pi_device_t;
typedef struct pi_evt { int unused; } pi_evt_t;
struct pi_cluster_conf { int id; };
struct pi_cluster_task { void (*entry)(void *); void *arg; };

enum { PI_FREQ_DOMAIN_FC, PI_FREQ_DOMAIN_CL, PI_FREQ_DOMAIN_PERIPH };
enum { PI_CAMERA_CMD_ON, PI_CAMERA_CMD_START, PI_CAMERA_OV5647 };

/* cluster */
void pi_cl_team_fork(int cores, void (*entry)(void *), void *arg);
void pi_cl_team_barrier(void);
uint32_t pi_core_id(void);
struct pi_cluster_task *pi_cluster_task(struct pi_cluster_task *task, void (*entry)(void *), void *arg);
void pi_cluster_send_task_to_cl(struct pi_device *dev, struct pi_cluster_task *task);

static inline void pi_cluster_send_task_to_cl_async(struct pi_device *dev, struct pi_cluster_task *task, pi_evt_t *evt)
{
    (void)evt;
    pi_cluster_send_task_to_cl(dev, task);
}
static inline void pi_cluster_task_stacks(struct pi_cluster_task *task, void *stacks, int size)
{
    (void)task; (void)stacks; (void)size;
}
static inline void pi_cluster_conf_init(struct pi_cluster_conf *conf) { conf->id = 0; }
static inline int pi_cluster_open(struct pi_device *dev) { (void)dev; return 0; }
static inline void pi_open_from_conf(struct pi_device *dev, void *conf) { (void)dev; (void)conf; }

/* events, time, frequency, memory */
static inline pi_evt_t *pi_evt_sig_init(pi_evt_t *evt) { return evt; }
static inline void pi_evt_wait(pi_evt_t *evt) { (void)evt; }
uint32_t pi_time_get_us(void);
static inline void pi_time_wait_us(int us) { (void)us; }
static inline int pi_freq_set(int domain, int freq) { (void)domain; return freq; }
static inline int pi_freq_get(int domain) { (void)domain; return 0; }
static inline void *pi_l2_malloc(size_t size) { return calloc(1, size); }
static inline void pi_l2_free(void *ptr, size_t size) { (void)size; free(ptr); }
static inline void pmsis_exit(int code) { exit(code); }

/* never reached in the offline mode */
static inline int pi_open(int what, pi_device_t **dev) { (void)what; (void)dev; return -1; }
static inline void pi_camera_control(pi_device_t *dev, int cmd, void *arg) { (void)dev; (void)cmd; (void)arg; }
static inline void pi_camera_capture_async(pi_device_t *dev, void *buf, int size, pi_evt_t *evt)
{
    (void)dev; (void)buf; (void)size; (void)evt;
}
#endif
