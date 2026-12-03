"""Build reviewed lmi r3 fixes without production promotion."""
from pathlib import Path
from zipfile import ZipFile
import hashlib
import json
import os
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/ci'))
from asset_tools import certificate, download
from lmi_compatibility import verify_lmi_compatibility
from lmi_device_tree import verify_lmi_device_trees

PINS = json.loads((ROOT / 'scripts/audit/inputs.json').read_text())
STATE = json.loads((ROOT / '.github/lmi-upstream.json').read_text())
# The audit branch can update FinaSU independently of the stable sync checkpoint.
FINASU = PINS.get('finasu', STATE['finasu'])
OUT = ROOT / 'audit-kernel'


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT)


def save(name, data):
    (OUT / name).write_text(json.dumps(data, indent=2) + '\n')


def prepare():
    OUT.mkdir(exist_ok=False)
    subprocess.run(['git', 'merge-base', '--is-ancestor', PINS['baseline'], 'HEAD'], check=True)
    assert (ROOT / '.github/lmi-upstream.json').read_bytes() == git(
        'show', PINS['baseline'] + ':.github/lmi-upstream.json'), 'r3 dependency pins changed'
    allowed = {*PINS['source_paths'], 'LMI-AUDIT.md', '.github/workflows/lmi-audit.yml'}
    for path in git('diff', '--name-only', PINS['baseline'], 'HEAD').decode().splitlines():
        assert path in allowed or path.startswith('scripts/audit/'), 'Unreviewed source change: ' + path
    for commit in PINS['changes'].values():
        subprocess.run(['git', 'merge-base', '--is-ancestor', commit, 'HEAD'], check=True)
    baseline = ROOT / 'scripts/audit/r3.config'
    assert hashlib.sha256(baseline.read_bytes()).hexdigest() == PINS['r3_config_sha256']
    temp = Path(os.environ['RUNNER_TEMP'])
    apk, template, compiler = temp / 'finasu.apk', temp / 'lmi-template.zip', temp / 'clang.tar.gz'
    for asset, destination in ((FINASU['apk'], apk), (STATE['template'], template),
                               (STATE['toolchain'], compiler)):
        download(asset, destination)
    signer = certificate(apk.read_bytes())
    assert len(signer) == 0x02cc
    assert hashlib.sha256(signer).hexdigest() == '2d89b50aaf1db013c2b6738f973f48b62ea21a3a8d7216bfec3521065d448458'
    env = {'FINASU_TAG': FINASU['tag'], 'FINASU_COMMIT': FINASU['commit'],
           'FINASU_CERT_SIZE': '0x02cc', 'FINASU_CERT_SHA256': hashlib.sha256(signer).hexdigest(),
           'FINASU_ANYKERNEL_ARCHIVE': str(template), 'FINASU_BUILD_REVISION': PINS['runtime_label']}
    with open(os.environ['GITHUB_ENV'], 'a') as file:
        for key, value in env.items():
            file.write(f'{key}={value}\n')
    patch = git('diff', '--binary', PINS['baseline'], '--', *PINS['source_paths'], 'build_kernel.sh')
    (OUT / 'prepared-source.patch').write_bytes(patch)
    sources = {path: hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
               for path in PINS['source_paths']}
    save('inputs.json', {'baseline': PINS['baseline'],
                         'build_recipe_commit': git('rev-parse', 'HEAD').decode().strip(),
                         'prepared_source_sha256': sources,
                         'prepared_patch_sha256': hashlib.sha256(patch).hexdigest(),
                         'variant': 'audit', 'changes': PINS['changes'],
                         'runtime_label': env['FINASU_BUILD_REVISION'], 'dependencies': {**STATE, 'finasu': FINASU},
                         'device_tested': False, 'performance_benefit_verified': False})


def config_values(text):
    values = {}
    for line in text.splitlines():
        if match := re.fullmatch(r'(CONFIG_[A-Z0-9_]+)=(.*)', line):
            values[match[1]] = match[2]
        elif match := re.fullmatch(r'# (CONFIG_[A-Z0-9_]+) is not set', line):
            values[match[1]] = 'n'
    return values


