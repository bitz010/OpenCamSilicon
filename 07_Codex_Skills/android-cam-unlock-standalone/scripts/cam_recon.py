#!/usr/bin/env python3
"""Portable Android camera recon & read-only streaming artifact puller (v7.2).

Upgrades in v7.2:
- Preserves FULL stream lists (yuv420, private, raw16, raw10, raw12, rawPrivate) — never drops 1080p/4K tiers!
- Parses `android.control.availableHighSpeedVideoConfigurations` (HFR 1080p120/240, 4K120, etc.)
  and `android.lens.facing` (front/back/external) + exact `android.logicalMultiCamera.physicalIds`.
- Strict SoC-only platform classification (`ro.board.platform`, `ro.hardware`, `ro.soc.model`) — never matches product/fingerprint strings.
- Inventories MediaTek kernel `imgsensor` modules & `media_profiles*.xml` in addition to Qualcomm CamX files.
- Refuses silent truncation when `--max-pull` is exceeded unless `--allow-partial-pull` is explicitly passed.
- Binary UTF-8 LF stdin + read-only `adb exec-out` tar streaming + EOF-drained `dumpsys` + provider PID guard.
"""

from __future__ import annotations

import argparse
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile


FACING_MAP = {0: "front", 1: "back", 2: "external"}


def find_adb() -> str:
    found = shutil.which("adb")
    if found:
        return found
    candidates = [
        Path.home() / "adb" / "platform-tools" / "adb.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Android" / "Sdk" / "platform-tools" / "adb.exe",
        Path(os.environ.get("USERPROFILE", "")) / "adb" / "platform-tools" / "adb.exe",
    ]
    for path in candidates:
        if path.is_file():
            return str(path)
    raise RuntimeError("adb executable not found in PATH or common Windows locations")


def run_adb_bytes(
    adb: str,
    serial: str | None,
    args: list[str],
    timeout: int = 90,
    stdin_bytes: bytes | None = None,
) -> subprocess.CompletedProcess:
    cmd = [adb]
    if serial:
        cmd.extend(["-s", serial])
    cmd.extend(args)
    return subprocess.run(cmd, input=stdin_bytes, capture_output=True, text=False, timeout=timeout)


def pick_serial(adb: str, requested: str | None) -> str:
    res = run_adb_bytes(adb, None, ["devices"], timeout=20)
    out = res.stdout.decode("utf-8", errors="replace")
    devices = []
    for line in out.splitlines()[1:]:
        parts = line.strip().split()
        if len(parts) >= 2 and parts[1] == "device":
            devices.append(parts[0])
    if requested:
        if requested not in devices:
            raise RuntimeError(f"Requested serial {requested!r} not online; available: {devices}")
        return requested
    if not devices:
        raise RuntimeError("No authorized ADB devices connected")
    if len(devices) > 1:
        raise RuntimeError(f"Multiple ADB devices connected ({devices}); pass --serial <id>")
    return devices[0]


def adb_su(adb: str, serial: str, script: str, timeout: int = 60, require_root: bool = True) -> str:
    """Execute LF-only sh script as root via binary stdin (zero CRLF / zero quoting bugs)."""
    lf_script = script.replace("\r\n", "\n").replace("\r", "\n").rstrip("\n") + "\nexit\n"
    res = run_adb_bytes(adb, serial, ["shell", "su", "-c", "sh"], timeout=timeout, stdin_bytes=lf_script.encode("utf-8"))
    stdout = res.stdout.decode("utf-8", errors="replace").replace("\r\n", "\n")
    stderr = res.stderr.decode("utf-8", errors="replace").replace("\r\n", "\n")
    if res.returncode != 0 and require_root:
        raise RuntimeError(f"adb su command exited {res.returncode}: {stderr.strip() or stdout[:200]}")
    return stdout


