#!/usr/bin/env bash
# Build the materialized, tested lmi MIUI source. No patch re-application.
set -euo pipefail
[[ ${1:-lmi} == lmi ]]
cd "$(dirname "$0")"
ROOT="$PWD"
P=docs/lmi-board-20261223
OUT="${OUT_DIR:-$ROOT/out}"
DIST="${DIST_DIR:-$ROOT/dist}"
export ARCH=arm64 SUBARCH=arm64 PATH="$HOME/zyc-clang/bin:$PATH"
mkdir -p "$OUT" "$DIST"
test ! -e "$OUT/.config" || { echo "Use a fresh OUT_DIR" >&2; exit 1; }
test -L drivers/kernelsu
test "$(readlink drivers/kernelsu)" = ../FinaSU/kernel
test -f FinaSU/kernel/Kbuild
test -f FinaSU/uapi/ksu.h
test -f fs/susfs.c
test -f "$P/kernel.config"
test -f "$P/ksu_susfs_symbols.h"
echo 'Building the materialized source directly; no patch application.'
cp "$P/kernel.config" "$OUT/.config"
mkdir -p "$OUT/include/generated"
cp "$P/ksu_susfs_symbols.h" "$OUT/include/generated/ksu_susfs_symbols.h"
# Pinned official FinaSU v2.2.3 inputs; original 4.19 configuration preserved.
opts=(-j"${JOBS:-$(nproc)}" O="$OUT" ARCH=arm64 SUBARCH=arm64 LLVM=1 LLVM_IAS=1 CC="ccache clang" HOSTCC="ccache clang" CROSS_COMPILE=aarch64-linux-gnu- CROSS_COMPILE_ARM32=arm-linux-gnueabi- KSU_GIT_VERSION_VALID=1 KSU_GIT_VERSION=3475 KSU_VERSION_TAG=2.2.3 KSU_VERSION_SHA=b044a462 KSU_VERSION_BRANCH=HEAD)
opts+=(KSU_EXPECTED_SIZE2=0x02cc KSU_EXPECTED_HASH2=2d89b50aaf1db013c2b6738f973f48b62ea21a3a8d7216bfec3521065d448458 KSU_SECOND_SIGNATURE_RELEASE=1)
make "${opts[@]}" olddefconfig
cmp "$P/kernel.config" "$OUT/.config"
make "${opts[@]}" headers_install
make "${opts[@]}" security/selinux/ fs/namespace.o
make "${opts[@]}" KSU_REQUIRE_PREINIT=1
cmp "$P/kernel.config" "$OUT/.config"
python3 scripts/check-lmi-config.py . "$OUT/.config" "$OUT/arch/arm64/boot/Image" > "$DIST/configuration-verification.json"
boot="$OUT/arch/arm64/boot"
cat "$boot/dts/vendor/qcom/kona-v2.1.dtb" "$boot/dts/vendor/qcom/kona.dtb" "$boot/dts/vendor/qcom/kona-v2.dtb" > "$OUT/lmi-board.dtb"
template="$OUT/verified-board-template.zip"
url=https://github.com/qzq505098-collab/android_kernel_xiaomi_sm8250/releases/download/lmi-hyperos402-cip137-finasu-v2.1.1-susfs-v2.4.0-board-20261223/APTKernel_HyperOS4.0.2.0_lmi_2a727acc7_BOARD_COMPAT_NATIVE_DTBO_FULL_AK3.zip
curl -fLsS --retry 4 "$url" -o "$template"
echo "a88e3eb4f35132c5b8c9375a6f04d237b812ce78592b6d1f1b8a536cb077d121  $template" | sha256sum -c -
commit=$(git rev-parse HEAD)
zipname="APTKernel_HyperOS4.0.2.0_lmi_${commit:0:8}_CI_UNVERIFIED_AK3.zip"
python3 scripts/lmi-ci-repack.py "$template" "$boot/Image" "$OUT/lmi-board.dtb" "$boot/dtbo.img" "$OUT/.config" "$DIST/$zipname" "$commit" --upstream-kernel 13d2e23db816a3276c68e0fd85b8b74fbedef538 --finasu-commit b044a4626e2877296747018138ed328c0006a7fa --susfs-commit 10182e277155b9b9f3875f1578711ab87da3c991 --baseline-boot-sha 8f57f52825eac5346ad7f0a40eb5c82f94523c772390df578b8d5060ba5e171d --baseline-dtbo-sha ebb7e8276d0aaf97e74b0c0d5d818ca5c36cdee4cbdd002eb759c0937fb20c37
cp "$OUT/.config" "$DIST/kernel.config"
cp "$OUT/include/config/kernel.release" "$DIST/kernel.release"
(cd "$DIST" && sha256sum "$zipname" kernel.config > SHA256SUMS)
