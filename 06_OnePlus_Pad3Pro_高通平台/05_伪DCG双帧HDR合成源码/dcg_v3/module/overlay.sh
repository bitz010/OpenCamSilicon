#!/system/bin/sh
set -f
umask 077
MODDIR=${0%/*}
PACKAGE=com.dcg.control
fail() { echo "$*" >&2; exit 1; }
[ "$#" -le 1 ] || fail '参数无效'
case "${1:-}" in ""|background) ;; *) fail '参数无效';; esac
background=0; [ "${1:-}" = background ] && background=1
expected=$(cat "$MODDIR/overlay.apk.sha256") || exit 1
actual=$(sha256sum "$MODDIR/overlay.apk" | cut -d ' ' -f 1)
[ "$actual" = "$expected" ] || fail '悬浮窗安装包校验失败'
installed=$(pm path "$PACKAGE" 2>/dev/null | sed -n 's/^package://p' | head -n 1)
if [ -z "$installed" ] || [ "$(sha256sum "$installed" 2>/dev/null | cut -d ' ' -f 1)" != "$expected" ]; then
 [ "$background" -eq 0 ] || exit 0
 pm install -r "$MODDIR/overlay.apk" >/dev/null || fail '悬浮窗应用安装失败'
fi
installed=$(pm path "$PACKAGE" | sed -n 's/^package://p' | head -n 1)
[ "$(sha256sum "$installed" | cut -d ' ' -f 1)" = "$expected" ] || fail '已安装悬浮窗校验不一致'
companion_uid=$(cmd package list packages -U "$PACKAGE" | awk '$1=="package:com.dcg.control" {sub(/^uid:/,"",$2); print $2}')
case "$companion_uid" in ''|*[!0-9]*) fail '无法确定悬浮窗 UID';; esac
[ "$companion_uid" -ge 10000 ] && [ "$companion_uid" -le 2000000 ] || fail '悬浮窗 UID 无效'
APPFILES=/data/user/0/com.dcg.control/files
# The normal Android app creates its private credential under its own UID.
# Root never writes/chowns/chmods any app-owned directory or token path.
if [ "$background" -eq 0 ]; then
 am start -W -n com.dcg.control/.ControlActivity --ez prepare_only true >/dev/null || fail '无法初始化悬浮控制应用'
fi
[ -f "$APPFILES/control.token" ] || exit 0
chmod 755 "$MODDIR/bin/dcg-control-broker" || exit 1
"$MODDIR/bin/dcg-control-broker" "$companion_uid" /data/adb/modules/simulated_dcg_hal/control.sh </dev/null >/data/adb/dcg/overlay-broker.log 2>&1 &
[ "$background" -eq 0 ] || exit 0
appops set "$PACKAGE" SYSTEM_ALERT_WINDOW allow || fail '无法授权悬浮显示'
am start -n com.dcg.control/.ControlActivity --ez start_overlay true