def classify_platform(props: dict[str, str]) -> str:
    """Classify SoC strictly from SoC/board properties with word boundaries (never matches 'sun' inside 'samsung')."""
    soc_vals = " ".join(props.get(k, "") for k in ("ro.board.platform", "ro.hardware", "ro.soc.model")).lower()
    if re.search(r"\b(qcom|qualcomm|kalama|pineapple|sun|canoe|lahaina|taro|kona)\b|\b(msm|sdm|sm[678]\d{2,3})[a-z0-9_]*\b", soc_vals):
        return "qualcomm"
    if re.search(r"\b(mediatek|dimensity)\b|\bmt[68]\d{3}[a-z0-9_]*\b", soc_vals):
        return "mediatek"
    return "unknown"


def _add_unique(lst: list[str], val: str) -> None:
    if val not in lst:
        lst.append(val)


def _parse_stream_entries(blob: str) -> dict:
    """Parse stream configurations keeping ALL sizes and ALL formats distinct."""
    res: dict[str, list[str]] = {
        "raw16": [], "raw10": [], "raw12": [], "rawPrivate": [],
        "private": [], "yuv420": [], "otherOutputs": [],
    }
    matched_any = False

    def record(fmt_key: str, w: int, h: int) -> None:
        sz = f"{w}x{h}"
        if fmt_key in res:
            _add_unique(res[fmt_key], sz)
        else:
            _add_unique(res["otherOutputs"], f"{fmt_key}:{sz}")

    name_to_key = {
        "RAW16": "raw16", "RAW_SENSOR": "raw16", "RAW10": "raw10",
        "RAW12": "raw12", "RAW_PRIVATE": "rawPrivate",
        "IMPLEMENTATION_DEFINED": "private", "YUV_420_888": "yuv420",
    }
    id_to_key = {
        32: "raw16", 34: "private", 35: "yuv420", 36: "rawPrivate", 37: "raw10", 38: "raw12",
    }

    for m in re.finditer(r"\[([A-Z0-9_]+)[^\]]*?(\d+)\s*[x,]\s*(\d+)[^\]]*OUTPUT", blob):
        matched_any = True
        record(name_to_key.get(m.group(1), m.group(1)), int(m.group(2)), int(m.group(3)))

    for m in re.finditer(r"\[(\d+)\s+(\d+)\s+(\d+)\s+(OUTPUT|0)\s*\]", blob):
        matched_any = True
        fmt_id, w, h = int(m.group(1)), int(m.group(2)), int(m.group(3))
        record(id_to_key.get(fmt_id, f"fmt{fmt_id}"), w, h)

    if not matched_any:
        nums = [int(x) for x in re.findall(r"-?\d+", blob)]
        if len(nums) >= 4 and len(nums) % 4 == 0:
            for i in range(0, len(nums), 4):
                fmt_id, w, h, direction = nums[i : i + 4]
                if direction == 0:
                    record(id_to_key.get(fmt_id, f"fmt{fmt_id}"), w, h)
    return res


def _parse_min_durations(blob: str) -> dict[str, dict[str, int]]:
    """Parse availableMinFrameDurations 4-tuples even when AOSP splits int64 entries across 2 lines."""
    id_to_key = {32: "raw16", 34: "private", 35: "yuv420", 36: "rawPrivate", 37: "raw10", 38: "raw12"}
    out: dict[str, dict[str, int]] = {}
    nums = [int(x) for x in re.findall(r"-?\d+", blob)]
    if len(nums) >= 4:
        for i in range(0, len(nums) - 3, 4):
            fmt_id, w, h, dur_ns = nums[i : i + 4]
            if w <= 0 or h <= 0 or dur_ns < 0:
                continue
            fkey = id_to_key.get(fmt_id, f"fmt{fmt_id}")
            sz = f"{w}x{h}"
            bucket = out.setdefault(fkey, {})
            if sz not in bucket or dur_ns < bucket[sz]:
                bucket[sz] = dur_ns
    return out


