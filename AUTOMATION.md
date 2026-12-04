# lmi 上游同步与编译

唯一维护分支为 `rom/hyperos-4.0.1.0-cip137-finasu`，也是默认分支。工作流入口为 `.github/workflows/lmi-finasu.yml`。

自动同步从实机验证的 [audit-r8 Release](https://github.com/qzq505098-collab/android_kernel_xiaomi_sm8250/releases/tag/lmi-hyperos-cip137-finasu-v1.8.2-susfs-v2.4.0-audit-r8-20261204) 源码继续。维护记录的 `release_baseline` 固定刷机包、对应源码、上游提交和实机验证结果。`last_success` 随后续通过检查的自动构建推进。

- 每 6 小时检查一次，UTC 00:17 / 06:17 / 12:17 / 18:17，即北京时间 08:17 / 14:17 / 20:17 / 次日 02:17。GitHub 调度可能延迟。
- 监控 AstideLabs 内核默认分支，以及带官方管理器 APK 的 FinaSU 最新正式版。没有变化时跳过编译；手动运行可选择 `rebuild`。
- 当前源码实际基线为最新上游 `cc6eef7535ac7d0ffeeb1f6927d7d11bfde3cedc`，该上游提交是维护分支的祖先。后续默认分支更新通过三方补丁合入当前 lmi 适配；不再使用旧 ROM 树跳过历史差异的策略。
- 上游新增改动使用 Git 三方补丁合入 lmi 源码，并记录当前维护提交和实际上游提交两个父节点，保留可核查的上游祖先关系及现有 lmi、SUSFS、SELinux 查询、seccomp 和 TWRP 适配。冲突、上游重写历史、配置缺失或编译失败都会停止更新，保留此前成功版本及检查点。
- FinaSU 源码、APK、编译器和 AnyKernel 模板固定到解析出的提交和散列；从 APK v2 签名块提取证书，与编译驱动使用的参数匹配。FinaSU 未发布的开发提交不与旧管理器混用。
- 编译通过后检查实际配置、关键链接符号、ZIP 完整性、内核版本及 TWRP 属性读取器，再将源码和成功记录推送回同一个分支。推送前核对分支没有被其他人修改，不使用强制推送。
- 状态位于 `.github/lmi-upstream.json`，无需额外镜像或状态分支。无上游更新时每月写一次活动记录，避免公共仓库因长期无活动停用定时任务。
- ZIP、SHA256、实际 `.config`、`System.map` 和对应候选源码保存在 Actions Artifacts。自动产物表示编译检查通过，不代表已经实机刷写；已有实机验证 Release 保持原样。

升级 CIP/SUSFS 的接口或 FinaSU 大幅变更导致补丁冲突时，需要先更新相应移植补丁。失败任务不会推进上游检查点。

2026-12-02：upstream-r2 完成实机启动验证后恢复定时检查。DTC 1.7.0 作为受保护的集成输入保留；CI 对实际 DTB/DTBO 做实测基准校验。设备树发生有意变化时，应更新基准并重新实机验证，再恢复自动推进。自动构建记录与实机验证记录分开保存。

upstream-r3：新增 lmi 实际 C 逻辑测试，以及 AW2015、NFC、红外、xlog、QCA6390、schedutil、LZ4 默认压缩器与温控的有效配置检查。编译后继续验证链接实现、固件/PowerHAL 字符串及性能函数体，避免仅有配置名字而没有真实实现。r2 的后续 Wi-Fi 故障反馈已单独标注；r3 未实测的硬件项目不会继承 r2 的通过状态。
