#!/system/bin/sh
# Fixed volatile AUX property ownership. Caller serializes daemon/stock lifecycle.
# v2: five newline-terminated lines: v2, present(0/1), old, applied, boot UUID.
# Never use the persistent property store, source receipts, or clear unknown state.
set -eu
umask 077
ROOT=/data/vendor/camera/x17-camera9
PROP=camera.aux.packagelist
STATE=$ROOT/aux-property-owned
TMP=
fail() { echo "$*" >&2; exit 1; }
[ "$(id -u)" = 0 ] || fail 'Root required'
case "${1:-}" in
    apply) [ "$#" = 2 ] || fail 'Expected apply VALUE'; COMMAND=apply; REQUESTED=$2 ;;
    restore|archive-old-boot) [ "$#" = 1 ] || fail 'Expected one fixed command'; COMMAND=$1 ;;
    *) fail 'Expected apply VALUE, restore or archive-old-boot' ;;
esac
valid_value() {
    case "$1" in *[!a-zA-Z0-9_.,]*|,*|*,|*,,*) return 1 ;; esac
}
valid_boot() {
    [ "${#1}" = 36 ] || return 1
    case "$1" in *[!0-9a-f-]*) return 1 ;; esac
    case "$1" in ????????-????-????-????-????????????) ;; *) return 1 ;; esac
    HEX=$(printf '%s' "$1" | tr -d '-')
    [ "${#HEX}" = 32 ]
}
if [ "$COMMAND" = apply ]; then
    valid_value "$REQUESTED" || fail 'Invalid AUX package CSV'
    [ "$(printf '%s' "$REQUESTED" | wc -c)" -le 91 ] || fail 'AUX package CSV exceeds 91 bytes'
