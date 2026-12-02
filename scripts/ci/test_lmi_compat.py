"""Exercise the actual lmi C helpers on a build host before compiling the kernel."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
CC = shutil.which('clang') or shutil.which('cc') or shutil.which('gcc')
if os.environ.get('CI') and not CC:
    raise RuntimeError('The compatibility tests require a host C compiler')

def c_function(path, prefix):
    text = (ROOT / path).read_text()
    start = text.index(prefix)
    brace = text.index('{', start)
    level = 0
    for end in range(brace, len(text)):
        if text[end] == '{':
            level += 1
        elif text[end] == '}':
            level -= 1
            if not level:
                return text[start:end + 1]
    raise ValueError(prefix)

@unittest.skipUnless(CC, 'Host C compiler unavailable; CI requires and runs these tests')
class LmiCompatibilityTests(unittest.TestCase):
    def compile_run(self, code, flags=()):
        with tempfile.TemporaryDirectory(prefix='lmi-compat-', dir=ROOT.parent) as folder:
            folder = Path(folder)
            (folder / 'linux').mkdir()
            (folder / 'linux/types.h').write_text('#include <stdbool.h>\n#include <stdint.h>\n#include <stddef.h>\ntypedef uint8_t u8;\n')
            (folder / 'linux/errno.h').write_text('#define EPROTO 71\n#define EINVAL 22\n')
            source = folder / 'test.c'
            source.write_text(code)
            executable = folder / ('test.exe' if os.name == 'nt' else 'test')
            result = subprocess.run([CC, '-std=c99', '-Wall', '-Wextra', '-Werror', '-I', str(folder), '-I', str(ROOT),
                                     *flags, str(source), '-o', str(executable)], capture_output=True)
            if result.returncode:
                self.fail(result.stderr.decode(errors='replace'))
            subprocess.run([str(executable)], check=True, capture_output=True)

    def test_actual_lpm_events_keep_other_device_votes_and_reject_invalid_ids(self):
        helper = c_function('drivers/cpuidle/lpm-levels.c', 'void lpm_disable_for_dev(')
        self.compile_run('''
#include <assert.h>
#include <stdbool.h>
#define EVENT_INPUT 1
#define EVENT_SUM 2
#define BIT(value) (1UL << (value))
#define WRITE_ONCE(var, value) ((var) = (value))
#define pr_err(...) ((void)0)
#define spin_lock_irqsave(lock, flags) ((void)(lock), (flags) = 0)
#define spin_unlock_irqrestore(lock, flags) ((void)(lock), (void)(flags))
static unsigned long lpm_dev_bitmp;
static bool sleep_disabled_dev;
static int lpm_dev_lock;
''' + helper + '''
int main(void) {
    lpm_disable_for_dev(true, 1); assert(sleep_disabled_dev);
    lpm_disable_for_dev(true, 2); assert(sleep_disabled_dev);
    lpm_disable_for_dev(false, 1); assert(sleep_disabled_dev);
    lpm_disable_for_dev(false, 2); assert(!sleep_disabled_dev);
    lpm_disable_for_dev(true, 1);
    lpm_disable_for_dev(false, (char)-1);
    lpm_disable_for_dev(false, 0);
    lpm_disable_for_dev(false, 3);
    assert(sleep_disabled_dev);
    lpm_disable_for_dev(false, 1); assert(!sleep_disabled_dev);
    return 0;
}
''')

    def test_actual_ir_lengths_reject_overflow_and_partial_spi_words(self):
        self.compile_run('''
#include <assert.h>
#include "drivers/media/rc/ir-spi-lmi.h"
int main(void) {
    assert(ir_spi_lmi_valid_length(0) == 0);
    assert(ir_spi_lmi_valid_length(4) == 0);
    assert(ir_spi_lmi_valid_length(150000) == 0);
    assert(ir_spi_lmi_valid_length(150004) == -EINVAL);
    assert(ir_spi_lmi_valid_length(3) == -EINVAL);
    assert(ir_spi_lmi_valid_length((size_t)-1) == -EINVAL);
    return 0;
}
''')

    def test_actual_lmi_firmware_selection_covers_region_and_bom(self):
        self.compile_run('''
#include <assert.h>
#include <string.h>
#include "drivers/net/wireless/cnss2/lmi_firmware.h"
int main(void) {
    assert(!strcmp(cnss_lmi_bdf_name(false, false, false), "bd_j11.elf"));
    assert(!strcmp(cnss_lmi_bdf_name(false, false, true), "bd_j11_b.elf"));
    assert(!strcmp(cnss_lmi_bdf_name(true, false, false), "bd_j11gl.elf"));
    assert(!strcmp(cnss_lmi_bdf_name(true, false, true), "bd_j11gl.elf"));
    assert(!strcmp(cnss_lmi_bdf_name(false, true, false), "bd_j11in.elf"));
    assert(!strcmp(cnss_lmi_bdf_name(false, true, true), "bd_j11in.elf"));
    assert(!strcmp(CNSS_LMI_REGDB_FILE, "regdb_j11.bin"));
    return 0;
}
''')

    def test_actual_nfc_parser_rejects_truncated_and_oversized_frames(self):
        self.compile_run('''
#include <assert.h>
#include "drivers/nfc/nq-nci-lmi.h"
int main(void) {
    u8 valid[] = {0x60, 0x00, 4, 1, 2, 3, 4};
    u8 empty[] = {0x60, 0x00, 0};
    u8 oversized[] = {0x60, 0x00, 255, 1, 2, 3, 4};
    assert(nqx_lmi_reset_info_offset(valid, sizeof(valid)) == 6);
    assert(nqx_lmi_reset_info_offset(valid, 6) == -EPROTO);
    assert(nqx_lmi_reset_info_offset(valid, 2) == -EPROTO);
    assert(nqx_lmi_reset_info_offset(empty, sizeof(empty)) == -EPROTO);
    assert(nqx_lmi_reset_info_offset(oversized, sizeof(oversized)) == -EPROTO);
    assert(nqx_lmi_reset_info_offset(NULL, 0) == -EPROTO);
    return 0;
}
''')

    def test_actual_ini_fallback_preserves_primary_and_propagates_failure(self):
        helper = c_function('drivers/staging/qcacld-3.0/core/hdd/src/wlan_hdd_main.c', 'static QDF_STATUS hdd_parse_ini(')
        preamble = '''
#include <assert.h>
#include <string.h>
#define MSM_PLATFORM 1
#define CONFIG_MACH_XIAOMI_LMI 1
#include "drivers/staging/qcacld-3.0/core/hdd/inc/wlan_hdd_misc.h"
typedef int QDF_STATUS;
#define QDF_IS_STATUS_ERROR(value) ((value) != 0)
#define hdd_info(...) ((void)0)
static int primary, fallback, calls;
static const char *seen[2];
static QDF_STATUS cfg_parse(const char *name) {
    seen[calls] = name;
    return calls++ == 0 ? primary : fallback;
}
'''
        test = '''
int main(void) {
    primary = 0; fallback = -2; calls = 0;
    assert(hdd_parse_ini() == 0 && calls == 1);
    assert(!strcmp(seen[0], WLAN_INI_FILE));
    primary = -1; fallback = 0; calls = 0;
#ifdef DYNAMIC_SINGLE_CHIP
    assert(hdd_parse_ini() == -1 && calls == 1);
#else
    assert(hdd_parse_ini() == 0 && calls == 2);
    assert(!strcmp(seen[1], "wlan/qca_cld/qca6390/WCNSS_qcom_cfg.ini"));
#endif
    primary = -1; fallback = -2; calls = 0;
#ifdef DYNAMIC_SINGLE_CHIP
    assert(hdd_parse_ini() == -1 && calls == 1);
#else
    assert(hdd_parse_ini() == -2 && calls == 2);
#endif
    return 0;
}
'''
        self.compile_run(preamble + helper + test)
        self.compile_run(preamble + helper + test, flags=('-DDYNAMIC_SINGLE_CHIP="qca6390"',))

    def test_display_exception_rejects_unprivileged_process_name_spoofing(self):
        helper = c_function('drivers/gpu/drm/drm_ioctl.c', 'static bool drm_lmi_control_client(')
        self.compile_run('''
#include <assert.h>
#include <stdbool.h>
#include <string.h>
#define CONFIG_MACH_XIAOMI_LMI 1
#define IS_ENABLED(value) (value)
#define ARRAY_SIZE(value) (sizeof(value) / sizeof((value)[0]))
#define GLOBAL_ROOT_UID 0
#define uid_eq(a,b) ((a) == (b))
#define __kuid_val(value) (value)
static unsigned int uid;
static unsigned int current_euid(void) { return uid; }
static struct { char comm[16]; } task;
#define current (&task)
''' + helper + '''
int main(void) {
    strcpy(task.comm, "displayfeature");
    uid = 10123; assert(!drm_lmi_control_client());
    uid = 1000; assert(drm_lmi_control_client());
    uid = 0; assert(drm_lmi_control_client());
    strcpy(task.comm, "ordinary_app");
    assert(!drm_lmi_control_client());
    return 0;
}
''')

if __name__ == '__main__':
    unittest.main()
