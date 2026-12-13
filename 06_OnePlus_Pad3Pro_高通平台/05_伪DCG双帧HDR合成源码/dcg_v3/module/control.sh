#!/system/bin/sh
# Config is parsed as data, never executed. DCG_ROOT is a host-test prefix.
set -f
umask 077
MODDIR=${0%/*}
ROOT=${DCG_ROOT:-}
RUNTIME=$ROOT/data/vendor/camera/dcg
PERSIST=$ROOT/data/adb/dcg
fail() { printf '%s\n' "$*" >&2; exit 1; }
valid() {
 case "$1" in ''|*[!0-9]*|0[0-9]*) return 1;; esac
 [ "${#1}" -le 4 ] && [ "$1" -ge "$2" ] && [ "$1" -le "$3" ]
}
valid_ratio() {
 case "$1" in ''|*[!0-9.]*) return 1;; esac
 [ "${#1}" -le 10 ] || return 1
 awk -v value="$1" 'BEGIN {
  if(value !~ /^(0|[1-9][0-9]*)(\.[0-9]+)?$/) exit 1;
  split(value,parts,"."); if(length(parts[2])>6) exit 1;
  if(value+0<0.1 || value+0>10) exit 1;
 }' </dev/null
}
valid_mode() { case "$1" in ratio|manual|max) return 0;; *) return 1;; esac; }
valid_ns() {
 case "$1" in ''|*[!0-9]*|0*) return 1;; esac
 [ "${#1}" -le 10 ] && [ "$1" -le 1000000000 ]
}
validate() {
 valid "$1" 0 1 && valid_ratio "$2" && { [ "$3" = 0 ] || valid "$3" 100 1600; } && valid "$4" 100 1600 && valid_mode "$5" && valid_ns "$6"
}
read_config() {
 # Exact legacy four-key or new six-key protocol; never execute configuration.
 parsed=$(awk -F= '
 NF!=2 {bad=1}
 $1=="enabled" {e=$2; ne++; next}
 $1=="ratio" {r=$2; nr++; next}
 $1=="iso_low" {l=$2; nl++; next}
 $1=="iso_high" {h=$2; nh++; next}
 $1=="exposure_mode" {m=$2; nm++; next}
 $1=="exposure_high_ns" {t=$2; nt++; next}
 {bad=1}
 END {if(bad || ne!=1 || nr!=1 || nl!=1 || nh!=1 || !((nm==0&&nt==0)||(nm==1&&nt==1))) exit 1; if(nm==0){m="ratio";t="20833333";} printf "%s %s %s %s %s %s",e,r,l,h,m,t}' "$1") || return 1
 set -- $parsed
 [ "$#" -eq 6 ] && validate "$@" || return 1
 enabled=$1 ratio=$2 iso_low=$3 iso_high=$4 exposure_mode=$5 exposure_high_ns=$6
}
load() {
 if [ -f "$RUNTIME/config" ]; then source_file=$RUNTIME/config
 elif [ -f "$PERSIST/config" ]; then source_file=$PERSIST/config
 else source_file=$MODDIR/config.default; fi
 read_config "$source_file" || fail '配置无效；未执行配置内容。'
}
status() {
 load
 # Snapshot reports first. At60 source fps a report can advance while shell
 # helpers run; sampling uptime first incorrectly classifies it as future data.
 native_report=null; success_report=null; error_report=null
 if [ -f "$RUNTIME/status.json" ]; then native_report=$(cat "$RUNTIME/status.json") || exit 1; fi
 if [ -f "$RUNTIME/last_success.json" ]; then success_report=$(cat "$RUNTIME/last_success.json") || exit 1; fi
 if [ -f "$RUNTIME/last_error.json" ]; then error_report=$(cat "$RUNTIME/last_error.json") || exit 1; fi
 # /proc/uptime has10ms precision; use the sample interval's upper bound.
 boot=$(awk '{printf "%.0f",($1+0.01)*1000}' /proc/uptime) || fail '无法读取启动时间'
 printf '{"schema":1,"config":{"enabled":%s,"ratio":%s,"iso_low":%s,"iso_high":%s,"exposure_mode":"%s","exposure_high_ns":%s},"boottime_ms":%s,"native":%s,"last_success":%s,"last_error":%s' "$enabled" "$ratio" "$iso_low" "$iso_high" "$exposure_mode" "$exposure_high_ns" "$boot" "$native_report" "$success_report" "$error_report"
 if [ -f "$MODDIR/skip_mount" ]; then printf ',"hal_mount_enabled":false}\n'; else printf ',"hal_mount_enabled":true}\n'; fi
}
write_config() { printf 'enabled=%s\nratio=%s\niso_low=%s\niso_high=%s\nexposure_mode=%s\nexposure_high_ns=%s\n' "$1" "$2" "$3" "$4" "$5" "$6"; }
lock_config() {
 mkdir -p "$PERSIST" "$RUNTIME" || fail '无法创建配置目录'
 mkdir "$PERSIST/.lock" 2>/dev/null || fail '配置正在写入，请重试'
 cleanup() { rm -f "$PERSIST/config.tmp.$$" "$RUNTIME/config.tmp.$$"; rmdir "$PERSIST/.lock" 2>/dev/null; }
 trap cleanup EXIT
 trap 'exit 1' HUP INT TERM
}
store_config() {
 write_config "$@" > "$PERSIST/config.tmp.$$" || fail '无法写入持久配置'
 write_config "$@" > "$RUNTIME/config.tmp.$$" || fail '无法写入运行配置'
 chmod 600 "$PERSIST/config.tmp.$$" || fail '持久配置权限失败'
 chmod 640 "$RUNTIME/config.tmp.$$" || fail '运行配置权限失败'
 if [ -z "$ROOT" ]; then
  chown 1047:1006 "$RUNTIME" && chmod 750 "$RUNTIME" && chown 0:1006 "$RUNTIME/config.tmp.$$" && chcon u:object_r:vendor_camera_data_file:s0 "$RUNTIME" "$RUNTIME/config.tmp.$$" || fail '相机配置权限或 SELinux 标签失败'
 fi
 mv -f "$PERSIST/config.tmp.$$" "$PERSIST/config" || fail '持久配置替换失败'
 mv -f "$RUNTIME/config.tmp.$$" "$RUNTIME/config" || fail '运行配置替换失败'
 read_config "$PERSIST/config" && [ "$enabled $ratio $iso_low $iso_high $exposure_mode $exposure_high_ns" = "$*" ] || fail '持久配置回读不一致'
 read_config "$RUNTIME/config" && [ "$enabled $ratio $iso_low $iso_high $exposure_mode $exposure_high_ns" = "$*" ] || fail '运行配置回读不一致'
 status
}
case "$1" in
 status) [ "$#" -eq 1 ] || fail 'status 不接受参数'; status;;
 set)
 [ "$#" -eq 5 ] || [ "$#" -eq 7 ] || fail '用法: set enabled ratio iso_low iso_high [mode ns]'
 shift
 [ "$#" -ne 4 ] || set -- "$@" ratio 20833333
 validate "$@" || fail '参数超出范围或格式不规范'
 lock_config
 store_config "$@";;
 ratio)
 [ "$#" -eq 2 ] || fail '用法: ratio actual_positive_ratio'
 valid_ratio "$2" || fail '曝光比必须是 0.1–10，最多六位小数'
 next_ratio=$2
 lock_config
 # Read after taking the same lock as full updates; retain the latest ISO/enable values.
 load
 store_config "$enabled" "$next_ratio" "$iso_low" "$iso_high" "$exposure_mode" "$exposure_high_ns";;
 mode)
 [ "$#" -eq 2 ] || [ "$#" -eq 3 ] || fail '用法: mode ratio|manual|max [ns]'
 valid_mode "$2" || fail '无效曝光模式'
 next_mode=$2; next_ns=${3:-}
 [ "$#" -eq 2 ] || valid_ns "$3" || fail '第二路曝光必须是1–1000000000整数纳秒'
 lock_config
 load
 store_config "$enabled" "$ratio" "$iso_low" "$iso_high" "$next_mode" "${next_ns:-$exposure_high_ns}";;
 *) fail '用法: control.sh status | set enabled ratio iso_low iso_high [mode ns] | ratio actual_positive_ratio | mode ratio|manual|max [ns]';;
esac