def verify():
    receipt = json.loads((OUT / 'inputs.json').read_text())
    for path, digest in receipt['prepared_source_sha256'].items():
        assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == digest, path
    assert hashlib.sha256((OUT / 'prepared-source.patch').read_bytes()).hexdigest() == receipt['prepared_patch_sha256']
    output = ROOT / 'out_miui'
    release = (output / 'include/config/kernel.release').read_text().strip()
    finasu = receipt['dependencies']['finasu']
    assert finasu == FINASU
    assert subprocess.check_output(['git', '-C', 'FinaSU', 'rev-parse', 'HEAD'], cwd=ROOT).decode().strip() == finasu['commit']
    expected = f"4.19.325-cip137-APT-lmi-FinaSU-{finasu['tag']}-SUSFS-v2.4.0-{receipt['runtime_label']}"
    assert release == expected and len(release) <= 64, release
    config = (output / '.config').read_text()
    old, new = config_values((ROOT / 'scripts/audit/r3.config').read_text()), config_values(config)
    delta = {key: [old.get(key, 'n'), new.get(key, 'n')] for key in old.keys() | new.keys()
             if old.get(key, 'n') != new.get(key, 'n')}
    save('config-delta.json', delta)
    expected_delta = {'CONFIG_LOCALVERSION', *('CONFIG_' + k for k in PINS['disabled_config'])}
    assert set(delta) == expected_delta, delta
    for name in PINS['disabled_config']:
        assert delta['CONFIG_' + name] == ['y', 'n'], name
    symbols = (output / 'System.map').read_text()
    for option in ('CONFIG_TOUCHSCREEN_FTS', 'CONFIG_TOUCHSCREEN_FTS_FOD'):
        assert new[option] == 'y', option
    for name in ('kernelsu_init', 'susfs_init', 'susfs_security_context_to_sid',
                 'susfs_security_compute_av_user', 'ksu_selinux_hide_init',
                 'ksu_seccomp_allow_driver_install', 'mi_reclaim_global', 'reclaim_global',
                 'ramoops_memreserve', 'msm_register_ramoops_device',
                 'fts_i2c_read', 'fts_i2c_write', 'fts_ts_interrupt', 'zcomp_decompress'):
        assert re.search(r' [tT] ' + name + r'$', symbols, re.M), name
    assert re.search(r' [a-zA-Z] __tracepoint_android_vh_do_send_sig_info$', symbols, re.M)
    packages = list(ROOT.glob('APTKernel_MIUI_lmi_FinaSU-*-SUSFS-*.zip'))
    assert len(packages) == 1
    with ZipFile(packages[0]) as archive:
        assert archive.testzip() is None
        image, dtb, dtbo = (archive.read('kernels/miui/' + name) for name in ('Image', 'dtb', 'dtbo.img'))
        assert b'Linux version ' + release.encode() in image
        verify_lmi_device_trees(dtb, dtbo)
        hooks = verify_lmi_compatibility(config, symbols, image, output / 'vmlinux')
        assert b'"$AKHOME/tools/busybox" awk' in archive.read('tools/getprop.sh')
        assert b'\n    mount_apex;\n' not in archive.read('META-INF/com/google/android/update-binary')
        for name, digest in PINS['installer_sha256'].items():
            assert hashlib.sha256(archive.read(name)).hexdigest() == digest, name
        for name, data in (('Image', image), ('dtb', dtb), ('dtbo.img', dtbo)):
            (OUT / name).write_bytes(data)
    for source, name in ((output / '.config', 'kernel.config'), (output / 'System.map', 'System.map'),
                         (output / 'include/config/kernel.release', 'kernel.release'),
                         (packages[0], 'EXPERIMENTAL-' + receipt['variant'] + '-AnyKernel3.zip')):
        (OUT / name).write_bytes(source.read_bytes())
    save('verification.json', {'kernel_release': release, 'finasu': finasu, 'config_delta': delta, 'lmi_hook_sizes': hooks,
                               'image_bytes': len(image), 'r3_device_tree_and_TWRP_guards': 'passed', 'device_tested': False,
                               'performance_benefit_verified': False})
    checksums = []
    for path in sorted(OUT.iterdir()):
        if path.name != 'SHA256SUMS' and path.is_file():
            checksums.append(hashlib.sha256(path.read_bytes()).hexdigest() + '  ' + path.name)
    (OUT / 'SHA256SUMS').write_text('\n'.join(checksums) + '\n')


if __name__ == '__main__':
    {'prepare': prepare, 'verify': verify}[sys.argv[1]]()
