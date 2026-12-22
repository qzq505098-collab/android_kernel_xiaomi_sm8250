#!/usr/bin/env python3
"""Build the lmi recovery installer without replacing the working device trees."""
import hashlib
import json
import struct
import sys
from pathlib import Path

def sha(data):
    return hashlib.sha256(data).hexdigest()

def fdt_records(data):
    pos = 0
    result = []
    while pos < len(data):
        if len(data) - pos < 40:
            raise ValueError("truncated DTB header")
        magic, size = struct.unpack_from(">II", data, pos)
        if magic != 0xd00dfeed or size < 40 or pos + size > len(data):
            raise ValueError("invalid DTB record")
        result.append(sha(data[pos:pos + size]))
        pos += size
    return result

def dtbo_count(data):
    if len(data) < 32:
        raise ValueError("truncated DTBO")
    magic, total, hs, es, count, offset, page, version = struct.unpack_from(">8I", data)
    if magic != 0xd7b7ab1e or total > len(data) or hs < 32 or es < 32 or offset + count * es > total:
        raise ValueError("invalid DTBO table")
    for i in range(count):
        length, start = struct.unpack_from(">II", data, offset + i * es)
        if length < 40 or start < offset + count * es or start + length > total:
            raise ValueError("invalid DTBO entry")
        if struct.unpack_from(">I", data, start)[0] != 0xd00dfeed:
            raise ValueError("invalid overlay magic")
    return count

def build(stage, image, dtb, dtbo, config, profile_path):
    profile = json.loads(profile_path.read_text())
    cfg = dict(line.split("=", 1) for line in config.read_text().splitlines() if line.startswith("CONFIG_") and "=" in line)
    missing = [key for key in profile["kernel_config_required"] if cfg.get("CONFIG_" + key) != "y"]
    if missing:
        raise ValueError("required lmi board drivers not built-in: " + ", ".join(missing))
    hashes = fdt_records(dtb.read_bytes())
    if sorted(hashes) != sorted(profile["working_dtb_order"]):
        raise ValueError("built base DTBs differ from the known-working device profile")
    overlays = dtbo_count(dtbo.read_bytes())
    kernel = image.read_bytes()
    if len(kernel) < 64 or kernel[56:60] != b"ARMd":
        raise ValueError("not an arm64 Linux Image")
    current = (stage / "anykernel.sh").read_text()
    if "flash_generic dtbo;" not in current or "device.name1=lmi" not in current:
        raise ValueError("unexpected original AK3 layout")
    t = (profile_path.parent / "lmi-bootonly-anykernel.sh.in").read_text()
    for key, value in {"@BOOT_SHA256@": profile["required_boot_sha256"], "@DTBO_SHA256@": profile["required_dtbo_sha256"], "@DTB_SHA256@": profile["preserved_dtb_sha256"], "@KERNEL_SHA256@": sha(kernel)}.items():
        if t.count(key) != 1 or len(value) != 64:
            raise ValueError("invalid profile/template")
        t = t.replace(key, value)
    core_path = stage / "tools" / "ak3-core.sh"
    core = core_path.read_text()
    needle = "  blockdev --setrw $BLOCK 2>/dev/null;"
    if core.count(needle) != 1:
        raise ValueError("unexpected AK3 write path")
    core = core.replace(needle, '  lmi_verify_repack "$AKHOME/boot-new.img" || abort "Repacked kernel, DTB or ramdisk verification failed; no flash";\n' + needle)
    updater = stage / "META-INF" / "com" / "google" / "android" / "update-binary"
    code = updater.read_text()
    start = code.index("  for mount in /cache /data /metadata /persist; do")
    end = code.index("  setup_mountpoint $ANDROID_ROOT;", start)
    code = code[:start] + "  # Boot-only package: no cache/data/metadata/persist mounts needed.\n" + code[end:]
    dest = stage / "kernels" / "miui"
    dest.mkdir(parents=True, exist_ok=True)
    for relative in ["dtb", "dtbo.img"]:
        if (dest / relative).exists() or (stage / relative).exists():
            raise ValueError("unexpected preexisting device-tree payload")
    if any(x.name in ("dtb", "dtbo.img") for x in (stage / "kernels").rglob("*") if x.is_file()):
        raise ValueError("unexpected device-tree payload")
    (dest / "Image").write_bytes(kernel)
    (stage / "anykernel.sh").write_text(t, newline="\n")
    core_path.write_text(core, newline="\n")
    updater.write_text(code, newline="\n")
    return {"kernel_sha256": sha(kernel), "built_dtb_order": hashes, "working_dtb_order": profile["working_dtb_order"], "built_dtbo_count": overlays, "working_dtbo_count": profile["working_dtbo_count"], "working_dtbo_index": profile["observed_working_dtbo_index"], "package_policy": "boot-only; preserve existing DTB/DTBO", "required_board_drivers": profile["kernel_config_required"]}

if __name__ == "__main__":
    if len(sys.argv) != 7:
        raise SystemExit("usage: lmi-bootonly-package.py AK3 IMAGE DTB DTBO CONFIG PROFILE")
    print(json.dumps(build(*(Path(x) for x in sys.argv[1:])), indent=2))
