"""Host regression checks using the patched C functions and installer helper."""
from pathlib import Path
import os
import re
import shutil
import subprocess
import sys
import tempfile

root = Path(sys.argv[1]).resolve()
scripts = Path(__file__).resolve().parent

def source(name):
    return (root / name).read_text(encoding='utf8')

def function(text, name):
    match = re.search(r'(?m)^(?:static (?:inline )?)?(?:int|void|bool|pagemap_entry_t) ' + name + r'\([^;{}]*\)\s*\{', text)
    assert match, name
    begin = text.index('{', match.start())
    depth = 1
    i = begin + 1
    while depth:
        depth += (text[i] == '{') - (text[i] == '}')
        i += 1
    return text[match.start():i] + '\n'

cc = os.environ.get('HOST_TEST_CC', 'cc')
assert shutil.which(cc), 'Host C compiler is required'
shell = os.environ.get('HOST_TEST_SH', 'sh')

with tempfile.TemporaryDirectory(prefix='lmi-runtime-') as temp:
    temp = Path(temp)
    def run_c(name, text):
        c = temp / (name + '.c')
        exe = temp / name
        c.write_text(text, encoding='utf8')
        subprocess.run([cc, '-std=gnu11', '-Wall', '-Werror', '-Wno-unused-function', '-Wno-unused-parameter', str(c), '-o', str(exe)], check=True)
        subprocess.run([str(exe)], check=True)
        print(name + ' passed', flush=True)

    pm = source('fs/proc/task_mmu.c')
    preamble = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#define CONFIG_KSU_SUSFS_SUS_MAP 1
#define PAGE_SIZE 4096UL
#define PM_END_OF_BUFFER 1
#define PM_PFRAME_MASK ((1ULL << 55) - 1)
typedef uint64_t u64;
typedef struct { u64 pme; } pagemap_entry_t;
struct pagemapread { int pos, len; pagemap_entry_t *buffer; bool show_pfn; };
struct inode { bool hidden; };
struct file { struct inode *inode; };
struct vm_area_struct { struct file *vm_file; };
static bool filtered;
#define file_inode(f) ((f)->inode)
#define SUSFS_IS_INODE_SUS_MAP(i) ((i)->hidden && filtered)
'''
    run_c('pagemap-range', preamble + ''.join(function(pm, n) for n in ['make_pme', 'add_to_pagemap', 'pagemap_susfs_hidden', 'pagemap_susfs_fill']) + r'''
