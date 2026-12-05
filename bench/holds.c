/* holds.c: what a guest thread sees of the emulator: how fast it runs, how long and how often
 * it is held, what the guest itself counts on its cpus meanwhile, and what a read of the
 * counter, a syscall, a wake-up from another cpu, a sleep and a timer cost. Run by holds.py.
 * Usage: holds [SECONDS=3] [fifo], the time the threads of one count run, and whether they
 * run at a real-time priority, above everything of the guest but its interrupts. */
#define _GNU_SOURCE
#include <ctype.h>
#include <fcntl.h>
#include <linux/futex.h>
#include <pthread.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

#define CPUS 8 /* what the emulator gives the guest: the exploit was written for them */
#define TURNS_BETWEEN_READS 63
/* Where the ranges end in which a gap between two reads of the counter is counted. */
static const long edge[] = {5000, 20000, 50000, 100000, 300000, 1000000, 5000000};
#define RANGES (sizeof edge / sizeof *edge + 1)
static volatile int go;

static uint64_t ns(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000000000ull + t.tv_nsec;
}

static void pin(int cpu) {
    cpu_set_t set;
    CPU_ZERO(&set);
    CPU_SET(cpu, &set);
    if (sched_setaffinity(0, sizeof set, &set)) perror("sched_setaffinity");
}

static int compare(const void *a, const void *b) {
    long x = *(const long *)a, y = *(const long *)b;
    return (x > y) - (x < y);
}

static char *read_file(const char *path) {
    static char buffer[262144];
    int fd = open(path, O_RDONLY);
    if (fd < 0) return NULL;
    size_t length = 0;
    ssize_t got;
    while ((got = read(fd, buffer + length, sizeof buffer - length - 1)) > 0) length += got;
    close(fd);
    buffer[length] = 0;
    return buffer;
}

/* What the guest counts on its cpus, and its interrupts: read before and after a run. */
enum { USER, SYSTEM, IRQ, SOFTIRQ, IDLE, PARTS };
struct account {
    long long part[PARTS][CPUS];
    long long interrupts[CPUS];
    long long ticks;
};

static void accounts(struct account *to) {
    memset(to, 0, sizeof *to);
    to->ticks = sysconf(_SC_CLK_TCK);
    char *text = read_file("/proc/stat");
    if (text) {
        for (int cpu = 0; cpu < CPUS; cpu++) {
            char needle[16];
            snprintf(needle, sizeof needle, "cpu%d ", cpu);
            char *line = strstr(text, needle);
            long long user, nice, system, idle, iowait, irq, softirq, steal, guest, guest_nice;
            if (line && sscanf(line, "cpu%*d %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld",
                               &user, &nice, &system, &idle, &iowait, &irq, &softirq, &steal,
                               &guest, &guest_nice) == 10) {
                to->part[USER][cpu] = user + nice + guest + guest_nice;
                to->part[SYSTEM][cpu] = system;
                to->part[IRQ][cpu] = irq;
                to->part[SOFTIRQ][cpu] = softirq;
                to->part[IDLE][cpu] = idle + iowait;
            }
        }
    }
    text = read_file("/proc/interrupts");
    if (text) {
        char *save, *line = strtok_r(text, "\n", &save);
        while ((line = strtok_r(NULL, "\n", &save)) != NULL) {
            const char *p = strchr(line, ':');
            if (!p) continue;
            p++;
            for (int cpu = 0; cpu < CPUS; cpu++) {
                while (*p && isspace((unsigned char)*p)) p++;
                char *next;
                long long count = strtoll(p, &next, 10);
                if (next == p) break;
                to->interrupts[cpu] += count;
                p = next;
            }
        }
    }
}

struct job {
    int cpu;
    volatile int tid;
    uint64_t seconds;
    uint64_t turns, gaps[RANGES], time_in[RANGES], longest, span, ran;
    long alone; /* ns a turn costs with no read of the counter in between */
    /* What the loops add to. Volatile, or the compiler would sum the series and run no loop;
     * one to a thread, or the loops would measure the caches of the host. */
    volatile long own;
};

