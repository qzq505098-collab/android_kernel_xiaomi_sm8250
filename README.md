# lmi：最新 AstideLabs 上游 / CIP137 / FinaSU / SUSFS

> **启动故障反馈（2026-12-01）**：`upstream-r1` 刷入后停在 Redmi 标志，用户已刷回旧内核恢复开机。完整编译通过不代表可正常启动；本版暂勿刷入。修复与实机复测完成前，请使用此前已验证的 `rom401-r2` Release。

本维护线以 AstideLabs `android17-aptusitu` 的 `cc6eef7535ac7d0ffeeb1f6927d7d11bfde3cedc` 为实际源码基线，移植 lmi 设备支持，并保留该提交的全部上游历史。目标为 Redmi K30 Pro / Zoom Edition / POCO F2 Pro 的 MIUI / HyperOS。

- 官方 CIP137 提交 `1bb512106982a56a0eb71afb604bb3afa03d1d46` 是上游基线的祖先；此次保留完整 CIP137 / st21 源码，并以 `cip137` 标识维护级别。
- 从此前可用的 ROM401 源码移植 lmi 配置、设备树、小米相机选择、显示/音频/触摸/指纹/充电以及 HyperOS 接口，三方合并保留上游核心修改。
- 集成 FinaSU v1.8.1 / SUSFS v2.4.0、4.19 SELinux 策略查询、ARM64 映射和 seccomp 驱动握手兼容。
- 保留 AnyKernel 静态属性读取器、lmi/lmipro 白名单与 TWRP APEX 挂载兼容修复。

版本后缀为 `upstream-r1`，用于区分此前已实机验证的 `rom401-r2`。

编译说明见 [ROM401-README.md](ROM401-README.md)，自动更新见 [AUTOMATION.md](AUTOMATION.md)，来源及验证边界见 `latest-upstream-manifest.json`。

本次是新源码基线的移植。此前 ROM401 的实机结果不等同于此基线已通过实机测试。