def _parse_high_speed_configs(blob: str) -> list[dict]:
    """Parse android.control.availableHighSpeedVideoConfigurations (5-tuples: w, h, fpsMin, fpsMax, batch)."""
    nums = [int(x) for x in re.findall(r"-?\d+", blob)]
    configs = []
    if len(nums) >= 5:
        for i in range(0, len(nums) - 4, 5):
            w, h, fmin, fmax, batch = nums[i : i + 5]
            if w > 0 and h > 0 and fmax > 0:
                configs.append({"size": f"{w}x{h}", "fpsMin": fmin, "fpsMax": fmax, "batchSize": batch})
    return configs


def _normalize_cam_id(raw_header: str) -> str:
    """Extract clean camera ID from HAL device title while keeping raw header separately."""
    m = re.search(r"/([0-9A-Za-z_.-]+)\s*(?:\(|$)", raw_header)
    if m:
        return m.group(1)
    return raw_header.strip().split()[0]


def summarize_dumpsys(text: str) -> dict:
    """Exact-tag parser for Camera2 static metadata (v7.2: full sizes, HFR, facing, physical IDs, declared count)."""
    cameras = []
    cur = None
    active_tag: str | None = None
    buf_lines: list[str] = []

    exact_tags = {
        "android.scaler.availableStreamConfigurations": "streams",
        "android.scaler.availableStreamConfigurationsMaximumResolution": "maxResStreams",
        "android.scaler.availableMinFrameDurations": "minDurations",
        "android.scaler.availableMinFrameDurationsMaximumResolution": "maxResMinDurations",
        "android.control.aeAvailableTargetFpsRanges": "fps",
        "android.control.availableHighSpeedVideoConfigurations": "hfrConfigs",
        "android.sensor.info.sensitivityRange": "iso",
        "android.sensor.maxAnalogSensitivity": "maxAnalogIso",
        "android.sensor.info.exposureTimeRange": "exp",
        "android.sensor.info.activeArraySize": "array",
        "android.lens.facing": "facing",
        "android.logicalMultiCamera.physicalIds": "physicalIds",
    }

    def flush_tag() -> None:
        nonlocal active_tag, buf_lines
        if cur is None or active_tag is None:
            active_tag = None
            buf_lines = []
            return
        blob = " ".join(buf_lines)
        nums = [int(x) for x in re.findall(r"-?\d+", blob)]
        if active_tag == "streams":
            parsed = _parse_stream_entries(blob)
            cur["raw16"] = parsed["raw16"]
            cur["raw10"] = parsed["raw10"]
            cur["raw12"] = parsed["raw12"]
            cur["rawPrivate"] = parsed["rawPrivate"]
            cur["yuvSizes"] = parsed["yuv420"]
            cur["privateSizes"] = parsed["private"]
            if parsed["yuv420"]:
                cur["maxYuv"] = max(parsed["yuv420"], key=lambda s: int(s.split("x")[0]) * int(s.split("x")[1]))
            if parsed["private"]:
                cur["maxPrivate"] = max(parsed["private"], key=lambda s: int(s.split("x")[0]) * int(s.split("x")[1]))
        elif active_tag == "maxResStreams":
            cur["maxResolutionStreams"] = _parse_stream_entries(blob)
        elif active_tag == "minDurations":
            cur["minFrameDurationsNs"] = _parse_min_durations(blob)
        elif active_tag == "maxResMinDurations":
            cur["maxResMinFrameDurationsNs"] = _parse_min_durations(blob)
        elif active_tag == "fps" and len(nums) >= 2:
            cur["fpsRanges"] = [[nums[i], nums[i + 1]] for i in range(0, len(nums) - 1, 2)]
        elif active_tag == "hfrConfigs":
            cur["highSpeedVideoConfigs"] = _parse_high_speed_configs(blob)
        elif active_tag == "iso" and len(nums) >= 2:
            cur["sensitivityRange"] = nums[:2]
        elif active_tag == "maxAnalogIso" and len(nums) >= 1:
            cur["maxAnalogSensitivity"] = nums[0]
        elif active_tag == "exp" and len(nums) >= 2:
            cur["exposureTimeRange"] = nums[:2]
        elif active_tag == "array" and len(nums) >= 4:
            cur["activeArray"] = nums[:4]
        elif active_tag == "facing":
            low = blob.lower()
            if "front" in low:
                cur["facing"] = "front"
            elif "back" in low:
                cur["facing"] = "back"
            elif "external" in low:
                cur["facing"] = "external"
            elif nums:
                cur["facing"] = FACING_MAP.get(nums[0], f"unknown({nums[0]})")
        elif active_tag == "physicalIds":
            # Distinguish NUL-separated ASCII byte arrays (`[48 0 50 0]` or `[65 0 66 0]`) from readable ID lists (`[0 2 3 ]`)!
            if nums and 0 in nums and all(n == 0 or 32 <= n <= 126 for n in nums) and any(n >= 48 for n in nums):
                raw_s = bytes(nums).decode("ascii", errors="ignore")
                ids = [x for x in raw_s.split("\x00") if x]
                cur["physicalIds"] = ids
            else:
                cur["physicalIds"] = re.findall(r"[0-9A-Za-z_.-]+", blob)
        active_tag = None
        buf_lines = []

    tag_header_re = re.compile(r"^([A-Za-z][A-Za-z0-9_.]*)\s*\([^)]*\)\s*:")
    in_physical_sub = False
    for raw in text.splitlines():
        line = raw.rstrip()
        if re.match(r"^\s*(?:==\s*)?Physical camera\s+\S+\s+static information:", line, re.IGNORECASE):
            flush_tag()
            in_physical_sub = True
            continue
        m_cam = re.match(r"^\s*==\s*Camera HAL device\s+(.+?)\s+static information:\s*==", line)
        if not m_cam:
            m_cam = re.match(r"^\s*Camera\s+(\S+)\s+static information:", line)
        if m_cam:
            flush_tag()
            in_physical_sub = False
            if cur:
                cameras.append(cur)
            raw_hdr = m_cam.group(1).strip()
            cur = {
                "id": raw_hdr,
                "shortId": _normalize_cam_id(raw_hdr),
                "facing": "unknown",
                "physicalIds": [],
                "activeArray": None,
                "raw16": [],
                "raw10": [],
                "raw12": [],
                "rawPrivate": [],
                "yuvSizes": [],
                "privateSizes": [],
                "maxYuv": None,
                "maxPrivate": None,
                "maxResolutionStreams": None,
                "minFrameDurationsNs": {},
                "maxResMinFrameDurationsNs": {},
                "fpsRanges": [],
                "highSpeedVideoConfigs": [],
                "sensitivityRange": None,
                "maxAnalogSensitivity": None,
                "exposureTimeRange": None,
            }
            continue
        if cur is None or in_physical_sub:
            continue
        stripped = line.strip()
        m_hdr = tag_header_re.match(stripped)
        if m_hdr:
            flush_tag()
            active_tag = exact_tags.get(m_hdr.group(1))
            continue
        if stripped.startswith("=="):
            flush_tag()
            continue
        if active_tag is not None:
            if stripped.startswith("["):
                buf_lines.append(stripped)
            elif not stripped:
                flush_tag()

    flush_tag()
    if cur:
        cameras.append(cur)
    decl_m = re.search(r"Number of camera devices:\s*(\d+)", text)
    out = {"cameraCount": len(cameras), "cameras": cameras}
    if decl_m:
        out["declaredCameraCount"] = int(decl_m.group(1))
    return out