/* Wait for the word, pinned and, at a real-time priority, raised to it. */
static void ready(struct job *job) {
    pin(job->cpu);
    job->tid = syscall(SYS_gettid);
    while (!go) {
    }
}

/* Run for the given time, reading the counter every TURNS_BETWEEN_READS + 1 turns, and count
 * the gaps between two reads by how long they were. */
static void *watched(void *argument) {
    struct job *job = argument;
    ready(job);
    uint64_t start = ns(), last = start, end = start + job->seconds * 1000000000ull, t = start;
    while ((t = ns()) < end) {
        for (int k = 0; k < TURNS_BETWEEN_READS; k++) job->own += k;
        job->turns += TURNS_BETWEEN_READS + 1;
        uint64_t gap = t - last;
        if (gap > job->longest) job->longest = gap;
        size_t range = 0;
        while (range < RANGES - 1 && gap > (uint64_t)edge[range]) range++;
        job->gaps[range]++;
        job->time_in[range] += gap;
        last = t;
    }
    job->span = t - start;
    struct timespec on;
    clock_gettime(CLOCK_THREAD_CPUTIME_ID, &on);
    job->ran = on.tv_sec * 1000000000ull + on.tv_nsec;
    return NULL;
}

/* Run a fixed number of turns with nothing else, for the cost of a turn alone. */
static void *alone(void *argument) {
    struct job *job = argument;
    ready(job);
    uint64_t turns = 50000000;
    uint64_t start = ns();
    for (uint64_t i = 0; i < turns; i++) job->own += i;
    job->alone = (ns() - start) / turns;
    return NULL;
}

static int fifo;
static struct account before, after;

static void threads(int count, uint64_t seconds, void *(*run)(void *)) {
    pthread_t ids[CPUS];
    struct job jobs[CPUS];
    struct sched_param priority = {.sched_priority = 80};
    memset(jobs, 0, sizeof jobs);
    go = 0;
    for (int cpu = 0; cpu < count; cpu++) {
        jobs[cpu].cpu = cpu;
        jobs[cpu].seconds = seconds;
        pthread_create(&ids[cpu], NULL, run, &jobs[cpu]);
    }
    for (int cpu = 0; cpu < count; cpu++) {
        while (!jobs[cpu].tid) {
        }
        if (fifo && sched_setscheduler(jobs[cpu].tid, SCHED_FIFO, &priority)) perror("sched_setscheduler");
    }
    accounts(&before);
    go = 1;
    for (int cpu = 0; cpu < count; cpu++) pthread_join(ids[cpu], NULL);
    accounts(&after);
    for (int cpu = 0; cpu < count; cpu++) {
        struct job *job = &jobs[cpu];
        long long guest[5], total = 0;
        for (int part = 0; part < 5; part++) {
            guest[part] = after.part[part][cpu] - before.part[part][cpu];
            total += guest[part];
        }
        if (run == alone) {
            printf("%d cpus, alone: cpu %d, a turn alone %ld ns\n", count, cpu, job->alone);
            continue;
        }
        printf("%d cpus, watched: cpu %d ran %llu turns in %.2f s (%.0f a s, %.1f ns a turn,"
               " a read of the counter every 64)\n",
               count, cpu, (unsigned long long)job->turns, job->span / 1e9,
               job->turns / (job->span / 1e9), (double)job->span / (job->turns ? job->turns : 1));
        printf("  the guest counts %.2f s of the cpu meanwhile (user %.0f %%, system %.0f %%, irq %.0f %%,"
               " softirq %.0f %%, idle %.0f %%), and %.0f interrupts a s; the thread was on the cpu for"
               " %.0f %% of the time\n",
               total / (double)after.ticks, 100.0 * guest[0] / total, 100.0 * guest[1] / total,
               100.0 * guest[2] / total, 100.0 * guest[3] / total, 100.0 * guest[4] / total,
               (after.interrupts[cpu] - before.interrupts[cpu]) / (job->span / 1e9),
               100.0 * job->ran / job->span);
        printf("  time between two reads of the counter:");
        long lower = 0;
        for (size_t range = 0; range < RANGES; range++) {
            long upper = range < RANGES - 1 ? edge[range] : 0;
            printf("%s%.0f-%.0f us: %.1f %% in %.0f gaps a s", range == 4 ? "\n    " : "  ",
                   lower / 1000.0, upper / 1000.0, 100.0 * job->time_in[range] / job->span,
                   job->gaps[range] / (job->span / 1e9));
            lower = upper;
        }
        printf("; the longest %.1f ms\n", job->longest / 1e6);
    }
}

