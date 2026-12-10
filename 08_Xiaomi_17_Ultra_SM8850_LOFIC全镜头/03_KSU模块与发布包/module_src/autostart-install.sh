#!/system/bin/sh
# Every successful flash explicitly re-enables boot startup in the staged module.
# Do not read/copy the active module's historical OFF or mutate the active module.
set -eu
[ "$#" = 0 ] || exit 2
MODDIR=${0%/*}
for marker in autostart.off autostart.off.new; do
    [ ! -d "$MODDIR/$marker" ] || { echo 'Staged boot marker is a directory' >&2; exit 1; }
    rm -f "$MODDIR/$marker"
done
echo 'AUTOSTART=on (this flash enables startup after reboot)'
