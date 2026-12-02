# lmi：最新 AstideLabs 上游 / CIP137 / FinaSU / SUSFS


本维护线以 AstideLabs `android17-aptusitu` 的 `cc6eef7535ac7d0ffeeb1f6927d7d11bfde3cedc` 为实际源码基线，移植 lmi 设备支持，并保留该提交的全部上游历史。目标为 Redmi K30 Pro / Zoom Edition / POCO F2 Pro 的 MIUI / HyperOS。

- 官方 CIP137 提交 `1bb512106982a56a0eb71afb604bb3afa03d1d46` 是上游基线的祖先；此次保留完整 CIP137 / st21 源码，并以 `cip137` 标识维护级别。
- 从此前可用的 ROM401 源码移植 lmi 配置、设备树、小米相机选择、显示/音频/触摸/指纹/充电以及 HyperOS 接口，三方合并保留上游核心修改。
- 集成 FinaSU v1.8.1 / SUSFS v2.4.0、4.19 SELinux 策略查询、ARM64 映射和 seccomp 驱动握手兼容。
- 保留 AnyKernel 静态属性读取器、lmi/lmipro 白名单与 TWRP APEX 挂载兼容修复。

当前源码修复版为 `upstream-r3`：补齐 lmi 无线固件选择、Android HAL 接口和均衡调度参数。完整编译、六组 C 逻辑测试和实际配置/符号/Image/DTB/DTBO/ZIP 检查已通过；Wi-Fi、红外、NFC、相机等实机状态见 `latest-upstream-manifest.json`。

`upstream-r2` 虽已验证 TWRP 刷入、开机和 FinaSU/SUSFS 识别，但随后收到 **Wi-Fi 无法开启** 的反馈；不再将它描述为全部硬件可用。旧 Release 保留问题说明。`upstream-r1` 存在 Redmi 标志卡住问题。

编译说明见 [ROM401-README.md](ROM401-README.md)，自动更新见 [AUTOMATION.md](AUTOMATION.md)，本次逐项审计、修复和验证边界见 [LMI-COMPAT-AUDIT.md](LMI-COMPAT-AUDIT.md)。

成功构建：[r3 Actions](https://github.com/qzq505098-collab/android_kernel_xiaomi_sm8250/actions/runs/46830766435)；ZIP SHA256：`ef82196782d9dd6d7201ee445d3030c02202ab1ee10aaaf58822d7c54d1e2b21`。
