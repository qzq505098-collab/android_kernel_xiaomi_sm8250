# lmi upstream-r3 兼容审计（2026-12-02）

目标：Redmi K30 Pro / Zoom Edition / POCO F2 Pro，HyperOS / MIUI。比较此前 ROM401 成功源码 `2052a7ff` 与上游移植版 `3cac0a00`，同时核对实际 lmi DTBO、已编译配置及当前原厂系统接口。上游基线、CIP137、FinaSU v1.8.1 与 SUSFS v2.4.0 保留。

## 已修复的移植缺口

| 部分 | 缺口及处理 |
| --- | --- |
| Wi-Fi | 恢复 J11 中国版/BOM/国际版/印度版 BDF 选择与 `regdb_j11.bin`，文件名缓冲区容纳完整名称；补齐 QCA6390 INI 失败回退，避免重复芯片目录。lmi 恢复 20 秒 QMI 等待、设备树自恢复选项和 PCIe 快速恢复 L1 保护。其余上游 CNSS 修复保留。 |
| PowerHAL | 恢复 `peach_v2/power_stats` 的真实 WLAN 功耗数据接口及对应 WLAN_POWER_DEBUG。 |
| LED | 实际 lmi 设备树包含 AW2015，补回 Kconfig/Makefile/驱动；恢复 `flashlight` 双路手电筒别名，使用设备内指针替代旧全局指针。 |
| 红外 | 实际设备树是 `ir-spi`，通用 `ir-spi-led` 不匹配。新增 lmi 专用 `/dev/ir_spi` 原始波形接口，保留 Android HAL 的长度 ioctl；限制为 150000 字节及 32 位字对齐，正确处理用户拷贝、并发、设备移除和文件引用。通用 rc-core 驱动保留，并排除对 lmi 旧节点的名称回退匹配，防止抢先绑定。lmi SPI 等待恢复为 1500 毫秒，覆盖长波形传输。 |
| NFC | lmi SN100 恢复整帧复位握手；解析前核对实收长度、声明长度与版本字段边界。其他机型保留新流程。 |
| 音频 | 恢复原厂存在的 `/dev/xlog` 固定包日志 ABI，修正旧代码用户拷贝错误、环形缓冲区状态、poll 与初始化释放路径。 |
| 显示 | 恢复 DSI bridge 开关同步；恢复显示服务所需的 DRM master 兼容例外，并限制为 root/system UID。其他 ioctl 权限检查保留。 |
| GPIO / modem / RTC | lmi 调试转储避开安全 NFC/指纹 SPI 管脚；恢复 lmi modem 可恢复策略、RTC 闹钟使能位读取和错误路径清理。 |
| 故障诊断 | 保留 DTC 1.7、DTB/DTBO 黄金值检查和 ramoops 注册；lmi panic 使用 warm reset，保留故障 RAM。上游 EDL/转储策略不改动。 |

## 均衡参数及配置有效性

- `CONFIG_XIAOMI_MIUI` 没有 Kconfig 定义，先前两个接口实际上是空函数。触摸 boost 与设备低功耗屏蔽改用真实 `CONFIG_MACH_XIAOMI_LMI` 条件，编译后检查函数体大于单条返回指令。低功耗事件位图增加 IRQ 安全锁及事件号检查，避免触摸与前摄并发更新丢失状态、造成错误休眠屏蔽。
- schedutil 默认升频间隔 500 微秒、降频间隔 20000 微秒，与当前原厂系统各 CPU policy 的读值相同。继续允许 PowerHAL 写入；保留上游 64 位更新逻辑。
- 恢复可配置的 ZRAM 默认压缩器，让 lmi 已请求的 LZ4 配置实际生效，保留最新通用引擎、去重、压缩后端及 writeback。
- 删除构建模板中无对应实现、最终配置未生效的开关，避免将其误报成性能功能。
- 不修改频率/电压上限，不关闭温控或 LMH。没有 FPS、续航或温度改善百分比的实测结论。

## 核对后保留的上游变化

蓝牙 HSUART 中断由 runtime resume/suspend 管理，不能重复补回旧 enable/disable。保留 USB 恢复、GPU ioctl 长度、FastRPC 内存、燃料计资源释放等上游修复。实际 lmi DTBO 不含 PM8008；不将其他机型的电源管理代码加入 lmi。