fi
BOOT=$(cat /proc/sys/kernel/random/boot_id) || fail 'Cannot read boot UUID'
valid_boot "$BOOT" || fail 'Invalid current boot UUID'
root_safe() {
    [ -d "$ROOT" ] && [ ! -L "$ROOT" ] || fail 'Unsafe AUX state directory'
    [ "$(stat -c %u "$ROOT")" = 0 ] || fail 'AUX state directory must be root owned'
    # Existing daemon ROOT is 755; forbid group/other write and special mode bits.
    case "$(stat -c %a "$ROOT")" in [0-7][0145][0145]) ;; *) fail 'Unsafe AUX state directory permissions' ;; esac
}
file_safe() {
    [ -f "$1" ] && [ ! -L "$1" ] || fail 'Unsafe AUX receipt/archive'
    [ "$(stat -c %u "$1")" = 0 ] && [ "$(stat -c %a "$1")" = 600 ] || fail 'AUX receipt/archive must be root owned mode 600'
}
exists() { [ -e "$1" ] || [ -L "$1" ]; }
cleanup() { [ -z "$TMP" ] || rm -f "$TMP"; }
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
if exists "$ROOT"; then root_safe; elif [ "$COMMAND" != apply ]; then exit 0; fi
load_receipt() {
    LOADED=false
    exists "$STATE" || return 0
    file_safe "$STATE"
    VERSION=$(sed -n '1p' "$STATE")
    case "$VERSION" in
        v2)
            [ "$(wc -l < "$STATE")" -eq 5 ] || fail 'Invalid v2 AUX receipt length'
            PRESENT=$(sed -n '2p' "$STATE"); OLD=$(sed -n '3p' "$STATE")
            APPLIED=$(sed -n '4p' "$STATE"); SAVED_BOOT=$(sed -n '5p' "$STATE")
            case "$PRESENT" in 0) [ -z "$OLD" ] || fail 'Absent AUX receipt has a value' ;; 1) ;; *) fail 'Invalid AUX presence bit' ;; esac
            ;;
        *)
            [ "$(wc -l < "$STATE")" -eq 3 ] || fail 'Invalid legacy AUX receipt length'
            SAVED_BOOT=$VERSION; OLD=$(sed -n '2p' "$STATE"); APPLIED=$(sed -n '3p' "$STATE")
            VERSION=legacy; PRESENT=1
            ;;
    esac
    valid_boot "$SAVED_BOOT" && valid_value "$OLD" && valid_value "$APPLIED" || fail 'Invalid AUX receipt contents'
    # Canonical bytes reject NULs, missing terminators and hidden extra contents.
    if [ "$VERSION" = v2 ]; then
        printf 'v2\n%s\n%s\n%s\n%s\n' "$PRESENT" "$OLD" "$APPLIED" "$SAVED_BOOT" | cmp -s - "$STATE" || fail 'Noncanonical AUX receipt'
    else
        printf '%s\n%s\n%s\n' "$SAVED_BOOT" "$OLD" "$APPLIED" | cmp -s - "$STATE" || fail 'Noncanonical legacy AUX receipt'
    fi
    RECEIPT_HASH=$(sha256sum "$STATE"); RECEIPT_HASH=${RECEIPT_HASH%% *}
    LOADED=true
}
retire_receipt() {
    file_safe "$STATE"
    CURRENT_HASH=$(sha256sum "$STATE"); CURRENT_HASH=${CURRENT_HASH%% *}
    [ "$CURRENT_HASH" = "$RECEIPT_HASH" ] || fail 'AUX receipt changed; retained'
    rm "$STATE" || fail 'Cannot retire verified AUX receipt'
}
archive_previous_boot() {
    load_receipt
    [ "$LOADED" = true ] && [ "$SAVED_BOOT" != "$BOOT" ] || return 0
    ARCHIVE=$STATE.previous-$SAVED_BOOT
    if ! exists "$ARCHIVE"; then
        # Hard-link creation is no-clobber and preserves the full receipt inode.
        ln "$STATE" "$ARCHIVE" 2>/dev/null || fail 'Cannot create AUX boot archive; source retained'
    fi
    file_safe "$ARCHIVE"
    cmp -s "$STATE" "$ARCHIVE" || fail 'AUX boot archive differs; both retained'
    retire_receipt
    LOADED=false
}
read_current() {
    NOW=$(getprop "$PROP") || fail 'Cannot read AUX property'
    valid_value "$NOW" || fail 'Invalid/foreign AUX property value'
    # Android mksh can resolve printf to an external command. A complete property
    # dump passed as one argument can exceed exec limits before grep ever runs.
    # Read through a private file so getprop's status and absent/empty distinction
    # remain exact, without putting the dump in argv or diagnostic output.
    TMP=$(mktemp "$ROOT/.aux-properties.XXXXXX") || fail 'Cannot prepare AUX property read'
    getprop > "$TMP" || fail 'Cannot inspect AUX property presence'
    MATCH_STATUS=0
    LINE=$(grep '^\[camera\.aux\.packagelist\]:' "$TMP") || MATCH_STATUS=$?
    rm "$TMP"; TMP=
    [ "$MATCH_STATUS" -le 1 ] || fail 'Cannot select AUX property presence'
    NOW_PRESENT=0
    if [ -n "$LINE" ]; then
        [ "$LINE" = "[$PROP]: [$NOW]" ] || fail 'Inconsistent AUX property read; retained'
        NOW_PRESENT=1
    else
        [ -z "$NOW" ] || fail 'Inconsistent AUX property presence; retained'
    fi
}
old_matches() { [ "$NOW_PRESENT" = "$PRESENT" ] && [ "$NOW" = "$OLD" ]; }
restore_current() {
    load_receipt
    [ "$LOADED" = true ] || return 0
    [ "$SAVED_BOOT" = "$BOOT" ] || fail 'AUX receipt boot changed; retry restore'
    if [ "$VERSION" = legacy ] && [ -z "$OLD" ]; then
        fail 'Legacy empty AUX presence is ambiguous; disable and reboot; receipt retained'
    fi
    read_current
    if old_matches; then retire_receipt; return 0; fi
    [ "$NOW_PRESENT" = 1 ] && [ "$NOW" = "$APPLIED" ] || fail 'Foreign AUX property; not overwritten; receipt retained'
    if [ "$PRESENT" = 1 ]; then
        resetprop -n "$PROP" "$OLD" || fail 'AUX restore failed; receipt retained'
    else
        resetprop --delete "$PROP" || fail 'AUX deletion failed; receipt retained'
    fi
    read_current
    old_matches || fail 'AUX exact restore verification failed; receipt retained'
    retire_receipt
}
archive_previous_boot
case "$COMMAND" in
    archive-old-boot) exit 0 ;;
    restore) restore_current ;;
    apply)
        exists "$STATE" && fail 'Same-boot AUX receipt exists; restore before apply'
        if ! exists "$ROOT"; then mkdir "$ROOT" || fail 'Cannot create AUX state directory'; fi
        root_safe
        read_current
        TMP=$(mktemp "$ROOT/.aux-property.XXXXXX") || fail 'Cannot prepare AUX receipt'
        printf 'v2\n%s\n%s\n%s\n%s\n' "$NOW_PRESENT" "$NOW" "$REQUESTED" "$BOOT" > "$TMP" || fail 'Cannot write AUX receipt'
        chmod 600 "$TMP" || fail 'Cannot secure AUX receipt'
        # Commit before property write; an existing receipt is never overwritten.
        ln "$TMP" "$STATE" 2>/dev/null || fail 'AUX receipt already exists or commit failed'
        rm "$TMP"; TMP=
        if resetprop -n "$PROP" "$REQUESTED"; then
            if ( read_current; [ "$NOW_PRESENT" = 1 ] && [ "$NOW" = "$REQUESTED" ] ); then exit 0; fi
        fi
        # Rollback may clear ownership only after exact original state is observed.
        if ( restore_current ); then :; else echo 'AUX rollback incomplete; receipt retained for recovery' >&2; fi
        fail 'AUX apply failed; exact restore attempted'
        ;;
esac
