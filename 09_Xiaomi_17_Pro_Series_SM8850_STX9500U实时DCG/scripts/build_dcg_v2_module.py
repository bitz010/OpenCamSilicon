#!/usr/bin/env python3
"""Build Xiaomi 17 Pro (pandora) + 17 Pro Max (popsicle) STX9500U Real-Time DCG Control v2.2 KernelSU module:
  - Fixes all P0/P1 findings from joint audit with 6.3 Astra:
    * pandora_dcgctl v2.2 checks exact col-5 /proc/1/mountinfo + live camera provider mountinfo/maps
    * dcg16.sh uses /data/vendor/camera/.pandora_stage with exact target uid/gid/mode/SELinux context,
      checked `mount --bind` + rollback, explicit nsenter discovery, `setprop ctl.restart vendor.camera-provider`
    * service.sh logs cleanly to /data/vendor/camera/pandora_dcg_boot.log with provider wait + 3 retries
    * customize.sh & launch-overlay stream-install APK whenever installed versionCode < 220
    * Standalone APK (v2.2.0) shows explicit Root-denied errors (never fakes "未挂载") and exposes Mount On/Off + Diagnostics
    * Relaxed device/ROM-version gate preserved per user request
"""
from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT_DIR = ROOT / "ksu_dcg16_lock"
MOD_DIR = OUT_DIR / "module"
ZIP_PATH = OUT_DIR / "xiaomi17pro-series-stx9500u-dcg-control-v2.2.zip"

NDK_BIN = Path(os.environ.get("ANDROID_NDK_LLVM_BIN", "android-ndk-llvm-bin"))
CLANG = NDK_BIN / "clang.exe"
STRIP = NDK_BIN / "llvm-strip.exe"

import patch_so_realtime
sys.path.insert(0, str(ROOT / "overlay_app"))
import build_overlay_apk


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_lf(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.replace("\r\n", "\n").encode("utf-8"))


def build_dcgctl() -> Path:
    src = ROOT / "pandora_dcgctl.c"
    out = MOD_DIR / "bin/pandora_dcgctl"
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.check_call([
        str(CLANG),
        "--target=aarch64-linux-android35",
        "-O2", "-Wall", "-Wextra", "-Werror",
        "-fPIE", "-pie",
        str(src), "-lm",
        "-o", str(out),
    ])
    subprocess.check_call([str(STRIP), "--strip-all", str(out)])
    print(f"[CTL OK] {out} ({out.stat().st_size:,} bytes)")
    return out


