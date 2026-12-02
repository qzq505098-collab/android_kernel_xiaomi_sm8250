# r3 performance experiments

Fixed baseline: `d148c171f8a55ea25eda21daaf18c06b937691c4` / released upstream-r3.
Compiled r3 source: `04afcf2a86a680f058720287339f305a32108d6a`.
Baseline AnyKernel SHA256: `ef82196782d9dd6d7201ee445d3030c02202ab1ee10aaaf58822d7c54d1e2b21`.

Scope: CPU, GPU, memory and touch responsiveness with balanced power behavior.
Keep each change as an independently reviewable commit. Compare against r3 and
the preceding accepted change; retain source and measurements for rejected ideas.
Keep r3 and the production update workflow intact. Experimental kernels use only
temporary fastboot boot until there is verified benefit and functional regression
coverage. Do not publish experiments as a stable Release.

## Evidence required

- Record actual runtime policies, ROM overrides, module state, battery/charging,
  thermal state, display and supported trace sources before every comparison.
- Use identical measurement binaries, fixed work, repeated and interleaved tests.
- CPU: steady throughput plus periodic fixed-work latency; distinguish code cost,
  scheduler wakeup delay and frequency response.
- GPU: hardware-Adreno offscreen throughput and periodic submit/finish latency,
  plus visible UI frame evidence. Offscreen samples are not game FPS.
- Memory: fixed anonymous page-fault work, reclaim/pressure counters and app-switch
  latency. Synthetic bandwidth alone does not prove better memory-pressure behavior.
- Touch: verified generated gestures and frame/scheduler traces; measure the
  input-to-work path and burst lifecycle, not just a successful command exit.
- USB-powered sessions support matched performance comparisons, not battery-life
  claims. Battery/idle conclusions require unplugged, controlled trials.
- Preserve thermal/LMH protections and hardware frequency/voltage limits; retest
  Wi-Fi, Root, suspend/resume and relevant device functions after candidate boots.
- Restore temporary profiling settings and test-specific policy/module changes.

Initial status: tools and r3 runtime inventory are being established. No measured
performance improvement is claimed by this plan or the measurement-tool commit.
