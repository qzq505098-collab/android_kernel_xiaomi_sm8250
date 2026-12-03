"""Host comparison of valid lmi requests, using the actual old kernel scanner."""
from pathlib import Path
import json
import os
import statistics
import subprocess
import tempfile

from test_lmi_audit import CC, ROOT, MSM_PERF, function

BASELINE = 'bf9290292d24f4b6b51317a283e553ab5d9825d6'

SHIMS = r'''
#define _GNU_SOURCE
#include <assert.h>
#include <ctype.h>
#include <errno.h>
#include <limits.h>
#include <stdbool.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
typedef uint8_t u8;
typedef int16_t s16;
typedef uint64_t u64;
#define __noinline __attribute__((noinline))
#define unlikely(x) __builtin_expect(!!(x),0)
#undef _tolower
#define _tolower(x) ((x)|0x20)
#define KSTRTOX_OVERFLOW (1U<<31)
#define div_u64(n, d) ((n)/(d))
#define DECLARE_BITMAP(name, size) bool name[size]
#define set_bit(bit, map) ((map)[bit]=true)
#define clear_bit(bit, map) ((map)[bit]=false)
#define test_bit(bit, map) ((map)[bit])
#define bitmap_complement(dest, src, n) do { for(int i=0;i<(n);i++) (dest)[i]=!(src)[i]; } while(0)
#define GFP_KERNEL 0
#define WRITE_ONCE(x, v) ((x)=(v))
#define ARRAY_SIZE(array) (sizeof(array)/sizeof((array)[0]))
struct cpu_status { unsigned int min, max; };
struct cpumask { unsigned int bits; };
typedef struct cpumask cpumask_var_t[1];
struct kernel_param { int unused; };
static const unsigned int nr_cpu_ids=8;
static struct cpu_status msm_perf_cpu_stats[8];
static unsigned int last_mask;
#define per_cpu(array,cpu) ((array)[cpu])
#define for_each_cpu(cpu, mask) for((cpu)=0;(cpu)<8;(cpu)++) if((mask)->bits & (1U<<(cpu)))
static void cpumask_clear(struct cpumask *mask) { mask->bits=0; }
static void cpumask_set_cpu(unsigned int cpu,struct cpumask *mask) { mask->bits|=1U<<cpu; }
static bool zalloc_cpumask_var(cpumask_var_t *mask,int flags) { cpumask_clear(*mask); return true; }
static void free_cpumask_var(cpumask_var_t mask) {}
static bool cpumask_empty(const struct cpumask *mask) { return !mask->bits; }
static bool cpu_possible(unsigned int cpu) { return cpu<nr_cpu_ids; }
static void *kmalloc_array(size_t count,size_t bytes,int flags) { return malloc(count*bytes); }
static void kfree(void *p) { free(p); }
static const char *skip_spaces(const char *s) { while(isspace((unsigned char)*s)) s++; return s; }
static void update_cpu_limits(struct cpumask *mask,bool minimum) { last_mask=mask->bits; }
'''


def previous_setter():
    source = subprocess.check_output(['git', 'show', f'{BASELINE}:{MSM_PERF}'], cwd=ROOT).decode()
    begin = source.index('static int set_cpu_max_freq(')
    end = source.index('static int get_cpu_max_freq(', begin)
    return source[begin:end].replace('static int set_cpu_max_freq(', '__noinline static int old_set_max(')


def main():
    if hasattr(os, 'sched_getaffinity'):
        os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    conversions = '\n'.join(function('lib/kstrtox.c', name) for name in (
        'const char *_parse_integer_fixup_radix(', 'unsigned int _parse_integer_limit('))
    conversions += '\n' + '\n'.join(function('lib/vsprintf.c', name) for name in (
        'static unsigned long long simple_strntoull(', 'static long long simple_strntoll(',
        'int skip_atoi(', 'int vsscanf(', 'int sscanf('))
    source = SHIMS + '\n#define sscanf kernel_sscanf\n#define vsscanf kernel_vsscanf\n'
    source += conversions + '\n' + previous_setter() + '\n'
    source += '\n'.join(function(MSM_PERF, name) for name in (
        'static int parse_cpu_limit_number(', 'static int parse_cpu_limits(',
        'static int set_cpu_freq(')) + '\n'
    source += r'''
static __noinline int new_set_max(const char *buf,const struct kernel_param *unused) {
 return set_cpu_freq(buf,false);
}
typedef int (*setter)(const char *,const struct kernel_param *);
static unsigned long long now(void) {
 struct timespec ts;
 assert(!clock_gettime(CLOCK_MONOTONIC_RAW,&ts));
 return (unsigned long long)ts.tv_sec*1000000000ULL+ts.tv_nsec;
}
static unsigned long long measure(setter set,const char *buf,unsigned int calls) {
 unsigned long long start=now();
 for(unsigned int i=0;i<calls;i++) assert(!set(buf,NULL));
 return now()-start;
}
int main(void) {
 static const char *requests[]={
  "7:844800\n",
  "4:4294967295 5:4294967295 6:4294967295 7:4294967295\n",
  "0:1171200 1:1171200 2:1171200 3:1171200 4:2419200 5:2419200 6:2419200 7:844800\n",
 };
 const unsigned int calls=100000;
 for(unsigned int i=0;i<ARRAY_SIZE(requests);i++) {
  struct cpu_status expected[8];
  memset(msm_perf_cpu_stats,0,sizeof(msm_perf_cpu_stats));
  assert(!old_set_max(requests[i],NULL));
  memcpy(expected,msm_perf_cpu_stats,sizeof(expected));
  unsigned int mask=last_mask;
  memset(msm_perf_cpu_stats,0,sizeof(msm_perf_cpu_stats));
  assert(!new_set_max(requests[i],NULL));
  assert(mask==last_mask && !memcmp(expected,msm_perf_cpu_stats,sizeof(expected)));
  measure(old_set_max,requests[i],10000);
  measure(new_set_max,requests[i],10000);
  for(unsigned int run=0;run<7;run++) {
   unsigned long long old,new;
   if(run%2) {
    new=measure(new_set_max,requests[i],calls);
    old=measure(old_set_max,requests[i],calls);
   } else {
    old=measure(old_set_max,requests[i],calls);
    new=measure(new_set_max,requests[i],calls);
   }
   printf("%u %.3f %.3f\n",i,(double)old/calls,(double)new/calls);
  }
 }
 return 0;
}
'''
    with tempfile.TemporaryDirectory(prefix='lmi-parser-bench-') as directory:
        path = Path(directory) / 'benchmark.c'
        binary = path.with_suffix('')
        path.write_text(source, encoding='utf-8')
        subprocess.run([CC, '-std=gnu11', '-O2', str(path), '-o', str(binary)], check=True)
        rows = [line.split() for line in subprocess.check_output([str(binary)], text=True).splitlines()]
    report = {'scope': 'host request parsing and publication; CPU frequency hardware and hotplug callbacks stubbed',
              'baseline': BASELINE, 'calls_per_trial': 100000, 'repeats': 7,
              'source_commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
              'results_ns_per_write': {}}
    for index, name in enumerate(('one_cpu', 'four_cpu_stock_restore', 'eight_cpu')):
        pairs = [[float(old), float(new)] for case, old, new in rows if int(case) == index]
        assert len(pairs) == 7
        old, new = (statistics.median(items) for items in zip(*pairs))
        report['results_ns_per_write'][name] = {'audit_r4_median': old, 'audit_r5_median': new,
                                                'samples_r4_r5': pairs}
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
