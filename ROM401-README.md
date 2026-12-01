# lmi：最新 AstideLabs 上游 / CIP137 / FinaSU / SUSFS

此构建基于最新上游 `cc6eef7535ac7d0ffeeb1f6927d7d11bfde3cedc`，lmi 硬件适配来自原 ROM 对应源码 `c17f7e074757` 及此前成功移植。构建名称使用 `upstream-r2`。

## 编译

在 Ubuntu 24.04 上检出本分支：

```bash
git clone --branch rom/hyperos-4.0.1.0-cip137-finasu \
  https://github.com/qzq505098-collab/android_kernel_xiaomi_sm8250.git lmi-rom401
cd lmi-rom401

sudo apt-get update
sudo apt-get install -y bc binutils-aarch64-linux-gnu binutils-arm-linux-gnueabi \
  bison build-essential ccache cpio curl flex gawk gcc-aarch64-linux-gnu \
  gcc-arm-linux-gnueabi gperf libelf-dev libncurses-dev libssl-dev \
  libxml2-utils lz4 lzop python-is-python3 rsync unzip zip zlib1g-dev

curl -fL --retry 3 -o clang.tar.gz \
  https://github.com/ZyCromerZ/Clang/releases/download/16.0.6-20260807-release/Clang-16.0.6-20260807.tar.gz
echo 'c11341a58e15cebc4e25472291791ae6a5dceb3675c9dfde2cb035ad893b6ae0  clang.tar.gz' | sha256sum -c -
mkdir -p "$HOME/zyc-clang"
tar -xzf clang.tar.gz -C "$HOME/zyc-clang"

curl -fL --retry 3 -o lmi-miui-template.zip \
  https://github.com/AstideLabs/android_kernel_xiaomi_sm8250/releases/download/v20260821-a8adb967/APTKernel_MIUI_lmi_NoKernelSU_20260821_101027_anykernel3_a8adb967.zip
echo 'c0d4431f658018a97c4d64b93f7f7ca6797cdb516526deb61b4fdb76f204910a  lmi-miui-template.zip' | sha256sum -c -

export FINASU_TAG=v1.8.1
export FINASU_COMMIT=652b7bc0849deb2ac49d84a208823cae72f338d3
export FINASU_CERT_SIZE=0x02cc
export FINASU_CERT_SHA256=2d89b50aaf1db013c2b6738f973f48b62ea21a3a8d7216bfec3521065d448458
export FINASU_ANYKERNEL_ARCHIVE="$PWD/lmi-miui-template.zip"
bash build_kernel.sh lmi finasu-susfs miui
```

源码分支已包含 CIP、SUSFS 和内核查询改动。构建脚本会检查完整补丁状态，跳过已合入的改动，拒绝部分集成；FinaSU 按固定标签克隆并应用 4.19 C 适配。请在干净检出中构建，脚本会重新创建输出目录。

也可在 Actions 中选择工作流 `lmi-finasu.yml`，运行分支 `rom/hyperos-4.0.1.0-cip137-finasu`。工作流固定编译器和模板散列，并保留编译配置、链接符号与版本文件。

## 验证边界

完整编译和产物校验状态见 Actions 与 `latest-upstream-manifest.json`。upstream-r2 已在 Redmi K30 Pro Zoom Edition / OS4.0.1.0.XJKCNXM 上完整刷入并正常开机；FinaSU 显示工作中、SUSFS Built-In，SELinux 为 Enforcing。普通 ADB Shell 的 su 不可用，因此没有记录 Root Shell 成功；SELinux 查询开关和具体应用隐藏效果未重测。

SUSFS priority UID filter 保持关闭；编译使用 Actions 保存的实际 `.config`。

本版 [完整编译](https://github.com/qzq505098-collab/android_kernel_xiaomi_sm8250/actions/runs/46667173251)和实际产物核验已通过，详情见 `latest-upstream-manifest.json`。upstream-r2 实机验证状态见下文及来源清单。

upstream-r2 恢复 DTC 1.7.0，并在 CI 中校验实际 DTB/DTBO 与实测基准；相同源码不再允许不兼容 overlay 静默通过。TWRP 安装会重新压缩 ramdisk，已核对解压后的 CPIO 内容完全不变。