#define TIMED(name, count, what)                                                 \
    do {                                                                         \
        long n_ = (count), samples_[n_];                                         \
        for (long i_ = 0; i_ < n_; i_++) {                                       \
            uint64_t start_ = ns();                                              \
            what;                                                                \
            samples_[i_] = (long)(ns() - start_);                                \
        }                                                                        \
        qsort(samples_, n_, sizeof *samples_, compare);                          \
        printf("%-44s median %7ld ns, ninth in ten %7ld ns, worst %9ld ns\n",    \
               name, samples_[n_ / 2], samples_[n_ * 9 / 10], samples_[n_ - 1]); \
    } while (0)

static int first, second;

static void *answer(void *argument) {
    (void)argument;
    pin(1);
    for (int i = 0; i < 20000; i++) {
        while (first != 1) syscall(SYS_futex, &first, FUTEX_WAIT, 0, NULL);
        first = 0;
        second = 1;
        syscall(SYS_futex, &second, FUTEX_WAKE, 1, NULL);
    }
    return NULL;
}

int main(int argc, char **argv) {
    uint64_t seconds = argc > 1 ? strtoull(argv[1], NULL, 10) : 3;
    fifo = argc > 2 && !strcmp(argv[2], "fifo");
    setvbuf(stdout, NULL, _IOLBF, 0);
    printf("holds: cpus online %ld, %ld ticks a second, the threads %s\n", sysconf(_SC_NPROCESSORS_ONLN),
           sysconf(_SC_CLK_TCK), fifo ? "at a real-time priority" : "as the guest schedules them");
    for (int count = 1; count < CPUS; count *= 2) threads(count, seconds, alone);
    threads(CPUS - 1, seconds, alone);
    for (int count = 1; count < CPUS; count *= 2) threads(count, seconds, watched);
    threads(CPUS - 1, seconds, watched);
    pin(0);
    TIMED("clock_gettime, the counter", 200000, clock_gettime(CLOCK_MONOTONIC, &(struct timespec){0}));
    TIMED("getpid", 200000, syscall(SYS_getpid));
    TIMED("getppid", 200000, syscall(SYS_getppid));
    {
        long samples[2000];
        for (int i = 0; i < 2000; i++) {
            uint64_t start = ns();
            nanosleep(&(struct timespec){0, 50000}, NULL);
            samples[i] = (long)(ns() - start) - 50000;
        }
        qsort(samples, 2000, sizeof *samples, compare);
        printf("%-44s median %7ld ns, ninth in ten %7ld ns, worst %9ld ns\n",
               "a sleep of 50 us, over it by", samples[1000], samples[1800], samples[1999]);
    }
    {
        timer_t timer;
        struct sigevent event;
        memset(&event, 0, sizeof event);
        event.sigev_notify = SIGEV_SIGNAL;
        event.sigev_signo = SIGCHLD;
        TIMED("timer_create and timer_delete", 20000, ({
            syscall(SYS_timer_create, CLOCK_THREAD_CPUTIME_ID, &event, &timer);
            syscall(SYS_timer_delete, timer);
        }));
    }
    {
        pthread_t other;
        pthread_create(&other, NULL, answer, NULL);
        pin(0);
        TIMED("futex wake and be woken on another cpu", 20000, ({
            second = 0;
            first = 1;
            syscall(SYS_futex, &first, FUTEX_WAKE, 1, NULL);
            while (second != 1) syscall(SYS_futex, &second, FUTEX_WAIT, 0, NULL);
        }));
        pthread_join(other, NULL);
    }
    return 0;
}
