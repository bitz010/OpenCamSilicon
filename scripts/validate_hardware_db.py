#!/usr/bin/env python3
"""Automated CI & local validator for OpenCamSilicon hardware-database/ and devices/.

Enforces:
1. Required 4 files per device: device.json, capabilities.json, unlock-recipe.md, thought-chain.md
2. Strict JSON schema, verificationStatus honesty (unverified data cannot claim live_verified),
   retail/stock FPS floor, tier geometry (4k >= 3840, 8k >= 7000), native bit-depth proof (rejects RAW16 container),
   and hardware-wall proof on overclocked live_verified entries.
3. Mandatory reverse-engineering thought-chain log (`thought-chain.md`) covering all 5 reasoning sections.
4. Matching SoC platform doc under `hardware-database/<socVendor>/<soc>/README.md`.
5. Zero proprietary OEM binaries / raw captures / leaked personal paths.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
import re
import sys


REPO_ROOT = Path(__file__).resolve().parent.parent
VALID_STATUSES = {"unverified_draft", "offline_candidate", "live_verified"}
VALID_FACINGS = {"back", "front", "external"}
VALID_TIERS = {"full_res", "isz", "4k", "16x9", "binned", "1080p_hfr", "8k", "other"}
VALID_PATHS = {"raw", "video"}
FORBIDDEN_EXTS = {".so", ".bin", ".ko", ".o", ".bc", ".zip", ".apk", ".dex", ".mcraw", ".raw", ".dng", ".tar", ".gz"}
PLACEHOLDER_RE = re.compile(r"(<(?:YOUR|FILL|REPLACE|INSERT)[^>]{0,30}>|\bTODO\b|\bTBD\b|\bFIXME\b|\bplaceholder\b)", re.IGNORECASE)
PRIVACY_RE = re.compile(r"(?:[A-Za-z]:\\Users\\[^\\\s\"'`]+|/Users/[^/\s\"'`]+|/home/[^/\s\"'`]+)", re.IGNORECASE)

THOUGHT_CHAIN_PILLARS = [
    ("Phenomenon & Baseline", re.compile(r"(现象|基线|phenomenon|baseline)", re.IGNORECASE)),
    ("Anchors & Deduction", re.compile(r"(锚点|推理|逆向|anchor|deduction|reverse)", re.IGNORECASE)),
    ("Ruled-Out Paths & Pitfalls", re.compile(r"(排除|踩坑|坑点|ruled.?out|pitfall)", re.IGNORECASE)),
    ("Hardware Walls & OC Limits", re.compile(r"(硬件墙|物理墙|边界|极限|wall|ceiling|limit)", re.IGNORECASE)),
    ("Minimal Verification Loop", re.compile(r"(验证|闭环|复现|verif|reproduc)", re.IGNORECASE)),
]


def is_num(val: object) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(val)


def non_empty_str(val: object) -> bool:
    return isinstance(val, str) and bool(val.strip()) and not PLACEHOLDER_RE.search(val)


def check_forbidden_files(base: Path, errors: list[str]) -> None:
    if not base.exists():
        return
    for p in base.rglob("*"):
        if not p.is_file():
            continue
        rel = p.relative_to(REPO_ROOT).as_posix()
        if p.suffix.lower() in FORBIDDEN_EXTS:
            errors.append(f"FORBIDDEN_BINARY: {rel} (proprietary binaries / media captures are never allowed)")
        elif p.suffix.lower() in {".md", ".json", ".py", ".sh", ".txt", ".yaml", ".yml"}:
            txt = p.read_text(encoding="utf-8", errors="replace")
            if PRIVACY_RE.search(txt):
                errors.append(f"PRIVACY_PATH_LEAK: {rel} contains local workstation path")


def validate_device_dir(dev_dir: Path, errors: list[str]) -> None:
    rel_dir = dev_dir.relative_to(REPO_ROOT).as_posix()
    required = ("device.json", "capabilities.json", "unlock-recipe.md", "thought-chain.md")
    for fname in required:
        fp = dev_dir / fname
        if not fp.is_file() or fp.stat().st_size == 0:
            errors.append(f"{rel_dir}: missing or empty required file `{fname}`")

    # 1. Validate thought-chain.md (MANDATORY reverse-engineering reasoning log!)
    tc_path = dev_dir / "thought-chain.md"
    if tc_path.is_file():
        tc_text = tc_path.read_text(encoding="utf-8", errors="replace")
        if len(tc_text.strip()) < 400:
            errors.append(f"{rel_dir}/thought-chain.md: too short (<400 chars); must document real reverse-engineering thought chain")
        if PLACEHOLDER_RE.search(tc_text):
            errors.append(f"{rel_dir}/thought-chain.md: contains unresolved placeholder/TODO text")
        for label, pat in THOUGHT_CHAIN_PILLARS:
            if not pat.search(tc_text):
                errors.append(f"{rel_dir}/thought-chain.md: missing required reasoning section `{label}`")

    # 2. Validate unlock-recipe.md
    rec_path = dev_dir / "unlock-recipe.md"
    if rec_path.is_file():
        rec_text = rec_path.read_text(encoding="utf-8", errors="replace")
        if len(rec_text.strip()) < 200:
            errors.append(f"{rel_dir}/unlock-recipe.md: too short (<200 chars)")
        if PLACEHOLDER_RE.search(rec_text):
            errors.append(f"{rel_dir}/unlock-recipe.md: contains unresolved placeholder/TODO text")

    # 3. Validate device.json
    dev_data = None
    dev_path = dev_dir / "device.json"
    if dev_path.is_file():
        try:
            dev_data = json.loads(dev_path.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"{rel_dir}/device.json: invalid JSON ({exc})")
    if isinstance(dev_data, dict):
        if dev_data.get("schemaVersion") != 1:
            errors.append(f"{rel_dir}/device.json: schemaVersion must be 1")
        for k in ("brand", "model", "socVendor", "soc", "halStack", "firmwareVersion"):
            if not non_empty_str(dev_data.get(k)):
                errors.append(f"{rel_dir}/device.json: `{k}` must be a non-empty non-placeholder string")
        dstat = dev_data.get("verificationStatus")
        if dstat not in VALID_STATUSES:
            errors.append(f"{rel_dir}/device.json: invalid verificationStatus {dstat!r}")
        tenv = dev_data.get("testEnvironment")
        if not isinstance(tenv, dict):
            errors.append(f"{rel_dir}/device.json: `testEnvironment` must be a JSON object")
        else:
            for tk in ("androidVersion", "rootMethod", "probeTool"):
                if not non_empty_str(tenv.get(tk)):
                    errors.append(f"{rel_dir}/device.json: testEnvironment.{tk} missing/placeholder")
        cams = dev_data.get("cameras")
        cam_ids: set[str] = set()
        if not isinstance(cams, list) or not cams:
            errors.append(f"{rel_dir}/device.json: `cameras` must be a non-empty list")
        else:
            for idx, cam in enumerate(cams):
                if not isinstance(cam, dict):
                    errors.append(f"{rel_dir}/device.json: cameras[{idx}] must be an object")
                    continue
                cid = str(cam.get("cameraId", "")).strip()
                if not cid or cid in cam_ids:
                    errors.append(f"{rel_dir}/device.json: cameras[{idx}] missing or duplicate cameraId {cid!r}")
                else:
                    cam_ids.add(cid)
                if cam.get("facing") not in VALID_FACINGS:
                    errors.append(f"{rel_dir}/device.json: cameras[{cid}].facing invalid ({cam.get('facing')!r})")
                for ck in ("role", "sensorModel", "nativeResolution"):
                    if not non_empty_str(cam.get(ck)):
                        errors.append(f"{rel_dir}/device.json: cameras[{cid}].{ck} missing/placeholder")

        # Require matching SoC doc under hardware-database/<socVendor>/<soc>/README.md
        sv = dev_data.get("socVendor")
        sc = dev_data.get("soc")
        if non_empty_str(sv) and non_empty_str(sc):
            soc_readme = REPO_ROOT / "hardware-database" / str(sv) / str(sc) / "README.md"
            if not soc_readme.is_file() or soc_readme.stat().st_size < 100:
                errors.append(
                    f"{rel_dir}: missing matching SoC platform doc `hardware-database/{sv}/{sc}/README.md`"
                )
    elif dev_path.is_file():
        errors.append(f"{rel_dir}/device.json: root must be a JSON object")

    # 4. Validate capabilities.json
    cap_data = None
    cap_path = dev_dir / "capabilities.json"
    if cap_path.is_file():
        try:
            cap_data = json.loads(cap_path.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"{rel_dir}/capabilities.json: invalid JSON ({exc})")
    if isinstance(cap_data, dict):
        if cap_data.get("schemaVersion") != 1:
            errors.append(f"{rel_dir}/capabilities.json: schemaVersion must be 1")
        cstat = cap_data.get("verificationStatus")
        if cstat not in VALID_STATUSES:
            errors.append(f"{rel_dir}/capabilities.json: invalid verificationStatus {cstat!r}")
        if isinstance(dev_data, dict) and dev_data.get("verificationStatus") == "live_verified" and cstat != "live_verified":
            errors.append(f"{rel_dir}: device.json claims `live_verified` but capabilities.json is {cstat!r}")

        if cstat == "live_verified":
            ev = cap_data.get("verificationEvidence")
            if not isinstance(ev, dict):
                errors.append(f"{rel_dir}/capabilities.json: `live_verified` requires `verificationEvidence` object")
            else:
                if ev.get("onOffReversibleVerified") is not True or ev.get("pixelPurityChecked") is not True:
                    errors.append(f"{rel_dir}/capabilities.json: `live_verified` requires onOffReversibleVerified=true and pixelPurityChecked=true")
                if not non_empty_str(ev.get("summary")):
                    errors.append(f"{rel_dir}/capabilities.json: verificationEvidence.summary missing/placeholder")

        modes = cap_data.get("modes")
        has_oc = False
        if not isinstance(modes, list) or not modes:
            errors.append(f"{rel_dir}/capabilities.json: `modes` must be a non-empty list")
        else:
            seen_mids: set[str] = set()
            for idx, m in enumerate(modes):
                if not isinstance(m, dict):
                    errors.append(f"{rel_dir}/capabilities.json: modes[{idx}] must be an object")
                    continue
                mid = str(m.get("modeId", "")).strip()
                if not mid or mid in seen_mids:
                    errors.append(f"{rel_dir}/capabilities.json: missing/duplicate modeId {mid!r}")
                else:
                    seen_mids.add(mid)
                if m.get("tier") not in VALID_TIERS:
                    errors.append(f"{rel_dir}/capabilities.json: {mid} invalid tier {m.get('tier')!r}")
                if m.get("path") not in VALID_PATHS:
                    errors.append(f"{rel_dir}/capabilities.json: {mid} invalid path {m.get('path')!r}")
                mst = m.get("verificationStatus")
                if mst not in VALID_STATUSES:
                    errors.append(f"{rel_dir}/capabilities.json: {mid} invalid verificationStatus {mst!r}")
                if cstat != "live_verified" and mst == "live_verified":
                    errors.append(f"{rel_dir}/capabilities.json: {mid} cannot claim `live_verified` when file status is {cstat!r}")
                for nf in ("width", "height", "fll", "llp", "stockFps", "achievedFps"):
                    if not is_num(m.get(nf)) or m[nf] <= 0:
                        errors.append(f"{rel_dir}/capabilities.json: {mid}.{nf} must be a positive number")
                if is_num(m.get("width")) and is_num(m.get("height")):
                    long_edge = max(float(m["width"]), float(m["height"]))
                    if m.get("tier") == "4k" and long_edge < 3840:
                        errors.append(f"{rel_dir}/capabilities.json: {mid} claims `4k` with {m['width']}x{m['height']} (<3840)")
                    if m.get("tier") == "8k" and long_edge < 7000:
                        errors.append(f"{rel_dir}/capabilities.json: {mid} claims `8k` with {m['width']}x{m['height']} (<7000)")
                if is_num(m.get("achievedFps")) and is_num(m.get("stockFps")):
                    if float(m["achievedFps"]) > float(m["stockFps"]) + 0.5:
                        has_oc = True
                    if mst == "live_verified":
                        retail = m.get("retailSpecFps")
                        floor_fps = max(float(retail) if is_num(retail) else 0.0, float(m["stockFps"]))
                        if float(m["achievedFps"]) + 0.6 < floor_fps:
                            errors.append(
                                f"{rel_dir}/capabilities.json: {mid} live_verified achievedFps={m['achievedFps']} < floor={floor_fps}"
                            )
                nb = str(m.get("nativeBitDepth", "")).lower()
                if m.get("dcg") is True or any(tok in nb for tok in ("dcg16", "12-bit", "14-bit", "16-bit", "raw12", "raw14")):
                    nb_ev = m.get("nativeBitDepthEvidence")
                    nb_ev_l = str(nb_ev).lower() if isinstance(nb_ev, str) else ""
                    if not non_empty_str(nb_ev) or ("raw16 container" in nb_ev_l and not re.search(r"\b(not|non|histogram|adc|register)\b", nb_ev_l)):
                        errors.append(
                            f"{rel_dir}/capabilities.json: {mid} claims DCG/high native bit-depth without valid `nativeBitDepthEvidence`"
                        )

        if cstat == "live_verified" and has_oc:
            walls = cap_data.get("overclockWalls")
            if not isinstance(walls, list) or not walls:
                errors.append(f"{rel_dir}/capabilities.json: overclocked `live_verified` entry requires non-empty `overclockWalls`")
            else:
                for wi, w in enumerate(walls):
                    if not isinstance(w, dict) or not all(non_empty_str(w.get(k)) for k in ("cameraId", "lastCleanPoint", "firstHardwareWall", "productionTarget")):
                        errors.append(f"{rel_dir}/capabilities.json: overclockWalls[{wi}] missing required fields")
    elif cap_path.is_file():
        errors.append(f"{rel_dir}/capabilities.json: root must be a JSON object")


def main() -> int:
    errors: list[str] = []

    for req_root in ("CONTRIBUTING.md", "HARDWARE_DATABASE_SCHEMA.md", ".github/PULL_REQUEST_TEMPLATE.md"):
        if not (REPO_ROOT / req_root).is_file():
            errors.append(f"Missing required community governance file: {req_root}")

    hw_root = REPO_ROOT / "hardware-database"
    dev_root = REPO_ROOT / "devices"
    check_forbidden_files(hw_root, errors)
    check_forbidden_files(dev_root, errors)

    soc_count = 0
    if hw_root.is_dir():
        for vendor_dir in sorted(p for p in hw_root.iterdir() if p.is_dir()):
            for soc_dir in sorted(p for p in vendor_dir.iterdir() if p.is_dir()):
                soc_count += 1
                readme = soc_dir / "README.md"
                if not readme.is_file() or readme.stat().st_size < 100:
                    errors.append(f"{soc_dir.relative_to(REPO_ROOT).as_posix()}: missing or empty README.md")
    else:
        errors.append("Missing `hardware-database/` directory")

    dev_count = 0
    if dev_root.is_dir():
        for brand_dir in sorted(p for p in dev_root.iterdir() if p.is_dir()):
            for model_dir in sorted(p for p in brand_dir.iterdir() if p.is_dir()):
                dev_count += 1
                validate_device_dir(model_dir, errors)
    else:
        errors.append("Missing `devices/` directory")

    # Also verify zero broken relative markdown links in governance / docs / hardware-database / devices
    link_re = re.compile(r"(?<!!)\[[^\]]+\]\(([^)#]+)(?:#[^)]*)?\)")
    link_docs = list(REPO_ROOT.glob("*.md")) + list((REPO_ROOT / "docs").rglob("*.md")) + \
                list(hw_root.rglob("*.md")) + list(dev_root.rglob("*.md"))
    for md in sorted(set(link_docs)):
        if not md.is_file():
            continue
        txt = re.sub(r"```.*?```", "", md.read_text(encoding="utf-8", errors="replace"), flags=re.S)
        for m in link_re.finditer(txt):
            tgt = m.group(1).strip().strip("<>")
            if not tgt or tgt.startswith(("http://", "https://", "mailto:", "#")) or "<" in tgt or "*" in tgt:
                continue
            if not (md.parent / tgt).resolve().exists():
                errors.append(f"BROKEN_LINK: {md.relative_to(REPO_ROOT).as_posix()} -> {tgt}")

    print(f"[validate_hardware_db] soc_entries={soc_count} device_entries={dev_count} errors={len(errors)}")
    for e in errors:
        print(f"  FAIL: {e}")
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
