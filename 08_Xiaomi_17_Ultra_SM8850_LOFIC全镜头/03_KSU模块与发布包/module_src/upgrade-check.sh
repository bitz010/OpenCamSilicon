#!/system/bin/sh
# Staged installation validates only the incoming module, not the running OS.
# No system version/fingerprint/SELinux state, camera-library identity or old
# module runtime state is queried here. Installation does not activate payloads.
set -eu
case "$#:${1:-}" in
    0:) ;;
    1:--bundle) ;;
    *) echo 'Usage: upgrade-check.sh [--bundle]' >&2; exit 1 ;;
esac
[ "$(id -u)" = 0 ] || { echo 'Root required' >&2; exit 1; }
MODDIR=${0%/*}
(
    cd "$MODDIR" &&
    { [ "$#" = 0 ] || sha256sum -c bundle.sha256; } &&
    sha256sum -c installation.sha256 &&
    sha256sum -c payload.sha256
) || {
    echo 'X17_INSTALL_REFUSED: module bundle hash failure' >&2
    exit 1
}
echo 'X17_V85_UPGRADE: release any live v84 mounts with the old module stock command before replacing the active module.'
echo 'X17_UPGRADE_STAGE_VERIFIED: incoming bundle verified; no system-version or active-camera checks. Staged only.'
