#!/bin/sh

lmi_classify_rom() {
  case "$1" in
    missi*|qssi*|miproduct_*) printf '%s\n' miui; return 0 ;;
  esac
  shift
  for version in "$@"; do
    case "$version" in
      ''|0|false|unknown|null) ;;
      *) printf '%s\n' miui; return 0 ;;
    esac
  done
  return 1
}

lmi_detect_rom() {
  local files file readable flavor miui_name miui_code hyperos_name hyperos_code hyperos_version value
  files=${LMI_ROM_PROP_FILES:-'/system/build.prop /system/system/build.prop /system_root/system/build.prop /product/build.prop /product/etc/build.prop /system/product/etc/build.prop /system_root/system/product/etc/build.prop'}
  readable=0
  flavor=
  miui_name=
  miui_code=
  hyperos_name=
  hyperos_code=
  hyperos_version=
  for file in $files; do
    [ -r "$file" ] || continue
    readable=1
    [ -n "$flavor" ] || flavor=$(file_getprop "$file" ro.build.flavor)
    [ -n "$miui_name" ] || miui_name=$(file_getprop "$file" ro.miui.ui.version.name)
    [ -n "$miui_code" ] || miui_code=$(file_getprop "$file" ro.miui.ui.version.code)
    [ -n "$hyperos_name" ] || hyperos_name=$(file_getprop "$file" ro.mi.os.version.name)
    [ -n "$hyperos_code" ] || hyperos_code=$(file_getprop "$file" ro.mi.os.version.code)
    [ -n "$hyperos_version" ] || hyperos_version=$(file_getprop "$file" ro.mi.os.version.incremental)
  done
  # A mounted AOSP system takes precedence over recovery/vendor properties.
  if [ "$readable" = 0 ]; then
    flavor=$(getprop ro.build.flavor)
    miui_name=$(getprop ro.miui.ui.version.name)
    miui_code=$(getprop ro.miui.ui.version.code)
    hyperos_name=$(getprop ro.mi.os.version.name)
    hyperos_code=$(getprop ro.mi.os.version.code)
    hyperos_version=$(getprop ro.mi.os.version.incremental)
  fi
  lmi_classify_rom "$flavor" "$miui_name" "$miui_code" "$hyperos_name" "$hyperos_code" "$hyperos_version"
}
