"""Validate effective lmi hardware configuration and nonempty performance hooks."""
import re
import subprocess

REQUIRED_CONFIG = {
    'CNSS2': 'y', 'CNSS2_QMI': 'y', 'CNSS_QCA6390': 'y', 'CNSS_UTILS': 'y',
    'QCA_CLD_WLAN': 'y', 'QCA_CLD_WLAN_PROFILE': '"qca6390"',
    'NFC_NQ': 'y', 'IR_SPI_LMI': 'y', 'LEDS_AW2015': 'y', 'XLOGCHAR': 'y',
    'CPU_FREQ_GOV_SCHEDUTIL': 'y', 'SCHEDUTIL_UP_RATE_LIMIT': '500',
    'SCHEDUTIL_DOWN_RATE_LIMIT': '20000', 'ZRAM': 'y',
    'ZRAM_DEF_COMP_LZ4': 'y', 'ZRAM_DEF_COMP': '"lz4"',
    'THERMAL': 'y', 'THERMAL_TSENS': 'y', 'CPU_THERMAL': 'y',
}

def verify_lmi_compatibility(config, symbols, image, vmlinux):
    for name, expected in REQUIRED_CONFIG.items():
        if not re.search('^CONFIG_' + name + '=' + re.escape(expected) + '$', config, re.M):
            raise ValueError('Missing effective lmi config: ' + name + '=' + expected)
    for name in ('aw2015_led_init', 'xlogchar_kwrite', 'hdd_sysfs_create_powerstats_interface',
                 'touch_irq_boost', 'lpm_disable_for_dev', 'lmi_ir_probe'):
        if not re.search(r' [tT] ' + name + r'$', symbols, re.M):
            raise ValueError('Missing linked lmi implementation: ' + name)
    for marker in (b'bd_j11.elf', b'bd_j11_b.elf', b'bd_j11gl.elf', b'bd_j11in.elf',
                   b'regdb_j11.bin', b'peach_v2', b'ir_spi', b'wlan/qca_cld/qca6390/WCNSS_qcom_cfg.ini'):
        if marker not in image:
            raise ValueError('Missing lmi firmware/PowerHAL ABI marker: ' + marker.decode())
    listing = subprocess.check_output(['aarch64-linux-gnu-nm', '-S', '--defined-only', str(vmlinux)]).decode()
    sizes = {}
    for line in listing.splitlines():
        fields = line.split()
        if len(fields) == 4 and fields[3] in ('touch_irq_boost', 'lpm_disable_for_dev'):
            sizes[fields[3]] = int(fields[1], 16)
    for name in ('touch_irq_boost', 'lpm_disable_for_dev'):
        if sizes.get(name, 0) <= 4:
            raise ValueError('lmi performance hook is missing or compiled to a no-op: ' + name)
    return sizes
