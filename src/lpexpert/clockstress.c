/* clockstress.c: whether the guest's time is sound under load: the counter and
 * CLOCK_MONOTONIC never go backwards on a cpu nor from one cpu to another, CLOCK_MONOTONIC
 * keeps its distance from the counter, and no sleep ends before it was asked to; meanwhile
 * other threads exec children, map and unmap memory, which sends a flush of the TLB to every
 * cpu of the process, and wake each other with futexes. To run as root on a device of eight
 * cpus. Usage: clockstress [SECONDS=120]. Exits with 1 when something was violated. */
#define _GNU_SOURCE
#include <linux/futex.h>
#include <pthread.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <signal.h>
#include <ucontext.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define READERS 5 /* on cpus 0 to 4; the sleeper has cpu 5 and the churn cpus 6 and 7 */
#define DRIFT 100 /* parts in a million a second that CLOCK_MONOTONIC may move from the counter */
#define STEP 10000 /* ns that CLOCK_MONOTONIC may have moved from the counter since the read before */
#define SLEEPS 200000

static uint64_t seconds = 120;
static volatile uint64_t until;
static uint64_t period; /* the ns a tick of the counter takes, times 2^32 */
static uint64_t seen[READERS];
static volatile int first, second;
static unsigned violations;
/* Static: too large for the stack of a thread, which is under 1 MiB. */
static long long late[SLEEPS];

static uint64_t counter(void) {
    uint64_t value;
    __asm__ volatile("mrs %0, cntvct_el0" : "=r"(value)::"memory");
    return value;
}

static uint64_t ns(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000000000ull + t.tv_nsec;
}

static long long of_counter(uint64_t ticks) {
    return (long long)(((unsigned __int128)ticks * period) >> 32);
}

static void pin(int cpu) {
    cpu_set_t set;
    CPU_ZERO(&set);
    CPU_SET(cpu, &set);
    if (sched_setaffinity(0, sizeof set, &set)) perror("sched_setaffinity");
}

static int compare(const void *a, const void *b) {
    long long x = *(const long long *)a, y = *(const long long *)b;
    return (x > y) - (x < y);
}

/* Where a fault ended the program, since the kernel says nothing of a fault in user space. */
static void faulted(int signal, siginfo_t *info, void *context) {
    ucontext_t *uc = context;
    printf("FAULT on thread %d: at %p (%s), pc %p, sp %p, lr %p\n", syscall(SYS_gettid), info->si_addr,
           info->si_code == SEGV_MAPERR ? "not mapped" : info->si_code == SEGV_ACCERR ? "not allowed" : "other",
           (void *)uc->uc_mcontext.pc, (void *)uc->uc_mcontext.sp, (void *)uc->uc_mcontext.regs[30]);
    _exit(139);
}

static void complain(const char *what, long long by) {
    if (__atomic_add_fetch(&violations, 1, __ATOMIC_RELAXED) <= 20) printf("VIOLATED: %s by %lld ns\n", what, by);
}

/* Read the counter and the clock, and check all three promises of them. */
static void *read_time(void *argument) {
    int me = (int)(long)argument, other;
    uint64_t reads = 0, last_ns = 0, last = 0, last_at = 0;
    long long low = 0, high = 0; /* where CLOCK_MONOTONIC stood from the counter at the last read */
    pin(me);
    for (uint64_t now = ns(); now < until; now = ns()) {
        uint64_t before = counter();
        struct timespec t;
        clock_gettime(CLOCK_MONOTONIC, &t);
        uint64_t after = counter();
        reads++;
        if (before < last) complain("the counter went backwards on one cpu", of_counter(last) - of_counter(before));
        if (after < before) complain("the counter went backwards between two reads", of_counter(before) - of_counter(after));
        last = after;
        long long now_ns = (long long)(t.tv_sec * 1000000000ull + t.tv_nsec);
        if (now_ns < (long long)last_ns) complain("CLOCK_MONOTONIC went backwards on one cpu", (long long)last_ns - now_ns);
        last_ns = now_ns;
        /* The clock was taken at a tick of the counter between before and after. */
        long long here_low = now_ns - of_counter(after), here_high = now_ns - of_counter(before);
        if (reads > 1) {
            long long allowed = (now_ns - (long long)last_at) / 1000000 * DRIFT + STEP;
            if (here_low > high + allowed) complain("CLOCK_MONOTONIC jumped ahead of the counter", here_low - high - allowed);
            if (here_high < low - allowed) complain("CLOCK_MONOTONIC fell behind the counter", low - allowed - here_high);
        }
        low = here_low, high = here_high;
        last_at = now_ns;
        /* What this cpu read is not later than what another cpu reads once it has seen it. */
        __atomic_store_n(&seen[me], after, __ATOMIC_RELEASE);
        for (other = 0; other < READERS; other++) {
            if (other == me) continue;
            uint64_t theirs = __atomic_load_n(&seen[other], __ATOMIC_ACQUIRE);
            if (theirs && counter() < theirs) complain("the counter went backwards from one cpu to another", 0);
        }
    }
    printf("reader on cpu %d: %llu reads\n", me, (unsigned long long)reads);
    return NULL;
}

