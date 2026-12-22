#!/usr/bin/env bash
# Adapted from AstideLabs/android_kernel_xiaomi_sm8250 v20260821-a8adb967 build_kernel.sh (lmi MIUI).
set -euo pipefail
[[ ${1:-lmi} == lmi ]]
export ARCH=arm64 SUBARCH=arm64 PATH="$HOME/zyc-clang/bin:$PATH"
opts=(-j"$(nproc)" O="$PWD/out" ARCH=arm64 SUBARCH=arm64 LLVM=1 LLVM_IAS=1 CC="ccache clang" HOSTCC="ccache clang" CROSS_COMPILE=aarch64-linux-gnu- CROSS_COMPILE_ARM32=arm-linux-gnueabi-)
# Certificate extracted from LyraVoid/FinaSU v2.1.1 release APK
# (SHA256 1a0df85ebddd94c90f4d610975e502913244cb980d0d2eb7d25c27282db29e96).
# Match muling0721/GKI_FinaSU f46d638e via Kbuild variables.
manager_hash=2d89b50aaf1db013c2b6738f973f48b62ea21a3a8d7216bfec3521065d448458
opts+=(KSU_EXPECTED_SIZE2=0x02cc KSU_EXPECTED_HASH2="$manager_hash" KSU_SECOND_SIGNATURE_RELEASE=1)
build() { make "${opts[@]}" "$@"; }
fetch() {
  curl -fLsS --retry 4 "$1" -o "$2"
  echo "$3  $2" | sha256sum -c -
}
test ! -e FinaSU
git clone --single-branch -b master https://github.com/LyraVoid/FinaSU.git FinaSU
git -C FinaSU checkout --detach 19ab34b16668c09dc62a544b1d6f500712c61807
test "$(git -C FinaSU rev-parse HEAD)" = 19ab34b16668c09dc62a544b1d6f500712c61807
for p in scripts/lmi-4.19-{kernel-apis,susfs-kernel,selinux-query,seccomp-install}.patch; do
  git apply --reverse --check "$p" 2>/dev/null || git apply "$p"
done
# SUSFS v2.4.0: GKI android12-5.10 upstream 6f9968f20f0afa11a21f40ed159262c3b3881c73.
git apply --check scripts/lmi-4.19-finasu-inline.patch
git apply scripts/lmi-4.19-finasu-inline.patch
git apply --check scripts/lmi-4.19-susfs-feature-hooks.patch
git apply scripts/lmi-4.19-susfs-feature-hooks.patch
for p in scripts/finasu-4.19{,-port,-arm64-blocks,-susfs,-selinux-query,-seccomp-field,-seccomp-install}.patch; do
  git -C FinaSU apply "$PWD/$p"
done
git apply --check scripts/lmi-4.19-runtime-fixes.patch
git apply scripts/lmi-4.19-runtime-fixes.patch
git -C FinaSU apply --check "$PWD/scripts/finasu-4.19-runtime-fixes.patch"
git -C FinaSU apply "$PWD/scripts/finasu-4.19-runtime-fixes.patch"
git apply --check scripts/lmi-4.19-upstream-coverage.patch
git apply scripts/lmi-4.19-upstream-coverage.patch
git -C FinaSU apply --check "$PWD/scripts/finasu-4.19-upstream-coverage.patch"
git -C FinaSU apply "$PWD/scripts/finasu-4.19-upstream-coverage.patch"
sh FinaSU/kernel/setup.sh --dir "$PWD/FinaSU"
# These references are conditional on the panel and battery model.
sed -i 's/^static void _sde_encoder_input_handler_unregister(/static void __maybe_unused _sde_encoder_input_handler_unregister(/' techpack/display/msm/sde/sde_encoder.c
sed -i 's/\*data, \*fallback_type;/\*data, \*fallback_type __maybe_unused;/' drivers/power/supply/qcom/qpnp-fg-gen4.c
v=arch/arm64/configs/vendor
mkdir -p out dist
scripts/kconfig/merge_config.sh -m -O out "$v/kona-perf_defconfig" "$v/xiaomi/sm8250-common.config" "$v/xiaomi/lmi.config"
scripts/config --file out/.config -e KSU -e KSU_LEGACY_419 -e THREAD_INFO_IN_TASK -e KSU_SUSFS -d KSU_SUSFS_PRIORITY_UID_FILTER -e KPROBES -e KALLSYMS_ALL -e EXT4_FS -e FTRACE -e FTRACE_SYSCALLS -e HEADERS_INSTALL -e OVERLAY_FS
# AstideLabs lmi MIUI panel and ROM configuration.
DTS_SOURCE=arch/arm64/boot/dts/vendor/qcom
grep -q 'SUSFS_VERSION "v2.4.0"' include/linux/susfs.h
grep -Fq 'obj-$(CONFIG_KSU_SUSFS) += susfs.o' fs/Makefile || printf '\nobj-$(CONFIG_KSU_SUSFS) += susfs.o\n' >> fs/Makefile
sed -i 's/<155>/<1545>/g' ${DTS_SOURCE}/dsi-panel-j11-38-08-0a-fhd-cmd.dtsi
sed -i 's/<70>/<695>/g' ${DTS_SOURCE}/dsi-panel-j11-38-08-0a-fhd-cmd.dtsi
scripts/config --file out/.config \
            --set-str STATIC_USERMODEHELPER_PATH /system/bin/micd \
            -e OVERLAY_FS \
            -d LTO_CLANG \
            -e LTO_NONE \
            -d SHADOW_CALL_STACK \
            -e XIAOMI_MIUI \
            -e TASK_DELAY_ACCT \
            -e PERF_HELPER \
            -e BOOTUP_RECLAIM