def stream_pull_readonly(adb: str, serial: str, out_dir: Path, files: list[str]) -> dict:
    clean_files = sorted({f.strip() for f in files if f.strip().startswith("/") and ".." not in f})
    if not clean_files:
        return {"pulledCount": 0, "requestedCount": 0, "files": [], "sha256": {}}

    safe_files = [f for f in clean_files if re.fullmatch(r"/[A-Za-z0-9._/@:+-]+", f)]
    skipped_unsafe = sorted(set(clean_files) - set(safe_files))
    quoted = " ".join(f"'{f}'" for f in safe_files)
    cmd_str = f"su -c \"tar -czf - {quoted} 2>/dev/null\""
    res = run_adb_bytes(adb, serial, ["exec-out", cmd_str], timeout=180)
    raw_tar = res.stdout
    if len(raw_tar) < 20 or raw_tar[:2] != b"\x1f\x8b":
        raise RuntimeError(f"Read-only exec-out tar stream failed (rc={res.returncode}, bytes={len(raw_tar)})")

    extract_dir = (out_dir / "pulled_files").resolve()
    extract_dir.mkdir(parents=True, exist_ok=True)
    extracted = []
    hashes = {}
    with tarfile.open(fileobj=io.BytesIO(raw_tar), mode="r:gz") as tf:
        for member in tf.getmembers():
            if not member.isfile():
                continue
            rel = Path(member.name.lstrip("/"))
            if ".." in rel.parts:
                raise RuntimeError(f"Unsafe tar member path rejected: {member.name!r}")
            dest = (extract_dir / rel).resolve()
            if extract_dir not in dest.parents:
                raise RuntimeError(f"Tar member escapes extract_dir: {member.name!r}")
            dest.parent.mkdir(parents=True, exist_ok=True)
            src = tf.extractfile(member)
            if src is None:
                continue
            data = src.read()
            dest.write_bytes(data)
            rel_posix = "/" + rel.as_posix()
            extracted.append(rel_posix)
            hashes[rel_posix] = sha256(data).hexdigest()

    missing = sorted(set(safe_files) - set(extracted))
    return {
        "mode": "readonly-exec-out-tar",
        "requestedCount": len(safe_files),
        "pulledCount": len(extracted),
        "missingRequested": missing,
        "skippedUnsafePaths": skipped_unsafe,
        "extractDir": str(extract_dir),
        "sha256": hashes,
    }


