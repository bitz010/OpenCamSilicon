#!/system/bin/sh
# Fixed controller APK lifecycle API. Host mocked; no device acceptance implied.
# Bundle manifest: "<64 lowercase SHA256>  controller/X17-Control.apk".
# Boot/WebUI callers use install; boot-completed waits/timeouts belong to caller.
# No overlay/appops permission grant: MainActivity owns the settings prompt.
set -eu
umask 077
STATE_ROOT=/data/adb/x17-camera9-controller
PKG=com.x17uleica.control
COMPONENT=com.x17uleica.control/.MainActivity
[ "$(id -u)" = 0 ] || { echo 'Root required' >&2; exit 1; }
IN_INIT=false
if [ "${1:-}" = --in-init-mount ]; then IN_INIT=true; shift; fi
[ "$#" = 1 ] || { echo 'One fixed command required' >&2; exit 1; }
case "$1" in status|install|open|uninstall) COMMAND=$1 ;; *) echo 'Invalid command' >&2; exit 1 ;; esac
if [ "$IN_INIT" = false ]; then
    exec nsenter -t 1 -m -- /system/bin/sh "$0" --in-init-mount "$COMMAND"
fi
MODDIR=$(CDPATH= cd -P -- "$(dirname -- "$0")" && pwd)
APK=$MODDIR/controller/X17-Control.apk
MANIFEST=$MODDIR/controller/apk.sha256
STATE=$STATE_ROOT/state
LOCK=$STATE_ROOT/lock
STATE_TMP=
HAVE_LOCK=false
ORIGIN=none
OWNED_HASH=
INSTALLED=false
INSTALLED_HASH=
BUNDLE_VALID=false
BUNDLE_HASH=
BUNDLED_MATCH=false
OWNED=false
fail() { echo "$*" >&2; exit 1; }
is_digest() {
    [ "${#1}" = 64 ] || return 1
    case "$1" in *[!0-9a-f]*|'') return 1 ;; esac
}
digest() {
    DIGEST_LINE=$(sha256sum "$1" 2>/dev/null) || return 1
    DIGEST_VALUE=${DIGEST_LINE%% *}
    is_digest "$DIGEST_VALUE" || return 1
    printf '%s\n' "$DIGEST_VALUE"
}
private_root() {
    [ ! -L "$STATE_ROOT" ] && [ -d "$STATE_ROOT" ] || fail 'Unsafe controller state directory'
    [ "$(stat -c %u "$STATE_ROOT")" = 0 ] && [ "$(stat -c %a "$STATE_ROOT")" = 700 ] || fail 'Controller state must be root owned mode 700'
}
ensure_root() {
    if [ ! -e "$STATE_ROOT" ] && [ ! -L "$STATE_ROOT" ]; then
        mkdir "$STATE_ROOT" || fail 'Cannot create controller state directory'
        chmod 700 "$STATE_ROOT" || fail 'Cannot secure controller state directory'
    fi
    private_root
}
load_state() {
    ORIGIN=none; OWNED_HASH=
    if [ ! -e "$STATE_ROOT" ] && [ ! -L "$STATE_ROOT" ]; then return; fi
    private_root
    if [ ! -e "$STATE" ] && [ ! -L "$STATE" ]; then return; fi
    [ ! -L "$STATE" ] && [ -f "$STATE" ] || fail 'Unsafe controller ownership state'
    [ "$(stat -c %u "$STATE")" = 0 ] && [ "$(stat -c %a "$STATE")" = 600 ] || fail 'Controller state must be root owned mode 600'
    STATE_TEXT=$(cat "$STATE") || fail 'Cannot read controller ownership state'
    case "$STATE_TEXT" in
        'v1 external -') ORIGIN=external ;;
        'v1 owned '*)
            OWNED_HASH=${STATE_TEXT#v1 owned }
            is_digest "$OWNED_HASH" || fail 'Invalid controller ownership state'
            ORIGIN=module ;;
        *) fail 'Invalid controller ownership state' ;;
    esac
}
write_state() {
    # Never source/eval state. New inode plus rename is atomic to status readers.
    STATE_TMP=$(mktemp "$STATE_ROOT/.state.XXXXXX") || fail 'Cannot prepare controller ownership state'
    printf 'v1 %s %s\n' "$1" "$2" > "$STATE_TMP" || fail 'Cannot write controller ownership state'
    chmod 600 "$STATE_TMP" || fail 'Cannot secure controller ownership state'
    mv -f "$STATE_TMP" "$STATE" >&2 || fail 'Cannot commit controller ownership state'
    STATE_TMP=
    load_state
}
bundle_info() {
    BUNDLE_VALID=false; BUNDLE_HASH=
    [ ! -L "$MODDIR/controller" ] && [ ! -L "$APK" ] && [ ! -L "$MANIFEST" ] || return 0
    [ -f "$APK" ] && [ -f "$MANIFEST" ] || return 0
    BUNDLE_TEXT=$(cat "$MANIFEST") || return 0
    EXPECTED=${BUNDLE_TEXT%% *}
    is_digest "$EXPECTED" || return 0
    # Bind the manifest to exactly one fixed relative path; no options/other files.
    [ "$BUNDLE_TEXT" = "$EXPECTED  controller/X17-Control.apk" ] || return 0
    (cd "$MODDIR" && sha256sum -c controller/apk.sha256) >/dev/null 2>&1 || return 0
    ACTUAL=$(digest "$APK") || return 0
    [ "$ACTUAL" = "$EXPECTED" ] || return 0
    BUNDLE_HASH=$EXPECTED; BUNDLE_VALID=true
}
installed_info() {
    INSTALLED=false; INSTALLED_HASH=
    PM_PATH_RC=0
    PM_PATH=$(sh "$MODDIR/bounded-run.sh" 5 pm path "$PKG" 2>&1) || PM_PATH_RC=$?
    if [ -z "$PM_PATH" ] && { [ "$PM_PATH_RC" = 0 ] || [ "$PM_PATH_RC" = 1 ]; }; then return; fi
    [ "$PM_PATH_RC" = 0 ] || fail 'Cannot inspect installed controller package'
    # Split APKs are installed but unverified: a base-only digest cannot own them.
    case "$PM_PATH" in package:/*) INSTALLED=true ;; *) fail 'Unexpected package path response' ;; esac
    case "$PM_PATH" in *'
'*) return ;; esac
    PM_APK=${PM_PATH#package:}
    [ -f "$PM_APK" ] && [ ! -L "$PM_APK" ] || return 0
    INSTALLED_HASH=$(digest "$PM_APK") || INSTALLED_HASH=
}
match_info() {
    BUNDLED_MATCH=false; OWNED=false
    if [ "$INSTALLED" = true ] && [ -n "$INSTALLED_HASH" ]; then
        if [ "$BUNDLE_VALID" = true ] && [ "$INSTALLED_HASH" = "$BUNDLE_HASH" ]; then BUNDLED_MATCH=true; fi
        if [ "$ORIGIN" = module ] && [ "$INSTALLED_HASH" = "$OWNED_HASH" ]; then OWNED=true; fi
    fi
}
status_json() {
    bundle_info; installed_info; match_info
    BUSY=false
    if [ "$HAVE_LOCK" = false ] && { [ -e "$LOCK" ] || [ -L "$LOCK" ]; }; then BUSY=true; fi
    # Every variable interpolated here is a fixed enum, boolean or validated digest.
    printf '{"ok":true,"installed":%s,"bundledMatch":%s,"owned":%s,"bundleValid":%s,"busy":%s,"origin":"%s","installedHash":"%s","bundledHash":"%s","result":"%s"}\n' "$INSTALLED" "$BUNDLED_MATCH" "$OWNED" "$BUNDLE_VALID" "$BUSY" "$ORIGIN" "$INSTALLED_HASH" "$BUNDLE_HASH" "$1"
}
install_guard() {
    { [ "$(getprop ro.product.device)" = nezha ] || [ "$(getprop ro.product.vendor.device)" = nezha ]; } || fail 'Unsupported device model'
    [ ! -e "$MODDIR/disable" ] && [ ! -e "$MODDIR/remove" ] || fail 'Enable module before installing/opening controller'
}
refresh_broker() {
    if [ -f "$MODDIR/controller-refresh.sh" ]; then
        REFRESH_LOG=$STATE_ROOT/broker-refresh.log
        [ ! -L "$REFRESH_LOG" ] || fail 'Unsafe broker refresh log'
        if [ -e "$REFRESH_LOG" ]; then
            [ -f "$REFRESH_LOG" ] && [ "$(stat -c %u "$REFRESH_LOG")" = 0 ] || fail 'Unsafe broker refresh log'
        fi
        # umask 077 creates a root-private log; fix permissions before the hook.
        : >> "$REFRESH_LOG" || fail 'Cannot create broker refresh log'
        chmod 600 "$REFRESH_LOG" || fail 'Cannot secure broker refresh log'
        sh "$MODDIR/controller-refresh.sh" >> "$REFRESH_LOG" 2>&1 || fail 'App installed; broker refresh failed. Restart camera service from WebUI'
    fi
}
valid_boot() {
    [ "${#1}" = 36 ] || return 1
    case "$1" in *[!0-9a-f-]*|'') return 1 ;; esac
    case "$1" in ????????-????-????-????-????????????) ;; *) return 1 ;; esac
    BOOT_HEX=$(printf '%s' "$1" | tr -d '-')
    [ "${#BOOT_HEX}" = 32 ]
}
valid_number() {
    case "$1" in ''|0*|*[!0-9]*) return 1 ;; esac
    [ "${#1}" -le 18 ] && [ "$1" -gt 0 ]
}
proc_start() {
    # The comm field may contain spaces and ')'; field22 follows the last ') '.
    sed 's/^.*) //' "/proc/$1/stat" 2>/dev/null | awk '{print $20}'
}
lock_dead() (
    # Subshell: parsing untrusted metadata must not alter this caller's identity.
    [ -d "$LOCK" ] && [ ! -L "$LOCK" ] || exit 1
    [ "$(stat -c %u "$LOCK")" = 0 ] && [ "$(stat -c %a "$LOCK")" = 700 ] || exit 1
    for entry in "$LOCK"/* "$LOCK"/.[!.]* "$LOCK"/..?*; do
        [ -e "$entry" ] || [ -L "$entry" ] || continue
        case "${entry##*/}" in owner|reclaim) ;; *) exit 1 ;; esac
    done
    # If owner file is missing or 0-byte empty (e.g. interrupted during lock creation),
    # safely reclaim when no other live controller-app.sh invocation exists.
    if [ ! -e "$LOCK/owner" ] || { [ -f "$LOCK/owner" ] && [ ! -L "$LOCK/owner" ] && [ ! -s "$LOCK/owner" ]; }; then
        for cm in $(grep -a -l -F 'controller-app.sh' /proc/[0-9]*/cmdline 2>/dev/null || true); do
            [ -r "$cm" ] || continue
            cpid=${cm%/cmdline}; cpid=${cpid##*/}
            [ "$cpid" = "$$" ] || [ "$cpid" = "$PPID" ] && continue
            cppid=$(sed 's/^.*) //' "/proc/$cpid/stat" 2>/dev/null | awk '{print $2}')
            [ "$cppid" = "$$" ] && continue
            # Only treat actual `sh ... controller-app.sh ...` invocations as conflicting holders.
            if tr '\000' '\n' < "$cm" 2>/dev/null | grep -Fq '/controller-app.sh'; then
                exit 1
            fi
        done
        exit 0
    fi
    [ -f "$LOCK/owner" ] && [ ! -L "$LOCK/owner" ] || exit 1
    [ "$(stat -c %u "$LOCK/owner")" = 0 ] && [ "$(stat -c %a "$LOCK/owner")" = 600 ] || exit 1
    [ "$(wc -l < "$LOCK/owner")" -eq 1 ] || exit 1
    read -r lock_boot lock_pid lock_start extra < "$LOCK/owner" || exit 1
    [ -z "$extra" ] && valid_boot "$lock_boot" && valid_number "$lock_pid" && valid_number "$lock_start" || exit 1
    [ "$lock_pid" -gt 1 ] || exit 1
    [ "$(cat "$LOCK/owner")" = "$lock_boot $lock_pid $lock_start" ] || exit 1
    [ "$lock_boot" = "$BOOT" ] || exit 0
    # Conservatively preserve even a reused live PID. A missing /proc entry AND
    # failed kill probe are required; inaccessible/zombie/unknown owners stay locked.
    ! kill -0 "$lock_pid" 2>/dev/null && [ ! -e "/proc/$lock_pid" ]
)
release_lock() {
    if [ "$HAVE_LOCK" = true ] && [ -d "$LOCK" ] && [ ! -L "$LOCK" ] &&
       [ -f "$LOCK/owner" ] && [ ! -L "$LOCK/owner" ] &&
       [ "$(cat "$LOCK/owner" 2>/dev/null)" = "$OWNER" ]; then
        rm -f "$LOCK/owner"
        rmdir "$LOCK" 2>/dev/null || true
    fi
}
cleanup() {
    [ -z "$STATE_TMP" ] || rm -f "$STATE_TMP"
    # A failed reclaim removes only our gate, even if the lock was replaced.
    if [ -n "$RECLAIM_INODE" ] && [ ! -L "$LOCK" ] &&
       [ ! -L "$LOCK/reclaim" ] &&
       [ "$(stat -c %d:%i "$LOCK/reclaim" 2>/dev/null)" = "$RECLAIM_INODE" ]; then
        rmdir "$LOCK/reclaim" 2>/dev/null || true
    fi
    release_lock
}
acquire_lock() {
    BOOT=$(cat /proc/sys/kernel/random/boot_id) || fail 'Cannot read boot identity'
    valid_boot "$BOOT" || fail 'Cannot validate boot identity'
    SELF_START=$(proc_start "$$")
    valid_number "$SELF_START" || fail 'Cannot identify controller process start'
    OWNER="$BOOT $$ $SELF_START"
    RECLAIM_INODE=
    trap cleanup EXIT
    trap 'exit 1' HUP INT TERM
    if ! mkdir "$LOCK" 2>/dev/null; then
        lock_dead || fail 'Controller lock is live, empty or malformed; no takeover attempted'
        OLD_INODE=$(stat -c %d:%i "$LOCK") || fail 'Cannot identify stale controller lock'
        mkdir "$LOCK/reclaim" 2>/dev/null || fail 'Another controller is reclaiming the lock; inspect if interrupted'
        RECLAIM_INODE=$(stat -c %d:%i "$LOCK/reclaim") || fail 'Cannot identify controller reclaim gate'
        [ "$(stat -c %d:%i "$LOCK")" = "$OLD_INODE" ] && lock_dead || fail 'Controller lock identity changed; no takeover attempted'
        # Retain stale identity for inspection, rather than deleting the evidence.
        ARCHIVE=$(mktemp -d "$STATE_ROOT/lock.stale.XXXXXX") || fail 'Cannot prepare stale lock archive'
        chmod 700 "$ARCHIVE" || fail 'Cannot secure stale lock archive'
        mv "$LOCK" "$ARCHIVE/lock" >&2 || fail 'Cannot archive stale controller lock'
        RECLAIM_INODE=
        mkdir "$LOCK" 2>/dev/null || fail 'Another controller acquired the lock'
    fi
    chmod 700 "$LOCK" || fail 'Cannot secure controller operation lock'
    # Empty/incomplete metadata fails closed if killed in this short publish gap.
    printf '%s\n' "$OWNER" > "$LOCK/owner" || fail 'Cannot write controller lock identity'
    chmod 600 "$LOCK/owner" || fail 'Cannot secure controller lock identity'
    HAVE_LOCK=true
}

