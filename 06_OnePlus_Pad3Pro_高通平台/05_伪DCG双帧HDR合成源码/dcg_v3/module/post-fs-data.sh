#!/system/bin/sh
MODDIR=${0%/*}
# Boot starts without a native success report. Runtime config is rebuilt from
# persisted data and passed through the same strict controller validation.
rm -f /data/vendor/camera/dcg/capture_evidence /data/vendor/camera/dcg/last_error.json /data/vendor/camera/dcg/last_success.json /data/vendor/camera/dcg/status.json /data/vendor/camera/dcg/config
if [ -f /data/adb/dcg/config ]; then cfg=/data/adb/dcg/config; else cfg=$MODDIR/config.default; fi
args=$(awk -F= '
 NF!=2 {bad=1}
 $1=="enabled" {e=$2;ne++;next}
 $1=="ratio" {r=$2;nr++;next}
 $1=="iso_low" {l=$2;nl++;next}
 $1=="iso_high" {h=$2;nh++;next}
 $1=="exposure_mode" {m=$2;nm++;next}
 $1=="exposure_high_ns" {t=$2;nt++;next}
 {bad=1}
 END {if(bad||ne!=1||nr!=1||nl!=1||nh!=1||!((nm==0&&nt==0)||(nm==1&&nt==1)))exit 1;if(nm==0){m="ratio";t="20833333";}printf "%s %s %s %s %s %s",e,r,l,h,m,t}' "$cfg") || exit 1
set -f
set -- $args
[ "$#" -eq 6 ] || exit 1
sh "$MODDIR/control.sh" set "$@" >/dev/null || { log -t DCG_CONTROL 'Configuration restore failed; enhancement must remain disabled'; exit 1; }
