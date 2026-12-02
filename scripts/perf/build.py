"""Build fixed r3 experiments without upstream discovery, promotion or publication."""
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

PINS = json.loads((ROOT / 'scripts/perf/experiments.json').read_text())
STATE = json.loads((ROOT / '.github/lmi-upstream.json').read_text())
OUT = ROOT / 'perf-kernel'


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT)


def save(name, data):
    (OUT / name).write_text(json.dumps(data, indent=2) + '\n')


def prepare():
    OUT.mkdir(exist_ok=False)
    subprocess.run(['git', 'merge-base', '--is-ancestor', PINS['baseline'], 'HEAD'], check=True)
    assert (ROOT / '.github/lmi-upstream.json').read_bytes() == git(
        'show', PINS['baseline'] + ':.github/lmi-upstream.json'), 'r3 dependency pins changed'
    allowed = {*PINS['kernel_paths'], 'build_kernel.sh', 'PERFORMANCE-PLAN.md',
               'PERFORMANCE-RESULTS.md', '.github/workflows/lmi-perf.yml'}
    for path in git('diff', '--name-only', PINS['baseline'], 'HEAD').decode().splitlines():
        assert path in allowed or path.startswith('scripts/perf/'), 'Unreviewed source change: ' + path
    variant = os.environ.get('PERF_VARIANT', 'combined')
    selected = PINS['variants'][variant]
    # Reset only the three explicitly reviewed experiment files, then select
    # patches. All other r3 compatibility and integration changes stay intact.
    for path in PINS['kernel_paths']:
        (ROOT / path).write_bytes(git('show', PINS['baseline'] + ':' + path))
    for name in selected:
        patch = git('diff', PINS['commits'][name] + '^', PINS['commits'][name], '--', *PINS['kernel_paths'])
        subprocess.run(['git', 'apply', '--check', '-'], input=patch, check=True)
        subprocess.run(['git', 'apply', '-'], input=patch, check=True)
    baseline = ROOT / 'scripts/perf/r3.config'
    assert hashlib.sha256(baseline.read_bytes()).hexdigest() == PINS['r3_config_sha256']
    temp = Path(os.environ['RUNNER_TEMP'])
    apk, template, compiler = temp / 'finasu.apk', temp / 'lmi-template.zip', temp / 'clang.tar.gz'
    for asset, destination in ((STATE['finasu']['apk'], apk), (STATE['template'], template),
                               (STATE['toolchain'], compiler)):
        download(asset, destination)
    signer = certificate(apk.read_bytes())
    assert len(signer) == 0x02cc
    assert hashlib.sha256(signer).hexdigest() == '2d89b50aaf1db013c2b6738f973f48b62ea21a3a8d7216bfec3521065d448458'
    assert STATE['finasu']['commit'] == '652b7bc0849deb2ac49d84a208823cae72f338d3'
    env = {'FINASU_TAG': STATE['finasu']['tag'], 'FINASU_COMMIT': STATE['finasu']['commit'],
           'FINASU_CERT_SIZE': '0x02cc', 'FINASU_CERT_SHA256': hashlib.sha256(signer).hexdigest(),
           'FINASU_ANYKERNEL_ARCHIVE': str(template), 'FINASU_BUILD_REVISION': PINS['labels'][variant]}
    with open(os.environ['GITHUB_ENV'], 'a') as file:
        for key, value in env.items():
            file.write(f'{key}={value}\n')
    patch = git('diff', '--binary', PINS['baseline'], '--', *PINS['kernel_paths'], 'build_kernel.sh')
    (OUT / 'prepared-source.patch').write_bytes(patch)
    sources = {path: hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
               for path in [*PINS['kernel_paths'], 'build_kernel.sh']}
    save('inputs.json', {'baseline': PINS['baseline'],
                         'build_recipe_commit': git('rev-parse', 'HEAD').decode().strip(),
                         'prepared_source_sha256': sources,
                         'prepared_patch_sha256': hashlib.sha256(patch).hexdigest(),
                         'variant': variant, 'changes': {key: PINS['commits'][key] for key in selected},
                         'runtime_label': env['FINASU_BUILD_REVISION'], 'dependencies': STATE,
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
    expected = '4.19.325-cip137-APT-lmi-FinaSU-v1.8.1-SUSFS-v2.4.0-' + receipt['runtime_label']
    assert release == expected and len(release) <= 64, release
    config = (output / '.config').read_text()
    old, new = config_values((ROOT / 'scripts/perf/r3.config').read_text()), config_values(config)
    delta = {key: [old.get(key, 'n'), new.get(key, 'n')] for key in old.keys() | new.keys()
             if old.get(key, 'n') != new.get(key, 'n')}
    save('config-delta.json', delta)
    assert set(delta) == {'CONFIG_LOCALVERSION'}, delta
    symbols = (output / 'System.map').read_text()
    for name in ('kernelsu_init', 'susfs_init', 'susfs_security_context_to_sid',
                 'susfs_security_compute_av_user', 'ksu_selinux_hide_init',
                 'ksu_seccomp_allow_driver_install', 'mi_reclaim_global', 'reclaim_global',
                 'ramoops_memreserve', 'msm_register_ramoops_device'):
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
        for name, data in (('Image', image), ('dtb', dtb), ('dtbo.img', dtbo)):
            (OUT / name).write_bytes(data)
    for source, name in ((output / '.config', 'kernel.config'), (output / 'System.map', 'System.map'),
                         (output / 'include/config/kernel.release', 'kernel.release'),
                         (packages[0], 'EXPERIMENTAL-' + receipt['variant'] + '-AnyKernel3.zip')):
        (OUT / name).write_bytes(source.read_bytes())
    save('verification.json', {'kernel_release': release, 'config_delta': delta, 'lmi_hook_sizes': hooks,
                               'r3_device_tree_and_TWRP_guards': 'passed', 'device_tested': False,
                               'performance_benefit_verified': False})
    checksums = []
    for path in sorted(OUT.iterdir()):
        if path.name != 'SHA256SUMS' and path.is_file():
            checksums.append(hashlib.sha256(path.read_bytes()).hexdigest() + '  ' + path.name)
    (OUT / 'SHA256SUMS').write_text('\n'.join(checksums) + '\n')


if __name__ == '__main__':
    {'prepare': prepare, 'verify': verify}[sys.argv[1]]()
