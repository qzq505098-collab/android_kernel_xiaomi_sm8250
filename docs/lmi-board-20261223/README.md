# lmi 4.19 tested board compatibility source

The default branch `android17-aptusitu` contains the materialized source of
the 2026-12-23 device-tested HyperOS OS4.0.2.0 XJKCNXM kernel. The firmware
ZIP remains the original tested build based on commit
`2a727acc72004a89bd7e1ab2b2dbecc2ba66d64a` with a dirty suffix. The
materialized source snapshot is `d1fc8f3ca9c2b39ccbe51063d60b6cad82e49f84`.
It includes the actual local kernel changes, FinaSU kernel and UAPI files,
shipping config, and generated compilation header.

## Build

From a fresh Linux checkout of this branch, with the pinned toolchain and
dependencies in `.github/workflows/lmi-miui.yml`:

    bash build_lmi_miui_inline.sh lmi

The script builds the materialized tree, without cloning FinaSU or applying
the already-applied patches a second time. It uses the shipped config
unchanged and the original FinaSU version inputs. If the rebuilt DTB/DTBO
differs from the tested board package, packaging stops instead of shipping
an incompatible image. CI-generated archives are marked **CI_UNVERIFIED**;
they are never automatically published as tested releases. A new build can
have a different Git suffix and timestamp.

The legacy AOSP workflow is manual and pinned to the preceding patch-based
source commit, not the integrated MIUI branch. Legacy scripts and patch
files remain in history for reference.

## Provenance

FinaSU: LyraVoid/FinaSU `19ab34b16668c09dc62a544b1d6f500712c61807`,
v2.1.1, 3448 Git revisions, exact local patch in `finasu-applied.patch`.
SUSFS upstream: `6f9968f20f0afa11a21f40ed159262c3b3881c73`.
See `source-provenance.json` for original source hashes and shipping
binary hashes. Vendored sources exclude unrelated app/build outputs.
Physical peripheral validation remains limited to the published release notes.