if [ "$COMMAND" = status ]; then load_state; status_json status; exit 0; fi
ensure_root
acquire_lock
load_state
case "$COMMAND" in
    install)
        install_guard
        bundle_info
        [ "$BUNDLE_VALID" = true ] || fail 'Bundled controller APK hash/manifest mismatch'
        TARGET_HASH=$BUNDLE_HASH
        installed_info; match_info
        # Record an existing package BEFORE pm, even if its upgrade later fails.
        # A preexisting app never becomes module-owned on subsequent retries.
        if [ "$ORIGIN" = none ] && [ "$INSTALLED" = true ]; then write_state external -; fi
        if [ "$BUNDLED_MATCH" = true ]; then
            refresh_broker
            status_json already_installed
            exit 0
        fi
        APK_BYTES=$(stat -c %s "$APK") || fail 'Cannot read bundled APK size'
        valid_number "$APK_BYTES" || fail 'Invalid bundled APK size'
        PM_INSTALL_RC=0
        # system_server need not open the private module path: root supplies stdin.
        # Target-vendor makeInstallParams rejects positional "-"; use -S alone.
        PM_INSTALL=$(sh "$MODDIR/bounded-run.sh" 45 pm install -r -S "$APK_BYTES" < "$APK" 2>&1) || PM_INSTALL_RC=$?
        if [ "$PM_INSTALL_RC" != 0 ] && printf '%s' "$PM_INSTALL" | grep -q 'INSTALL_FAILED_UPDATE_INCOMPATIBLE'; then
            if [ "$ORIGIN" = module ]; then
                sh "$MODDIR/bounded-run.sh" 20 pm uninstall "$PKG" >&2 || true
                PM_INSTALL_RC=0
                PM_INSTALL=$(sh "$MODDIR/bounded-run.sh" 45 pm install -S "$APK_BYTES" < "$APK" 2>&1) || PM_INSTALL_RC=$?
            else
                printf '%s\n' "$PM_INSTALL" >&2
                fail 'Signature mismatch with externally installed controller; existing app and data preserved (uninstall existing app manually to install bundled APK)'
            fi
        fi
        [ -z "$PM_INSTALL" ] || printf '%s\n' "$PM_INSTALL" >&2
        [ "$PM_INSTALL_RC" = 0 ] || fail 'Controller APK install failed; existing app and ownership state preserved'
        case "$PM_INSTALL" in *Success*) ;; *) fail 'Package manager did not confirm controller install' ;; esac
        installed_info
        [ "$INSTALLED" = true ] && [ "$INSTALLED_HASH" = "$TARGET_HASH" ] || fail 'Installed controller APK hash mismatch; ownership not updated'
        if [ "$ORIGIN" != external ]; then write_state owned "$TARGET_HASH"; fi
        # No uninstall-before-install: Android pm enforces signature compatibility.
        refresh_broker
        status_json installed
        ;;
    open)
        install_guard
        bundle_info; installed_info; match_info
        [ "$BUNDLED_MATCH" = true ] || fail 'Install the verified bundled controller APK before opening'
        refresh_broker
        AM_RC=0
        AM_OUTPUT=$(sh "$MODDIR/bounded-run.sh" 5 am start -n "$COMPONENT" --ez overlay true 2>&1) || AM_RC=$?
        [ -z "$AM_OUTPUT" ] || printf '%s\n' "$AM_OUTPUT" >&2
        [ "$AM_RC" = 0 ] || fail 'Cannot open controller activity'
        case "$AM_OUTPUT" in *Error:*|*Exception*) fail 'Cannot open controller activity' ;; esac
        status_json opened
        ;;
    uninstall)
        # Deliberately independent of module disable/remove, firmware and bundle.
        # A foreign same-package update must survive module removal.
        installed_info; match_info
        if [ "$INSTALLED" = false ]; then
            # Verified absence can retire our receipt, but never erase external origin.
            if [ "$ORIGIN" = module ]; then
                rm -f "$STATE" || fail 'Cannot clear absent controller ownership state'
                ORIGIN=none; OWNED_HASH=
            fi
            status_json already_absent
            exit 0
        fi
        if [ "$OWNED" != true ]; then status_json preserved_unowned; exit 0; fi
        PM_REMOVE_RC=0
        PM_REMOVE=$(sh "$MODDIR/bounded-run.sh" 45 pm uninstall "$PKG" 2>&1) || PM_REMOVE_RC=$?
        [ -z "$PM_REMOVE" ] || printf '%s\n' "$PM_REMOVE" >&2
        [ "$PM_REMOVE_RC" = 0 ] || fail 'Controller uninstall failed; ownership state retained for retry'
        case "$PM_REMOVE" in *Success*) ;; *) fail 'Package manager did not confirm controller uninstall; state retained' ;; esac
        installed_info
        [ "$INSTALLED" = false ] || fail 'Controller package still present; ownership state retained'
        rm -f "$STATE" || fail 'App removed; cannot clear ownership state'
        ORIGIN=none; OWNED_HASH=
        status_json uninstalled
        ;;
esac
