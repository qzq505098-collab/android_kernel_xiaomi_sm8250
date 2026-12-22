"""Validate the shipping lmi MIUI configuration and the Image's embedded config."""
from pathlib import Path
import gzip
import json
import re
import sys

root, config_path = map(Path, sys.argv[1:3])
raw = config_path.read_bytes()
config = dict(re.findall(r'^CONFIG_(\w+)=(.*)$', raw.decode(), re.M))
required = '''KSU KSU_LEGACY_419 KSU_HOOK_SUSFS_INLINE KSU_SUSFS
KSU_SUSFS_SUS_PATH KSU_SUSFS_SUS_MOUNT KSU_SUSFS_SUS_KSTAT
KSU_SUSFS_SPOOF_UNAME KSU_SUSFS_ENABLE_LOG KSU_SUSFS_SPOOF_CMDLINE_OR_BOOTCONFIG
KSU_SUSFS_OPEN_REDIRECT KSU_SUSFS_SUS_MAP KSU_SUSFS_HIDE_KSU_SUSFS_SYMBOLS
MACH_XIAOMI_LMI MACH_XIAOMI_SM8250 XIAOMI_MIUI ARM64_4K_PAGES
THREAD_INFO_IN_TASK KPROBES KALLSYMS_ALL EXT4_FS OVERLAY_FS
STATIC_USERMODEHELPER TASK_DELAY_ACCT PERF_HELPER BOOTUP_RECLAIM LTO_NONE IKCONFIG'''.split()
for key in required:
    assert config.get(key) == 'y', key
for key in ['KSU_HOOK_TRACEPOINT', 'LTO_CLANG', 'SHADOW_CALL_STACK', 'KSU_SUSFS_PRIORITY_UID_FILTER']:
    assert config.get(key, 'n') == 'n', key
assert config['STATIC_USERMODEHELPER_PATH'] == '"/system/bin/micd"'
for key, value in config.items():
    if key.startswith('MACH_XIAOMI_') and key not in ['MACH_XIAOMI_LMI', 'MACH_XIAOMI_SM8250']:
        assert value != 'y', key
panel = root / 'arch/arm64/boot/dts/vendor/qcom/dsi-panel-j11-38-08-0a-fhd-cmd.dtsi'
text = panel.read_text()
assert 'qcom,mdss-pan-physical-width-dimension = <695>;' in text
assert 'qcom,mdss-pan-physical-height-dimension = <1545>;' in text
result = {'shipping_config_passed': True, 'required': required, 'priority_uid_filter': 'disabled', 'panel_dimensions': [695, 1545]}
if len(sys.argv) > 3:
    image = Path(sys.argv[3]).read_bytes()
    start = image.index(b'IKCFG_ST') + 8
    end = image.index(b'IKCFG_ED', start)
    assert gzip.decompress(image[start:end]) == raw, 'Image config mismatch'
    result['embedded_config_matches'] = True
print(json.dumps(result, indent=2))
