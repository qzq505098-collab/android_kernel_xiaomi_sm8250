# 最新上游 lmi 移植更新记录

- 实际基线更新至 AstideLabs `cc6eef7535ac7d0ffeeb1f6927d7d11bfde3cedc`，保留上游全部历史；以非强制合并提交继续原维护分支。
- 上游已包含官方 CIP137 / st21；不重复覆盖维护补丁。
- 三方移植 lmi 设备树和厂商驱动、相机包选择与 HyperOS 接口；保留最新通用内核、压缩和其他未涉及子系统实现。
- 重新生成针对最新源码的 FinaSU / SUSFS / SELinux / seccomp 适配检查补丁。
- TWRP 安装器沿用独立属性脚本和 APEX 兼容处理。
- 显示版本改为 `upstream-r1`；此前 ROM401 r2 Release 继续保留。

新基线验证：[完整编译及自动源码回写](https://github.com/qzq505098-collab/android_kernel_xiaomi_sm8250/actions/runs/46593333178)通过；实际配置、关键符号、ZIP 和 TWRP 安装器静态检查通过。此基线尚未实机刷写，原 ROM401 r2 Release 不受影响。

- 补齐 Binder 延后关闭文件引用的辅助 API、HyperOS 内存回收与信号钩子、设备树构建和 DTBO 打包工具。
- 接回小米显示通知、亮度/PCC 与 sysfs 控制、低功耗屏蔽和触摸 boost 的实际实现，保留上游 DRM 日志及 CPU boost 主流程。

## upstream-r2 诊断候选

- upstream-r1 收到停在 Redmi 标志的实机反馈，用户已恢复原厂内核。
- 将设备树编译器从上游 DTC 1.4.6 恢复到原成功版 DTC 1.7.0，并校验 DTB/DTBO 与实测基准一致。
- 接回 lmi `ramoops_memreserve` 参数和日志平台设备，便于保留早期启动故障日志。
- 此候选尚未实机验证，不能据编译成功认定停屏已修复。
