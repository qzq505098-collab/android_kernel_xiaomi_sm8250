#!/bin/bash

# Exit on any error
set -e

# ==========================================
# Argument Parsing
# ==========================================
if [ -z "$1" ]; then
    echo "[!] Error: No device specified."
    echo "Usage: $0 <device_name> [ksu|finasu|finasu-susfs] [miui|aosp]"
    echo "Example: $0 lmi"
    echo "         $0 lmi ksu"
    echo "         $0 lmi ksu miui"
    echo "         $0 lmi aosp"
    exit 1
fi

DEVICE_NAME="$1"
DEFCONFIG="${DEVICE_NAME}_defconfig"
DEFCONFIG_PATH="arch/arm64/configs/${DEFCONFIG}"

if [ ! -f "$DEFCONFIG_PATH" ]; then
    echo "[!] Error: Defconfig not found at $DEFCONFIG_PATH"
    echo "[!] Please verify the device name and try again."
    exit 1
fi

ENABLE_KSU=0
ENABLE_FINASU=0
ENABLE_FINASU_SUSFS=0
TARGET_OS="both"

shift
# Parse remaining arguments loosely
for arg in "$@"; do
    case "$arg" in
        ksu) ENABLE_KSU=1 ;;
        finasu) ENABLE_FINASU=1 ;;
        finasu-susfs) ENABLE_FINASU=1; ENABLE_FINASU_SUSFS=1 ;;
        miui) TARGET_OS="miui" ;;
        aosp) TARGET_OS="aosp" ;;
    esac
done

# ReSukiSU and FinaSU use the same kernel driver entry point.
if [ "$ENABLE_KSU" -eq 1 ] && [ "$ENABLE_FINASU" -eq 1 ]; then
    echo "[!] Select either ksu or finasu." >&2
    exit 1
fi

# ==========================================
# Configuration & Environment
# ==========================================
KERNEL_DIR="$(pwd)"
TOOLCHAIN_BIN="$HOME/zyc-clang/bin"

export PATH="${TOOLCHAIN_BIN}:${PATH}"
export ARCH="arm64"
export SUBARCH="arm64"

# ccache Setup
export CCACHE_DIR="$HOME/.cache/ccache_mikernel"
export CCACHE_EXEC=$(command -v ccache)

if [ -z "$CCACHE_EXEC" ]; then
    echo "[!] ccache not found! Please install ccache first."
    exit 1
fi

export USE_CCACHE=1
export CROSS_COMPILE="aarch64-linux-gnu-"
export CROSS_COMPILE_ARM32="arm-linux-gnueabi-"

echo "[*] Checking Clang version..."
clang --version || { echo "[!] Clang not found at ${TOOLCHAIN_BIN}. Please check the path."; exit 1; }

echo "[*] Setting up ccache in $CCACHE_DIR..."
mkdir -p "$CCACHE_DIR"

# Apply a pinned integration only when needed; reject a partial integration.
apply_kernel_patch() {
    local integration="$1"
    if git apply --check "$integration" >/dev/null 2>&1; then
        git apply "$integration"
    elif git apply --reverse --check "$integration" >/dev/null 2>&1; then
        echo "[*] Already integrated: $integration"
    else
        echo "[!] Kernel integration does not match this source: $integration" >&2
        return 1
    fi
}

# ==========================================
# KernelSU Setup
# ==========================================
if [ "$ENABLE_KSU" -eq 1 ]; then
    echo "==========================================="
    echo " [*] Initializing KernelSU (ReSukiSU) Setup"
    echo "==========================================="
    echo "[*] Downloading and running ReSukiSU remote setup script..."
    curl -LSs "https://raw.githubusercontent.com/ReSukiSU/ReSukiSU/main/kernel/setup.sh" | bash
    echo "[+] KernelSU setup finished."
fi