int main(void) {
    pagemap_entry_t out[8] = {0};
    struct pagemapread pm = {.pos=0, .len=8, .buffer=out};
    struct inode inode = {true}; struct file file = {&inode};
    struct vm_area_struct vma = {&file};
    pagemap_entry_t normal = make_pme(123, 1ULL << 63);
    filtered = true;
    assert(pagemap_susfs_hidden(&vma));
    assert(!pagemap_susfs_hidden(NULL));
    assert(!add_to_pagemap(0, &normal, &pm));
    assert(!pagemap_susfs_fill(PAGE_SIZE, PAGE_SIZE * 4, &pm));
    assert(!add_to_pagemap(PAGE_SIZE * 4, &normal, &pm));
    assert(pm.pos == 5 && out[0].pme == normal.pme && out[4].pme == normal.pme);
    for (int i=1; i<4; ++i) assert(out[i].pme == 0);
    pm.pos=0; pm.len=2;
    assert(pagemap_susfs_fill(0, PAGE_SIZE * 4, &pm) == PM_END_OF_BUFFER);
    assert(pm.pos == 2);
    filtered = false; assert(!pagemap_susfs_hidden(&vma));
    return 0;
}
''')
    # Check all three page-walk paths, including holes and huge pages.
    assert 'pagemap_susfs_fill' in function(pm, 'pagemap_pmd_range')
    assert 'pagemap_susfs_fill' in function(pm, 'pagemap_hugetlb_range')
    assert '!pagemap_susfs_hidden(vma)' in function(pm, 'pagemap_pte_hole')
    assert 'find_vma(mm, start_vaddr)' not in pm[pm.index('static ssize_t pagemap_read('):]

    pre = source('FinaSU/kernel/preinit/preinit.c')
    preamble = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#define CONFIG_KSU_HOOK_SUSFS_INLINE 1
#define __user
#define INIT_PATH "/system/bin/init"
#define O_CLOEXEC 1
#define READ_ONCE(x) (x)
#define xchg(p,v) __extension__ ({ __typeof__(*(p)) old=*(p); *(p)=(v); old; })
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define PTR_ERR(p) ((long)(p))
#define pr_err(...) do {} while(0)
#define pr_info(...) do {} while(0)
struct file { int unused; };
struct filename { const char *name; };
struct user_arg_ptr { const char *arg; };
static struct file staged, *ksu_preinit_file;
static struct filename *direct_orig_filename, *direct_swapped_filename;
static int direct_preinit_fd=-1, next_fd, closed, freed, fput_count;
static bool fail_name;
static const char *ksu_get_user_arg_ptr(struct user_arg_ptr a, int n) { return a.arg; }
static int strncpy_from_user(char *d,const char *s,size_t n) { strncpy(d,s,n); return strlen(s); }
static int get_unused_fd_flags(int flags) { return next_fd; }
static void fd_install(int fd,struct file *f) { assert(f == &staged); }
static void fput(struct file *f) { ++fput_count; }
static void ksu_close_fd(int fd) { assert(fd == next_fd); ++closed; }
static struct filename *getname_kernel(const char *s) {
    if (fail_name) return (void *)-12;
    struct filename *f=malloc(sizeof(*f)); f->name=strdup(s); return f;
}
static void putname(struct filename *f) { ++freed; free((void*)f->name); free(f); }
'''
    run_c('preinit-fd-zero', preamble + function(pre, 'ksu_setup_preinit_file') + function(pre, 'ksu_preinit_handle_post_execveat') + r'''
int main(void) {
    struct filename original={INIT_PATH}, *filename=&original;
    struct user_arg_ptr argv={"selinux_setup"};
    int fd=-100, flags=0, result=0, prefd;
    next_fd=0; ksu_preinit_file=&staged;
    prefd=ksu_setup_preinit_file(&filename, &argv);
    assert(prefd == 0 && filename != &original && !strcmp(filename->name,"/proc/self/fd/0"));
    assert(!ksu_preinit_handle_post_execveat(&fd,&filename,&argv,NULL,&flags,&result,&prefd));
    assert(filename == &original && prefd == -1 && freed == 1 && closed == 0);
    ksu_preinit_file=&staged; result=-2;
    prefd=ksu_setup_preinit_file(&filename, &argv);
    assert(ksu_preinit_handle_post_execveat(&fd,&filename,&argv,NULL,&flags,&result,&prefd));
    assert(filename == &original && prefd == -1 && freed == 2 && closed == 1);
    ksu_preinit_file=&staged; fail_name=true;
    assert(ksu_setup_preinit_file(&filename,&argv) == -1 && filename == &original && closed == 2);
    fail_name=false; next_fd=-24; ksu_preinit_file=&staged;
    assert(ksu_setup_preinit_file(&filename,&argv) == -1 && fput_count == 1);
    return 0;
}
''')

    sus = source('fs/susfs.c')
    run_c('susfs-feature-oom', r'''
#include <assert.h>
#include <stdbool.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#define __user
#define GFP_KERNEL 0
#define CONFIG_KSU_SUSFS_SUS_PATH 1
#define SUSFS_ENABLED_FEATURES_SIZE 8192
#define SUSFS_LOGE(...) do {} while(0)
#define SUSFS_LOGI(...) do {} while(0)
struct st_susfs_enabled_features { char enabled_features[8192]; int err; };
static bool fail_alloc;
static void *kzalloc(size_t n,int flags) { return fail_alloc ? NULL : calloc(1,n); }
static int copy_to_user(void *d,const void *s,size_t n) { memcpy(d,s,n); return 0; }
static int copy_from_user(void *d,const void *s,size_t n) { memcpy(d,s,n); return 0; }
#define kfree free
''' + function(sus, 'copy_config_to_buf') + function(sus, 'susfs_get_enabled_features') + r'''
int main(void) {
    struct st_susfs_enabled_features result;
    void *arg=&result;
    memset(&result,0x7f,sizeof(result)); fail_alloc=true;
    susfs_get_enabled_features(&arg); assert(result.err == -ENOMEM);
    fail_alloc=false; susfs_get_enabled_features(&arg);
    assert(result.err == 0 && !strcmp(result.enabled_features,"CONFIG_KSU_SUSFS_SUS_PATH\n"));
    return 0;
}
''')
    runtime = source('FinaSU/kernel/runtime/ksud_integration.c')
    run_c('input-stop-deferred', r'''
#include <assert.h>
#include <stdbool.h>
#define CONFIG_KSU_HOOK_SUSFS_INLINE 1
struct work_struct { int unused; };
static struct work_struct stop_input_hook_work;
static int input_hook_stopped, queued;
static bool locked=true;
static struct { bool enabled; } ksu_is_input_hook_enabled={true};
static int atomic_xchg(int *v,int next) { int old=*v;*v=next;return old; }
#define static_key_enabled(k) ((k)->enabled)
#define static_branch_disable(k) do { assert(!locked);(k)->enabled=false; } while(0)
static void schedule_work(struct work_struct *w) { assert(w==&stop_input_hook_work);++queued; }
''' + function(runtime, 'do_stop_input_hook') + function(runtime, 'ksu_stop_input_hook_runtime') + r'''
int main(void) {
    ksu_stop_input_hook_runtime();
    assert(input_hook_stopped==1 && queued==1 && ksu_is_input_hook_enabled.enabled);
    ksu_stop_input_hook_runtime(); assert(queued==1);
    locked=false;do_stop_input_hook(&stop_input_hook_work);
    assert(!ksu_is_input_hook_enabled.enabled);
    return 0;
}
''')
    stop = function(runtime, 'ksu_stop_input_hook_runtime')
    assert 'static_branch_disable' not in stop and 'schedule_work' in stop and 'atomic_xchg' in stop
    assert 'DECLARE_WORK(stop_input_hook_work' in runtime
    assert 'static_branch_disable' in function(runtime, 'do_stop_input_hook')
    execute = source('fs/exec.c')
    wrapper = function(execute, '__do_execve_file')
    assert 'preinit_fd >= 0' in wrapper and 'int preinit_fd = -1' in wrapper
    assert 'static_branch_likely(&ksu_su_compat_enabled)' not in wrapper
    ext = source('FinaSU/kernel/extension/susfs.c')
    assert 'case CMD_SUSFS_SET_SUS_PATH_UID_FILTER:' in ext
    assert 'susfs_parse_sus_path_app_strings();' in source('FinaSU/kernel/manager/pkg_observer.c')
    off = sus.split('#ifdef CONFIG_KSU_SUSFS_ENABLE_LOG',1)[1].split('#else',1)[1].split('#endif',1)[0]
    assert '#define SUSFS_LOGI_RL' in off and '#define SUSFS_LOGE_RL' in off
    avc = source('security/selinux/avc.c')
    part = avc.split('if (unlikely(tsid == susfs_ksu_sid))',1)[1].split('goto bypass_orig_flow;',1)[0]
    assert 'kfree(scontext)' in part
    assert 'atomic_cmpxchg(&sdcard_monitor_started' in sus
    assert 'for (attempt = 0; attempt < 60;' in sus
    assert 'susfs_finish_sdcard_monitor(0)' in sus
    print('Source invariants passed', flush=True)

    helper = scripts / 'lmi-rom-detect.sh'
    # Exercise the same shell helper that will be included in the AK3.
    program = r'''
set -eu
. "$1"
expect() {
  expected=$1; shift
  actual=$(lmi_classify_rom "$@" || true)
  [ "$actual" = "$expected" ]
}
expect miui missi-user '' ''
expect miui qssi-userdebug '' ''
expect miui miproduct_lmi-user '' ''
expect miui custom_lmi V14 ''
expect miui custom_lmi '' OS2.0
expect '' lineage_lmi '' ''
expect '' custom_lmi unknown false
fixture=$2
file_getprop() { awk -F= -v key="$2" '$1==key {print substr($0,length(key)+2);exit}' "$1"; }
getprop() { [ "$1" != ro.miui.ui.version.name ] || printf '%s\n' V14; return 0; }
LMI_ROM_PROP_FILES=$fixture
printf 'ro.build.flavor=lineage_lmi-user\n' > "$fixture"
if lmi_detect_rom; then exit 1; fi
printf 'ro.build.flavor=custom_lmi-user\nro.mi.os.version.name=OS2.0\n' > "$fixture"
[ "$(lmi_detect_rom)" = miui ]
printf 'ro.build.flavor=custom_lmi-user\nro.miui.ui.version.name=V14\n' > "$fixture"
[ "$(lmi_detect_rom)" = miui ]
LMI_ROM_PROP_FILES=$fixture.missing
[ "$(lmi_detect_rom)" = miui ]
'''
    subprocess.run([shell, '-c', program, 'lmi-rom-test', str(helper), str(temp/'build.prop')], check=True)
    print('ROM classifier and mounted-system precedence passed', flush=True)

print('All host regressions passed; kernel/device runtime tests remain separate', flush=True)