/* Sleep until a moment and make sure no sleep ended before it. */
static void *sleep_time(void *argument) {
    (void)argument;
    uint64_t count = 0, kept = 0;
    pin(READERS);
    for (uint64_t now = ns(); now < until; now = ns()) {
        struct timespec deadline = {.tv_sec = 0, .tv_nsec = 0};
        uint64_t at = now + 20000 + (uint64_t)rand() % 2000000;
        deadline.tv_sec = at / 1000000000;
        deadline.tv_nsec = at % 1000000000;
        clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &deadline, NULL);
        uint64_t woke = ns();
        if (woke < at) complain("a sleep ended before its moment", at - woke);
        else if (kept < SLEEPS) late[kept++] = woke - at;
        count++;
    }
    qsort(late, kept, sizeof *late, compare);
    printf("sleeper on cpu %d: %llu sleeps, over by a median of %lld ns, a ninth in ten by %lld ns, the worst by %lld ns\n",
           READERS, (unsigned long long)count, late[kept / 2], late[kept * 9 / 10], late[kept - 1]);
    return NULL;
}

static void *answer(void *argument) {
    (void)argument;
    for (;;) {
        while (first != 1) syscall(SYS_futex, &first, FUTEX_WAIT, 0, NULL);
        first = 0;
        second = 1;
        syscall(SYS_futex, &second, FUTEX_WAKE, 1, NULL);
    }
    return NULL;
}

/* What reaches every cpu of the process: the exec of a child, a flush of the whole TLB. */
static void *churn(void *argument) {
    int what = (int)(long)argument;
    uint64_t done = 0;
    if (what < 2) pin(READERS + 1 + what);
    for (uint64_t now = ns(); now < until; now = ns()) {
        if (what == 0) {
            pid_t child = fork();
            if (child == 0) {
                char *argv[] = {"clockstress", "child", NULL};
                execv("/proc/self/exe", argv);
                _exit(127);
            }
            waitpid(child, NULL, 0);
        } else if (what == 1) {
            size_t size = 32L << 20;
            char *p = mmap(NULL, size, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
            for (size_t off = 0; off < size; off += 4096) p[off] = 1;
            munmap(p, size);
        } else {
            second = 0;
            first = 1;
            syscall(SYS_futex, &first, FUTEX_WAKE, 1, NULL);
            while (second != 1) syscall(SYS_futex, &second, FUTEX_WAIT, 0, NULL);
        }
        done++;
    }
    printf("churn: %llu %s\n", (unsigned long long)done,
           what == 0 ? "execs" : what == 1 ? "unmaps of 32 MiB" : "futex wake-ups across cpus");
    return NULL;
}

int main(int argc, char **argv) {
    if (argc > 1 && !strcmp(argv[1], "child")) return 0;
    seconds = argc > 1 ? strtoull(argv[1], NULL, 10) : 120;
    setvbuf(stdout, NULL, _IOLBF, 0);
    struct sigaction action = {.sa_sigaction = faulted, .sa_flags = SA_SIGINFO};
    sigemptyset(&action.sa_mask);
    sigaction(SIGSEGV, &action, NULL);
    sigaction(SIGBUS, &action, NULL);
    pthread_attr_t attributes;
    size_t stack;
    pthread_attr_init(&attributes);
    pthread_attr_getstacksize(&attributes, &stack);
    printf("clockstress: a thread's stack is %zu KiB\n", stack / 1024);
    /* A read of the frequency from user space is answered by the kernel, so measure the
     * ticks the counter gains a ns of CLOCK_MONOTONIC: that is what the checks stand on. */
    uint64_t c0 = counter(), t0 = ns();
    struct timespec two = {.tv_sec = 2, .tv_nsec = 0};
    nanosleep(&two, NULL);
    uint64_t t1 = ns(), c1 = counter();
    period = (uint64_t)((long double)(t1 - t0) * 4294967296.0L / (long double)(c1 - c0) + 0.5L);
    uint64_t frequency;
    __asm__ volatile("mrs %0, cntfrq_el0" : "=r"(frequency)::"memory");
    double megahertz = (double)(c1 - c0) / (double)(t1 - t0) * 1000.0;
    printf("clockstress: the counter gains %.3f ticks a us, %.3f MHz by the clock (user space is"
           " told %llu Hz); %ld cpus online; %llu s\n",
           megahertz, megahertz, (unsigned long long)frequency, sysconf(_SC_NPROCESSORS_ONLN),
           (unsigned long long)seconds);
    pthread_t threads[READERS + 4];
    uint64_t began = ns();
    until = began + seconds * 1000000000ull;
    for (long cpu = 0; cpu < READERS; cpu++) pthread_create(&threads[cpu], NULL, read_time, (void *)cpu);
    pthread_create(&threads[READERS], NULL, sleep_time, NULL);
    pthread_create(&threads[READERS + 1], NULL, churn, (void *)0);
    pthread_create(&threads[READERS + 2], NULL, churn, (void *)1);
    pthread_create(&threads[READERS + 3], NULL, answer, NULL);
    churn((void *)2);
    for (int i = 0; i < READERS + 3; i++) pthread_join(threads[i], NULL);
    printf("clockstress: %u violations; %.2f s went by the clock\n", violations, (ns() - began) / 1e9);
    return violations != 0;
}
