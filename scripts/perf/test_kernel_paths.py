"""Exercise extracted candidate C paths; these are not device performance results."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(os.environ.get('LMI_TEST_ROOT', Path(__file__).resolve().parents[2]))
CC = shutil.which('clang') or shutil.which('cc') or shutil.which('gcc')
if not CC:
    raise RuntimeError('A host C compiler is required; run the performance CI checks')


def function(path, signature):
    source = (ROOT / path).read_text()
    start = source.index(signature)
    brace = source.index('{', start)
    depth = 0
    for end in range(brace, len(source)):
        if source[end] == '{':
            depth += 1
        elif source[end] == '}':
            depth -= 1
            if depth == 0:
                return source[start:end + 1]
    raise ValueError(signature)


class KernelPathTests(unittest.TestCase):
    def compile_run(self, code, flags=()):
        with tempfile.TemporaryDirectory(prefix='lmi-perf-check-') as directory:
            directory = Path(directory)
            source = directory / 'test.c'
            executable = directory / ('test.exe' if os.name == 'nt' else 'test')
            source.write_text(code)
            subprocess.run([CC, '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror',
                            '-Wno-unused-parameter', '-fsanitize=undefined',
                            *flags, str(source), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True, timeout=30)

    def test_policy_coverage_with_hotplug_masks_and_missing_policies(self):
        body = function('drivers/cpufreq/cpu-boost.c', 'static void update_policy_online(')
        self.compile_run(r'''
#include <assert.h>
#include <stdint.h>
#include <string.h>
typedef unsigned int cpumask_t;
struct cpufreq_policy { cpumask_t *related_cpus; int refs; unsigned int calls; };
static cpumask_t online, masks[8];
static const cpumask_t *cpu_online_mask = &online;
static struct cpufreq_policy policies[8], *lookup[8];
static int online_lock;
#define cpumask_copy(dst, src) (*(dst) = *(src))
#define cpumask_andnot(dst, a, b) (*(dst) = *(a) & ~*(b))
#define for_each_cpu(cpu, mask) for ((cpu) = 0; (cpu) < 8; ++(cpu)) if (*(mask) & (1U << (cpu)))
#define pr_debug(...) ((void)0)
static void get_online_cpus(void) { assert(!online_lock); online_lock = 1; }
static void put_online_cpus(void) { assert(online_lock); online_lock = 0; }
static struct cpufreq_policy *cpufreq_cpu_get(unsigned int cpu) {
    assert(online_lock && (online & (1U << cpu)));
    if (lookup[cpu]) lookup[cpu]->refs++;
    return lookup[cpu];
}
static void cpufreq_cpu_put(struct cpufreq_policy *policy) { assert(policy->refs > 0); policy->refs--; }
static void cpufreq_update_policy(unsigned int cpu) {
    assert(online_lock && (online & (1U << cpu)) && lookup[cpu]);
    assert(!lookup[cpu]->refs);
    lookup[cpu]->calls++;
}
''' + body + r'''
int main(void) {
    const unsigned int layouts[2][8] = {{0,0,0,0,1,1,1,2}, {0,1,2,3,4,5,6,7}};
    for (unsigned int layout = 0; layout < 2; layout++) {
        memset(masks, 0, sizeof(masks));
        for (unsigned int cpu = 0; cpu < 8; cpu++) masks[layouts[layout][cpu]] |= 1U << cpu;
        for (online = 0; online < 256; online++) {
            for (int absent = -1; absent < 8; absent++) {
                memset(policies, 0, sizeof(policies));
                for (unsigned int p = 0; p < 8; p++) policies[p].related_cpus = &masks[p];
                for (unsigned int cpu = 0; cpu < 8; cpu++) {
                    unsigned int p = layouts[layout][cpu];
                    lookup[cpu] = (int)p == absent ? 0 : &policies[p];
                }
                update_policy_online();
                assert(!online_lock);
                for (unsigned int p = 0; p < 8; p++) {
                    unsigned int expected = ((int)p != absent && (masks[p] & online)) ? 1 : 0;
                    assert(policies[p].calls == expected && !policies[p].refs);
                }
            }
        }
    }
    return 0;
}
''')

    def test_touch_batch_irq_concurrency_throttle_and_busy_queue(self):
        path = 'drivers/cpufreq/cpu-boost.c'
        body = '\n'.join(function(path, signature) for signature in (
            'static void cpuboost_queue_input_boost(', 'static void cpuboost_input_events(',
            'void touch_irq_boost('))
        self.compile_run(r'''
#define _XOPEN_SOURCE 700
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <pthread.h>
typedef uint64_t u64;
struct input_handle { int unused; };
struct input_value { unsigned short type, code; int value; };
static bool input_boost_enabled, pending;
static u64 last_input_time, clock_us;
static int attempts, queued, reads, input_boost_work, cpu_boost_wq;
static pthread_mutex_t input_boost_lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_barrier_t start;
#define MIN_INPUT_INTERVAL 150000ULL
#define CONFIG_MACH_XIAOMI_LMI 1
#define READ_ONCE(value) (value)
#define spin_lock_irqsave(lock, flags) ((flags) = 0, pthread_mutex_lock(lock))
#define spin_unlock_irqrestore(lock, flags) ((void)(flags), pthread_mutex_unlock(lock))
#define ktime_to_us(value) (value)
static u64 ktime_get(void) { reads++; return clock_us; }
static bool queue_work(int wq, int *work) {
    attempts++;
    if (pending) return false;
    pending = true; queued++; return true;
}
''' + body + r'''
static void *producer(void *arg) {
    pthread_barrier_wait(&start);
    if ((uintptr_t)arg & 1) touch_irq_boost();
    else cpuboost_input_events(0, 0, 25);
    return 0;
}
int main(void) {
    pthread_t threads[32];
    clock_us = 2000000;
    cpuboost_input_events(0, 0, 25); assert(!reads && !attempts);
    input_boost_enabled = true;
    cpuboost_input_events(0, 0, 0); assert(!reads && !attempts);
    pthread_barrier_init(&start, 0, 32);
    for (uintptr_t i = 0; i < 32; i++) assert(!pthread_create(&threads[i], 0, producer, (void *)i));
    for (int i = 0; i < 32; i++) assert(!pthread_join(threads[i], 0));
    assert(queued == 1 && attempts == 1 && last_input_time == clock_us);
    pending = false; clock_us += 149999; touch_irq_boost(); assert(queued == 1);
    clock_us++; cpuboost_input_events(0, 0, 40); assert(queued == 2);
    assert(last_input_time == clock_us);
    clock_us += 150000; touch_irq_boost(); assert(queued == 2 && attempts == 3);
    assert(last_input_time == clock_us - 150000);
    pending = false; touch_irq_boost(); assert(queued == 3 && last_input_time == clock_us);
    int previous = reads;
    clock_us += 150000; pending = false;
    cpuboost_input_events(0, 0, 100); assert(reads == previous + 1 && queued == 4);
    pthread_barrier_destroy(&start);
    return 0;
}
''', ('-pthread',))

    def test_gpu_sampling_windows_tile_wall_time_and_preserve_bus_counters(self):
        body = function('drivers/gpu/msm/kgsl_pwrscale.c', 'int kgsl_devfreq_get_dev_status(')
        self.compile_run(r'''
#include <assert.h>
#include <stdint.h>
#include <string.h>
typedef int64_t ktime_t;
#define ENODEV 19
#define EINVAL 22
struct stats { unsigned long busy_time, ram_time, ram_wait; };
struct kgsl_pwrscale { ktime_t time; struct stats accum_stats; };
struct kgsl_pwrctrl { int bus_control, bus_mod; };
struct kgsl_device { struct kgsl_pwrscale pwrscale; struct kgsl_pwrctrl pwrctrl; int mutex, active_context_count; };
struct device { struct kgsl_device *data; };
struct xstats { unsigned long ram_time, ram_wait; int mod; };
struct devfreq_dev_status { unsigned long total_time, busy_time, current_frequency; void *private_data; };
static struct xstats last_b;
static struct devfreq_dev_status last_status = {.private_data = &last_b};
static ktime_t clock_us, read_cost;
static unsigned long sample_busy, sample_ram, sample_wait, recorded_total, recorded_busy;
static void *dev_get_drvdata(struct device *dev) { return dev->data; }
static void mutex_lock(int *mutex) { assert(!*mutex); *mutex = 1; }
static void mutex_unlock(int *mutex) { assert(*mutex); *mutex = 0; }
static ktime_t ktime_get(void) { return clock_us; }
static unsigned long ktime_us_delta(ktime_t a, ktime_t b) { assert(a >= b); return a - b; }
static void kgsl_pwrscale_update_stats(struct kgsl_device *dev) {
    assert(dev->mutex); clock_us += read_cost;
    dev->pwrscale.accum_stats.busy_time += sample_busy;
    dev->pwrscale.accum_stats.ram_time += sample_ram;
    dev->pwrscale.accum_stats.ram_wait += sample_wait;
}
static unsigned long kgsl_pwrctrl_active_freq(struct kgsl_pwrctrl *pwr) { return 587000000; }
static void kgsl_pwrctrl_busy_time(struct kgsl_device *dev, unsigned long total, unsigned long busy) {
    recorded_total = total; recorded_busy = busy;
}
#define trace_kgsl_pwrstats(...) ((void)0)
''' + body + r'''
int main(void) {
    struct kgsl_device gpu = {.pwrctrl = {.bus_control = 1, .bus_mod = 2}};
    struct device dev = {.data = &gpu}, absent = {0};
    struct devfreq_dev_status stat;
    assert(kgsl_devfreq_get_dev_status(&absent, &stat) == -ENODEV);
    assert(kgsl_devfreq_get_dev_status(&dev, 0) == -EINVAL);
    clock_us = gpu.pwrscale.time = 1000000;
    unsigned long sum = 0, start_time = clock_us;
    for (int i = 0; i < 100; i++) {
        unsigned long previous = clock_us;
        clock_us += i % 2 ? 1000 : 16667;
        read_cost = (i % 7) * 137 + 1;
        sample_busy = i % 3 ? 700 : 0;
        sample_ram = 19; sample_wait = 3;
        assert(!kgsl_devfreq_get_dev_status(&dev, &stat));
        assert(stat.total_time == (unsigned long)clock_us - previous);
        assert(stat.busy_time == sample_busy && stat.current_frequency == 587000000);
        assert(stat.private_data == &gpu.active_context_count);
        assert(recorded_total == stat.total_time && recorded_busy == stat.busy_time);
        assert(last_status.total_time == stat.total_time && last_status.busy_time == sample_busy);
        assert(last_b.ram_time == sample_ram && last_b.ram_wait == sample_wait && last_b.mod == 2);
        assert(!gpu.mutex && !gpu.pwrscale.accum_stats.busy_time);
        assert(!gpu.pwrscale.accum_stats.ram_time && !gpu.pwrscale.accum_stats.ram_wait);
        sum += stat.total_time;
    }
    assert(sum == (unsigned long)clock_us - start_time);
    return 0;
}
''')

    def test_zram_every_word_and_random_pages_against_byte_reference(self):
        body = function('drivers/block/zram/zram_drv.c', 'static bool page_same_filled(')
        for page_size in (4096, 16384, 65536):
            with self.subTest(page_size=page_size):
                self.compile_run(r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
''' + body + r'''
static bool reference(unsigned long *page) {
    const unsigned char *bytes = (void *)page;
    for (unsigned int pos = sizeof(*page); pos < PAGE_SIZE; pos++)
        if (bytes[pos] != bytes[pos % sizeof(*page)]) return false;
    return true;
}
int main(void) {
    unsigned long page[PAGE_SIZE / sizeof(unsigned long)], element;
    unsigned long patterns[] = {0, 1, ~0UL, 0x123456789abcdef0UL};
    for (unsigned int p = 0; p < sizeof(patterns) / sizeof(*patterns); p++) {
        for (unsigned int i = 0; i < sizeof(page) / sizeof(*page); i++) page[i] = patterns[p];
        element = ~patterns[p];
        assert(page_same_filled(page, &element) && element == patterns[p]);
        for (unsigned int i = 0; i < sizeof(page) / sizeof(*page); i++) {
            page[i] ^= 1; element = 0xfeedUL;
            assert(page_same_filled(page, &element) == reference(page));
            assert(!page_same_filled(page, &element) && element == 0xfeedUL);
            page[i] ^= 1;
        }
    }
    uint64_t state = 123;
    for (unsigned int n = 0; n < 1000; n++) {
        for (unsigned int i = 0; i < sizeof(page) / sizeof(*page); i++) {
            state ^= state << 13; state ^= state >> 7; state ^= state << 17;
            page[i] = state;
        }
        assert(page_same_filled(page, &element) == reference(page));
    }
    return 0;
}
''', (f'-DPAGE_SIZE={page_size}',))


if __name__ == '__main__':
    unittest.main()
