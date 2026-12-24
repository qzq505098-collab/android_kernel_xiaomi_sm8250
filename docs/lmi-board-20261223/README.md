# lmi 4.19 tested board compatibility source snapshot

This branch is a materialized source snapshot of the 2026-12-23 device-tested
HyperOS OS4.0.2.0 XJKCNXM kernel. The shipped kernel reports base commit
2a727acc72004a89bd7e1ab2b2dbecc2ba66d64a with a dirty suffix; this snapshot
records the exact local source modifications, including the FinaSU kernel
and UAPI files used by that build. The regular android17-aptusitu branch
continues to use its existing patch-application workflow.

The release ZIP is the original hash-verified build, not a rebuild from this
new snapshot commit. The shipping config and generated build header are
included here. FinaSU source provenance: LyraVoid/FinaSU 19ab34b16668c09dc62a544b1d6f500712c61807,
v2.1.1, with the exact local patch in finasu-applied.patch. SUSFS upstream
revision: 6f9968f20f0afa11a21f40ed159262c3b3881c73.

The FinaSU kernel build derives its version from a separate upstream Git
checkout. For a reproduction, use a separate clone pinned to that revision
and apply finasu-applied.patch, keeping its Git history. The vendored source
files here are the exact build sources and exclude unrelated app/build
output. Do not run the patch-application workflow over the already
materialized snapshot. Rebuilds may have a different Git suffix or timestamp.
Use the provided config with the same upstream toolchain and the recorded
build inputs. Full physical peripheral validation was not performed.