旧 MIUI ZRAM 私有统计、页面生命周期和 batch-writeback 扩展未启用。旧实现含释放与并发问题，当前也没有证据证明 ROM 必须依赖这些统计接口；标准 ZRAM 和上游 writeback 保留。这属于已记录的功能差异，不作为已移植功能宣传。

## 验证范围

`test_lmi_compat.py` 在 CI 编译并运行实际 C 逻辑：区域/BOM 固件选择、INI 回退成功/失败、NFC 截断/超长、红外长度溢出/对齐、多个低功耗事件的独立撤销与非法事件号、DRM 名称伪装权限边界。编译后的实际配置、链接符号、Image 固件路径、PowerHAL 接口和两个性能函数体均需通过检查，DTB/DTBO 与安装器仍执行既有验证。

审计初期的原厂 Wi-Fi 基线不作为 r3 证据。r3 现已正式刷入并完成下表所列验证；未测试的项目单独标注，实际构建与实机记录以 `latest-upstream-manifest.json` 和 Actions 为准。旧 r2 的启动/FinaSU 证据保留在清晰标注的历史字段中，r2 的 Wi-Fi 故障反馈仍有效。

原厂只读核对：`/dev/ir_spi` 为 system/system 0660、SPI 驱动绑定 ir-spi；`/dev/xlog` 为 system/audio 0666。Airoha 驱动的 bcm4775/gps-ldo 绑定在实际 lmi DTB/DTBO 中不存在；不补入与本机无对应节点的驱动。

构建结果：2026-12-02 [完整 CI](https://github.com/qzq505098-collab/android_kernel_xiaomi_sm8250/actions/runs/46830766435)通过，包括六组实际 C 逻辑测试和编译后检查。`touch_irq_boost` 为 168 字节，`lpm_disable_for_dev` 为 152 字节，均已链接为实际函数。该结果不等同于实机测试。

## r3 正式刷入与实机验证（2026-12-02）

设备：Redmi K30 Pro Zoom Edition / OS4.0.1.0.XJKCNXM。实际编译源码为 `04afcf2a86a680f058720287339f305a32108d6a`，刷入包 SHA256 为 `ef82196782d9dd6d7201ee445d3030c02202ab1ee10aaaf58822d7c54d1e2b21`。

| 项目 | 实测结果 |
| --- | --- |
| TWRP 完整 ZIP | 安装成功；回读 boot 中的 Image/DTB 及 dtbo 与 CI 产物一致；原 ramdisk 解压内容不变。 |
| 开机与内核 | HyperOS 启动完成，确认运行 upstream-r3；当前启动日志没有 panic/Oops/WLAN 固件崩溃匹配。 |
| Wi-Fi | 关闭、重新开启、扫描、自动重连和 IPv4 获取通过，后续检查保持连接。 |
| FinaSU / Root / SUSFS | 首页工作中、Built-In；Root 命令返回 UID 0；SUSFS v2.4.0 Built-In，SELinux Enforcing。临时 Shell Root 待用户关闭；ADB 点击没有改变该开关。 |
| 手电筒 | 用户通过系统控制中心确认可以点亮并关闭。 |
| 红外 | ir-spi-lmi 已绑定；4 字节全零数据经字符设备写入成功。未验证实际遥控。 |
| AW2015 | 两颗 I2C 设备已绑定驱动。 |
| WLAN 功耗统计 | peach_v2/power_stats 实际返回固件睡眠/唤醒计数。 |
| ZRAM | 实际活动压缩器为 LZ4。 |
| NFC / 蓝牙 / 音频 | NFC 初始化为 on；蓝牙 ON、崩溃计数 0；audioserver 与 xlog 节点正常。刷卡、配对传输、播放录音未测试。 |

运行时发现 `/vendor/bin/init.qcom.post_boot.sh` 的 Kona 分支会把三个 policy 的 schedutil 间隔设置为 0/0，覆盖内核 500/20000 微秒默认值。临时写入 500/20000 后，三组 policy 均正确回读，短时场景切换后仍保持；测试后已恢复原运行值，并移除临时 kprobe/trace 实例。没有修改 ROM 开机脚本或现有模块配置。

本轮未修改隐藏开关，没有测试具体应用隐藏效果；相机、实际红外遥控、NFC 交易、蓝牙配对/音频、游戏 FPS 和长时间续航仍未验证。初始化与接口读写成功不等于这些项目全部通过。
