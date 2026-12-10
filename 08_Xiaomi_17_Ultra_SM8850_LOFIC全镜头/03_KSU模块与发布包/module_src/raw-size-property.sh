#!/system/bin/sh
# Volatile resetprop only. Keep the existing three-line ownership format.
set -eu
umask 077
ROOT=/data/vendor/camera/x17-camera9
PROP=persist.vendor.camera.maxRAWSizes
STATE=$ROOT/raw-size-property-owned
TMP=
BOOT=$(cat /proc/sys/kernel/random/boot_id)
[ "$(id -u)" = 0 ] || exit 1
fail() { echo "$*" >&2; exit 1; }
exists() { [ -e "$1" ] || [ -L "$1" ]; }
valid_boot() {
    case "$1" in *[!0-9a-f-]*) return 1 ;; esac
    case "$1" in ????????-????-????-????-????????????) ;; *) return 1 ;; esac
    [ "$(printf '%s' "$1" | tr -d '-' | wc -c)" -eq 32 ]
}
valid_value() { case "$1" in *[!0-9]*) return 1 ;; esac; }
file_safe() {
    [ -f "$1" ] && [ ! -L "$1" ] &&
        [ "$(stat -c %u "$1")" = 0 ] && [ "$(stat -c %a "$1")" = 600 ]
}
read_current() {
    NOW=$(getprop "$PROP") || fail 'Cannot read RAW property'
    valid_value "$NOW" || fail 'Invalid or foreign RAW property value'
    TMP=$(mktemp "$ROOT/.raw-properties.XXXXXX") || fail 'Cannot prepare RAW property read'
    getprop > "$TMP" || fail 'Cannot inspect RAW property presence'
    match_status=0
    line=$(grep '^\[persist\.vendor\.camera\.maxRAWSizes\]:' "$TMP") || match_status=$?
    rm "$TMP"; TMP=
    NOW_PRESENT=0
    case "$match_status" in
        0)
            [ "$line" = "[$PROP]: [$NOW]" ] || fail 'Inconsistent RAW property read'
            NOW_PRESENT=1 ;;
        1) [ -z "$NOW" ] || fail 'Inconsistent RAW property presence' ;;
        *) fail 'Cannot select RAW property presence' ;;
    esac
}
load_receipt() {
    file_safe "$STATE" || fail 'Unsafe RAW receipt'
    PRESENT=$(sed -n '1p' "$STATE")
    OLD=$(sed -n '2p' "$STATE")
    SAVED_BOOT=$(sed -n '3p' "$STATE")
    case "$PRESENT" in
        0) [ -z "$OLD" ] || fail 'Absent RAW receipt has a value' ;;
        1) ;;
        *) fail 'Invalid RAW receipt presence' ;;
    esac
    valid_value "$OLD" && valid_boot "$SAVED_BOOT" || fail 'Invalid RAW receipt contents'
    receipt_matches || fail 'Noncanonical RAW receipt'
}
receipt_matches() {
    printf '%s\n%s\n%s\n' "$PRESENT" "$OLD" "$SAVED_BOOT" | cmp -s - "$STATE"
}
retire_receipt() {
    file_safe "$STATE" && receipt_matches || fail 'RAW receipt changed; retained'
    rm "$STATE" || fail 'Cannot retire verified RAW receipt'
}
old_matches() { [ "$NOW_PRESENT" = "$PRESENT" ] && [ "$NOW" = "$OLD" ]; }
restore_current() {
    read_current
    if ! old_matches; then
        [ "$NOW_PRESENT" = 1 ] && [ "$NOW" = 55 ] || fail 'Foreign RAW property; receipt retained'
        if [ "$PRESENT" = 1 ]; then
            resetprop -n "$PROP" "$OLD" || fail 'RAW restore failed; receipt retained'
        else
            resetprop --delete "$PROP" || fail 'RAW deletion failed; receipt retained'
        fi
        read_current
        old_matches || fail 'RAW exact restore verification failed; receipt retained'
    fi
    retire_receipt
}
[ "$#" = 1 ] || fail 'Expected apply or restore'
case "$1" in apply|restore) ;; *) fail 'Expected apply or restore' ;; esac
valid_boot "$BOOT" || fail 'Invalid current boot UUID'
trap '[ -z "$TMP" ] || rm -f "$TMP"' EXIT
trap 'exit 1' HUP INT TERM
if ! exists "$ROOT"; then
    [ "$1" = apply ] || exit 0
    mkdir "$ROOT"
fi
[ -d "$ROOT" ] && [ ! -L "$ROOT" ] && [ "$(stat -c %u "$ROOT")" = 0 ] || fail 'Unsafe RAW state directory'
case "$(stat -c %a "$ROOT")" in [0-7][0145][0145]) ;; *) fail 'Unsafe RAW state directory permissions' ;; esac
if exists "$STATE"; then
    load_receipt
    if [ "$SAVED_BOOT" != "$BOOT" ]; then
        archive=$STATE.previous-$SAVED_BOOT
        if ! exists "$archive"; then
            ln -T "$STATE" "$archive" || fail 'Cannot create RAW boot archive; receipt retained'
        fi
        file_safe "$archive" && cmp -s "$STATE" "$archive" || fail 'RAW boot archive differs; receipt retained'
        retire_receipt
    elif [ "$1" = restore ]; then
        restore_current
        exit 0
    else
        fail 'Same-boot RAW receipt exists; restore before apply'
    fi
fi
[ "$1" = apply ] || exit 0
read_current
PRESENT=$NOW_PRESENT OLD=$NOW SAVED_BOOT=$BOOT
TMP=$(mktemp "$ROOT/.raw-property.XXXXXX")
printf '%s\n%s\n%s\n' "$PRESENT" "$OLD" "$SAVED_BOOT" > "$TMP"
ln -T "$TMP" "$STATE" || fail 'Cannot commit RAW receipt'
rm "$TMP"; TMP=
if resetprop -n "$PROP" 55 && ( read_current; [ "$NOW_PRESENT" = 1 ] && [ "$NOW" = 55 ] ); then exit 0; fi
if ( restore_current ); then :; else echo 'RAW rollback incomplete; receipt retained' >&2; fi
fail 'RAW application failed; exact restore attempted'
