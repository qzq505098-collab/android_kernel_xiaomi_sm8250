# lmi / HyperOS OS4.0.1.0 — CIP137 / FinaSU v1.8.1 / SUSFS v2.4.0

本版从指定 ROM 的内核版本字符串定位源码，以 [AstideLabs c17f7e074757](https://github.com/AstideLabs/android_kernel_xiaomi_sm8250/commit/c17f7e0747570187382643c8506c283cc2776245) 为起点，建立独立分支 `rom/hyperos-4.0.1.0-cip137-finasu`。

## 与 ROM 对应上游源码对比

| 项目 | ROM / 对应源码 | 本发布目标 |
| --- | --- | --- |
| Linux 维护级别 | 4.19.325-cip136-st20 | 4.19.325-cip137 |
| SUSFS 源码 | v2.3.0 | v2.4.0，适配 4.19 |
| Root 驱动 | 不根据内嵌配置推断原始 ROM 的运行状态 | FinaSU v1.8.1 Built-In / Tracepoint |
| 显示名称 | `4.19.325-cip136-st20-perf-gc17f7e074757` | `4.19.325-cip137-APT-lmi-FinaSU-v1.8.1-SUSFS-v2.4.0-rom401-r2` |
| 设备识别 | lmi 模板的原始属性检查 | lmi / lmipro 白名单和多属性回退 |
| HyperOS 判断 | `missi*` / `qssi*` | 增加 `miproduct_*` 和多种 build.prop 布局 |
| TWRP 安装 | 通用 AnyKernel APEX 挂载流程 | 包内静态工具、Recovery 属性快照，避免 APEX loop 挂载阻塞 |

## CIP136 → 137

- 合入官方 [v4.19.325-cip137](https://gitlab.com/cip-project/cip-kernel/linux-cip/-/tags/v4.19.325-cip137)，固定提交 `1bb512106982a56a0eb71afb604bb3afa03d1d46`。这是 2026 年 11 月 30 日核对的最新 4.19 稳定 CIP 版本。
- 官方维护差异涉及 831 个文件，在 ROM 下游源码中去重并处理重叠改动后，CIP 合并提交修改 827 个文件。
- 保留 Android 下游的 BPF 辅助结构与锁、schedutil 上下行独立限速、高通 RMNET / GLINK 接口，并处理 MMC、NFC、交换文件、网络和 KVM 等冲突。
- 显示名保留实际的 `cip137`；stable 跟踪来源在源码中记录。

## FinaSU v1.8.1

- 固定上游 [v1.8.1](https://github.com/LyraVoid/FinaSU/releases/tag/v1.8.1) / `652b7bc0849deb2ac49d84a208823cae72f338d3`，保留既有的 4.19 C 适配与 ARM64 section 块映射修复。
- 适配新版 Kbuild 的 SELinux 探测，保留上游的能力检测逻辑。4.19 使用独立的策略查询适配。
- 对 4.19 的 seccomp `filter_count` 回移植进行源码检测，兼容本 ROM 没有该字段的布局，同时保留带该字段内核的处理。
- 修复实机发现的 Root Shell 初始化失败：4.19 没有 seccomp 放行缓存，官方 ksud 的驱动安装调用会被过滤；现在仅对符合原生 ARM64、完整 magic 和现有管理器 / Root 授权检查的安装握手提供兼容入口，保留其余过滤。
- 与 v1.8.0 相比，上游 v1.8.1 恢复兼容内置内核上的 kstat 完整克隆控制，完善 SELinux 回退支持边界，并修复管理器模块列表重载。对应用户空间行为需要搭配官方 v1.8.1 管理器；本次未验证所有控制项的实际效果。
- 官方管理器 APK 与签名证书已核验，内核使用匹配的签名参数。

## SUSFS 和 SELinux 查询

- 在 ROM 自带的 v2.3.0 实现上合入适配后的 v2.4.0，处理 4.19 文件系统接口及共享 ABI。
- 隔离旧 ReSukiSU 的手工钩子与 FinaSU Tracepoint 后端，保留 SUSFS 文件系统功能。
- 保存首次 FinaSU 策略事务前的原始策略，在 4.19 原生策略锁保护下提供应用 UID 的 context / access 查询；完整策略重载时清理快照。
- 实际权限检查继续使用生效的 SELinux 策略。
- SUSFS 可选的 priority UID filter 保持关闭。

## TWRP / AnyKernel

- 安装时使用随包静态工具，不调用通用 `mount_apex`，避免在 TWRP 中挂载 Android 17 APEX loop 设备时阻塞。
- 将属性读取器作为独立脚本随 ZIP 提供，修复实际 TWRP 更新器环境中动态生成的脚本仅写入 shebang、导致设备属性为空的问题。
- 系统挂载前保存 Recovery 属性，精确匹配属性名，支持默认值与属性文件回退。
- 保留 Recovery 动态库环境并清除 shell 命令路径缓存，使设备和 ROM 识别能在 Recovery 环境下继续工作。
- 保留设备白名单、boot 重打包及 dtbo 写入流程。请使用 lmi / lmipro 的 MIUI / HyperOS 版本。

## 验证记录

已完成固定源码的补丁组合、构建脚本语法、工作流和官方管理器签名检查。

- [完整编译及产物校验](https://github.com/qzq505098-collab/android_kernel_xiaomi_sm8250/actions/runs/46446743338)通过，二进制来自源码提交 `58fa1c47b516403d0d8be4489b7f45e4f38d2e32`；发布标签另包含最终文档和校验记录。
- 使用 TWRP `3.7.1_12-RedmiK30ProZoomEdition_v9.2_A15` 实际完整刷入最终 ZIP，lmi 设备及 HyperOS 类型识别通过，无 APEX 挂载阻塞。
- 分区回读的 Image / dtb 与发布 ZIP 完全一致，dtbo 写入数据一致，原 ramdisk 解压内容保留。
- 当前 Redmi K30 Pro Zoom Edition 已正常启动 `OS4.0.1.0.XJKCNXM`，运行本版 `rom401-r2`，SELinux 为 Enforcing。
- 官方 FinaSU v1.8.1 已识别内置驱动和 Tracepoint 后端，Root Shell 验证通过，SUSFS v2.4.0 Built-In 识别通过。

SELinux 查询开关切换及具体应用中的隐藏效果尚未验证。

## 源码与使用

源码分支、补丁、构建说明及固定依赖随发布提供。原始 ROM 镜像和手机分区备份保留在本地。

刷写前备份当前 boot / dtbo。AnyKernel 会保留目标设备当前 boot 的 ramdisk，并装入重新编译的内核、dtb 和 dtbo。管理器使用 [官方 FinaSU v1.8.1](https://github.com/LyraVoid/FinaSU/releases/tag/v1.8.1)。
