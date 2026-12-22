This revision fixes the ten issues reported in the 2026-12-22 lmi review.

1. Input callbacks atomically mark the hook stopped and queue a statically initialized worker. The worker changes the static key outside the input spinlock. Module exit cancels pending work.
2. SUSFS feature-query allocation failure writes an error through the user payload and returns without accessing the failed allocation. Successful feature lists receive an explicit terminator.
3. Pagemap fills one zero entry per marked virtual page through the page-walk callbacks. It preserves offsets, buffer limits, mixed mappings, holes, transparent huge pages and hugetlb paths.
4. The alternate AVC logging branch releases the successfully allocated context string.
5. Reboot dispatch accepts the existing SUS_PATH UID filter command, and package observer refreshes its package-to-UID rules through the existing deferred callback. The fallback path uses the same refresh helper.
6. The logging-disabled branch defines both rate-limited logging macros.
7. Preinit uses -1 for no swap and accepts every nonnegative descriptor, including fd 0. Filename ownership and the guarded retry path remain in the 4.19 exec wrapper.
8. The sdcard monitor retries for up to five minutes, polls for an already-existing Android directory, serializes cleanup, balances fsnotify references and ends early-boot state after failure. Cleanup remains outside fsnotify's SRCU callback.
9. Exec observation and adb root handling continue when sucompat is disabled. Su redirection still checks the feature switch and the existing authorization policy.
10. The AK3 helper recognizes MIUI and HyperOS properties as well as known build flavors. Readable installed-system properties take precedence over recovery properties. An unidentified system is rejected.

The shipping profile keeps KSU_LEGACY_419=y and KSU_HOOK_SUSFS_INLINE=y. Tracepoint is disabled in the shipped image. The unrelated optional PRIORITY_UID_FILTER feature remains disabled because this port does not carry its priority/ioprio syscall integration. SUS_PATH UID filtering is a separate interface and is connected in this revision.

The script retains the MIUI settings supported by this upstream tree, checks the final lmi configuration, and compares it with the configuration embedded in Image. It removes obsolete configuration requests without Kconfig definitions and panel replacements without matching source properties. The J11 panel remains at the upstream 60 Hz setting, with the upstream MIUI physical-dimension adjustments.

The build runs host regression tests extracted from the patched C functions, shell ROM detection fixtures, partial kernel compilation for three alternate configurations, the shipping Inline build, compiled entry-point checks, control-interface reference checks and archive integrity checks. The alternate profiles cover disabled logging, disabled optional SUSFS features and Legacy Tracepoint without SUSFS. They are compilation checks and do not establish runtime support for alternate backends.

The host regressions use mocked kernel APIs. Actual boot, manager operation, su authorization, module startup and SUSFS behavior still require device testing. No phone is flashed by this workflow.