def main() -> None:
    patched = patch_so_realtime.main()
    p_ofilm = patched["com.qti.sensor.pandora_ofilm_stx9500u_wide_i.so"]
    p_sunny = patched["com.qti.sensor.pandora_sunny_stx9500u_wide_ii.so"]
    m_ofilm = patched["com.qti.sensor.popsicle_ofilm_stx9500u_wide_i.so"]
    m_semco = patched["com.qti.sensor.popsicle_semco_stx9500u_wide_ii.so"]

    ctl_bin = build_dcgctl()
    apk_path = build_overlay_apk.main()

    write_lf(
        MOD_DIR / "module.prop",
        """id=pandora_stx9500u_dcg16_lock
name=Xiaomi 17 Pro / Pro Max STX9500U Real-Time DCG Control
version=v2.2.0
versionCode=220
author=OpenCamSilicon
description=Unified reversible bind-mount for Xiaomi 17 Pro (pandora) & 17 Pro Max (popsicle) STX9500U with real-time DCG ratio (Auto/1x-16x) & LOFIC floor (Stock 1.4x/1x-4x) + KSU WebUI + Apple-rounded floating overlay APK.
""",
    )
    write_lf(MOD_DIR / "skip_mount", "")

    write_lf(
        MOD_DIR / "customize.sh",
        """#!/system/bin/sh
SKIPUNZIP=0
ui_print "- Xiaomi 17 Pro / Pro Max STX9500U Real-Time DCG Control v2.2.0"

DEV="$(getprop ro.product.vendor.device)"
[ -z "$DEV" ] && DEV="$(getprop ro.product.device)"
ui_print "  [INFO] Device: ${DEV:-unknown} (device/ROM-version hard gate disabled)"

FOUND=0
for name in \
    com.qti.sensor.pandora_ofilm_stx9500u_wide_i.so \
    com.qti.sensor.pandora_sunny_stx9500u_wide_ii.so \
    com.qti.sensor.popsicle_ofilm_stx9500u_wide_i.so \
    com.qti.sensor.popsicle_semco_stx9500u_wide_ii.so; do
    if [ -f "/odm/lib64/camera/$name" ]; then
        ui_print "  [OK] Matched target: $name"
        FOUND=$((FOUND + 1))
    fi
done
[ "$FOUND" -eq 0 ] && ui_print "  [WARN] No pandora/popsicle STX9500U library currently in /odm/lib64/camera."

set_perm_recursive "$MODPATH" 0 0 0755 0644
set_perm "$MODPATH/dcg16.sh" 0 0 0755
set_perm "$MODPATH/action.sh" 0 0 0755
set_perm "$MODPATH/service.sh" 0 0 0755
set_perm "$MODPATH/bin/pandora_dcgctl" 0 0 0755

APK="$MODPATH/controller/Pandora-DCG-Overlay.apk"
if [ -f "$APK" ]; then
    SZ="$(wc -c < "$APK" 2>/dev/null || echo 0)"
    ui_print "- Installing/Upgrading Floating Overlay App v2.2.0 ($SZ B)..."
    OUT="$(pm install -r -S "$SZ" < "$APK" 2>&1 || pm install -r "$APK" 2>&1 || true)"
    ui_print "  $OUT"
fi

ui_print "- Install complete! Remember to grant Root to '17P/PM DCG 悬浮控' in KernelSU."
""",
    )

    write_lf(
        MOD_DIR / "dcg16.sh",
        f"""#!/system/bin/sh
# Unified reversible controller v2.2.0 for Xiaomi 17 Pro (pandora) & 17 Pro Max (popsicle)
set -u
export PATH="/system/bin:/vendor/bin:/data/adb/ksu/bin:/data/adb/ap/bin:/data/adb/magisk:$PATH"
MODDIR="${{0%/*}}"
STATE_FILE="$MODDIR/.enabled"
CTRL_STATE="$MODDIR/.ctrl_state"
CTL_BIN="$MODDIR/bin/pandora_dcgctl"
STAGE_DIR="/data/vendor/camera/.pandora_stage"
BOOT_LOG="/data/vendor/camera/pandora_dcg_boot.log"
OVERLAY_APK="$MODDIR/controller/Pandora-DCG-Overlay.apk"
OVERLAY_PKG="com.pandora.dcgcontrol"
OVERLAY_VERCODE=220

TARGETS="
com.qti.sensor.pandora_ofilm_stx9500u_wide_i.so:{p_ofilm}
com.qti.sensor.pandora_sunny_stx9500u_wide_ii.so:{p_sunny}
com.qti.sensor.popsicle_ofilm_stx9500u_wide_i.so:{m_ofilm}
com.qti.sensor.popsicle_semco_stx9500u_wide_ii.so:{m_semco}
"

find_nsenter() {{
    for p in /system/bin/nsenter /vendor/bin/nsenter; do
        [ -x "$p" ] && {{ printf '%s\n' "$p"; return 0; }}
    done
    for bb in /data/adb/ksu/bin/busybox /data/adb/ap/bin/busybox /data/adb/magisk/busybox; do
        if [ -x "$bb" ] && "$bb" --list 2>/dev/null | grep -qx nsenter; then
            printf '%s nsenter\n' "$bb"
            return 0
        fi
    done
    return 1
}}

if [ "${{1:-}}" = "--in-init-ns" ]; then
    shift
else
    NS="$(find_nsenter || true)"
    if [ -n "$NS" ]; then
        exec $NS -t 1 -m -- /system/bin/sh "$0" --in-init-ns "$@"
    fi
fi

sha_of() {{
    out="$(sha256sum "$1" 2>/dev/null)" || return 1
    printf '%s\n' "${{out%% *}}"
}}

is_mounted_pid1() {{
    awk -v t="$1" '$5 == t {{found=1}} END {{exit !found}}' /proc/1/mountinfo 2>/dev/null
}}

ensure_ctrl_initialized() {{
    mkdir -p /data/vendor/camera || return 1
    if [ -f "$CTRL_STATE" ]; then
        set -- $(cat "$CTRL_STATE")
        if [ "$#" -ge 4 ]; then
            "$CTL_BIN" set "$1" "$2" "$3" "$4" >/dev/null || return 1
            return 0
        fi
    fi
    "$CTL_BIN" set fixed 16.00 stock 1.40 >/dev/null || return 1
}}

restart_camera_provider() {{
    old_pid="$(pidof vendor.qti.camera.provider-service_64 2>/dev/null || true)"
    setprop ctl.restart vendor.camera-provider 2>/dev/null || true
    i=0
    while [ "$i" -lt 16 ]; do
        cur_pid="$(pidof vendor.qti.camera.provider-service_64 2>/dev/null || true)"
        if [ -n "$cur_pid" ] && [ "$cur_pid" != "$old_pid" ]; then
            return 0
        fi
        sleep 0.5 2>/dev/null || sleep 1
        i=$((i + 1))
    done
    # Fallback only if init restart did not rotate provider PID
    if [ -n "$old_pid" ]; then
        kill -TERM "$old_pid" 2>/dev/null || true
        sleep 1
    fi
}}

stage_and_mount_one() {{
    name="$1"; patch="$2"
    src="$MODDIR/payload/$name"
    tgt="/odm/lib64/camera/$name"
    [ -f "$src" ] && [ -f "$tgt" ] || return 2

    src_sha="$(sha_of "$src")" || {{ echo "ERR: cannot hash $src"; return 1; }}
    [ "$src_sha" = "$patch" ] || {{ echo "ERR: payload SHA mismatch on $name"; return 1; }}

    if is_mounted_pid1 "$tgt"; then
        cur_sha="$(sha_of "$tgt" || true)"
        if [ "$cur_sha" = "$patch" ]; then
            echo "  [OK] already mounted: $name"
            return 0
        fi
        echo "ERR: foreign mount already present on $tgt (sha=$cur_sha), refusing to overwrite"
        return 1
    fi

    # Copy target exact uid/gid/mode/SELinux context (17 Ultra live-verified pattern)
    details="$(stat -c '%u %g %a %C' "$tgt" 2>/dev/null || true)"
    uid=0; gid=0; mode=644; ctx="u:object_r:vendor_file:s0"
    if [ -n "$details" ]; then
        set -- $details
        uid="${{1:-0}}"; gid="${{2:-0}}"; mode="${{3:-644}}"; ctx="${{4:-u:object_r:vendor_file:s0}}"
    fi

    mkdir -p "$STAGE_DIR" || {{ echo "ERR: mkdir $STAGE_DIR failed"; return 1; }}
    chmod 0755 "$STAGE_DIR" || true
    stage="$STAGE_DIR/$name"
    cp -f "$src" "$stage" || {{ echo "ERR: cp $name to stage failed"; return 1; }}
    chown "$uid:$gid" "$stage" || {{ echo "ERR: chown $uid:$gid failed on $stage"; return 1; }}
    chmod "$mode" "$stage" || {{ echo "ERR: chmod $mode failed on $stage"; return 1; }}
    chcon "$ctx" "$stage" || {{ echo "ERR: chcon $ctx failed on $stage"; return 1; }}

    mount --bind "$stage" "$tgt" || mount -o bind "$stage" "$tgt" || {{ echo "ERR: mount --bind failed on $tgt"; return 1; }}
    mount -o remount,ro,bind "$tgt" 2>/dev/null || true

    # Post-mount verification
    if ! is_mounted_pid1 "$tgt"; then
        echo "ERR: post-mount verify failed (not in /proc/1/mountinfo): $tgt"
        return 1
    fi
    got_sha="$(sha_of "$tgt" || true)"
    if [ "$got_sha" != "$patch" ]; then
        echo "ERR: post-mount SHA mismatch on $tgt (got $got_sha, want $patch)"
        umount "$tgt" 2>/dev/null || true
        return 1
    fi
    echo "  [MOUNTED] $name (ctx=$ctx sha=${{got_sha%%????????*}}...)"
    return 0
}}

umount_one() {{
    tgt="/odm/lib64/camera/$1"
    if is_mounted_pid1 "$tgt"; then
        umount "$tgt" 2>/dev/null || umount -l "$tgt" 2>/dev/null || {{ echo "ERR: umount failed on $tgt"; return 1; }}
    fi
    return 0
}}

cmd_on() {{
    mounted_ok=0
    mounted_list=""
    failed=0
    for entry in $TARGETS; do
        name="${{entry%%:*}}"
        patch="${{entry##*:}}"
        stage_and_mount_one "$name" "$patch"
        rc=$?
        if [ "$rc" -eq 0 ]; then
            mounted_ok=$((mounted_ok + 1))
            mounted_list="$mounted_list $name"
        elif [ "$rc" -eq 1 ]; then
            failed=1
            break
        fi
    done

    if [ "$failed" -ne 0 ] || [ "$mounted_ok" -eq 0 ]; then
        for n in $mounted_list; do
            umount_one "$n" || true
        done
        [ "$mounted_ok" -eq 0 ] && [ "$failed" -eq 0 ] && echo "ERR: no pandora/popsicle STX9500U library found in /odm/lib64/camera"
        return 1
    fi

    if ! ensure_ctrl_initialized; then
        echo "ERR: failed to initialize /data/vendor/camera/pandora_dcg_ctrl.bin"
        return 1
    fi
    echo 1 > "$STATE_FILE"
    restart_camera_provider
    cmd_status
    return 0
}}

cmd_off() {{
    err=0
    for entry in $TARGETS; do
        name="${{entry%%:*}}"
        umount_one "$name" || err=1
    done
    rm -f "$STATE_FILE"
    restart_camera_provider
    cmd_status
    return "$err"
}}

cmd_status() {{
    echo "=== Xiaomi 17 Pro / Pro Max STX9500U Real-Time DCG v2.2.0 ==="
    echo "  device=$(getprop ro.product.vendor.device) uid=$(id -u) pid1_ns=$(readlink /proc/1/ns/mnt 2>/dev/null || echo ?)"
    prov_pid="$(pidof vendor.qti.camera.provider-service_64 2>/dev/null || true)"
    echo "  provider_pid=${{prov_pid:-none}}"
    for entry in $TARGETS; do
        name="${{entry%%:*}}"
        tgt="/odm/lib64/camera/$name"
        if [ -f "$tgt" ]; then
            st="STOCK"
            is_mounted_pid1 "$tgt" && st="MOUNTED"
            sh="$(sha_of "$tgt" || echo err)"
            echo "  $name: $st (sha256=$(printf '%s' "$sh" | cut -c1-16))"
        fi
    done
    if [ -f /data/vendor/camera/pandora_dcg_ctrl.bin ]; then
        echo "  ctrl: $(ls -lZ /data/vendor/camera/pandora_dcg_ctrl.bin 2>/dev/null || ls -l /data/vendor/camera/pandora_dcg_ctrl.bin)"
    else
        echo "  ctrl: missing (stock passthrough)"
    fi
    if [ -f "$BOOT_LOG" ]; then
        echo "  boot_log: $(tail -n 3 "$BOOT_LOG" 2>/dev/null | tr '\n' ' ')"
    fi
    "$CTL_BIN" get 2>&1 || true
}}

install_or_upgrade_overlay() {{
    [ -f "$OVERLAY_APK" ] || {{ echo "ERR: missing $OVERLAY_APK"; return 1; }}
    cur_vc="$(dumpsys package "$OVERLAY_PKG" 2>/dev/null | awk -F= '/versionCode=/{{print $2; exit}}' | awk '{{print $1}}')"
    if [ -z "$cur_vc" ] || [ "$cur_vc" -lt "$OVERLAY_VERCODE" ] 2>/dev/null; then
        sz="$(wc -c < "$OVERLAY_APK")"
        pm install -r -S "$sz" < "$OVERLAY_APK" || pm install -r "$OVERLAY_APK" || return 1
    fi
    appops set "$OVERLAY_PKG" SYSTEM_ALERT_WINDOW allow 2>/dev/null || true
}}

cmd_launch_overlay() {{
    install_or_upgrade_overlay || return 1
    am start -n "$OVERLAY_PKG/.MainActivity" --ez overlay true
}}

case "${{1:-status}}" in
    on) cmd_on ;;
    off) cmd_off ;;
    status) cmd_status ;;
    get) "$CTL_BIN" get ;;
    set)
        shift
        mkdir -p /data/vendor/camera
        "$CTL_BIN" set "$@"
        ;;
    install-overlay) install_or_upgrade_overlay ;;
    launch-overlay) cmd_launch_overlay ;;
    *)
        echo "Usage: $0 on | off | status | get | set <auto|fixed> <dcg> <stock|custom> <lofic> | install-overlay | launch-overlay"
        exit 2
        ;;
esac
""",
    )

    write_lf(
        MOD_DIR / "service.sh",
        """#!/system/bin/sh
MODDIR="${0%/*}"
LOG="/data/vendor/camera/pandora_dcg_boot.log"
[ ! -e "$MODDIR/disable" ] && [ ! -e "$MODDIR/remove" ] || exit 0

i=0
while [ "$(getprop sys.boot_completed)" != "1" ] && [ "$i" -lt 60 ]; do
    sleep 2
    i=$((i + 1))
done

mkdir -p /data/vendor/camera 2>/dev/null || true
echo "[boot] $(date 2>/dev/null || echo now) boot_completed=$(getprop sys.boot_completed)" > "$LOG"

# Wait up to 20s for camera provider to initialize
j=0
while [ -z "$(pidof vendor.qti.camera.provider-service_64 2>/dev/null || true)" ] && [ "$j" -lt 10 ]; do
    sleep 2
    j=$((j + 1))
done

if [ ! -f "$MODDIR/.initialized" ]; then
    echo 1 > "$MODDIR/.enabled"
    echo 1 > "$MODDIR/.initialized"
fi

if [ -f "$MODDIR/.enabled" ]; then
    attempt=1
    while [ "$attempt" -le 3 ]; do
        echo "[boot] attempt $attempt..." >> "$LOG"
        if sh "$MODDIR/dcg16.sh" on >> "$LOG" 2>&1; then
            echo "[boot] OK on attempt $attempt" >> "$LOG"
            break
        fi
        sleep 3
        attempt=$((attempt + 1))
    done
fi
""",
    )

    write_lf(
        MOD_DIR / "action.sh",
        """#!/system/bin/sh
MODDIR="${0%/*}"
if "$MODDIR/bin/pandora_dcgctl" get 2>/dev/null | grep -q '"mounted":true'; then
    sh "$MODDIR/dcg16.sh" off
else
    sh "$MODDIR/dcg16.sh" on
fi
""",
    )

    write_lf(
        MOD_DIR / "README.md",
        f"""# Xiaomi 17 Pro (`pandora`) & 17 Pro Max (`popsicle`) STX9500U Real-Time DCG Control v2.2.0

## v2.2.0 核心修复（与 6.3 Astra 联合审计闭环）
1. **不再把 Root 未授权/桥接错误伪装成「未挂载 (原厂)」**：独立 APK 与 WebUI 明确显示红标 `未获 Root / 连接失败` 与完整错误信息，并在独立 APK 中直接开放 `启用实时挂载 (On)`、`原厂还原 (Off)` 与实时诊断日志。
2. **多命名空间真实状态验证**：`pandora_dcgctl` 精确匹配第 5 列校验 `/proc/1/mountinfo` + 运行中 `vendor.qti.camera.provider-service_64` 的 `mountinfo` 与 `/proc/<pid>/maps` 映射。
3. **17 Ultra 同款暂存挂载链**：将补丁 `.so` 暂存到 `/data/vendor/camera/.pandora_stage/`，按目标原厂 `stat -c '%u %g %a %C'` 精确复刻属主/权限/SELinux 标签（移除 Toybox 不支持的 `chcon --reference`），严格检查 `mount --bind` 与挂载后 SHA-256，失败自动回滚不误报成功；使用 `setprop ctl.restart vendor.camera-provider` 优雅重载。
4. **自动覆盖升级旧版悬浮窗 APK**：检测已安装 `versionCode < 220` 时自动流式升级，彻底杜绝混装旧版 v2.0 UI。
""",
    )

    if ZIP_PATH.exists():
        ZIP_PATH.unlink()
    with zipfile.ZipFile(ZIP_PATH, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(MOD_DIR.rglob("*")):
            if p.is_dir():
                continue
            rel = p.relative_to(MOD_DIR).as_posix()
            zf.write(p, rel)

    sums = [
        f"{sha256_file(ZIP_PATH)}  {ZIP_PATH.name}",
        f"{sha256_file(apk_path)}  Pandora-DCG-Overlay.apk",
        f"{sha256_file(ctl_bin)}  pandora_dcgctl",
        f"{p_ofilm}  com.qti.sensor.pandora_ofilm_stx9500u_wide_i.so",
        f"{p_sunny}  com.qti.sensor.pandora_sunny_stx9500u_wide_ii.so",
        f"{m_ofilm}  com.qti.sensor.popsicle_ofilm_stx9500u_wide_i.so",
        f"{m_semco}  com.qti.sensor.popsicle_semco_stx9500u_wide_ii.so",
    ]
    write_lf(OUT_DIR / "SHA256SUMS", "\n".join(sums) + "\n")
    print(f"[ZIP OK] {ZIP_PATH} ({ZIP_PATH.stat().st_size:,} bytes, sha256={sha256_file(ZIP_PATH)})")


if __name__ == "__main__":
    main()