if [ "$ENABLE_FINASU" -eq 1 ]; then
    : "${FINASU_TAG:?Missing FinaSU release tag}"
    : "${FINASU_COMMIT:?Missing FinaSU release commit}"
    : "${FINASU_CERT_SIZE:?Missing FinaSU manager certificate size}"
    : "${FINASU_CERT_SHA256:?Missing FinaSU manager certificate digest}"
    if grep -qx -- '-cip136' localversion-cip; then
        git apply "$KERNEL_DIR/scripts/lmi-rom401-cip137.patch"
    fi
    CIP_RELEASE=$(sed -n 's/^-\(cip[0-9][0-9]*\)$/\1/p' localversion-cip)
    [[ "$CIP_RELEASE" =~ ^cip[0-9]+$ ]] && [ "${CIP_RELEASE#cip}" -ge 137 ]
    grep -qx -- "-${CIP_RELEASE}" localversion-cip
    FINASU_BUILD_REVISION=upstream-r2
    # Retain the actual CIP level; record stable-tracking provenance in the source pins.
    # Keep the runtime release name specific to this lmi integration.
    for version_file in localversion-st; do
        if [ -f "$version_file" ]; then
            : > "$version_file"
        fi
    done
    FINASU_VERSION_SUFFIX="-APT-${DEVICE_NAME}-FinaSU-${FINASU_TAG}"
    FINASU_KERNEL_LABEL="APTKernel ${DEVICE_NAME} ${CIP_RELEASE} FinaSU ${FINASU_TAG}"
    if [ "$ENABLE_FINASU_SUSFS" -eq 1 ]; then
        FINASU_VERSION_SUFFIX="${FINASU_VERSION_SUFFIX}-SUSFS-v2.4.0"
        FINASU_KERNEL_LABEL="${FINASU_KERNEL_LABEL} SUSFS v2.4.0"
    fi
    FINASU_VERSION_SUFFIX="${FINASU_VERSION_SUFFIX}-${FINASU_BUILD_REVISION}"
    FINASU_KERNEL_LABEL="${FINASU_KERNEL_LABEL} ${FINASU_BUILD_REVISION}"
    git clone --single-branch --branch "$FINASU_TAG" https://github.com/LyraVoid/FinaSU.git FinaSU
    test "$(git -C FinaSU rev-parse HEAD)" = "$FINASU_COMMIT"
    apply_kernel_patch "$KERNEL_DIR/scripts/lmi-4.19-kernel-apis.patch"
    git -C FinaSU apply "$KERNEL_DIR/scripts/finasu-4.19.patch" \
        "$KERNEL_DIR/scripts/finasu-4.19-port.patch"
    git -C FinaSU apply "$KERNEL_DIR/scripts/finasu-4.19-arm64-blocks.patch"
    if [ "$ENABLE_FINASU_SUSFS" -eq 1 ]; then
        apply_kernel_patch "$KERNEL_DIR/scripts/lmi-4.19-susfs-kernel.patch"
        grep -q '^#define SUSFS_VERSION "v2\.4\.0"' include/linux/susfs.h
        git -C FinaSU apply "$KERNEL_DIR/scripts/finasu-4.19-susfs.patch"
        apply_kernel_patch "$KERNEL_DIR/scripts/lmi-4.19-selinux-query.patch"
        git -C FinaSU apply "$KERNEL_DIR/scripts/finasu-4.19-selinux-query.patch"
    fi
    git -C FinaSU apply "$KERNEL_DIR/scripts/finasu-4.19-seccomp-field.patch"
    apply_kernel_patch "$KERNEL_DIR/scripts/lmi-4.19-seccomp-install.patch"
    git -C FinaSU apply "$KERNEL_DIR/scripts/finasu-4.19-seccomp-install.patch"
    sh FinaSU/kernel/setup.sh --dir "$KERNEL_DIR/FinaSU"
fi

# ==========================================
# Baseband-guard Setup
# ==========================================
echo "==========================================="
echo " [*] Initializing Baseband-guard Setup"
echo "==========================================="
echo "[*] Downloading and running Baseband-guard remote setup script..."
if [ "$ENABLE_FINASU" -eq 1 ]; then
    BBG_COMMIT=48d9fdea643bcb41d204541400e9d8656b97a54f
    git clone --no-checkout https://github.com/vc-teahouse/Baseband-guard.git Baseband-guard
    git -C Baseband-guard checkout --detach "$BBG_COMMIT"
    bash Baseband-guard/setup.sh "$BBG_COMMIT"
else
    wget -O- https://github.com/vc-teahouse/Baseband-guard/raw/main/setup.sh | bash
fi

echo "[*] Patching security/Kconfig for baseband_guard..."
sed -i '/^config LSM$/,/^help$/{ /^[[:space:]]*default/ { /baseband_guard/! s/selinux/selinux,baseband_guard/ } }' security/Kconfig
echo "[+] Baseband-guard setup finished."
echo "==========================================="

