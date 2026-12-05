/* costs.c: what one operation costs in the guest, each alone in a loop on one cpu, so that an
emulator can be compared with another and with a phone: syscalls, a page fault, a context
switch, a wake-up from another cpu and a store seen by another cpu. Run by costs.py. */

#define _GNU_SOURCE
#include <fcntl.h>
#include <linux/futex.h>
#include <pthread.h>
#include <sched.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define MEBIBYTES 16
#define EXECS 100

static volatile int flag;

static uint64_t ns(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000000000ull + t.tv_nsec;
}

static uint64_t counter(void) {
    uint64_t value;
    __asm__ volatile("mrs %0, cntvct_el0" : "=r"(value)::"memory");
    return value;
}

static void pin(int cpu) {
    cpu_set_t set;
    CPU_ZERO(&set);
    CPU_SET(cpu, &set);
    if (sched_setaffinity(0, sizeof set, &set)) perror("sched_setaffinity");
}

static int compare(const void *a, const void *b) {
    uint64_t x = *(const uint64_t *)a, y = *(const uint64_t *)b;
    return (x > y) - (x < y);
}

/* The median and the worst of `count` goes at `what`, in us. */
#define COST(name, count, what)                                                    \
    do {                                                                           \
        uint64_t samples_[(count)];                                                \
        for (long i_ = 0; i_ < (count); i_++) {                                    \
            uint64_t start_ = ns();                                                \
            what;                                                                  \
            samples_[i_] = ns() - start_;                                          \
        }                                                                          \
        qsort(samples_, count, sizeof *samples_, compare);                         \
        printf("| %s | %.2f us (%.2f in one of ten) |\n", name,                    \
               samples_[(count) / 2] / 1000.0, samples_[(count) / 10] / 1000.0);   \
    } while (0)

static void *answering(void *socket) {
    char byte;
    int mine = *(int *)socket;
    pin(1);
    for (;;) {
        if (recv(mine, &byte, 1, 0) != 1) break;
        send(mine, &byte, 1, 0);
    }
    return NULL;
}

static int first, second;

/* Wakes the other cpu over a futex and is woken over one. */
static void *replying(void *argument) {
    (void)argument;
    pin(1);
    for (;;) {
        while (first != 1) syscall(SYS_futex, &first, FUTEX_WAIT, 0, NULL);
        first = 0;
        second = 1;
        syscall(SYS_futex, &second, FUTEX_WAKE, 1, NULL);
    }
    return NULL;
}

/* Reads the counter the moment it sees the flag, which the other cpu sets. */
static volatile uint64_t seen_at;
static void *watching(void *argument) {
    (void)argument;
    pin(1);
    for (;;) {
        while (!__atomic_load_n(&flag, __ATOMIC_ACQUIRE)) {
        }
        __atomic_store_n(&seen_at, counter(), __ATOMIC_RELAXED);
        __atomic_store_n(&flag, 0, __ATOMIC_RELEASE);
    }
    return NULL;
}

/* An image that execs itself again: the count of the cycles left is its second argument, and
 * the time of the process by the clock of its cpu survives an exec. */
static int exec_cycles(char *left) {
    char count[16];
    snprintf(count, sizeof count, "%ld", atol(left) - 1);
    if (atol(left) > 1) {
        char *next[] = {"program", "exec-cycle", count, NULL};
        execv("/proc/self/exe", next);
        perror("execv");
        return 1;
    }
    struct timespec on;
    clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &on);
    printf("| an exec of this static binary, again and again, by the time of the process on its cpu | %.1f ms |\n",
           (on.tv_sec * 1000000000.0 + on.tv_nsec) / 1000000.0 / EXECS);
    return 0;
}

