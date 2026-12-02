# r3 performance experiments

Fixed baseline: `d148c171f8a55ea25eda21daaf18c06b937691c4` / released upstream-r3.
Compiled r3 source: `04afcf2a86a680f058720287339f305a32108d6a`.
Baseline AnyKernel SHA256: `ef82196782d9dd6d7201ee445d3030c02202ab1ee10aaaf58822d7c54d1e2b21`.
Branch: `perf/r3-lab`. The maintenance branch and stable r3 Release are unchanged.

Scope: CPU, GPU, memory and touch responsiveness with balanced power behavior.
Each candidate is a separate commit and can be built independently through
`lmi-perf.yml` (`target=kernel`, `variant=cpu|touch|gpu|memory|combined|r3`).
Artifacts are experimental, with explicit `device_tested=false` and
`performance_benefit_verified=false` until actual measurements establish otherwise.

## Source candidates

| Area | Independent commit | Reason and intended effect | Required device evidence |
| --- | --- | --- | --- |
| CPU | `96e07a650b261ad6a459da9d0ea0b48174a45d79` | Input boost updates a shared cpufreq policy repeatedly for its member CPUs. Visit each online policy once, retaining hotplug exclusion and policy references. With all eight lmi CPUs online, one begin/end pair goes from 16 policy updates to 6. Frequency floors and boost duration remain controlled by the existing ROM interfaces. | Trace actual policy-update counts/cost, input work duration, latency and frequency response. |
| Touch | `7673719dadba666f7e6eb1e398ffa0ea6a39d062` | Use the input core's batch callback, so one packet invokes the boost gate once instead of once per axis/key/sync value. Serialize the common timestamp and work enqueue used by different input devices and the lmi IRQ hook. Keep the 150 ms throttle and early physical-touch IRQ hook. | Confirm physical touch and generated Linux input both reach the boost path, test repeated gestures, and compare callback/IRQ-to-work timing and visible frames. |
| GPU | `99a02bc4c947e86dd1087c61be7f5659411b95ce` | The previous sample's starting timestamp was saved while the current sample used its ending timestamp. The counter-read interval therefore overlaps two reported windows. Save the same endpoint used in the delta to remove the overlap and one clock read, improving the governor's time denominator. | Inspect KGSL busy/total samples, rendering frame times, idle recovery and frequency residency. Accurate accounting alone does not establish higher FPS or lower power. |
| Memory | `5e1cc5a95be2bb2e8a17b2f3509ed45bf433fefa` | Backport the corrected upstream zram tail check. Pages with a repeating prefix but a different last word can avoid a full scalar scan before compression. Preserve full verification of the interior and the existing LZ4, deduplication and writeback behavior. | Test swap readback/data integrity, representative page patterns and bounded memory pressure; watch direct reclaim, PSI and application-switch latency. Random pages may pay for an extra cache-line access. |

The memory change is adapted from Taejoon Song's Linux upstream commit
[`90f82cbfe502e96e602614ebbaf7725470c5208a`](https://github.com/torvalds/linux/commit/90f82cbfe502e96e602614ebbaf7725470c5208a).
It uses the corrected `< last_pos` loop bound; the earlier mailing-list revision
missed the penultimate word and must not be used. Published upstream microbenchmark
percentages are not performance results for this phone.

## Offline validation and build gates

`scripts/perf/test_kernel_paths.py` compiles the actual extracted C functions:

- Shared and independent CPU layouts, all 256 online masks, missing-policy cases,
  exact coverage, balanced policy references and hotplug-lock lifetime.
- Concurrent batch/IRQ producers, throttle boundaries, disabled input, empty
  batches and a busy queue that must not advance the successful-enqueue timestamp.
- Repeated GPU samples with varying counter-read cost; windows tile elapsed time,
  preserve busy/bus data and clear accumulators after each read.
- zram all-equal patterns, a mismatch at every word (including the penultimate
  word), random pages, and 4/16/64 KiB pages against an independent byte reference.

The kernel build pins the r3 FinaSU, compiler, AnyKernel template and BBG inputs.
Its effective config must match the released r3 config except `CONFIG_LOCALVERSION`.
Existing device-tree record hashes, TWRP/APEX installer checks, hardware firmware
and HAL ABI checks, linked FinaSU/SUSFS symbols and nonempty lmi hooks remain gates.
This workflow does not run upstream discovery, update the successful production
checkpoint, flash a phone or publish a Release.

## Device comparison protocol

The user's latest instruction is to review the plan before deciding whether to
connect the phone. Device commands, reboots and tests wait for that decision.

1. Refresh actual runtime policies, ROM overrides, module state, battery/charging,
   thermal state, display and supported trace sources. Record every setting that
   a test changes and restore it in a `finally` cleanup.
2. Back up and verify the current boot/dtbo. Keep r3 as the permanent fallback.
   Build temporary images using the current working ramdisk/header and device
   trees. Temporary fastboot boot may require physical key recovery if it hangs.
3. Compare repeated, interleaved r3/candidate/r3 runs using identical native tools.
   Test each source change independently before combining accepted changes.
   Record per-run temperature and thermal throttling; do not compare a cold r3
   against a hot candidate or silently disable existing performance modules.
4. CPU: fixed steady work and periodic burst latency; GPU: Adreno offscreen
   throughput/submit latency plus visible frames. Offscreen samples are not game FPS.
5. Memory: bounded anonymous faults/pressure, swap integrity, reclaim counters,
   PSI and app switching. Abort pressure tests before OOM rather than forcing an
   application-kill scenario on a daily-use phone.
6. Touch: Android `input swipe` bypasses the physical Linux touch driver. A uinput
   gesture can cover generic Linux input but cannot prove physical IRQ latency.
   Include a short real-finger test and input/scheduler/frame traces.
7. Preserve thermal/LMH protections and frequency/voltage limits. Retest boot,
   Wi-Fi, Root, SUSFS, suspend/resume and relevant device functions.
8. USB-powered comparisons support matched latency/load results. Battery-life
   conclusions require unplugged, controlled trials. Keep raw process/module
   inventories and traces local; publish only scrubbed aggregate results.

## Status

- Four source candidates and their separate commits exist.
- First candidate host checks passed in Actions run `46927659477`.
- Full kernel build and artifact verification are in progress in that same run.
- No candidate has been booted, flashed or measured on the phone.
- No measured performance or battery improvement is claimed. Full goal completion
  still requires device comparisons and regression checks across all four areas.
