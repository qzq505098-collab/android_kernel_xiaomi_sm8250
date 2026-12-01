# lmi：最新 AstideLabs 上游 / CIP137 / FinaSU / SUSFS


本维护线以 AstideLabs `android17-aptusitu` 的 `cc6eef7535ac7d0ffeeb1f6927d7d11bfde3cedc` 为实际源码基线，移植 lmi 设备支持，并保留该提交的全部上游历史。目标为 Redmi K30 Pro / Zoom Edition / POCO F2 Pro 的 MIUI / HyperOS。

- 官方 CIP137 提交 `1bb512106982a56a0eb71afb604bb3afa03d1d46` 是上游基线的祖先；此次保留完整 CIP137 / st21 源码，并以 `cip137` 标识维护级别。
- 从此前可用的 ROM401 源码移植 lmi 配置、设备树、小米相机选择、显示/音频/触摸/指纹/充电以及 HyperOS 接口，三方合并保留上游核心修改。
- 集成 FinaSU v1.8.1 / SUSFS v2.4.0、4.19 SELinux 策略查询、ARM64 映射和 seccomp 驱动握手兼容。
- 保留 AnyKernel 静态属性读取器、lmi/lmipro 白名单与 TWRP APEX 挂载兼容修复。

当前版本后缀为 `upstream-r2`，已通过 OS4.0.1.0 上的 TWRP 完整刷入、分区回读和开机验证。FinaSU 显示工作中，SUSFS 为 Built-In，SELinux 为 Enforcing。

编译说明见 [ROM401-README.md](ROM401-README.md)，自动更新见 [AUTOMATION.md](AUTOMATION.md)，来源及验证边界见 `latest-upstream-manifest.json`。

故障版 `upstream-r1` 的刷机包停在 Redmi 标志，停止使用。`upstream-r2` 恢复原成功版 DTC 1.7.0 设备树生成方式，并增加实际 DTB/DTBO 校验与 lmi ramoops 支持，完整包已在本机验证启动。

成功构建：[Actions #46667173251](https://github.com/qzq505098-collab/android_kernel_xiaomi_sm8250/actions/runs/46667173251)。详细证据见 `latest-upstream-manifest.json`。
