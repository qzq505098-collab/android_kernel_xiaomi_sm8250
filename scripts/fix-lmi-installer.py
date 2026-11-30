from pathlib import Path
import re
import sys

DEVICE_CHECK = """do_devicecheck() {
  [ "$(file_getprop anykernel.sh do.devicecheck)" == 1 ] || return 1;
  local property value allowed supported detected;
  ui_print "Checking device...";
  supported=$(sed -n 's/^device[.]name[0-9][0-9]*=//p' anykernel.sh);
  for property in ro.product.device ro.build.product ro.product.vendor.device \\
      ro.vendor.product.device ro.product.odm.device ro.product.bootimage.device; do
    value=;
    if [ -x "$AKHOME/tools/getprop" ]; then
      value=$("$AKHOME/tools/getprop" "$property" 2>/dev/null);
    elif [ -x /system/bin/getprop ]; then
      value=$(/system/bin/getprop "$property" 2>/dev/null);
    fi;
    [ -n "$value" ] || value=$(getprop "$property" 2>/dev/null);
    [ -n "$value" ] || continue;
    for allowed in $supported; do
      if [ "$value" = "$allowed" ]; then
        ui_print "Device matched: $value ($property)";
        return 0;
      fi;
    done;
    detected="$detected $property=$value";
  done;
  abort " " "Unsupported device. Aborting..." "Detected device properties:$detected";
}
"""

RECOVERY_ENVIRONMENT = r"""setup_env() {
  $BOOTMODE && return 1;
  OLD_LD_PATH=$LD_LIBRARY_PATH;
  OLD_LD_PRE=$LD_PRELOAD;
  OLD_LD_CFG=$LD_CONFIG_FILE;
  PATH="$OLD_PATH" getprop > "$AKHOME/recovery.properties" 2>/dev/null;
  [ -f "$AKHOME/tools/getprop.sh" ] || abort "Recovery property helper missing";
  printf '#!%s/tools/busybox sh\nexec "%s/tools/busybox" sh "%s/tools/getprop.sh" "$@"\n' "$AKHOME" "$AKHOME" "$AKHOME" > "$AKHOME/tools/getprop";
  chmod 755 "$AKHOME/tools/getprop";
  hash -r;
  mount -o bind /dev/urandom /dev/random;
  if [ -L /etc ]; then
    setup_mountpoint /etc;
    cp -af /etc_link/* /etc;
    sed -i 's; / ; /system_root ;' /etc/fstab;
  fi;
  umount_all;
  mount_all;
}
"""

RECOVERY_GETPROP = r"""AKHOME="${0%/tools/getprop.sh}";
if [ -z "$1" ]; then
  "$AKHOME/tools/busybox" cat "$AKHOME/recovery.properties";
  exit 0;
fi;
value=$("$AKHOME/tools/busybox" awk -v key="$1" '
  BEGIN { prefix = "[" key "]: [" }
  index($0, prefix) == 1 {
    value = substr($0, length(prefix) + 1);
    sub(/\]$/, "", value);
    print value;
    exit;
  }
' "$AKHOME/recovery.properties");
if [ -n "$value" ]; then
  printf '%s\n' "$value";
  exit 0;
fi;
for directory in / /system_root/system /system_root /system /vendor /product /product/etc /system_ext/etc /odm/etc; do
  for name in default.prop build.prop; do
    [ -f "$directory/$name" ] || continue;
    value=$("$AKHOME/tools/busybox" awk -v key="$1" '
      index($0, key "=") == 1 {
        print substr($0, length(key) + 2);
        exit;
      }
    ' "$directory/$name");
    if [ -n "$value" ]; then
      printf '%s\n' "$value";
      exit 0;
    fi;
  done;
done;
printf '%s\n' "$2";
"""

def update_recovery_environment(contents: bytes) -> bytes:
    source = contents.decode("utf-8")
    pattern = re.compile(r"(?ms)^setup_env\(\) \{\n.*?^\}\n")
    match = pattern.search(source)
    if match is None or source.count("\n    mount_apex;\n") != 1:
        raise ValueError("Unexpected recovery environment setup")
    source = source[:match.start()] + RECOVERY_ENVIRONMENT + source[match.end():]
    source = source.replace(
        "\n    mount_apex;\n",
        "\n    # Use recovery properties with the bundled static tools.\n",
        1,
    )
    return source.encode()

def update_installer(contents: bytes) -> bytes:
    previous = contents.decode("utf-8")
    pattern = re.compile(r"(?ms)^do_devicecheck\(\) \{\n.*?^\}\n(?=\s*do_versioncheck\(\))")
    match = pattern.search(previous)
    if match is None or "Unsupported device. Aborting..." not in match[0]:
        raise ValueError("Expected installer device check not found")
    return (previous[:match.start()] + DEVICE_CHECK + previous[match.end():]).encode()

def update_properties(contents: bytes) -> bytes:
    if contents.count(b"\ndevice.name1=lmi\n") != 1 or re.search(rb"(?m)^device\.name[2-9]\d*=", contents):
        raise ValueError("Unexpected existing device list")
    if b"\ndo.devicecheck=1\n" not in contents:
        raise ValueError("Expected device check to be enabled")
    return contents.replace(b"\ndevice.name1=lmi\n", b"\ndevice.name1=lmi\ndevice.name2=lmipro\n", 1)

def update_rom_detection(contents: bytes) -> bytes:
    old = b'userflavor="$(file_getprop /system/build.prop "ro.build.flavor")";'
    new = b"""userflavor="$(file_getprop /system/build.prop "ro.build.flavor" 2>/dev/null)";
[ -n "$userflavor" ] || userflavor="$(file_getprop /system/system/build.prop "ro.build.flavor" 2>/dev/null)";
[ -n "$userflavor" ] || userflavor="$(file_getprop /system_root/system/build.prop "ro.build.flavor" 2>/dev/null)";
[ -n "$userflavor" ] || userflavor="$(getprop ro.build.flavor 2>/dev/null)";"""
    if contents.count(old) != 1 or contents.count(b"missi*|qssi*)") != 1:
        raise ValueError("Unexpected existing ROM detection")
    return contents.replace(old, new, 1).replace(b"missi*|qssi*)", b"missi*|qssi*|miproduct_*)", 1)


target = Path(sys.argv[1])
installer = target / "META-INF/com/google/android/update-binary"
properties = target / "anykernel.sh"
updated_installer = update_recovery_environment(update_installer(installer.read_bytes()))
updated_properties = update_rom_detection(update_properties(properties.read_bytes()))
installer.write_bytes(updated_installer)
properties.write_bytes(updated_properties)
(target / "tools/getprop.sh").write_bytes(RECOVERY_GETPROP.encode("utf-8"))
