# lmi：最新 AstideLabs 上游 / CIP137 / FinaSU / SUSFS

此构建基于最新上游 `cc6eef7535ac7d0ffeeb1f6927d7d11bfde3cedc`，lmi 硬件适配来自原 ROM 对应源码 `c17f7e074757` 及此前成功移植。构建名称使用 `upstream-r3`。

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

upstream-r3 的完整构建、实际配置/符号、ZIP 与 DTB/DTBO 校验状态见 [Actions](https://github.com/qzq505098-collab/android_kernel_xiaomi_sm8250/actions/runs/46830766435) 和 `latest-upstream-manifest.json`。本轮修复和保留的功能差异见 [LMI-COMPAT-AUDIT.md](LMI-COMPAT-AUDIT.md)。

r2 曾验证 TWRP 安装、开机与 FinaSU/SUSFS 识别，随后收到 Wi-Fi 无法开启的反馈。那些测试不能作为 r3 或全部硬件的实测证据。r3 实机状态单独记录，未测试的项目保持未测试。

SUSFS priority UID filter 保持关闭；未开启隐藏开关。DTC 1.7.0 与实际 DTB/DTBO 黄金值检查继续保留，TWRP 安装器仍绕开不兼容 APEX 挂载。不要把 CI 通过等同于硬件运行验证。

2026-12-02 实机更新：r3 已在本机正式通过 TWRP 安装和分区回读，正常开机，Wi-Fi 开关/扫描/重连、Root 与 FinaSU/SUSFS、手电筒通过。细项与未测范围见 LMI-COMPAT-AUDIT.md。ROM 的 Kona 开机脚本会覆盖 schedutil 默认间隔为 0/0；没有据默认参数宣称 FPS 或续航提升。
