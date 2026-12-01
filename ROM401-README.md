# lmi HyperOS OS4.0.1.0：CIP137 / FinaSU v1.8.1 / SUSFS v2.4.0

此分支针对 `lmi-ota_full-OS4.0.1.0.XJKCNXM-user-17.0-d1c7b5d32b`，以该 ROM 内核报告的源码提交为起点重新编译。

| 项目 | ROM 原始内核 | 本分支目标 |
| --- | --- | --- |
| 源码起点 | [c17f7e0747570187382643c8506c283cc2776245](https://github.com/AstideLabs/android_kernel_xiaomi_sm8250/commit/c17f7e0747570187382643c8506c283cc2776245) | 保留该起点的 lmi / MIUI 适配 |
| Linux / CIP | 4.19.325-cip136-st20 | 4.19.325-cip137 |
| SUSFS 源码 | v2.3.0 | v2.4.0，保留 4.19 接口适配 |
| FinaSU | 不以 ROM 内嵌配置判断 Root 方案 | [v1.8.1](https://github.com/LyraVoid/FinaSU/releases/tag/v1.8.1)，Built-In / Tracepoint |
| boot 格式 | Header v2，4096 字节分页 | AnyKernel 保留目标设备当前 boot 的 ramdisk 和头部信息 |

目标版本名：

```text
4.19.325-cip137-APT-lmi-FinaSU-v1.8.1-SUSFS-v2.4.0-rom401-r2
```

## 提取与源码对应

已从指定 ROM 提取原始 boot、kernel Image、ramdisk、dtb、dtbo，并记录 SHA-256。原始镜像保留在本地；公开仓库中的 `rom401-kernel-manifest.json` 保存校验值和源码依据。

原始内核报告 `4.19.325-cip136-st20-perf-gc17f7e074757`，对应源码提交中的维护后缀也为 CIP136 / st20。镜像内嵌配置的版本后缀为 `-IMMENSITY-X`，与实际运行版本字符串不同。该源码的 `kernel/Makefile` 使用 stock defconfig 生成内嵌配置，编译校验使用 Actions 保存的实际 `.config`。本分支使用对应源码的 `lmi_defconfig` 和 MIUI 构建选项，不声称与 ROM 原始镜像逐字节一致。

## 集成内容

- 合入官方 CIP136→137 维护差异，保留 Android 下游的 BPF 辅助结构、schedutil 上下行限速和高通驱动接口，处理 GLINK、网络、MMC、交换文件和 KVM 等重叠修改。
- 将该源码的 SUSFS 从 v2.3.0 适配到 v2.4.0，隔离旧 ReSukiSU 手工钩子与 FinaSU Tracepoint 后端的重复接入。
- 保留此前的 ARM64 section 块映射地址转换修复，以及 4.19 SELinux 原始策略快照和 context / access 查询路径。
- 适配 FinaSU v1.8.1 新增的构建探测，保留上游的 SELinux 能力检测代码。4.19 使用独立查询适配路径，不将新版面向其他内核的运行时回退视为已经完成实机验证。
- AnyKernel 使用包内静态工具和 Recovery 属性快照，将属性读取脚本作为独立文件随包提供，并显式用 Busybox 执行；保留 Recovery 动态库环境，避免通用 APEX loop 挂载阻塞。
- 修复 4.19 无 seccomp allow cache 时管理器子进程无法取得驱动句柄的问题：只允许通过现有 Root 授权检查的原生 ARM64 FinaSU 驱动安装握手；其他系统调用保持原有过滤。
- 支持 lmi / lmipro 白名单和 `miproduct_*` HyperOS 构建类型。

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

已完成固定源码的补丁组合、构建脚本语法、工作流和官方管理器签名检查。

- [完整编译及产物校验](https://github.com/qzq505098-collab/android_kernel_xiaomi_sm8250/actions/runs/46446743338)通过，二进制来自源码提交 `58fa1c47b516403d0d8be4489b7f45e4f38d2e32`；发布标签另包含最终文档和校验记录。
- 使用 TWRP `3.7.1_12-RedmiK30ProZoomEdition_v9.2_A15` 实际完整刷入最终 ZIP，lmi 设备及 HyperOS 类型识别通过，无 APEX 挂载阻塞。
- 分区回读的 Image / dtb 与发布 ZIP 完全一致，dtbo 写入数据一致，原 ramdisk 解压内容保留。
- 当前 Redmi K30 Pro Zoom Edition 已正常启动 `OS4.0.1.0.XJKCNXM`，运行本版 `rom401-r2`，SELinux 为 Enforcing。
- 官方 FinaSU v1.8.1 已识别内置驱动和 Tracepoint 后端，Root Shell 验证通过，SUSFS v2.4.0 Built-In 识别通过。

SELinux 查询开关切换及具体应用中的隐藏效果尚未验证。

完整对比记录见 [ROM401-CHANGELOG.md](ROM401-CHANGELOG.md)。

SUSFS 可选的 priority UID filter 保持关闭。SELinux 查询开关的切换及具体应用中的隐藏效果尚未验证。刷写前备份当前 boot / dtbo，管理器使用官方 FinaSU v1.8.1。

## 自动更新

本分支同时作为唯一默认分支。每 6 小时检测上游内核增量及 FinaSU 正式版；完整编译和产物校验成功后，才推进同一分支。运行细节和与 ROM 源码分叉的处理策略见 [AUTOMATION.md](AUTOMATION.md)。