# ==========================================
# AnyKernel3 Setup
# ==========================================
echo "==========================================="
echo " [*] Initializing AnyKernel3 Workspace"
echo "==========================================="
rm -rf anykernel
echo "[*] Cloning AnyKernel3..."
if [ "$ENABLE_FINASU" -eq 1 ]; then
    : "${FINASU_ANYKERNEL_ARCHIVE:?Set FINASU_ANYKERNEL_ARCHIVE to the upstream lmi NoKernelSU package for the selected ROM}"
    unzip -q "$FINASU_ANYKERNEL_ARCHIVE" -d anykernel
    sed -i "s/^kernel\.string=.*/kernel.string=${FINASU_KERNEL_LABEL}/" anykernel/anykernel.sh
else
    git clone https://github.com/AstideLabs/AnyKernel3 -b kona --single-branch --depth=1 anykernel
fi
echo "[+] AnyKernel3 cloned successfully."
echo "[*] Adjusting AnyKernel3..."
sed -i "s/^device\.name1=.*/device.name1=${DEVICE_NAME}/" anykernel/anykernel.sh
if [ "$ENABLE_FINASU" -eq 1 ]; then
    python3 "$KERNEL_DIR/scripts/fix-lmi-installer.py" anykernel
fi
echo "[*] AnyKernel3 adjusted successfully."
echo "==========================================="

