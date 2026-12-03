# r3 performance candidates: device comparison on 2026-12-03

The combined perf-p1 candidate successfully booted temporarily on lmi/HyperOS.
Physical and generated input tests confirm fewer repeated CPU policy updates.
The broader CPU/GPU/memory comparison is mixed and has uncontrolled runtime
differences. No overall speed, game FPS or battery-life gain is established.
The installed kernel is restored to r3; this candidate is not promoted to Release.

| Item | Verified evidence |
| --- | --- |
| Baseline source | `d148c171f8a55ea25eda21daaf18c06b937691c4` |
| Compiled candidate | `f37b4f8a80dc2cc1bce54641404e10875f5304a2` |
| Kernel release | `4.19.325-cip137-APT-lmi-FinaSU-v1.8.1-SUSFS-v2.4.0-perf-p1` |
| Source checks and full kernel build | [Actions 46927659477](https://github.com/qzq505098-collab/android_kernel_xiaomi_sm8250/actions/runs/46927659477), passed |
| Measurement tools | [Original build](https://github.com/qzq505098-collab/android_kernel_xiaomi_sm8250/actions/runs/46928301969) and [corrected input tool](https://github.com/qzq505098-collab/android_kernel_xiaomi_sm8250/actions/runs/47052228365), passed |
| Effective configuration | Same as released r3 except the version label |
| Device trees | Same tested DTB records and DTBO payload as r3 |
| TWRP installer and property helper | Byte-identical to the tested r3 package |
| Linked lmi hooks | `touch_irq_boost`: 168 bytes; `lpm_disable_for_dev`: 152 bytes |
| Source provenance | Downloaded prepared patch applied to r3 and resulting blobs matched the compiled revision |
| Independent variants | CPU, touch, GPU and memory patches each apply directly to r3; all four full builds and downloaded artifact checks passed |

Build artifact `EXPERIMENTAL-lmi-r3-combined`, ID `15631817825`, ZIP SHA256:
`1de642878ad1efee8754b5af777aa10dc4c0b4f96997f9d7853a7c50f7647ece`.
The artifact contains the kernel, device trees, experimental AnyKernel ZIP,
effective config, symbols, source patch, dependency pins and payload checksums.
It is an experimental artifact and does not replace the stable r3 Release.
Its build-time `device_tested=false` flag records the state at compilation;
the later, limited device evidence is recorded below.

The source-level checks exercise actual extracted C functions, including CPU
policy coverage across all online masks, concurrent input producers, nonoverlapping
GPU sampling windows, and a changed word at every zram page position. These
checks establish specific code invariants. Device evidence is evaluated separately.


## Independent builds

[Actions 46931328958](https://github.com/qzq505098-collab/android_kernel_xiaomi_sm8250/actions/runs/46931328958) passed all four full kernel builds. Each downloaded archive and every payload checksum were verified locally. Each effective configuration differs from r3 only in its version label; tested DT payloads and TWRP installer bytes match r3.

| Variant | Runtime suffix | Artifact ID | Archive SHA256 |
| --- | --- | --- | --- |
| cpu | `perf-cpu` | `15633669117` | `2a24772e2230e365e50e1bb6e2cf6c0299d0af3c58eb7c2e259c49010d2d9a47` |
| touch | `perf-touch` | `15633754307` | `d04f4c95a43ed1e62a371418be272a99b373664c66be68ffc4a3656ffed859ed` |
| gpu | `perf-gpu` | `15631729860` | `f6b4da96c5515b053f00be8deab3661413f0c138be560c4a8434ed29fee0d1e5` |
| memory | `perf-mem` | `15633034222` | `d4c59ce75734848cb3e5be78e48167f5e22602f3c65a6c94d922669087e25d8d` |

These builds use recipe revision `818c46cfe0a4015044ee48324239e1db5c7096c2`. The source patch and exact kernel-file hashes in each artifact prove its selected change independently of the recipe revision. All five candidate temporary images (combined plus four isolated) were prepared locally with the saved r3 ramdisk and device tree. Only the combined image has been booted; the four isolated variants have build verification, not device verification.

## Temporary boot and functional checks

Device session date: 2026-12-03, Asia/Shanghai. ROM: OS4.0.1.0.XJKCNXM.
The user authorized temporary boot and automated tests. No partition was flashed.

| Check | Observed result |
| --- | --- |
| Temporary boot | perf-p1 reached the desktop with the saved r3 ramdisk/DTB |
| FinaSU | Manager showed Working / Built-In; shell Root returned UID 0 |
| SUSFS | Manager detected v2.4.0 Built-In; hiding switches were not part of this test |
| SELinux | Enforcing |
| Wi-Fi | Disable/enable, 15 scan entries and automatic IPv4 reconnection passed; enabled state restored |
| Input | Physical IRQ hook and generated Linux input both reached boost work |
| zram integrity | All 30 synthetic write/readback trials passed across the two kernels |
| Kernel log check | No matches for Kernel panic, Oops, BUG, watchdog bite or firmware crash in the collected candidate log; this is not a long-term stability proof |
| Final fallback | Normal reboot returned to upstream-r3; boot/dtbo SHA256 matched the original backup |
| Cleanup | Private probes/trace instances and temporary zram device removed; original zram0 and swap-device list preserved; display mode/timeout/USB setting restored; six owned test files removed |

The existing shell Root authorization was preserved. No voltage, frequency ceiling,
thermal protection or installed performance module was disabled for these tests.

## CPU and touch mechanism measurements

For the diagnostic input tests only, boost was temporarily set to 40 ms with a
little-cluster floor no higher than the current minimum/cap. Original values and
file modes were restored after each test. These are controlled mechanism tests,
not measurements of the phone's unchanged daily profile.

| Same three generated swipes | r3 | perf-p1 |
| --- | ---: | ---: |
| Input callback invocations | 323 | 102 |
| Boost work / removal work | 6 / 6 | 6 / 6 |
| Policy updates in each work item | 8 | 3 |
| Policy updates inside all boost/removal work | 96 | 36 |

The work-item result is a 62.5% reduction in repeated policy-update calls for
this eight-CPU, three-policy layout. It is not a 62.5% responsiveness, FPS or
power improvement. The generated tool actually scrolled Settings; a successful
uinput write alone was not used as evidence.

Real finger input independently produced physical IRQ callbacks and the same
8-versus-3 policy updates per work item. Human gesture totals differ and include
unlocking/opening Settings, so their raw callback counts are not paired speed
measurements. Probe timings include instrumentation overhead and are not reported
as end-to-end touch latency or proof of smoother visible frames.

The initial virtual-input tool used an ABS_MT_SLOT axis with equal minimum and
maximum; Android ignored it. Its apparent GUI results are excluded. Tool-only
commit `384436da833485a0a34d3924c11f5ccd3aced944` corrected the range. Both reported
generated-input runs use the same corrected binary. A physical test window with
zero events before the user's delayed completion reply is also excluded.

## Whole-workload comparison

Three phases ran in order: r3-before, perf-p1, r3-after. Each phase contains
nine five-second workloads, repeated three times: 81 trials total. The same
native binary was used throughout, SHA256:
`7d2ca0d8365555f70d6ed49c4f7a4136e48d3d8d4cd428832fc9d8fc87e70914`.
Table values are medians of the three per-run results; P95 rows are medians of
per-run P95s, not a pooled P95 or a confidence interval.

| Metric | r3-before | perf-p1 | r3-after |
| --- | ---: | ---: | ---: |
| CPU0, million iterations/s; higher is better | 102.726 | 100.584 | 99.839 |
| CPU4, million iterations/s; higher is better | 449.579 | 408.745 | 430.775 |
| CPU7, million iterations/s; higher is better | 563.167 | 513.000 | 551.770 |
| CPU0 burst work P95, microseconds; lower is better | 6555.730 | 7597.344 | 7637.917 |
| CPU4 burst work P95, microseconds; lower is better | 2604.948 | 3382.187 | 3669.063 |
| CPU7 burst work P95, microseconds; lower is better | 3389.532 | 3421.146 | 3369.271 |
| 64 MiB anonymous-fault P95, milliseconds; lower is better | 22.699 | 27.098 | 24.501 |
| Offscreen Adreno throughput render P95, milliseconds; lower is better | 3.073 | 2.932 | 3.353 |
| Offscreen Adreno paced render P95, milliseconds; lower is better | 4.989 | 3.676 | 4.857 |
| Observed battery temperature range, degrees C | 33.0–33.5 | 34.5–34.7 | 31.2–32.2 |

GPU render tails were lower in the candidate, while CPU4/7 throughput was lower
and anonymous-fault tails higher. The candidate therefore does not pass an
overall performance-improvement gate. The GPU observations are a lead for an
isolated follow-up, not established gains caused by the GPU patch. Anonymous
faults do not themselves isolate the zram code change.

Runtime conditions prevent a clean causal comparison:

- All phases used the existing `powersave` governor and an active userspace
  policy writer. A short stack trace confirmed calls through `msm_performance`.
  Limits changed dynamically; before/after snapshots are not frequency residency.
- Input boost was disabled, with zero frequencies and read-only mode 444, in the
  r3-before and perf-p1 macro phases. After reboot, r3 had 120 ms, CPU0 1344000 kHz
  and mode 644. Input tests restored those observed r3 pre-test values. The change
  across boots was not normalized, so a consistent daily-profile CPU gain cannot
  be claimed from the input-boost patch.
- Battery temperature, boot age and background CPU/memory pressure differed.
  Workload-time CPU/GPU frequency residency and SoC temperature were not captured.
- GPU tests render to an offscreen surface; they are not game FPS, touch-to-display
  latency or representative gaming battery measurements.
- The phone was USB powered at 100% battery. Battery-life improvement was not tested.

## Actual zram path: correctness and mixed timing

Each kernel ran five 64 MiB trials for each synthetic pattern on a new, unswapped
zram device. The existing zram0 was never reset, written or added/removed as swap.
Every stored readback matched the source SHA256. The new device was removed.

The device/tool combination rejected direct I/O. The reported method uses a
buffered write with fsync, then invalidates only the new block device's cache
before hashing its readback. Timing includes VFS/writeback/compression and is
not a pure compressor microbenchmark; asynchronous writeback can run elsewhere.

| Pattern; median write seconds, n=5 | r3 | perf-p1 |
| --- | ---: | ---: |
| Repeating prefix, different last word | 0.511 | 0.469 |
| Random | 0.605 | 0.704 |
| All words equal within each page | 0.387 | 0.382 |

The intended late-mismatch case is faster, but the random-case median is slower.
Its r3 trials also vary substantially (0.571–0.730 s). This supports data integrity
and a useful targeted case; it does not justify a general memory-speed or power
claim. The memory patch stays experimental pending isolated, better-controlled
representative-page and memory-pressure comparisons.

## Acceptance and remaining work

| Area | Current decision | Evidence still needed |
| --- | --- | --- |
| CPU/shared-policy and input batching | Retain as independent experiments; repeated-call reduction confirmed | Consistent target profile, uninstrumented UI/burst latency and power cost |
| GPU accounting | Retain correctness-focused candidate; whole-device benefit unproven | Isolated variant, KGSL samples/frequency residency and visible frame comparison |
| zram tail check | Keep experimental; mixed timing prevents promotion | Isolated variant, controlled representative data and bounded reclaim/app switching |
| Combined kernel | Temporary boot and scoped functional tests passed; keep stable r3 installed | Resolve CPU/memory regression concerns and isolate effects before a performance Release |

Scrubbed counts, individual metric values and cleanup checks are available in
[`scripts/perf/results/2026-12-03.json`](scripts/perf/results/2026-12-03.json).
Raw traces, UI dumps, process/module inventories and network details remain local.
The four source changes remain separate commits on `perf/r3-lab`; the stable
maintenance branch, default branch and released binaries are unchanged.
