#!/usr/bin/env bash
# Adapted from AstideLabs/android_kernel_xiaomi_sm8250 v20260821-a8adb967 build_kernel.sh (lmi AOSP).
set -euo pipefail
[[ ${1:-lmi} == lmi ]]
export ARCH=arm64 SUBARCH=arm64 PATH="$HOME/zyc-clang/bin:$PATH"
opts=(-j"$(nproc)" O="$PWD/out" ARCH=arm64 SUBARCH=arm64 LLVM=1 LLVM_IAS=1 CC="ccache clang" HOSTCC="ccache clang" CROSS_COMPILE=aarch64-linux-gnu- CROSS_COMPILE_ARM32=arm-linux-gnueabi-)
build() { make "${opts[@]}" "$@"; }
fetch() {
  curl -fLsS --retry 4 "$1" -o "$2"
  echo "$3  $2" | sha256sum -c -
}
test ! -e FinaSU
git clone --single-branch -b master https://github.com/LyraVoid/FinaSU.git FinaSU
git -C FinaSU checkout --detach 19ab34b16668c09dc62a544b1d6f500712c61807
test "$(git -C FinaSU rev-parse HEAD)" = 19ab34b16668c09dc62a544b1d6f500712c61807
for p in scripts/lmi-4.19-{kernel-apis,seccomp-install}.patch; do
  git apply --reverse --check "$p" 2>/dev/null || git apply "$p"
done
for p in scripts/finasu-4.19{,-port,-arm64-blocks,-seccomp-field,-seccomp-install}.patch; do
  git -C FinaSU apply "$PWD/$p"
done
sh FinaSU/kernel/setup.sh --dir "$PWD/FinaSU"
# These references are conditional on the panel and battery model.
sed -i 's/^static void _sde_encoder_input_handler_unregister(/static void __maybe_unused _sde_encoder_input_handler_unregister(/' techpack/display/msm/sde/sde_encoder.c
sed -i 's/\*data, \*fallback_type;/\*data, \*fallback_type __maybe_unused;/' drivers/power/supply/qcom/qpnp-fg-gen4.c
v=arch/arm64/configs/vendor
mkdir -p out dist
scripts/kconfig/merge_config.sh -m -O out "$v/kona-perf_defconfig" "$v/xiaomi/sm8250-common.config" "$v/xiaomi/lmi.config"
scripts/config --file out/.config -e KSU -e KSU_HOOK_TRACEPOINT -e KSU_LEGACY_419 -d KSU_SUSFS -e KPROBES -e KALLSYMS_ALL -e EXT4_FS -e FTRACE -e FTRACE_SYSCALLS -e HEADERS_INSTALL -e OVERLAY_FS
build olddefconfig
for k in MACH_XIAOMI_LMI KSU KSU_LEGACY_419 KSU_HOOK_TRACEPOINT; do grep -x "CONFIG_$k=y" out/.config; done
build headers_install
build security/selinux/ fs/namespace.o
build KSU_REQUIRE_PREINIT=1 drivers/kernelsu/
build -k KSU_REQUIRE_PREINIT=1
grep -Eq " [tT] kernelsu_init$" out/System.map
boot=out/arch/arm64/boot
find "$boot/dts" -name '*.dtb' -print0 | sort -z | xargs -0 -r cat > "$boot/dtb"
fetch https://github.com/AstideLabs/android_kernel_xiaomi_sm8250/releases/download/v20260821-a8adb967/APTKernel_AOSP_lmi_NoKernelSU_20260821_095834_anykernel3_a8adb967.zip ak3.zip cd7e02447fb532a768f12335b5523b7f9dae541a4c2fb8218fabd7f1408c9bf4
unzip -q ak3.zip -x 'kernels/*' -d ak3
mkdir -p ak3/kernels/aosp
for f in Image dtb dtbo.img; do test -s "$boot/$f"; cp "$boot/$f" ak3/kernels/aosp/; done
sed -i 's/^kernel.string=.*/kernel.string=APTKernel lmi AOSP FinaSU 19ab34b1/' ak3/anykernel.sh
grep -x 'device.name1=lmi' ak3/anykernel.sh
zipname="APTKernel_AOSP_lmi_FinaSU-19ab34b1_$(git rev-parse --short HEAD)_AK3.zip"
(cd ak3 && zip -qr9 "../dist/$zipname" .)
cp out/.config dist/kernel.config
cp out/include/config/kernel.release dist/
(cd dist && unzip -tq "$zipname" && sha256sum "$zipname" > SHA256SUMS)
