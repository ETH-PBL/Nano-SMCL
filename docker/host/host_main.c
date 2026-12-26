/* Runs the authors' offline function test_sequential_from_file() on a PC.
 *
 * usage: smcl_host SEED OUTPUT_FILE [tof_only] [free_threads]
 *   tof_only      sets every detection confidence to 0, so that the semantic
 *                 update leaves all weights unchanged
 *   free_threads  multi-core build: let the eight threads run freely. By
 *                 default they take turns between barriers (repeatable).
 */
#include "pmsis.h"
#include "gaplib/fs_switch.h"
#include "best_float32Kernels.h"
#include <pthread.h>
#include <time.h>

extern uint32_t random_int;
extern float detection_input[][62];
extern const int host_detection_rows;
void test_sequential_from_file(void);

/* --- eight cluster cores as threads --- */
static __thread uint32_t core_id;
static int free_threads;
static int team, turn;
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t changed = PTHREAD_COND_INITIALIZER;
static pthread_barrier_t barrier;

struct core_arg { uint32_t id; void (*entry)(void *); void *arg; };

static void wait_turn(void)
{
    pthread_mutex_lock(&lock);
    while (turn != (int)core_id)
        pthread_cond_wait(&changed, &lock);
    pthread_mutex_unlock(&lock);
}

static void pass_turn(void)
{
    pthread_mutex_lock(&lock);
    turn = (turn + 1) % team;
    pthread_cond_broadcast(&changed);
    pthread_mutex_unlock(&lock);
}

static void *core_run(void *p)
{
    const struct core_arg *a = p;
    core_id = a->id;
    if (free_threads) {
        pthread_barrier_wait(&barrier);
        a->entry(a->arg);
    } else {
        wait_turn();
        a->entry(a->arg);
        pass_turn();
    }
    return NULL;
}

uint32_t pi_core_id(void) { return core_id; }

void pi_cl_team_barrier(void)
{
    if (free_threads) {
        pthread_barrier_wait(&barrier);
    } else {
        pass_turn();
        wait_turn();
    }
}

void pi_cl_team_fork(int cores, void (*entry)(void *), void *arg)
{
    pthread_t threads[8];
    struct core_arg args[8];
    if (cores > 8)
        abort();
    team = cores;
    turn = 0;
    pthread_barrier_init(&barrier, NULL, (unsigned)cores);
    for (int i = 0; i < cores; ++i) {
        args[i] = (struct core_arg){(uint32_t)i, entry, arg};
        if (pthread_create(&threads[i], NULL, core_run, &args[i]) != 0)
            abort();
    }
    for (int i = 0; i < cores; ++i)
        pthread_join(threads[i], NULL);
    pthread_barrier_destroy(&barrier);
}

struct pi_cluster_task *pi_cluster_task(struct pi_cluster_task *task, void (*entry)(void *), void *arg)
{
    task->entry = entry;
    task->arg = arg;
    return task;
}

void pi_cluster_send_task_to_cl(struct pi_device *dev, struct pi_cluster_task *task)
{
    (void)dev;
    task->entry(task->arg);
}

uint32_t pi_time_get_us(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (uint32_t)(t.tv_sec * 1000000LL + t.tv_nsec / 1000);
}

/* --- files --- */
static const char *output_file;

FILE *host_open_write(const char *name)
{
    (void)name; /* smcl.c always asks for predictions_4096_0.txt */
    FILE *f = fopen(output_file, "w");
    if (f == NULL) {
        perror(output_file);
        exit(2);
    }
    return f;
}

/* Declared in MCL_utils.h and called by the offline mode, but defined nowhere
 * in the repository. */
int WriteRowToFile(void *file, unsigned int size, char *row)
{
    return (int)fwrite(row, 1, size, (FILE *)file);
}

/* --- never reached in the offline mode --- */
AT_L2_POINTER best_float32_L2_Memory_Dyn;
int best_float32CNN_Construct(void) { return -1; }
int best_float32CNN(unsigned char *in, signed char *out1, unsigned char *out2)
{
    (void)in; (void)out1; (void)out2;
    return -1;
}
void gpio_init(void) {}
void spi_slave_driver_init(void) {}
void spi_exchange_blocking(void *tx, void *rx, size_t len) { (void)tx; (void)rx; (void)len; }

int main(int argc, char **argv)
{
    if (argc < 3) {
        fprintf(stderr, "usage: %s SEED OUTPUT_FILE [tof_only] [free_threads]\n", argv[0]);
        return 2;
    }
    random_int = (uint32_t)strtoul(argv[1], NULL, 10);
    output_file = argv[2];
    for (int i = 3; i < argc; ++i) {
        if (strcmp(argv[i], "tof_only") == 0) {
            for (int row = 0; row < host_detection_rows; ++row)
                for (int k = 0; k < 10; ++k)
                    detection_input[row][2 + 6 * k + 5] = 0.0f;
        } else if (strcmp(argv[i], "free_threads") == 0) {
            free_threads = 1;
        }
    }
    test_sequential_from_file();
    return 0;
}
