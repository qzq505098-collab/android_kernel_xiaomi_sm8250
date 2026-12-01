# 最新上游 lmi 移植更新记录

- 实际基线更新至 AstideLabs `cc6eef7535ac7d0ffeeb1f6927d7d11bfde3cedc`，保留上游全部历史；以非强制合并提交继续原维护分支。
- 上游已包含官方 CIP137 / st21；不重复覆盖维护补丁。
- 三方移植 lmi 设备树和厂商驱动、相机包选择与 HyperOS 接口；保留最新通用内核、压缩和其他未涉及子系统实现。
- 重新生成针对最新源码的 FinaSU / SUSFS / SELinux / seccomp 适配检查补丁。
- TWRP 安装器沿用独立属性脚本和 APEX 兼容处理。
- 显示版本改为 `upstream-r1`；此前 ROM401 r2 Release 继续保留。

新基线验证：完整编译待完成，实机未测试。