int main(int argc, char **argv) {
    if (argc > 2 && !strcmp(argv[1], "exec-cycle")) return exec_cycles(argv[2]);
    setvbuf(stdout, NULL, _IOLBF, 0);
    pin(0);
    printf("%ld cpus online\n", sysconf(_SC_NPROCESSORS_ONLN));
    COST("getpid", 200000, syscall(SYS_getpid));
    COST("open and close of /proc/self/status", 20000, ({
             int fd = open("/proc/self/status", O_RDONLY);
             close(fd);
         }));
    COST("socketpair, send, recv and close", 20000, ({
             int pair[2];
             char byte;
             socketpair(AF_UNIX, SOCK_STREAM, 0, pair);
             send(pair[0], &byte, 1, 0);
             recv(pair[1], &byte, 1, 0);
             close(pair[0]);
             close(pair[1]);
         }));
    COST("mmap and munmap of a page", 20000, ({
             void *page = mmap(NULL, 4096, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
             munmap(page, 4096);
         }));
    COST("mmap, the first touch of the page and munmap", 20000, ({
             void *page = mmap(NULL, 4096, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
             *(volatile char *)page = 1;
             munmap(page, 4096);
         }));
    char *page = mmap(NULL, 4096, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    COST("madvise(MADV_DONTNEED) of a page and the fault again", 20000, ({
             madvise(page, 4096, MADV_DONTNEED);
             *(volatile char *)page = 1;
         }));
    COST("fork, exit and wait", 1000, ({
             pid_t child = fork();
             if (child == 0) _exit(0);
             waitpid(child, NULL, 0);
         }));
    COST("sched_yield", 100000, sched_yield());
    {
        int pair[2];
        char byte;
        pthread_t other;
        socketpair(AF_UNIX, SOCK_STREAM, 0, pair);
        pthread_create(&other, NULL, answering, pair + 1);
        COST("a thread waking another through a socket, and the answer", 20000, ({
                 send(pair[0], &byte, 1, 0);
                 recv(pair[0], &byte, 1, 0);
             }));
        close(pair[0]);
    }
    COST("timer_create and timer_delete", 20000, ({
             timer_t timer;
             struct sigevent event = {.sigev_notify = SIGEV_SIGNAL, .sigev_signo = SIGCHLD};
             syscall(SYS_timer_create, CLOCK_THREAD_CPUTIME_ID, &event, &timer);
             syscall(SYS_timer_delete, timer);
         }));
    {
        pthread_t other;
        pthread_create(&other, NULL, replying, NULL);
        COST("a futex wake of another cpu and the wake back", 20000, ({
                 second = 0;
                 first = 1;
                 syscall(SYS_futex, &first, FUTEX_WAKE, 1, NULL);
                 while (second != 1) syscall(SYS_futex, &second, FUTEX_WAIT, 0, NULL);
             }));
    }
    {
        pthread_t other;
        uint64_t samples[100000];
        pthread_create(&other, NULL, watching, NULL);
        for (int i = 0; i < 100000; i++) {
            uint64_t at = counter();
            __atomic_store_n(&flag, 1, __ATOMIC_RELEASE);
            while (__atomic_load_n(&flag, __ATOMIC_ACQUIRE)) {
            }
            samples[i] = __atomic_load_n(&seen_at, __ATOMIC_RELAXED) - at;
        }
        qsort(samples, 100000, sizeof *samples, compare);
        printf("| a store of one cpu as seen by another | %.2f us (%.2f in nine of ten) |\n",
               samples[50000] / 1000.0, samples[90000] / 1000.0);
    }
    {
        volatile uint64_t sum = 0;
        uint64_t turns = 50000000, start = ns();
        for (uint64_t i = 0; i < turns; i++) sum += i;
        printf("| a loop in registers | %.0f millions a second |\n", turns / ((ns() - start) / 1000.0));
    }
    {
        /* 8192 mappings of a page, none holding a page: half are refused, one of read and
         * write between each. */
        size_t count = 8192;
        char *range = mmap(NULL, count * 4096, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        uint64_t samples[10];
        for (int i = 0; i < 10; i++) {
            for (size_t vma = 0; vma < count; vma += 2)
                mprotect(range + vma * 4096, 4096, PROT_NONE);
            uint64_t start = ns();
            mprotect(range, count * 4096, PROT_READ | PROT_WRITE);
            samples[i] = ns() - start;
        }
        qsort(samples, 10, sizeof *samples, compare);
        printf("| mprotect over 8192 VMAs, none holding a page | %.0f us |\n", samples[5] / 1000.0);
        munmap(range, count * 4096);
    }
    {
        char *range = mmap(NULL, MEBIBYTES << 20, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        COST("MADV_DONTNEED of 16 MB and the first touch of every page again, a byte a page", 5, ({
                 madvise(range, MEBIBYTES << 20, MADV_DONTNEED);
                 for (size_t off = 0; off < (MEBIBYTES << 20); off += 4096) range[off] = 1;
             }));
        COST("MADV_DONTNEED of those 16 MB", 5, madvise(range, MEBIBYTES << 20, MADV_DONTNEED));
        munmap(range, MEBIBYTES << 20);
    }
    {
        /* No page in it: what the call costs is the flush of the whole address space. */
        size_t size = (1UL << 30) + 65536;
        char *range = mmap(NULL, size, PROT_READ, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        COST("mprotect of 1 GiB and 64 KiB, none holding a page: a flush of the address space", 200,
             mprotect(range, size, PROT_NONE));
        munmap(range, size);
    }
    {
        pid_t child = fork();
        if (child == 0) {
            char count[16];
            char *first[] = {"program", "exec-cycle", count, NULL};
            snprintf(count, sizeof count, "%d", EXECS);
            execv("/proc/self/exe", first);
            _exit(127);
        }
        waitpid(child, NULL, 0);
    }
    return 0;
}