def query_provider_pids(adb: str, serial: str) -> list[str]:
    out = adb_su(adb, serial, "ps -A -o PID,NAME | grep -iE 'camera\\.provider|camerahalserver' || true")
    return [ln.strip() for ln in out.splitlines() if ln.strip()]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--serial", help="ADB device serial (optional if only one device connected)")
    ap.add_argument("--out", type=Path, required=True, help="Output directory (must be on a roomy non-C drive on Windows)")
    ap.add_argument("--pull-artifacts", action="store_true", help="Read-only stream-pull key camera binaries/configs")
    ap.add_argument("--max-pull", type=int, default=200, help="Max priority camera files to pull")
    ap.add_argument("--allow-partial-pull", action="store_true", help="Allow truncating pull list at --max-pull instead of failing")
    args = ap.parse_args()

    out_dir = args.out.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    adb = find_adb()
    serial = pick_serial(adb, args.serial)

    uid_out = adb_su(adb, serial, "id", require_root=True).strip()
    if "uid=0(" not in uid_out:
        raise RuntimeError(f"Root check failed (expected uid=0): {uid_out!r}")

    boot_id_before = adb_su(adb, serial, "cat /proc/sys/kernel/random/boot_id").strip()
    provider_before = query_provider_pids(adb, serial)

    prop_keys = [
        "ro.board.platform", "ro.hardware", "ro.soc.model", "ro.product.device",
        "ro.product.model", "ro.build.product", "ro.build.version.release",
        "ro.build.fingerprint", "ro.boot.product.vendor.sku", "persist.vendor.camera.maxRAWSizes",
    ]
    prop_script = "\n".join(f'printf "%s=%s\\n" "{k}" "$(getprop {k})"' for k in prop_keys)
    raw_props = adb_su(adb, serial, prop_script)
    props = {}
    for line in raw_props.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            props[k.strip()] = v.strip()

    prop_present = adb_su(adb, serial, "getprop | grep -q '^\\[persist\\.vendor\\.camera\\.maxRAWSizes\\]' && echo PRESENT || echo UNSET").strip()
    max_raw_val = props.get("persist.vendor.camera.maxRAWSizes", "")
    max_raw_state = "UNSET" if prop_present == "UNSET" else ("EMPTY" if max_raw_val == "" else f"SET:{max_raw_val}")

    platform = classify_platform(props)
    selinux = adb_su(adb, serial, "getenforce").strip()
    mounts = [
        ln for ln in adb_su(adb, serial, "mount").splitlines()
        if any(tok in ln.lower() for tok in ("camera", "sensormodule", "chromatix", "metastore", "cam_oc", "dcg16"))
    ]
    providers = [ln for ln in adb_su(adb, serial, "ps -A | grep -iE 'camera|camerahal|media\\.(hw|sw)codec' || true").splitlines() if ln.strip()]

    dumpsys_res = run_adb_bytes(adb, serial, ["shell", "dumpsys", "media.camera"], timeout=90)
    if dumpsys_res.returncode != 0 or len(dumpsys_res.stdout) < 500:
        raise RuntimeError(f"dumpsys media.camera failed (rc={dumpsys_res.returncode}, bytes={len(dumpsys_res.stdout)})")
    dumpsys_text = dumpsys_res.stdout.decode("utf-8", errors="replace").replace("\r\n", "\n")
    dumpsys_path = out_dir / "dumpsys_media_camera.txt"
    dumpsys_path.write_text(dumpsys_text, encoding="utf-8", newline="\n")
    dumpsys_sha = sha256(dumpsys_path.read_bytes()).hexdigest()
    camera_summary = summarize_dumpsys(dumpsys_text)
    if camera_summary["cameraCount"] == 0:
        raise RuntimeError("Parsed 0 cameras from dumpsys media.camera — check dumpsys format or camera provider health")

    if platform == "qualcomm":
        find_script = """
for d in /odm/lib64/camera /vendor/lib64/camera /vendor/lib64/hw /odm/etc/camera /vendor/etc/camera /odm/etc /vendor/etc; do
  [ -d "$d" ] || continue
  find "$d" -maxdepth 3 \\( -name '*sensormodule*.bin' -o -name 'com.qti.sensor.*.so' -o -name 'CameraHWConfiguration.config' -o -name 'media_codecs*.xml' -o -name 'media_profiles*.xml' -o -name 'camera.qcom.core.so' \\) 2>/dev/null
done | sort -u
"""
    elif platform == "mediatek":
        find_script = """
for d in /vendor/lib64 /odm/lib64 /vendor/etc /odm/etc /vendor/lib/modules /vendor_dlkm/lib/modules; do
  [ -d "$d" ] || continue
  find "$d" -maxdepth 3 \\( -name 'libmtkcam_metastore.so' -o -name 'libcam.halsensor*.so' -o -name 'libmtkcam_hal_core_featurepolicy.so' -o -name 'media_codecs*.xml' -o -name 'media_profiles*.xml' -o -name '*imgsensor*.ko' \\) 2>/dev/null
done | sort -u
"""
    else:
        find_script = """
for d in /odm/lib64 /vendor/lib64 /odm/etc /vendor/etc; do
  [ -d "$d" ] || continue
  find "$d" -maxdepth 3 \\( -name '*camera*' -o -name '*sensor*' -o -name 'media_codecs*.xml' -o -name 'media_profiles*.xml' \\) 2>/dev/null
done | sort -u | head -n 200
"""
    cam_files = [ln.strip() for ln in adb_su(adb, serial, find_script, timeout=60).splitlines() if ln.strip().startswith("/")]
    if not cam_files:
        raise RuntimeError("Camera file inventory returned 0 files — root find failed")
    (out_dir / "camera_files.txt").write_text("\n".join(cam_files) + "\n", encoding="utf-8", newline="\n")

    pulled = None
    omitted_from_pull: list[str] = []
    if args.pull_artifacts:
        priority = [
            f for f in cam_files if any(k in f for k in (
                "sensormodule", "com.qti.sensor.", "CameraHWConfiguration.config",
                "camera.qcom.core.so", "media_codecs", "media_profiles",
                "libmtkcam_metastore.so", "libcam.halsensor", "libmtkcam_hal_core_featurepolicy.so", "imgsensor",
            ))
        ]
        if len(priority) > args.max_pull:
            omitted_from_pull = priority[args.max_pull :]
            if not args.allow_partial_pull:
                raise RuntimeError(
                    f"Pull list ({len(priority)}) exceeds --max-pull={args.max_pull}; raise --max-pull or pass --allow-partial-pull"
                )
            priority = priority[: args.max_pull]
        pulled = stream_pull_readonly(adb, serial, out_dir, priority)
        pulled["omittedDueToMaxPull"] = omitted_from_pull

    boot_id_after = adb_su(adb, serial, "cat /proc/sys/kernel/random/boot_id").strip()
    provider_after = query_provider_pids(adb, serial)
    unexpected_restart = (boot_id_before != boot_id_after) or (provider_before != provider_after)

    report = {
        "schemaVersion": 7,
        "serial": serial,
        "platform": platform,
        "rootCheck": uid_out,
        "selinux": selinux,
        "bootIdBefore": boot_id_before,
        "bootIdAfter": boot_id_after,
        "providerPidsBefore": provider_before,
        "providerPidsAfter": provider_after,
        "unexpectedProviderRestart": unexpected_restart,
        "maxRAWSizesState": max_raw_state,
        "props": props,
        "activeCameraMounts": mounts,
        "cameraProcesses": providers,
        "cameraSummary": camera_summary,
        "inventoryCount": len(cam_files),
        "inventoryFile": f"{out_dir.name}/camera_files.txt" if out_dir.name == "recon" else "camera_files.txt",
        "dumpsysFile": f"{out_dir.name}/dumpsys_media_camera.txt" if out_dir.name == "recon" else "dumpsys_media_camera.txt",
        "dumpsysSha256": dumpsys_sha,
        "pulledArtifacts": pulled,
    }
    report_path = out_dir / "recon_summary.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8", newline="\n")
    baseline_path = (out_dir.parent / "01-baseline.json") if out_dir.name == "recon" else (out_dir / "01-baseline.json")
    baseline_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8", newline="\n")

    print(f"[recon v7] serial={serial} platform={platform} device={props.get('ro.product.device')} "
          f"android={props.get('ro.build.version.release')} selinux={selinux} restart={unexpected_restart}")
    print(f"[recon v7] maxRAWSizes={max_raw_state} activeMounts={len(mounts)} "
          f"inventoryFiles={len(cam_files)} cameras={camera_summary['cameraCount']}")
    for cam in camera_summary["cameras"]:
        print(f"  - Camera {cam['id']} (short={cam['shortId']}, facing={cam['facing']}, phys={cam['physicalIds']}): "
              f"array={cam['activeArray']} RAW16={cam['raw16']} RAW12={cam['raw12']} "
              f"maxYUV={cam['maxYuv']} yuvCount={len(cam['yuvSizes'])} HFR={len(cam['highSpeedVideoConfigs'])} "
              f"FPS={cam['fpsRanges']} ISO={cam['sensitivityRange']} EXP={cam['exposureTimeRange']}")
    if unexpected_restart:
        print("[recon v7] ERROR: provider PID or boot_id changed during read-only recon!", file=sys.stderr)
        return 2
    print(f"[recon v7] wrote {report_path} and {baseline_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