test -s FinaSU/kernel/extension/susfs.c
bash FinaSU/kernel/tools/check_susfs_inline.sh .
hook=KSU_HOOK_SUSFS_INLINE
scripts/config --file out/.config -d KSU_HOOK_TRACEPOINT -e "$hook"
echo "Selected backend: $hook"
build olddefconfig
for k in MACH_XIAOMI_LMI XIAOMI_MIUI KSU_SUSFS KSU KSU_LEGACY_419 "$hook"; do grep -x "CONFIG_$k=y" out/.config; done
grep -Fx '# CONFIG_KSU_HOOK_TRACEPOINT is not set' out/.config
python3 scripts/check-lmi-config.py . out/.config > dist/configuration-verification.json
python3 scripts/test-lmi-runtime.py . | tee dist/runtime-regression-tests.txt
python3 scripts/generate-lmi-symbol-filter.py out/include/generated/ksu_susfs_symbols.h --seed
python3 scripts/test-lmi-upstream-coverage.py . out/include/generated/ksu_susfs_symbols.h | tee dist/upstream-coverage-regressions.txt
build headers_install
build security/selinux/ fs/namespace.o
cp out/.config out/.config.shipping
matrix_targets=(drivers/kernelsu/ drivers/input/input.o fs/exec.o fs/open.o fs/read_write.o fs/ioctl.o fs/stat.o fs/susfs.o fs/namei.o fs/readdir.o fs/proc/base.o fs/proc/task_mmu.o fs/proc/fd.o fs/proc/cmdline.o fs/proc_namespace.o fs/notify/fdinfo.o fs/statfs.o fs/super.o mm/memory.o security/selinux/ kernel/kallsyms.o kernel/sys.o kernel/reboot.o kernel/seccomp.o)
check_profile() {
  local name=$1
  shift
  cp out/.config.shipping out/.config
  scripts/config --file out/.config "$@"
  build olddefconfig
  while (($#)); do
    case "$1" in
      -e) grep -Fx "CONFIG_$2=y" out/.config ;;
      -d)
        if grep -Eq "^CONFIG_$2=(y|m)$" out/.config; then
          echo "Profile unexpectedly enabled CONFIG_$2" >&2
          exit 1
        fi
        printf 'CONFIG_%s=n (resolved)\n' "$2"
        ;;
      *) echo "Unknown profile option $1" >&2; exit 1 ;;
    esac
    shift 2
  done
  cp out/.config "dist/profile-$name.config"
  build KSU_REQUIRE_PREINIT=1 "${matrix_targets[@]}"
  echo "$name passed" | tee -a dist/conditional-build-checks.txt
}
check_profile Inline-log-disabled -d KSU_SUSFS_ENABLE_LOG
check_profile Inline-features-disabled -d KSU_SUSFS_ENABLE_LOG -d KSU_SUSFS_SUS_PATH -d KSU_SUSFS_SUS_MOUNT -d KSU_SUSFS_SUS_KSTAT -d KSU_SUSFS_SPOOF_UNAME -d KSU_SUSFS_SPOOF_CMDLINE_OR_BOOTCONFIG -d KSU_SUSFS_OPEN_REDIRECT -d KSU_SUSFS_SUS_MAP -d KSU_SUSFS_HIDE_KSU_SUSFS_SYMBOLS
# SUSFS object is excluded when the addon is disabled.
saved_targets=("${matrix_targets[@]}")
filtered_targets=()
for target in "${matrix_targets[@]}"; do [[ $target == fs/susfs.o ]] || filtered_targets+=("$target"); done
matrix_targets=("${filtered_targets[@]}")
check_profile Legacy-Tracepoint-without-SUSFS -d KSU_HOOK_SUSFS_INLINE -d KSU_SUSFS -e KSU_HOOK_TRACEPOINT
matrix_targets=("${saved_targets[@]}")
cp out/.config.shipping out/.config
build olddefconfig
cmp out/.config.shipping out/.config
python3 scripts/check-lmi-config.py . out/.config > dist/configuration-verification.json
build security/selinux/ fs/namespace.o
build -k KSU_REQUIRE_PREINIT=1 drivers/kernelsu/ fs/susfs.o drivers/input/input.o fs/exec.o fs/open.o fs/read_write.o fs/stat.o kernel/reboot.o kernel/sys.o
# Prove the actual compiled objects refer to every Inline entry point.
{
  while read -r object symbol; do
    llvm-nm --undefined-only "out/$object" | grep -E " U ${symbol}$" || {
      echo "Missing compiled hook: $object -> $symbol" >&2
      exit 1
    }
    printf '%s -> %s\n' "$object" "$symbol"
  done <<'HOOKS'
drivers/input/input.o ksu_handle_input_handle_event
fs/exec.o ksu_handle_execveat
fs/exec.o ksu_handle_execveat_sucompat
fs/exec.o ksu_handle_post_execveat_sucompat
fs/exec.o ksu_setup_preinit_file
fs/exec.o ksu_preinit_handle_post_execveat
fs/open.o ksu_handle_faccessat
fs/read_write.o ksu_handle_sys_read
fs/stat.o ksu_handle_stat
fs/stat.o ksu_handle_vfs_fstat
kernel/reboot.o ksu_handle_sys_reboot
kernel/sys.o ksu_handle_setresuid
HOOKS
} | tee dist/inline-hook-verification.txt
# Generate the final output filter from shipping provider objects. Keep the
# internal symbol table intact for the provider's own runtime resolver.
python3 scripts/generate-lmi-symbol-filter.py out/include/generated/ksu_susfs_symbols.h --objects out/drivers/kernelsu/built-in.a out/fs/susfs.o --list dist/hidden-symbols.txt | tee dist/symbol-filter-generation.json
python3 scripts/test-lmi-upstream-coverage.py . out/include/generated/ksu_susfs_symbols.h | tee dist/upstream-coverage-regressions.txt
# Alternate-profile objects can remain on disk; inspect the linked backend below.
build -k KSU_REQUIRE_PREINIT=1
{
  for symbol in sys_call_table schedule selinux_state; do
    grep -Eq " [tTdDrRbB] ${symbol}$" out/System.map
    printf 'Internal symbol retained: %s\n' "$symbol"
  done
  while read -r object symbol; do
    llvm-nm --undefined-only "out/$object" | grep -E " U ${symbol}$"
    printf '%s -> %s\n' "$object" "$symbol"
  done <<'COVERAGE'
security/selinux/hooks.o susfs_security_context_to_sid
security/selinux/hooks.o susfs_security_context_to_sid_force
security/selinux/selinuxfs.o susfs_get_status_page_419
security/selinux/ss/status.o susfs_publish_hide_running_419
drivers/kernelsu/feature/selinux_query_419.o susfs_selinux_hide_get_419
drivers/kernelsu/feature/selinux_query_419.o susfs_selinux_hide_set_419
drivers/kernelsu/selinux/policy_transaction_419.o susfs_prepare_status_419
drivers/kernelsu/selinux/policy_transaction_419.o susfs_refresh_selinux_hide_419
fs/read_write.o ksu_get_real_file
fs/ioctl.o ksu_get_real_file
COVERAGE
  for symbol in handle_selinux_setprocattr handle_selinux_inode_setxattr handle_selinux_inode_post_setxattr; do
    llvm-nm --defined-only out/security/selinux/hooks.o | grep -E " [tT] ${symbol}$"
    printf 'LSM handler compiled: %s\n' "$symbol"
  done
} | tee dist/upstream-coverage-references.txt
grep -Eq " [tT] kernelsu_init$" out/System.map
grep -Eq " [tT] susfs_init$" out/System.map
for symbol in ksu_setup_preinit_file ksu_preinit_handle_post_execveat ksu_handle_setresuid; do
  grep -Eq " [tT] ${symbol}$" out/System.map
