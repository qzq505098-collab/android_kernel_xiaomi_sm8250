# perf-p1: offline verification, device comparison pending

This is an experimental source candidate based on the released r3. It has not
been booted on the phone, and has no verified speed, frame-rate or battery gain.

| Item | Verified evidence |
| --- | --- |
| Baseline source | `d148c171f8a55ea25eda21daaf18c06b937691c4` |
| Compiled candidate | `f37b4f8a80dc2cc1bce54641404e10875f5304a2` |
| Kernel release | `4.19.325-cip137-APT-lmi-FinaSU-v1.8.1-SUSFS-v2.4.0-perf-p1` |
| Source checks and full kernel build | [Actions 46927659477](https://github.com/qzq505098-collab/android_kernel_xiaomi_sm8250/actions/runs/46927659477), passed |
| Measurement tools | [Actions 46928301969](https://github.com/qzq505098-collab/android_kernel_xiaomi_sm8250/actions/runs/46928301969), passed |
| Effective configuration | Same as released r3 except the version label |
| Device trees | Same tested DTB records and DTBO payload as r3 |
| TWRP installer and property helper | Byte-identical to the tested r3 package |
| Linked lmi hooks | `touch_irq_boost`: 168 bytes; `lpm_disable_for_dev`: 152 bytes |
| Source provenance | Downloaded prepared patch applied to r3 and resulting blobs matched the compiled revision |
| Independent variants | CPU, touch, GPU and memory patches each apply directly to r3; full builds of individual variants remain pending |

Build artifact `EXPERIMENTAL-lmi-r3-combined`, ID `15631817825`, ZIP SHA256:
`1de642878ad1efee8754b5af777aa10dc4c0b4f96997f9d7853a7c50f7647ece`.
The artifact contains the kernel, device trees, experimental AnyKernel ZIP,
effective config, symbols, source patch, dependency pins and payload checksums.
It is a compile-checked experiment and does not replace the stable r3 Release.

The source-level checks exercise actual extracted C functions, including CPU
policy coverage across all online masks, concurrent input producers, nonoverlapping
GPU sampling windows, and a changed word at every zram page position. These
checks establish specific code invariants, not device performance or boot safety.

## Device evidence required

| Area | Required before accepting a benefit |
| --- | --- |
| CPU | Demonstrate that the target input-boost path is enabled and executes; compare policy-update counts, work duration and UI/burst latency against r3. |
| GPU | Compare KGSL sampling, frame-time distribution, frequency residency and temperature under identical rendering and visible UI workloads. |
| Memory | Exercise the actual zram write/read path with data verification, then assess bounded memory pressure, reclaim stalls and app switching. The existing anonymous-fault benchmark alone does not exercise the zram patch. |
| Touch | Verify virtual Linux input and real-finger input separately; measure the boost lifecycle and visible frames. Android injected swipes and a successful uinput write do not prove physical touch latency. |
| Power and reliability | Retain temperature/voltage/frequency limits, repeat functional regressions, and use unplugged controlled trials for any battery claim. USB-powered tests cannot establish longer battery life. |

Record actual interactive governor, frequency limits, boost settings and existing
module/profile state before and after every run. A historical screen-state-unknown
snapshot showed powersave and disabled input boost; do not treat that as a valid
interactive baseline or assume compiled defaults take effect.

Use repeated, interleaved r3/candidate/r3 comparisons with the same measurement
binary. Keep every candidate independent, retain rejected results, and accept
only changes supported by their applicable measurements and regressions.
