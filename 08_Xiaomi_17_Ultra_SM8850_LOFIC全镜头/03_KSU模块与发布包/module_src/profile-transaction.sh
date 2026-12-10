#!/system/bin/sh
# Shared by the init-namespace monitor, runtime control and Action worker.
TX=$ROOT/v85-transaction
TARGET=/odm/lib64/libmicamera_aidl_provider.so
SENSOR_TARGET=/odm/lib64/camera/com.qti.sensor.nezha_semco_ovx10500u_wide_i.so
NDK_TARGET=/system/lib64/libcamera2ndk.so
PROVIDER_SERVICE=vendor.camera-provider
PROVIDER_PROCESS=vendor.qti.camera.provider-service_64

digest() (
    checksum=$(sha256sum "$1") || exit 1
    printf '%s\n' "${checksum%% *}"
)
exists() { [ -e "$1" ] || [ -L "$1" ]; }
identity() { stat -c '%d:%i' "$1"; }
mount_ids() { awk -v target="$1" '$5 == target {print $1}' /proc/self/mountinfo; }
profile_plan() {
    case "$1" in ''|*[!a-z0-9-]*) return 1 ;; esac
    [ -f "$MODDIR/profiles/$1.plan" ] || return 1
    printf '%s/profiles/%s.plan\n' "$MODDIR" "$1"
}
profile_check() (
    name=$1
    plan=$(profile_plan "$name") || { echo "Unknown profile: $name" >&2; exit 1; }
    entry=$(awk -v name="$name" '$1 == name {$1=""; sub(/^ /, ""); print}' "$MODDIR/profiles/index")
    [ "$entry" = ready ] || { echo "$name unavailable: $entry" >&2; exit 1; }
    [ ! -L "$plan" ] || exit 1
    while read -r kind target source expected stock extra; do
        [ -z "$extra" ] || exit 1
        case "$kind" in
            bind)
                case "$target" in /*) ;; *) exit 1 ;; esac
                [ -n "$stock" ] || exit 1 ;;
            file)
                case "$target" in ''|.|..|*[!a-zA-Z0-9._-]*) exit 1 ;; esac
                [ "$stock" = - ] || exit 1 ;;
            *) exit 1 ;;
        esac
        case "$kind:$target:$source" in
            file:hdr-full-enable:@sensor|file:los-full-enable:@sensor|file:exp-fps:@30|file:exp-fps:@60|file:sensor-control:@1)
                [ "$expected" = - ] || exit 1 ;;
            *:payload/*)
                case "$source" in *'/../'*|*'/./'*) exit 1 ;; esac
                [ -f "$MODDIR/$source" ] && [ ! -L "$MODDIR/$source" ] && [ "$(digest "$MODDIR/$source")" = "$expected" ] || {
                    echo "$name payload verification failed: $source" >&2; exit 1;
                } ;;
            *) echo "Invalid plan row: $kind $target $source" >&2; exit 1 ;;
        esac
    done < "$plan"
    awk '
        seen[$2]++ {bad=1}
        $1 == "bind" && $2 == "/odm/lib64/camera/com.qti.sensormodule.nezha_sunny_ov50m_front_i.bin" {front_bin=1}
        $1 == "bind" && $2 == "/odm/lib64/camera/com.qti.sensor.nezha_sunny_ov50m_front_i.so" {front_so=1}
        $1 == "bind" && $3 == "payload/exp/provider_exp.so" {experimental=1}
        $1 == "file" && $2 == "sensor-control" {
            if ($3 != "@1") bad=1
            lease=1
        }
        END {exit (bad || experimental+0 != lease+0 || front_bin+0 != front_so+0)}
    ' "$plan"
)
stock_path() (
    [ -f "$1" ] && [ ! -L "$1" ] || exit 1
    mounts=$(mount_ids "$1") || exit 1
    [ -z "$mounts" ] || exit 1
    if [ -n "${2:-}" ] && [ "$2" != - ]; then
        [ "$(digest "$1")" = "$2" ] || exit 1
    fi
)
# Verify presence and clean unmounted state of core targets without locking to a single ROM SHA.
core_baseline_rows() { awk 'NR <= 9 {print "-", $2} END {exit NR < 9}' "$MODDIR/baseline.sha256"; }
verify_stock_rows() (
    [ -n "$1" ] || exit 1
    bad=0
    while read -r original target; do
        "$2" "$target" "$original" || {
            echo "STOCK_BASELINE_FAILED $target expected=$original" >&2
            bad=1
        }
    done <<EOF
$1
EOF
    exit "$bad"
)
scan_baseline_mounts() (
    bad=0
    while read -r original target; do
        if ! mounts=$(mount_ids "$target"); then
            echo "STOCK_MOUNT_SCAN_FAILED $target" >&2
            bad=1
        elif [ -n "$mounts" ]; then
            echo "STOCK_RESIDUAL_MOUNT $target ids=$mounts" >&2
            bad=1
        fi
    done < "$MODDIR/baseline.sha256"
    exit "$bad"
)
pending_bind_rows() (
    pending=$ROOT/recovery-pending
    name=
    if exists "$pending"; then
        [ -f "$pending" ] && [ ! -L "$pending" ] || exit 1
        receipt=$(cat "$pending") || exit 1
        case "$receipt" in
            'v85 '*" handoff="*) name=${receipt##* handoff=} ;;
            'v85 '*" profile="*) name=${receipt#* profile=}; name=${name%% *} ;;
            'v85 '*" recovery-in-progress") exists "$ROOT/ksu-active" || exit 0 ;;
        esac
    elif ! exists "$ROOT/ksu-active"; then
        exit 0
    fi
    if [ -z "$name" ]; then
        # The pre-transaction v84 default changed only the daily-v84 binds.
        name=daily-v84
        if exists "$ROOT/runtime-profile"; then
            [ -f "$ROOT/runtime-profile" ] && [ ! -L "$ROOT/runtime-profile" ] || exit 1
            name=$(cat "$ROOT/runtime-profile") || exit 1
        fi
    fi
    plan=$(profile_plan "$name") && [ ! -L "$plan" ] || exit 1
    awk '
        $1 == "bind" { print "-", $2 }
    ' "$plan"
)
stock_baseline() (
    bad=0
    rows=$(core_baseline_rows) || exit 1
    if exists "$TX"; then
        if secure_tx; then
            if [ "$(cat "$TX/boot")" = "$(cat /proc/sys/kernel/random/boot_id)" ]; then
                journal=$(awk '$2 == "bind" {print $5,$3}' "$TX/rows") || bad=1
            else
                # Prior-boot journal: kernel cleared bind mounts on reboot; OTA may have updated stock libs.
                journal=$(awk '$2 == "bind" {print "-", $3}' "$TX/rows") || bad=1
            fi
            [ -z "$journal" ] || rows=$(printf '%s\n%s\n' "$rows" "$journal")
        else
            bad=1
        fi
    fi
    if legacy=$(pending_bind_rows); then
        [ -z "$legacy" ] || rows=$(printf '%s\n%s\n' "$rows" "$legacy")
    else
        echo "STOCK_PENDING_BIND_SCOPE_FAILED $ROOT/recovery-pending" >&2
        bad=1
    fi
    verify_stock_rows "$(printf '%s\n' "$rows" | sort -u)" stock_path || bad=1
    scan_baseline_mounts || bad=1
    exit "$bad"
)
# During a switch, a verified owned mount is evidence for the stock target
# recorded before the bind. The daemon checks the exposed stock again after rollback.
preflight_stock_path() (
    if stock_path "$1" -; then exit 0; fi
    secure_tx && [ "$(cat "$TX/boot")" = "$(cat /proc/sys/kernel/random/boot_id)" ] || exit 1
    row=$(awk -v target="$1" '$2 == "bind" && $3 == target {print $1,$2,$3,$4,$6}' "$TX/rows") || exit 1
    [ -n "$row" ] || exit 1
    read -r index kind target expected source_id <<EOF
$row
EOF
    [ -f "$TX/$index.intent" ] && [ ! -L "$TX/$index.intent" ] && row_active "$index" "$kind" "$target" "$expected" "$source_id"
)
selected_plan() (
    plan=$1 check=$2
    while read -r kind target source expected original; do
        [ "$kind" = bind ] || continue
        "$check" "$target" - || {
            echo "STOCK_BASELINE_FAILED $target expected=-" >&2
            exit 1
        }
    done < "$plan"
    cat "$plan"
)
preflight_profile() (
    profile_check "$1" || exit 1
    plan=$(profile_plan "$1") || exit 1
    rows=$(core_baseline_rows) || exit 1
    verify_stock_rows "$rows" preflight_stock_path &&
        selected_plan "$plan" preflight_stock_path > /dev/null &&
        sh "$MODDIR/profile-defaults.sh" "$ROOT" > /dev/null
)
provider_pid() { pidof "$PROVIDER_PROCESS" 2>/dev/null || true; }
stop_provider() (
    setprop ctl.stop "$PROVIDER_SERVICE" || exit 1
    for attempt in $(seq 1 15); do
        [ -z "$(provider_pid)" ] && [ "$(getprop init.svc.vendor.camera-provider)" = stopped ] && exit 0
        sleep 1
    done
    echo 'PROVIDER_STOP_TIMEOUT' >&2
    exit 1
)
provider_mapped() (
    case "$1" in ''|*[!0-9]*) exit 1 ;; esac
    mapped_target=${2:-$TARGET}
    inode=$(stat -c '%i' "$mapped_target") || exit 1
    device=$(stat -c '%d' "$mapped_target") || exit 1
    # Compute Linux dev_t major:minor in awk to avoid 32-bit shift overflow in Android mksh.
    awk -v ino="$inode" -v d="$device" '
        BEGIN {
            hi = int(d / 4294967296);
            lo = d - hi * 4294967296;
            major = (int(lo / 256) % 4096) + hi * 4096;
            minor = (lo % 256) + int(lo / 1048576) * 256;
            dev = sprintf("%x:%x", major, minor);
        }
        $5 == ino && $2 ~ /x/ {
            split($4, parts, ":"); sub(/^0+/, "", parts[1]); sub(/^0+/, "", parts[2]);
            if (parts[1] == "") parts[1] = "0";
            if (parts[2] == "") parts[2] = "0";
            if (parts[1] ":" parts[2] == dev) found=1;
        }
        END {exit !found}
    ' "/proc/$1/maps"
)
enumeration_matches() {
    grep -qx 'camera_id=0' "$1" && grep -qx 'camera_id=1' "$1" || return 1
    case "$2" in
        fusion) grep -qx 'camera_id=9' "$1" ;;
        stock) ! grep -qx 'camera_id=9' "$1" ;;
    esac
}
profile_provider_mapped() (
    provider_mapped "$1" || exit 1
    if awk '$1 == "bind" && $3 == "payload/exp/provider_exp.so" {found=1} END {exit !found}' "$TX/plan"; then
        provider_mapped "$1" "$ROOT/original-mivi-provider.so" || exit 1
    fi
)
start_stock_provider() {
    if [ -z "$(provider_pid)" ]; then
        setprop ctl.start "$PROVIDER_SERVICE"
    elif [ "$1" = yes ]; then
        setprop ctl.restart "$PROVIDER_SERVICE"
    fi
}
stock_provider_ready() (
    previous=$1
    log=$ROOT/stock-enumeration.txt
    if [ -L "$log" ] || { [ -e "$log" ] && [ ! -f "$log" ]; }; then
        echo "STOCK_ENUMERATION_LOG_UNSAFE $log" >&2
        exit 1
    fi
    for attempt in $(seq 1 30); do
        pid=$(provider_pid)
        if [ -n "$pid" ] && [ "$pid" != "$previous" ] &&
           [ "$(getprop init.svc.vendor.camera-provider)" = running ] && provider_mapped "$pid" &&
           sh "$MODDIR/bounded-run.sh" 3 "$MODDIR/payload/enumerate" > "$log" 2>&1 &&
           enumeration_matches "$log" stock && [ "$(provider_pid)" = "$pid" ] &&
           [ "$(getprop init.svc.vendor.camera-provider)" = running ] && provider_mapped "$pid"; then
            printf '%s\n' "$pid"
            exit 0
        fi
        sleep 1
    done
    echo "STOCK_PROVIDER_VERIFICATION_FAILED $log" >&2
    exit 1
)
legacy_runtime_owned() (
    case "$1" in
        hdr-full-enable|los-full-enable)
            for sha in 97670c1d36cb8c9d97ce7b9efd6da4e5a5436c3179ea44b629153d613f2409ea \
                       f2e74dc83b50a2dad5e862197d8a8546d15b22ba6599c8e59d3ffeaf6981f98b; do
                if printf '%s\n' "$sha" | cmp -s - "$2"; then exit 0; fi
            done
            exit 1 ;;
        exp-fps)
            printf '30\n' | cmp -s - "$2" || printf '60\n' | cmp -s - "$2"
            exit $? ;;
        sensor-control)
            printf '1\n' | cmp -s - "$2"
            exit $? ;;
    esac
    sha=$(digest "$2") || exit 1
    case "$1:$sha" in
        hdr-full-port.cl:94aa75c122fa020c932a9be2afbf0ccd41823a62724221c58bf7d36534f3f4a3|\
        hdr-full-port.cl:9ceef7b7867a73fac6836d2af1119ad8a2ddb8b438b2d4ae37c69ba063a15f76|\
        los-full-port.cl:94aa75c122fa020c932a9be2afbf0ccd41823a62724221c58bf7d36534f3f4a3|\
        los-full-port.cl:9ceef7b7867a73fac6836d2af1119ad8a2ddb8b438b2d4ae37c69ba063a15f76|\
        parameters.bin:9fd94212de96bd778df7c0a6277b6e0517db1059cfa60062f8852357cb56e5bb|\
        parameters.bin:f8ff9e6da5a8f7b4f839619ebe00280054456d6e87489cd9be2d2a1823c65d17|\
        parameters.bin:b9efa6e252ec943722b4049414fb406949c182147fa8dbdea5cfbaa771fb6b6c|\
        parameters.bin:07c6123a232ec0bf867c2d9c813769df3f75546d2eef214253e3da1c3e1d9474|\
        parameters.bin:6bcf8cee488bc9e5523c018ac1c49cffbcf19eb640b1dae484e05b8198eaf850|\
        parameters.bin:a884183a19b30c0e5c3bc96289a8ad8cdd253606d33d19108340d1220f7b5887|\
        fusion.spv:3970292897c711e9cba7b1c04d9b33befec112495c81d297a17d62dcd83bab89|\
        fusion.spv:39bba4d2de5e9db91ea8819d3fba3977fb044508cb8cb39d83050140971e2c30|\
        linear16_multi.spv:39bba4d2de5e9db91ea8819d3fba3977fb044508cb8cb39d83050140971e2c30|\
        observed-routing-160.bin:b630fc232fda3b22e0b019094fdf0e791ded0902fe816c25aec6c5ad40856e36)
            exit 0 ;;
    esac
    if [ -f "$MODDIR/payload.sha256" ] && awk -v s="$sha" '$1 == s {found=1} END {exit !found}' "$MODDIR/payload.sha256"; then
        exit 0
    fi
    exit 1
)
cleanup_legacy_runtime() (
    result=0
    journal_rows=
    if exists "$TX"; then
        secure_tx || exit 1
        journal_rows=$(awk '$2 ~ /^(file|setting|remove)$/ {print $1,$3}' "$TX/rows") || exit 1
    fi
    for name in $(legacy_runtime_names); do
        path=$ROOT/$name
        exists "$path" || continue
        if [ -f "$path" ] && [ ! -L "$path" ] && mounts=$(mount_ids "$path") && [ -z "$mounts" ] &&
           legacy_runtime_owned "$name" "$path"; then
            index=$(printf '%s\n' "$journal_rows" | awk -v target="$path" '$2 == target {print $1}') || exit 1
            if [ -n "$index" ] && exists "$TX/$index.intent"; then
                # Record removal before unlinking restored bytes so rollback can retry.
                open_lock_file "$TX/$index.legacy-cleanup" || exit 1
                sync || exit 1
            fi
            if rm "$path"; then continue; fi
        fi
        echo "RECOVERY_PENDING_PATH $path (unverified legacy runtime ownership)" >&2
        result=1
    done
    exit "$result"
)
lock_fd() {
    if command -v flock >/dev/null 2>&1; then
        case "$2" in
            8) command flock "$1" 0 <&8 ;;
            9) command flock "$1" 0 <&9 ;;
            *) return 1 ;;
        esac
    else
        bb=
        for cand in /data/adb/ksu/bin/busybox /data/adb/ap/bin/busybox /data/adb/magisk/busybox; do
            if [ -x "$cand" ]; then bb=$cand; break; fi
        done
        [ -n "$bb" ] || return 1
        case "$2" in
            8) "$bb" flock "$1" 0 <&8 ;;
            9) "$bb" flock "$1" 0 <&9 ;;
            *) return 1 ;;
        esac
    fi
}
open_lock_file() (
    if ! exists "$1"; then
        (umask 077; set -C; : > "$1") 2>/dev/null || :
    fi
    [ -f "$1" ] && [ ! -L "$1" ] && [ "$(stat -c '%u:%a' "$1")" = 0:600 ]
)
legacy_runtime_names() {
    printf '%s\n' hdr-full-enable hdr-full-port.cl los-full-enable los-full-port.cl parameters.bin fusion.spv observed-routing-160.bin \
        linear16_multi.spv exp-fps sensor-control
}
legacy_runtime_absent() (
    result=0
    for name in $(legacy_runtime_names); do
        if exists "$ROOT/$name"; then
            echo "RECOVERY_PENDING_PATH $ROOT/$name (legacy runtime file remains)" >&2
            result=1
        fi
    done
    exit "$result"
)
recovery_evidence() (
    for name in v85-transaction recovery-pending raw-size-property-owned aux-property-owned vendor-aux-property-owned \
        ksu-active runtime-ready $(legacy_runtime_names); do
        if exists "$ROOT/$name"; then exit 0; fi
    done
    exit 1
)
mark_recovery_pending() (
    path=$ROOT/recovery-pending
    if exists "$path"; then
        if [ -f "$path" ] && [ ! -L "$path" ]; then exit 0; fi
        echo "RECOVERY_PENDING_PATH $path (unsafe marker)" >&2
        exit 1
    fi
    tmp=$(mktemp "$ROOT/.recovery-pending.XXXXXX") || exit 1
    trap 'rm -f "$tmp"' EXIT
    note=recovery-in-progress
    if ! exists "$TX" && exists "$ROOT/ksu-active"; then
        name=daily-v84
        if exists "$ROOT/runtime-profile"; then
            [ -f "$ROOT/runtime-profile" ] && [ ! -L "$ROOT/runtime-profile" ] || exit 1
            name=$(cat "$ROOT/runtime-profile") || exit 1
        fi
        profile_plan "$name" >/dev/null || exit 1
        note="handoff=$name"
    fi
    printf 'v85 %s %s\n' "$(cat /proc/sys/kernel/random/boot_id)" "$note" > "$tmp" &&
        ln -T "$tmp" "$path"
)
restore_properties() (
    result=0
    for property in raw-size aux; do
        path=$ROOT/$property-property-owned
        exists "$path" || continue
        if [ -f "$path" ] && [ ! -L "$path" ] &&
           sh "$MODDIR/$property-property.sh" restore && ! exists "$path"; then continue; fi
        echo "RECOVERY_PENDING_PATH $path (property restore incomplete)" >&2
        result=1
    done
    vaux=$ROOT/vendor-aux-property-owned
    if [ -f "$vaux" ] && [ ! -L "$vaux" ]; then
        vboot=$(sed -n '1p' "$vaux")
        vpres=$(sed -n '2p' "$vaux")
        vold=$(sed -n '3p' "$vaux")
        vok=true
        if [ "$vboot" = "$(cat /proc/sys/kernel/random/boot_id)" ]; then
            if [ "$vpres" = 1 ]; then
                resetprop -n vendor.camera.aux.packagelist "$vold" || vok=false
                cur_vaux=$(getprop vendor.camera.aux.packagelist 2>/dev/null || true)
                [ "$cur_vaux" = "$vold" ] || vok=false
            else
                resetprop --delete vendor.camera.aux.packagelist 2>/dev/null || vok=false
                cur_vaux=$(getprop vendor.camera.aux.packagelist 2>/dev/null || true)
                [ -z "$cur_vaux" ] || vok=false
            fi
        fi
        if [ "$vok" = true ]; then
            rm -f "$vaux"
        else
            echo "RECOVERY_PENDING_PATH $vaux (vendor.camera.aux.packagelist readback mismatch)" >&2
            result=1
        fi
    fi
    exit "$result"
)
# Called by the monitor during teardown or by the controller after it has exited.
# Preserve the journal through service verification so retries retain bind scope.
recover_stock() (
    need_restart=$1
    binary=0 properties=0 service=0 files=0
    mark_recovery_pending || files=1
    path=$ROOT/runtime-ready
    if exists "$path" && ! { [ -f "$path" ] && [ ! -L "$path" ] && rm "$path"; }; then
        echo "RECOVERY_PENDING_PATH $path (unsafe metadata)" >&2
        files=1
    fi
    sh "$MODDIR/control-service.sh" "$MODDIR" stop || files=1
    previous=$(provider_pid)
    rollback_ok=1
    stop_failed=0
    if exists "$TX"; then
        if ! secure_tx; then
            echo "RECOVERY_PENDING_PATH $TX (unsafe transaction)" >&2
            binary=1
        elif [ -e "$TX/quiesce" ]; then
            [ "$need_restart" = handoff ] || need_restart=yes
            if stop_provider; then
                rollback_transaction || { files=1; rollback_ok=0; }
            elif [ -z "$(provider_pid)" ] && [ "$(getprop init.svc.vendor.camera-provider)" = stopped ]; then
                rollback_transaction || { files=1; rollback_ok=0; }
            else
                stop_failed=1
                rollback_ok=0
                service=1
            fi
        fi
    fi
    stock_verified=1
    stock_baseline || { stock_verified=0; binary=1; }
    if [ "$stop_failed" = 1 ] && [ -z "$(provider_pid)" ] &&
       [ "$(getprop init.svc.vendor.camera-provider)" = stopped ] && exists "$TX" && secure_tx; then
        rollback_ok=1
        rollback_transaction || { files=1; rollback_ok=0; }
        stock_verified=1
        binary=0
        stock_baseline || { stock_verified=0; binary=1; }
    fi
    if [ "$stock_verified" = 1 ] && [ "$need_restart" != handoff ]; then
        start_stock_provider "$need_restart" || service=1
    fi
    sh "$MODDIR/stock-video-activation.sh" off || properties=1
    restore_properties || properties=1
    if [ "$binary" = 0 ] && [ "$stock_verified" = 1 ]; then
        if [ "$rollback_ok" = 1 ]; then cleanup_legacy_runtime || files=1; fi
        if [ "$need_restart" != handoff ]; then
            [ "$need_restart" = yes ] || previous=
            verified_pid=$(stock_provider_ready "$previous") || service=1
        fi
        stock_baseline || binary=1
        legacy_runtime_absent || files=1
    fi
    if [ "$binary:$properties:$service:$files" != 0:0:0:0 ]; then
        echo "RECOVERY_PENDING binary=$binary properties=$properties service=$service files=$files" >&2
        exit 1
    fi
    if [ "$need_restart" != handoff ]; then
        if [ "$(getprop init.svc.vendor.camera-provider)" != running ] ||
           [ "$(provider_pid)" != "$verified_pid" ] || ! provider_mapped "$verified_pid"; then
            echo 'RECOVERY_PENDING service=1 (provider changed before commit)' >&2
            exit 1
        fi
    fi
    path=$ROOT/ksu-active
    if exists "$path" && ! { [ -f "$path" ] && [ ! -L "$path" ] && rm "$path"; }; then
        echo "RECOVERY_PENDING_PATH $path (unsafe metadata)" >&2
        exit 1
    fi
    if exists "$TX"; then retire_transaction || exit 1; fi
    rm -f "$ROOT/recovery-pending"
)
secure_tx() {
    [ -d "$TX" ] && [ ! -L "$TX" ] && [ "$(stat -c '%u:%a' "$TX")" = 0:700 ] && [ -f "$TX/rows" ] && [ ! -L "$TX/rows" ] && [ -f "$TX/boot" ] && [ ! -L "$TX/boot" ]
}
runtime_stage() (
    cp "$1" "$2" && chmod 644 "$2" && chown 1047:1000 "$2" && chcon u:object_r:vendor_camera_data_file:s0 "$2"
)
aux_packages() (
    export LC_ALL=C
    value=$1
    while IFS= read -r package; do
        case "$package" in ''|'#'*) continue ;; *[!a-zA-Z0-9._]*) return 1 ;; esac
        case ",$value," in *",$package,"*) continue ;; esac
        candidate=${value:+$value,}$package
        if [ "${#candidate}" -le 91 ]; then
            value=$candidate
            if [ -n "${4:-}" ]; then printf '%s\n' "$package" >> "$4" || exit 1; fi
        else
            echo "AUX_PROPERTY_CAPACITY package=$package" >&2
            if [ -n "${3:-}" ]; then printf '%s\n' "$package" >> "$3" || exit 1; fi
        fi
    done < "$2"
    printf '%s\n' "$value"
)
prepare_transaction() (
    set -eu
    name=$1
    plan=$(profile_plan "$name")
    profile_check "$name"
    stock_baseline
    [ ! -e "$TX" ] && [ ! -L "$TX" ] || exit 1
    stage=$(mktemp -d "$ROOT/.v85-prepared.XXXXXX")
    trap 'rm -rf "$stage"' EXIT
    chmod 700 "$stage"
    cat /proc/sys/kernel/random/boot_id > "$stage/boot"
    printf '%s\n' "$name" > "$stage/profile"
    digest "$plan" > "$stage/profile-sha"
    : > "$stage/rows"
    sensor=$(awk -v target="$SENSOR_TARGET" '$2 == target {print $4}' "$plan")
    # Last two runtime files are the verified stock delegate and sensor backup.
    selected_plan "$plan" stock_path > "$stage/plan"
    {
        printf 'file original-mivi-provider.so %s %s -\n' "$TARGET" "$(digest "$TARGET")"
        printf 'file original-sensor.so %s %s -\n' "$SENSOR_TARGET" "$(digest "$SENSOR_TARGET")"
    } >> "$stage/plan"
    sh "$MODDIR/profile-defaults.sh" "$ROOT" >> "$stage/plan"
    index=0
    while read -r kind target source expected original; do
        index=$((index+1))
        copy=$stage/$index.new
        case "$kind" in
            bind)
                stock_path "$target" -
                original=$(digest "$target")
                [ "$expected" != "$original" ] || continue
                details=$(stat -c '%u %g %a %C' "$target")
                read -r uid gid mode context <<EOF
$details
EOF
                case "$context" in u:object_r:*:s0*) ;; *) exit 1 ;; esac
                cp "$MODDIR/$source" "$copy"
                chown "$uid:$gid" "$copy"
                chmod "$mode" "$copy"
                chcon "$context" "$copy"
                [ "$(stat -c '%u %g %a %C' "$copy")" = "$details" ]
                old_id=$(identity "$target")
                ;;
            file|setting|remove)
                target=$ROOT/$target
                [ ! -L "$target" ]
                old_id=-
                if [ -e "$target" ]; then
                    [ -f "$target" ]
                    ln "$target" "$stage/$index.old"
                    old_id=$(identity "$target")
                    original=$(digest "$target")
                fi
                if [ "$kind" = remove ]; then
                    [ "$old_id" != - ] || continue
                    printf '%s %s %s - %s - %s\n' "$index" "$kind" "$target" "$original" "$old_id" >> "$stage/rows"
                    continue
                fi
                case "$source" in
                    @*)
                        value=${source#@}
                        [ "$value" != sensor ] || value=$sensor
                        printf '%s\n' "$value" > "$stage/content"
                        expected=$(digest "$stage/content")
                        if [ "$kind" = setting ]; then
                            cp "$stage/content" "$copy"
                            chown 0:0 "$copy"
                            chmod 644 "$copy"
                            chcon u:object_r:vendor_camera_data_file:s0 "$copy"
                        else
                            runtime_stage "$stage/content" "$copy"
                        fi
                        ;;
                    /*)
                        runtime_stage "$source" "$copy"
                        chcon u:object_r:vendor_file:s0 "$copy"
                        ;;
                    *) runtime_stage "$MODDIR/$source" "$copy" ;;
                esac
                ;;
            *) exit 1 ;;
        esac
        [ "$(digest "$copy")" = "$expected" ]
        printf '%s %s %s %s %s %s %s\n' "$index" "$kind" "$target" "$expected" "$original" "$(identity "$copy")" "$old_id" >> "$stage/rows"
    done < "$stage/plan"
    rm -f "$stage/content"
    mv -T "$stage" "$TX"
)
row_active() (
    [ ! -L "$3" ] || exit 1
    if [ "$2" = remove ]; then [ ! -e "$3" ]; exit; fi
    [ "$(identity "$3" 2>/dev/null)" = "$5" ] && [ "$(digest "$3")" = "$4" ] || exit 1
    if [ "$2" = bind ]; then
        mounts=$(mount_ids "$3") || exit 1
        case "$mounts" in ''|*[!0-9]*) exit 1 ;; esac
        [ -f "$TX/$1.mount" ] && [ ! -L "$TX/$1.mount" ] &&
            [ "$mounts" = "$(cat "$TX/$1.mount")" ] || exit 1
    fi
)
apply_transaction() (
    set -eu
    secure_tx
    while read -r i kind target expected original source_id old_id; do
        case "$kind" in
            bind)
                stock_path "$target" "$original"
                [ "$(identity "$target")" = "$old_id" ]
                : > "$TX/$i.intent"
                mount --bind "$TX/$i.new" "$target"
                mount_id=$(mount_ids "$target")
                case "$mount_id" in ''|*[!0-9]*) exit 1 ;; esac
                printf '%s\n' "$mount_id" > "$TX/$i.mount.new"
                mv "$TX/$i.mount.new" "$TX/$i.mount"
                ;;
            file|setting|remove)
                [ ! -L "$target" ] && [ "$(identity "$target" 2>/dev/null || echo -)" = "$old_id" ]
                [ "$old_id" = - ] || [ "$(digest "$target")" = "$original" ]
                : > "$TX/$i.intent"
                if [ "$kind" = remove ]; then
                    rm "$target"
                else
                    ln "$TX/$i.new" "$TX/$i.link"
                    mv -fT "$TX/$i.link" "$target"
                fi
                ;;
        esac
        row_active "$i" "$kind" "$target" "$expected" "$source_id"
    done < "$TX/rows"
)
restore_target() (
    i=$1 target=$2 expected=$3 original=$4 source_id=$5 old_id=$6
    mounts=$(mount_ids "$target") || exit 1
    if [ -n "$mounts" ]; then
        case "$mounts" in *[!0-9]*) exit 1 ;; esac
        [ "$(cat "$TX/boot")" = "$(cat /proc/sys/kernel/random/boot_id)" ] || exit 1
        [ "$(identity "$target")" = "$source_id" ] && [ "$(digest "$target")" = "$expected" ] || exit 1
        if [ -f "$TX/$i.mount" ]; then
            [ "$(cat "$TX/$i.mount")" = "$mounts" ] || exit 1
        fi
        if error=$(LC_ALL=C umount "$target" 2>&1); then
            :
        else
            echo "$error" >&2
            case "$error" in *"Device or resource busy"*|*"target is busy"*) ;; *) exit 1 ;; esac
            # A running WebUI/app can still map this exact journalled NDK inode.
            # Detach only its file bind after full identity verification.
            [ "$target" = "$NDK_TARGET" ] || exit 1
            [ "$(cat "$TX/boot")" = "$(cat /proc/sys/kernel/random/boot_id)" ] || exit 1
            [ -f "$TX/$i.mount" ] && [ ! -L "$TX/$i.mount" ] || exit 1
            [ "$(cat "$TX/$i.mount")" = "$mounts" ] || exit 1
            [ "$(mount_ids "$target")" = "$mounts" ] || exit 1
            [ "$(identity "$TX/$i.new")" = "$source_id" ] || exit 1
            [ "$(identity "$target")" = "$source_id" ] || exit 1
            [ "$(digest "$target")" = "$expected" ] || exit 1
            umount -l "$target" || exit 1
        fi
    fi
    if [ "$(cat "$TX/boot")" = "$(cat /proc/sys/kernel/random/boot_id)" ]; then
        stock_path "$target" "$original" || exit 1
        [ "$(identity "$target")" = "$old_id" ] || exit 1
    else
        # Prior-boot recovery after reboot/OTA: bind is gone, verify stock file is regular and unmounted.
        stock_path "$target" - || exit 1
    fi
    echo "RESTORED $target $original"
)
restore_file() (
    i=$1 target=$2 expected=$3 original=$4 source_id=$5 old_id=$6
    [ ! -L "$target" ] || exit 1
    cleanup=$TX/$i.legacy-cleanup
    if ! exists "$target" && exists "$cleanup"; then
        [ "${target%/*}" = "$ROOT" ] &&
            legacy_runtime_names | grep -Fxq "${target##*/}" || exit 1
        [ -f "$cleanup" ] && [ ! -L "$cleanup" ] &&
            [ "$(stat -c '%u:%a' "$cleanup")" = 0:600 ] || exit 1
        exit 0
    fi
    current=$(identity "$target" 2>/dev/null || echo -)
    if [ "$current" = "$source_id" ] &&
       { [ "$source_id" = - ] || [ "$(digest "$target")" = "$expected" ]; }; then
        if [ "$old_id" = - ]; then
            rm "$target" || exit 1
        else
            [ "$(identity "$TX/$i.old")" = "$old_id" ] && [ "$(digest "$TX/$i.old")" = "$original" ] || exit 1
            mv -fT "$TX/$i.old" "$target" || exit 1
        fi
    fi
    [ "$(identity "$target" 2>/dev/null || echo -)" = "$old_id" ] || exit 1
    [ "$old_id" = - ] || [ "$(digest "$target")" = "$original" ]
)
rollback_transaction() (
    secure_tx || exit 1
    awk '{row[NR]=$0} END {for (i=NR;i;i--) print row[i]}' "$TX/rows" > "$TX/reverse" || exit 1
    ok=0
    while read -r i kind target expected original source_id old_id; do
        [ -f "$TX/$i.intent" ] || continue
        case "$kind" in
            bind) restore_target "$i" "$target" "$expected" "$original" "$source_id" "$old_id" ;;
            file|setting|remove) restore_file "$i" "$target" "$expected" "$original" "$source_id" "$old_id" ;;
        esac || { echo "ROLLBACK_REFUSED $target" >&2; ok=1; }
    done < "$TX/reverse"
    exit "$ok"
)
retire_transaction() (
    secure_tx || exit 1
    retired=$(mktemp -d "$ROOT/.v85-retired.XXXXXX") || exit 1
    mv "$TX" "$retired/transaction" || exit 1
    rm -rf "$retired"
)
active_transaction() (
    secure_tx || exit 1
    [ "$(cat "$TX/boot")" = "$(cat /proc/sys/kernel/random/boot_id)" ] || exit 1
    checked=0
    while read -r i kind target expected original source_id old_id; do
        row_active "$i" "$kind" "$target" "$expected" "$source_id" || exit 1
        checked=$((checked+1))
    done < "$TX/rows"
    [ "$checked" -gt 0 ]
)
ready_receipt() (
    pid=$1
    secure_tx || exit 1
    ! exists "$ROOT/recovery-pending" && [ "$(getprop persist.vendor.camera.maxRAWSizes)" = 55 ] || exit 1
    receipt=$ROOT/runtime-ready
    [ -f "$receipt" ] && [ ! -L "$receipt" ] && [ "$(stat -c '%u:%a' "$receipt")" = 0:600 ] || exit 1
    name=$(cat "$TX/profile")
    plan=$(profile_plan "$name") || exit 1
    plan_sha=$(digest "$plan")
    [ "$plan_sha" = "$(cat "$TX/profile-sha")" ] || exit 1
    [ "$(cat "$ROOT/runtime-profile")" = "$name" ] || exit 1
    boot=$(cat /proc/sys/kernel/random/boot_id)
    service_pid=$(provider_pid)
    [ "$(cat "$receipt")" = "v85 $boot $name $plan_sha $pid $service_pid $(digest "$TX/rows")" ] || exit 1
    active_transaction && profile_provider_mapped "$service_pid"
)