# ==========================================
# Modular Build Function
# ==========================================
build_target() {
    local OS_TYPE=$1
    echo "==========================================="
    echo " Starting Kernel Compilation for ${DEVICE_NAME} (Target: $OS_TYPE)"
    echo "==========================================="
    
    local OUT_DIR="${KERNEL_DIR}/out_${OS_TYPE}"
    
    local MAKE_OPTS=(
        -j"$(nproc)"
        O="${OUT_DIR}"
        ARCH="${ARCH}"
        SUBARCH="${SUBARCH}"
        LLVM=1
        LLVM_IAS=1
        CC="ccache clang"
        HOSTCC="ccache clang"
        CROSS_COMPILE="${CROSS_COMPILE}"
        CROSS_COMPILE_ARM32="${CROSS_COMPILE_ARM32}"
    )

    echo "[*] Cleaning ${OUT_DIR}..."
    rm -rf "${OUT_DIR}"
    mkdir -p "${OUT_DIR}"

    if [ "$ENABLE_FINASU" -eq 1 ]; then
        # Certificate from the matching official manager APK.
        MAKE_OPTS+=(
            LOCALVERSION=
            KSU_EXPECTED_SIZE="$FINASU_CERT_SIZE"
            KSU_EXPECTED_HASH="$FINASU_CERT_SHA256"
        )
    fi

    local DTS_SOURCE="arch/arm64/boot/dts/vendor/qcom"
    local DTS_BACKUP=".dts.bak.${OS_TYPE}"

    if [ "$OS_TYPE" == "miui" ]; then
        echo "[*] Applying MIUI DTS patches..."
        cp -a "${DTS_SOURCE}" "${DTS_BACKUP}"
        
        # Apply MIUI specific sed patches to dts
        sed -i 's/<154>/<1537>/g' ${DTS_SOURCE}/dsi-panel-j1s* || true
        sed -i 's/<154>/<1537>/g' ${DTS_SOURCE}/dsi-panel-j2* || true
        sed -i 's/<155>/<1544>/g' ${DTS_SOURCE}/dsi-panel-j3s-37-02-0a-dsc-video.dtsi || true
        sed -i 's/<155>/<1545>/g' ${DTS_SOURCE}/dsi-panel-j11-38-08-0a-fhd-cmd.dtsi || true
        sed -i 's/<155>/<1546>/g' ${DTS_SOURCE}/dsi-panel-k11a-38-08-0a-dsc-cmd.dtsi || true
        sed -i 's/<155>/<1546>/g' ${DTS_SOURCE}/dsi-panel-l11r-38-08-0a-dsc-cmd.dtsi || true
        sed -i 's/<70>/<695>/g' ${DTS_SOURCE}/dsi-panel-j11-38-08-0a-fhd-cmd.dtsi || true
        sed -i 's/<70>/<695>/g' ${DTS_SOURCE}/dsi-panel-j3s-37-02-0a-dsc-video.dtsi || true
        sed -i 's/<70>/<695>/g' ${DTS_SOURCE}/dsi-panel-k11a-38-08-0a-dsc-cmd.dtsi || true
        sed -i 's/<70>/<695>/g' ${DTS_SOURCE}/dsi-panel-l11r-38-08-0a-dsc-cmd.dtsi || true
        sed -i 's/<71>/<710>/g' ${DTS_SOURCE}/dsi-panel-j1s* || true
        sed -i 's/<71>/<710>/g' ${DTS_SOURCE}/dsi-panel-j2* || true

        sed -i 's/\/\/ mi,mdss-dsi-pan-enable-smart-fps/mi,mdss-dsi-pan-enable-smart-fps/g' ${DTS_SOURCE}/dsi-panel* || true
        sed -i 's/\/\/ mi,mdss-dsi-smart-fps-max_framerate/mi,mdss-dsi-smart-fps-max_framerate/g' ${DTS_SOURCE}/dsi-panel* || true
        sed -i 's/\/\/ qcom,mdss-dsi-pan-enable-smart-fps/qcom,mdss-dsi-pan-enable-smart-fps/g' ${DTS_SOURCE}/dsi-panel* || true
        sed -i 's/qcom,mdss-dsi-qsync-min-refresh-rate/\/\/qcom,mdss-dsi-qsync-min-refresh-rate/g' ${DTS_SOURCE}/dsi-panel* || true

        sed -i 's/120 90 60/120 90 60 50 30/g' ${DTS_SOURCE}/dsi-panel-g7a-36-02-0c-dsc-video.dtsi || true
        sed -i 's/120 90 60/120 90 60 50 30/g' ${DTS_SOURCE}/dsi-panel-g7a-37-02-0a-dsc-video.dtsi || true
        sed -i 's/120 90 60/120 90 60 50 30/g' ${DTS_SOURCE}/dsi-panel-g7a-37-02-0b-dsc-video.dtsi || true
        sed -i 's/144 120 90 60/144 120 90 60 50 48 30/g' ${DTS_SOURCE}/dsi-panel-j3s-37-02-0a-dsc-video.dtsi || true

        sed -i 's/\/\/39 00 00 00 00 00 03 51 03 FF/39 00 00 00 00 00 03 51 03 FF/g' ${DTS_SOURCE}/dsi-panel-j9-38-0a-0a-fhd-video.dtsi || true
        sed -i 's/\/\/39 00 00 00 00 00 03 51 0D FF/39 00 00 00 00 00 03 51 0D FF/g' ${DTS_SOURCE}/dsi-panel-j2-p2-1-38-0c-0a-dsc-cmd.dtsi || true
        sed -i 's/\/\/39 00 00 00 00 00 05 51 0F 8F 00 00/39 00 00 00 00 00 05 51 0F 8F 00 00/g' ${DTS_SOURCE}/dsi-panel-j1s-42-02-0a-dsc-cmd.dtsi || true
        sed -i 's/\/\/39 00 00 00 00 00 05 51 0F 8F 00 00/39 00 00 00 00 00 05 51 0F 8F 00 00/g' ${DTS_SOURCE}/dsi-panel-j1s-42-02-0a-mp-dsc-cmd.dtsi || true
        sed -i 's/\/\/39 00 00 00 00 00 05 51 0F 8F 00 00/39 00 00 00 00 00 05 51 0F 8F 00 00/g' ${DTS_SOURCE}/dsi-panel-j2-mp-42-02-0b-dsc-cmd.dtsi || true
        sed -i 's/\/\/39 00 00 00 00 00 05 51 0F 8F 00 00/39 00 00 00 00 00 05 51 0F 8F 00 00/g' ${DTS_SOURCE}/dsi-panel-j2-p2-1-42-02-0b-dsc-cmd.dtsi || true
        sed -i 's/\/\/39 00 00 00 00 00 05 51 0F 8F 00 00/39 00 00 00 00 00 05 51 0F 8F 00 00/g' ${DTS_SOURCE}/dsi-panel-j2s-mp-42-02-0a-dsc-cmd.dtsi || true
        sed -i 's/\/\/39 01 00 00 00 00 03 51 00 00/39 01 00 00 00 00 03 51 00 00/g' ${DTS_SOURCE}/dsi-panel-j2-38-0c-0a-dsc-cmd.dtsi || true
        sed -i 's/\/\/39 01 00 00 00 00 03 51 03 FF/39 01 00 00 00 00 03 51 03 FF/g' ${DTS_SOURCE}/dsi-panel-j11-38-08-0a-fhd-cmd.dtsi || true
        sed -i 's/\/\/39 01 00 00 00 00 03 51 03 FF/39 01 00 00 00 00 03 51 03 FF/g' ${DTS_SOURCE}/dsi-panel-j9-38-0a-0a-fhd-video.dtsi || true
        sed -i 's/\/\/39 01 00 00 00 00 03 51 07 FF/39 01 00 00 00 00 03 51 07 FF/g' ${DTS_SOURCE}/dsi-panel-j1u-42-02-0b-dsc-cmd.dtsi || true
        sed -i 's/\/\/39 01 00 00 00 00 03 51 07 FF/39 01 00 00 00 00 03 51 07 FF/g' ${DTS_SOURCE}/dsi-panel-j2-42-02-0b-dsc-cmd.dtsi || true
        sed -i 's/\/\/39 01 00 00 00 00 03 51 07 FF/39 01 00 00 00 00 03 51 07 FF/g' ${DTS_SOURCE}/dsi-panel-j2-p1-42-02-0b-dsc-cmd.dtsi || true
        sed -i 's/\/\/39 01 00 00 00 00 03 51 0F FF/39 01 00 00 00 00 03 51 0F FF/g' ${DTS_SOURCE}/dsi-panel-j1u-42-02-0b-dsc-cmd.dtsi || true
        sed -i 's/\/\/39 01 00 00 00 00 03 51 0F FF/39 01 00 00 00 00 03 51 0F FF/g' ${DTS_SOURCE}/dsi-panel-j2-42-02-0b-dsc-cmd.dtsi || true
        sed -i 's/\/\/39 01 00 00 00 00 03 51 0F FF/39 01 00 00 00 00 03 51 0F FF/g' ${DTS_SOURCE}/dsi-panel-j2-p1-42-02-0b-dsc-cmd.dtsi || true
        sed -i 's/\/\/39 01 00 00 00 00 05 51 07 FF 00 00/39 01 00 00 00 00 05 51 07 FF 00 00/g' ${DTS_SOURCE}/dsi-panel-j1s-42-02-0a-dsc-cmd.dtsi || true
        sed -i 's/\/\/39 01 00 00 00 00 05 51 07 FF 00 00/39 01 00 00 00 00 05 51 07 FF 00 00/g' ${DTS_SOURCE}/dsi-panel-j1s-42-02-0a-mp-dsc-cmd.dtsi || true
        sed -i 's/\/\/39 01 00 00 00 00 05 51 07 FF 00 00/39 01 00 00 00 00 05 51 07 FF 00 00/g' ${DTS_SOURCE}/dsi-panel-j2-mp-42-02-0b-dsc-cmd.dtsi || true
        sed -i 's/\/\/39 01 00 00 00 00 05 51 07 FF 00 00/39 01 00 00 00 00 05 51 07 FF 00 00/g' ${DTS_SOURCE}/dsi-panel-j2-p2-1-42-02-0b-dsc-cmd.dtsi || true
        sed -i 's/\/\/39 01 00 00 00 00 05 51 07 FF 00 00/39 01 00 00 00 00 05 51 07 FF 00 00/g' ${DTS_SOURCE}/dsi-panel-j2s-mp-42-02-0a-dsc-cmd.dtsi || true
        sed -i 's/\/\/39 01 00 00 01 00 03 51 03 FF/39 01 00 00 01 00 03 51 03 FF/g' ${DTS_SOURCE}/dsi-panel-j11-38-08-0a-fhd-cmd.dtsi || true
        sed -i 's/\/\/39 01 00 00 11 00 03 51 03 FF/39 01 00 00 11 00 03 51 03 FF/g' ${DTS_SOURCE}/dsi-panel-j2-p2-1-38-0c-0a-dsc-cmd.dtsi || true
    fi

    echo "[*] Making defconfig: ${DEFCONFIG}..."
    make "${MAKE_OPTS[@]}" "${DEFCONFIG}"

    # ----------------------------------------------------
    # Configuration tweaks
    # ----------------------------------------------------
    
    # 1. Baseband-guard configuration (Always applied)
    echo "[*] Injecting Baseband-guard configuration..."
    scripts/config --file "${OUT_DIR}/.config" -e BBG

    # 2. KernelSU configurations
    if [ "$ENABLE_KSU" -eq 1 ]; then
        echo "[*] Injecting KernelSU & SUSFS configurations..."
        scripts/config --file "${OUT_DIR}/.config" \
            -e KSU \
            -e THREAD_INFO_IN_TASK \
            -e KSU_SUSFS
    fi

    if [ "$ENABLE_FINASU" -eq 1 ]; then
        scripts/config --file "${OUT_DIR}/.config" \
            --set-str LOCALVERSION "$FINASU_VERSION_SUFFIX" -d LOCALVERSION_AUTO \
            -e KSU -e KSU_HOOK_TRACEPOINT -e KSU_LEGACY_419 -d KSU_SUSFS \
            -e KPROBES -e KALLSYMS_ALL -e EXT4_FS \
            -e FTRACE -e FTRACE_SYSCALLS -e HEADERS_INSTALL
        if [ "$ENABLE_FINASU_SUSFS" -eq 1 ]; then
            scripts/config --file "${OUT_DIR}/.config" \
                -e THREAD_INFO_IN_TASK -e KSU_SUSFS -d KSU_SUSFS_PRIORITY_UID_FILTER
        fi
    fi

    # 3. MIUI configurations
    if [ "$OS_TYPE" == "miui" ]; then
        echo "[*] Injecting MIUI specific configurations..."
        scripts/config --file "${OUT_DIR}/.config" \
            --set-str STATIC_USERMODEHELPER_PATH /system/bin/micd \
            -e PERF_CRITICAL_RT_TASK \
            -e SF_BINDER \
            -e OVERLAY_FS \
            -e MIGT \
            -e MIGT_ENERGY_MODEL \
            -e MIHW \
            -e PACKAGE_RUNTIME_INFO \
            -e BINDER_OPT \
            -e KPERFEVENTS \
            -e PERF_HUMANTASK \
            -d LTO_CLANG \
            -e LTO_NONE \
            -d SHADOW_CALL_STACK \
            -e XIAOMI_MIUI \
            -d MI_MEMORY_SYSFS \
            -e TASK_DELAY_ACCT \
            -e MIUI_ZRAM_MEMORY_TRACKING \
            -e PERF_HELPER \
            -e BOOTUP_RECLAIM \
            -e MI_RECLAIM \
            -e RTMM \
            -e MILLET_CGROUP \
            -e MILLET_SIG \
            -e MILLET_BINDER \
            -e MILLET_PKG \
            -e MILLET_BINDER_GKI \
            -e MILLET_CORE \
            -e MILLET_HS \
            -e BINDER_PRIO \
            -d REKERNEL \
            -d REKERNEL_NETWORK
    fi

    # 4. AOSP configurations
    if [ "$OS_TYPE" == "aosp" ]; then
        echo "[*] Injecting AOSP specific configurations..."
        scripts/config --file "${OUT_DIR}/.config" \
            -e REKERNEL \
            -e REKERNEL_NETWORK
    fi

    # We always need to re-evaluate dependencies because BBG is injected unconditionally
    echo "[*] Updating config (make olddefconfig)..."
    make "${MAKE_OPTS[@]}" olddefconfig

    # ----------------------------------------------------
    # Compilation
    # ----------------------------------------------------
    echo "[*] Building kernel..."
    if [ "$ENABLE_FINASU" -eq 1 ]; then
        for option in KSU KSU_HOOK_TRACEPOINT KSU_LEGACY_419 KPROBES KALLSYMS_ALL EXT4_FS; do
            grep -qx "CONFIG_${option}=y" "${OUT_DIR}/.config"
        done
        make "${MAKE_OPTS[@]}" headers_install
        make "${MAKE_OPTS[@]}" security/selinux/ fs/namespace.o
        if [ "$ENABLE_FINASU_SUSFS" -eq 1 ]; then
            grep -qx 'CONFIG_KSU_SUSFS=y' "${OUT_DIR}/.config"
            make -k "${MAKE_OPTS[@]}" fs/susfs.o fs/exec.o fs/open.o fs/stat.o \
                fs/read_write.o fs/readdir.o kernel/sys.o kernel/reboot.o drivers/input/input.o
        fi
        make -k "${MAKE_OPTS[@]}" KSU_REQUIRE_PREINIT=1 drivers/kernelsu/
        make "${MAKE_OPTS[@]}" KSU_REQUIRE_PREINIT=1
        grep -Eq ' [tT] kernelsu_init$' "${OUT_DIR}/System.map"
        grep -Fq -- "$FINASU_VERSION_SUFFIX" "${OUT_DIR}/include/generated/utsrelease.h"
        if [ "$ENABLE_FINASU_SUSFS" -eq 1 ]; then
            for symbol in susfs_security_context_to_sid susfs_security_compute_av_user ksu_selinux_hide_init; do
                grep -Eq " [tT] ${symbol}$" "${OUT_DIR}/System.map"
            done
            grep -Eq ' [tT] susfs_init$' "${OUT_DIR}/System.map"
        fi
        test -s "${OUT_DIR}/arch/arm64/boot/dtbo.img"
    else
        make "${MAKE_OPTS[@]}"
    fi

    # Restore DTS backup for MIUI
    if [ "$OS_TYPE" == "miui" ]; then
        echo "[*] Restoring DTS backups..."
        rm -rf "${DTS_SOURCE}"
        mv "${DTS_BACKUP}" "${DTS_SOURCE}"
    fi

    echo "==========================================="
    if [ -f "${OUT_DIR}/arch/arm64/boot/Image" ]; then
        echo "[+] $OS_TYPE Build Successful!"
        echo "[+] Kernel Image path: ${OUT_DIR}/arch/arm64/boot/Image"

        echo "[*] Packaging to AnyKernel3 ($OS_TYPE)..."
        # 确保独立打包：清空现有的 kernels 目录
        rm -rf anykernel/kernels/*
        mkdir -p "anykernel/kernels/${OS_TYPE}/"
        
        cp "${OUT_DIR}/arch/arm64/boot/Image" "anykernel/kernels/${OS_TYPE}/"
        cp "${OUT_DIR}/arch/arm64/boot/dtb" "anykernel/kernels/${OS_TYPE}/"
        
        if [ -f "${OUT_DIR}/arch/arm64/boot/dtbo.img" ]; then
            cp "${OUT_DIR}/arch/arm64/boot/dtbo.img" "anykernel/kernels/${OS_TYPE}/"
        fi
        
        # 确定 ZIP 文件名
        local KSU_ZIP_STR="NoKernelSU"
        if [ "$ENABLE_KSU" -eq 1 ]; then
            KSU_ZIP_STR="ReSukiSU-SuSFS"
        elif [ "$ENABLE_FINASU" -eq 1 ]; then
            KSU_ZIP_STR="FinaSU-${FINASU_TAG}"
            if [ "$ENABLE_FINASU_SUSFS" -eq 1 ]; then
                KSU_ZIP_STR="${KSU_ZIP_STR}-SUSFS-v2.4.0-SELinuxQuery"
            fi
        fi
        local GIT_COMMIT_ID=$(git rev-parse --short=8 HEAD 2>/dev/null || echo "unknown")
        local OS_UPPER=$(echo "$OS_TYPE" | tr '[:lower:]' '[:upper:]')
        local ZIP_FILENAME="APTKernel_${OS_UPPER}_${DEVICE_NAME}_${KSU_ZIP_STR}_$(date +'%Y%m%d_%H%M%S')_anykernel3_${GIT_COMMIT_ID}.zip"
        
        echo "[*] Zipping $ZIP_FILENAME ..."
        pushd anykernel > /dev/null
        zip -r9 "$ZIP_FILENAME" ./* -x .git .gitignore out/ ./*.zip > /dev/null
        mv "$ZIP_FILENAME" ../
        popd > /dev/null
        
        echo "[+] $OS_TYPE kernel binaries successfully packed into: $ZIP_FILENAME"
    else
        echo "[-] $OS_TYPE Build Failed. Kernel Image not found."
        exit 1
    fi
}

# ==========================================
# Execute builds based on target OS
# ==========================================
if [ "$TARGET_OS" == "aosp" ] || [ "$TARGET_OS" == "both" ]; then
    build_target "aosp"
fi

if [ "$TARGET_OS" == "miui" ] || [ "$TARGET_OS" == "both" ]; then
    build_target "miui"
fi

echo "==========================================="
echo "[*] ccache stats:"
ccache -s
echo "[+] All requested builds completed!"