done
if grep -Eq " [tT] ksu_syscall_hook_manager_init$" out/System.map; then
  echo "Unexpected Tracepoint backend linked" >&2
  exit 1
fi
# Verify the SUSFS feature providers are actually wired into the VFS and procfs.
{
  while read -r object symbol; do
    llvm-nm --undefined-only "out/$object" | grep -E " U ${symbol}$" || {
      echo "Missing SUSFS feature reference: $object -> $symbol" >&2
      exit 1
    }
    printf '%s -> %s\n' "$object" "$symbol"
  done <<'FEATURES'
fs/namei.o susfs_is_inode_sus_path
fs/namei.o susfs_open_redirect_spoof_do_sys_openat
fs/readdir.o susfs_is_inode_sus_path
fs/notify/fdinfo.o susfs_sus_kstat_spoof_inotify_fdinfo
fs/proc/base.o susfs_open_redirect_spoof_do_proc_readlink
fs/proc/cmdline.o susfs_spoof_cmdline_or_bootconfig
fs/proc/fd.o susfs_sus_kstat_spoof_proc_fd_seq_show
fs/proc/task_mmu.o susfs_sus_kstat_spoof_show_map_vma
fs/statfs.o susfs_sus_kstat_spoof_vfs_statfs
fs/super.o susfs_is_current_ksu_domain
kernel/sys.o susfs_spoof_uname
FEATURES
} | tee dist/susfs-feature-verification.txt
for symbol in susfs_set_sus_path_uid_filter; do
  llvm-nm --undefined-only out/drivers/kernelsu/extension/susfs.o | grep -E " U ${symbol}$"
