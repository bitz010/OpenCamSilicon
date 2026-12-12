#!/system/bin/sh
MODDIR="${0%/*}"
if "$MODDIR/bin/pandora_dcgctl" get 2>/dev/null | grep -q '"mounted":true'; then
    sh "$MODDIR/dcg16.sh" off
else
    sh "$MODDIR/dcg16.sh" on
fi
