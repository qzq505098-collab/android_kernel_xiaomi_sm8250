# 最新上游 lmi 移植更新记录

当前修复源码为 `upstream-r3`。`upstream-r2` 通过启动和驱动识别后收到 Wi-Fi 无法开启反馈；此前验证不覆盖全部硬件。下面结果仅作历史记录。

- 实际基线更新至 AstideLabs `cc6eef7535ac7d0ffeeb1f6927d7d11bfde3cedc`，保留上游全部历史；以非强制合并提交继续原维护分支。
- 上游已包含官方 CIP137 / st21；不重复覆盖维护补丁。
- 三方移植 lmi 设备树和厂商驱动、相机包选择与 HyperOS 接口；保留最新通用内核、压缩和其他未涉及子系统实现。
- 重新生成针对最新源码的 FinaSU / SUSFS / SELinux / seccomp 适配检查补丁。
- TWRP 安装器沿用独立属性脚本和 APEX 兼容处理。
- 显示版本改为 `upstream-r1`；此前 ROM401 r2 Release 继续保留。

新基线验证：[完整编译及自动源码回写](https://github.com/qzq505098-collab/android_kernel_xiaomi_sm8250/actions/runs/46593333178)通过；实际配置、关键符号、ZIP 和 TWRP 安装器静态检查通过。此基线尚未实机刷写，原 ROM401 r2 Release 不受影响。

- 补齐 Binder 延后关闭文件引用的辅助 API、HyperOS 内存回收与信号钩子、设备树构建和 DTBO 打包工具。
- 接回小米显示通知、亮度/PCC 与 sysfs 控制、低功耗屏蔽和触摸 boost 的实际实现，保留上游 DRM 日志及 CPU boost 主流程。

## upstream-r2 启动兼容修复

- upstream-r1 收到停在 Redmi 标志的实机反馈，用户已恢复原厂内核。
- 将设备树编译器从上游 DTC 1.4.6 恢复到原成功版 DTC 1.7.0，并校验 DTB/DTBO 与实测基准一致。
- 接回 lmi `ramoops_memreserve` 参数和日志平台设备，便于保留早期启动故障日志。
- 已通过完整编译、实际设备树校验、TWRP 完整 ZIP 安装、内核/DTB/DTBO 分区回读和 HyperOS 开机；FinaSU 与 SUSFS 驱动识别正常。

- 2026-12-02 再次核对：运行 upstream-r2，系统启动完成，FinaSU 工作中，SUSFS v2.4.0 Built-In，SELinux Enforcing。原可用 Release 保留。

## upstream-r3 lmi 兼容与均衡修复

- 恢复 J11 中国版/BOM/国际版/印度版无线 BDF 和 regdb_j11.bin，补齐 QCA6390 INI 备用路径、lmi QMI 等待与 PCIe 恢复保护。
- 补回 AW2015 LED、NFC SN100 整帧握手、Android 红外 /dev/ir_spi 和 flashlight 双灯别名；增强报文/传输边界与资源释放。
- 恢复 /dev/xlog 音频日志 ABI 和 peach_v2/power_stats；保留上游通用驱动修复。
- 修正没有 Kconfig 定义的 MIUI 条件导致触摸 boost 和低功耗屏蔽为空函数的问题，改为实际 lmi 条件。
- schedutil 默认采用当前原厂实测的 500/20000 微秒升降频间隔；允许 PowerHAL 正常写入；启用已有配置请求的 LZ4 ZRAM 默认压缩器。
- 保留温控、LMH、频率/电压上限、CIP137、DTC 1.7、TWRP APEX 与 FinaSU/SUSFS 安全修复。
- 新增实际 C 逻辑测试和编译后配置/链接实现检查；验证状态及未启用的旧版 ZRAM 私有扩展见 LMI-COMPAT-AUDIT.md。

- r3 [完整编译及产物检查](https://github.com/qzq505098-collab/android_kernel_xiaomi_sm8250/actions/runs/46830766435)通过，实际编译源码 `04afcf2a86a680f058720287339f305a32108d6a`；六组 C 逻辑测试通过，设备运行项目仍单独记录。

- 2026-12-02：r3 正式 TWRP 完整刷入及分区回读通过，Wi-Fi 实测关闭/开启/扫描/重连/IPv4 正常，Root UID 0、FinaSU/SUSFS 与手电筒通过。新增逐项实机矩阵，记录 ROM 覆盖 schedutil 为 0/0；不扩大为未测硬件或续航结论。