done
llvm-nm --undefined-only out/drivers/kernelsu/manager/pkg_observer.o | grep -E ' U susfs_parse_sus_path_app_strings$'
printf '%s\n' 'SUS_PATH UID dispatch and package refresh references passed' > dist/susfs-control-verification.txt
boot=out/arch/arm64/boot
python3 scripts/check-lmi-config.py . out/.config "$boot/Image" > dist/configuration-verification.json
grep -aFq "$manager_hash" "$boot/Image"
find "$boot/dts" -name '*.dtb' -print0 | sort -z | xargs -0 -r cat > "$boot/dtb"
fetch https://github.com/AstideLabs/android_kernel_xiaomi_sm8250/releases/download/v20260821-a8adb967/APTKernel_MIUI_lmi_NoKernelSU_20260821_101027_anykernel3_a8adb967.zip ak3.zip c0d4431f658018a97c4d64b93f7f7ca6797cdb516526deb61b4fdb76f204910a
unzip -q ak3.zip -x 'kernels/*' -d ak3
python3 scripts/fix-lmi-installer.py ak3
# Compile DTBs for a source compatibility audit, never include them in the recovery ZIP.
python3 scripts/lmi-bootonly-package.py ak3 "$boot/Image" "$boot/dtb" "$boot/dtbo.img" out/.config scripts/lmi-boot-profile.json > dist/device-tree-verification.json
grep -x 'device.name1=lmi' ak3/anykernel.sh
zipname="APTKernel_MIUI_lmi_HyperOS_FinaSU-19ab34b1_SUSFS-2.4.0_Inline_$(git rev-parse --short HEAD)_BOOTONLY_AK3.zip"
(cd ak3 && zip -qr9 "../dist/$zipname" .)
cp out/.config dist/kernel.config
cp out/include/config/kernel.release dist/
(cd dist && unzip -tq "$zipname" && sha256sum "$zipname" > SHA256SUMS)
