#!/usr/bin/env python3
"""Automated CI & local validator for OpenCamSilicon repository, hardware-database/, and devices/.

Enforces:
1. Required 5 files per device: device.json, capabilities.json, unlock-recipe.md, thought-chain.md, progress.md
2. Strict JSON typing (rejects bool-as-int, list-as-tier, null modeId, non-numeric retailSpecFps),
   honest verificationStatus (drafts/candidates may omit unknown measured fields; live_verified
   requires >=1 live_verified mode, verificationEvidence, cameraId membership, retail/stock FPS
   floor within 0.5 fps, tier geometry, native bit-depth proof, and overclockWalls on OC modes).
3. Mandatory reverse-engineering thought-chain log (`thought-chain.md`) with >=5 headings covering
   all 5 reasoning pillars.
4. Mandatory honest progress log (`progress.md`) explicitly separating Completed vs Not Started / Uncompleted items.
5. Matching SoC platform doc under `hardware-database/<socVendor>/<soc>/README.md` & ASCII paths.
6. Repo-wide zero forbidden OEM binaries, zero personal workstation paths/ADB serials, and zero
   broken or repo-escaping relative Markdown links.
"""

from __future__ import annotations

import hashlib
import html.parser
import json
import math
import os
from pathlib import Path
import posixpath
import re
import struct
from urllib.parse import unquote
import zlib


REPO_ROOT = Path(__file__).resolve().parent.parent
SKIP_DIRS = {".git", "__pycache__", "staged_module"}
VALID_STATUSES = {"unverified_draft", "offline_candidate", "live_verified"}
VALID_FACINGS = {"back", "front", "external"}
VALID_TIERS = {"full_res", "isz", "4k", "16x9", "binned", "1080p_hfr", "8k", "other"}
VALID_PATHS = {"raw", "video"}
FORBIDDEN_EXTS = {".so", ".bin", ".ko", ".o", ".bc", ".zip", ".apk", ".dex", ".mcraw", ".raw", ".dng", ".tar", ".gz", ".img"}
PLACEHOLDER_RE = re.compile(r"(<(?:YOUR|FILL|REPLACE|INSERT)[^>]{0,30}>|\bTODO\b|\bTBD\b|\bFIXME\b|\bplaceholder\b)", re.IGNORECASE)
PROGRESS_PLACEHOLDER_RE = re.compile(r"(<(?:YOUR|FILL|REPLACE|INSERT)[^>]{0,30}>|\bTBD\b|\bFIXME\b|\bplaceholder\b)", re.IGNORECASE)
PRIVACY_RE = re.compile(r"(?:[A-Za-z]:\\{1,2}Users\\{1,2}[^\\\s\"'`]+|/Users/[^/\s\"'`]+|/home/[^/\s\"'`]+)")
SERIAL_RE = re.compile(r"(?:adb\s+-s\s+|序列号[^\n]{0,8}|serial[=:\s]+)[`\"']?(?![A-Z_]*REDACTED|SYNTH_FLAGSHIP|SERIAL|DEVICE_ID)([0-9A-Za-z]{8,20})\b", re.IGNORECASE)
ASCII_DIR_RE = re.compile(r"^[A-Za-z0-9._-]+$")
FPS_TOLERANCE = 0.5

THOUGHT_CHAIN_PILLARS = [
    ("Phenomenon & Baseline", re.compile(r"(现象|基线|phenomenon|baseline)", re.IGNORECASE)),
    ("Anchors & Deduction", re.compile(r"(锚点|推理|逆向|anchor|deduction|reverse)", re.IGNORECASE)),
    ("Ruled-Out Paths & Pitfalls", re.compile(r"(排除|踩坑|坑点|ruled.?out|pitfall)", re.IGNORECASE)),
    ("Hardware Walls & OC Limits", re.compile(r"(硬件墙|物理墙|边界|极限|wall|ceiling|limit)", re.IGNORECASE)),
    ("Minimal Verification Loop", re.compile(r"(验证|闭环|复现|verif|reproduc)", re.IGNORECASE)),
]

PROGRESS_LOG_PILLARS = [
    ("Completed / 已完成", re.compile(r"(已完成|(?<!未)完成项|已实现|已验证|(?<![A-Za-z])completed\b|(?<![A-Za-z])done\b|(?<![A-Za-z])implemented\b)", re.IGNORECASE)),
    ("Not Started / Uncompleted / 未完成", re.compile(r"(未完成|未开始|尚未开始|待办|待完成|暂未|remaining|not started|uncompleted|pending|todo|in progress)", re.IGNORECASE)),
]


def is_num(val: object) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(val)


def is_schema_v1(val: object) -> bool:
    return type(val) is int and val == 1


def non_empty_str(val: object) -> bool:
    return isinstance(val, str) and bool(val.strip()) and not PLACEHOLDER_RE.search(val)


def check_repo_hygiene(errors: list[str]) -> set[str]:
    """Scan entire repository for forbidden OEM binaries, leaked paths, and broken/escaping links."""
    destination = r"(<[^>\r\n]*>|(?:[^\s()]|\([^()\r\n]*\))+)"
    title = r"""(?:[ \t]+(?:"[^"\r\n]*"|'[^'\r\n]*'|\([^()\r\n]*\)))?"""
    link_re = re.compile(rf"(?<!!)\[[^]\r\n]+\]\([ \t]*{destination}{title}[ \t]*\)")
    reference_re = re.compile(rf"^ {{0,3}}\[[^]\r\n]+\]:[ \t]*{destination}{title}[ \t]*$", re.M)
    external_re = re.compile(r"^(?:https?:|mailto:|ftp:|//)", re.I)
    fence_re = re.compile(r"^ {0,3}(~{3,}|```+)[^\n]*\n.*?(?:^ {0,3}\1[\x60~]*[ \t]*$|\Z)", re.M | re.S)
    inline_code_re = re.compile(r"(`+)[^\r\n]+?\1")
    exact_paths = {"."}
    files = []
    for folder, dirs, names in os.walk(REPO_ROOT):
        dirs[:] = [name for name in dirs if name not in SKIP_DIRS]
        parent = Path(folder)
        exact_paths.update((parent / name).relative_to(REPO_ROOT).as_posix() for name in dirs)
        for name in names:
            if name not in SKIP_DIRS:
                exact_paths.add((parent / name).relative_to(REPO_ROOT).as_posix())
                files.append(parent / name)

    for p in sorted(files):
        rel_obj = p.relative_to(REPO_ROOT)
        try:
            if not p.is_file():
                continue
        except OSError:
            continue
        rel = rel_obj.as_posix()
        # Ignore local untracked leftover zip/SHA256SUMS ignored by .gitignore
        if rel in (
            "06_OnePlus_Pad3Pro_高通平台/03_KSU模块与发布包/pad3pro_cam_oc-v1.0.zip",
            "06_OnePlus_Pad3Pro_高通平台/03_KSU模块与发布包/SHA256SUMS",
        ):
            continue
        if p.suffix.lower() in FORBIDDEN_EXTS:
            errors.append(f"FORBIDDEN_BINARY: {rel} (proprietary binaries / media captures are never allowed)")
            continue
        if p.suffix.lower() in {".md", ".json", ".py", ".sh", ".txt", ".yaml", ".yml", ".html"}:
            txt = p.read_text(encoding="utf-8", errors="replace")
            if rel != "scripts/validate_hardware_db.py":
                if PRIVACY_RE.search(txt):
                    for m in PRIVACY_RE.finditer(txt):
                        hit = m.group(0)
                        if not re.search(r"(<|\.\.\.|yourname|username|example)", hit, re.IGNORECASE):
                            errors.append(f"PRIVACY_PATH_LEAK: {rel} contains workstation path ({hit!r})")
                            break
                if not rel.startswith("07_Codex_Skills/tests/"):
                    for sm in SERIAL_RE.finditer(txt):
                        val = sm.group(1)
                        if any(c.isdigit() for c in val) and any(c.isalpha() for c in val):
                            errors.append(f"PRIVACY_SERIAL_LEAK: {rel} contains possible ADB serial ({val!r})")
                            break
            if p.suffix.lower() == ".md":
                txt_no_code = inline_code_re.sub("", fence_re.sub("", txt))
                targets = link_re.findall(txt_no_code) + reference_re.findall(txt_no_code)
                for tgt in targets:
                    tgt = tgt.removeprefix("<").removesuffix(">")
                    if external_re.match(tgt):
                        continue
                    target_path = unquote(re.split(r"[?#]", tgt, maxsplit=1)[0])
                    if "\\" in tgt or "\\" in target_path:
                        errors.append(f"INVALID_BACKSLASH_LINK: {rel} -> {tgt}")
                        continue
                    if not target_path:
                        continue
                    if re.match(r"^[A-Za-z]:", target_path) or target_path.lower().startswith("file:"):
                        errors.append(f"BROKEN_OR_ESCAPING_LINK: {rel} -> {tgt}")
                        continue
                    normalized = posixpath.normpath(posixpath.join(rel_obj.parent.as_posix(), target_path))
                    if normalized == ".." or normalized.startswith(("../", "/")):
                        errors.append(f"BROKEN_OR_ESCAPING_LINK: {rel} -> {tgt}")
                        continue
                    if normalized not in exact_paths:
                        errors.append(f"BROKEN_OR_CASE_MISMATCH_LINK: {rel} -> {tgt}")
                        continue
                    res = (p.parent / target_path).resolve()
                    if not res.is_relative_to(REPO_ROOT) or not res.exists():
                        errors.append(f"BROKEN_OR_ESCAPING_LINK: {rel} -> {tgt}")
    return exact_paths


def validate_device_dir(dev_dir: Path, errors: list[str]) -> None:
    rel_dir = dev_dir.relative_to(REPO_ROOT).as_posix()
    for part in dev_dir.relative_to(REPO_ROOT / "devices").parts:
        if not ASCII_DIR_RE.fullmatch(part):
            errors.append(f"{rel_dir}: directory segment {part!r} must use ASCII [A-Za-z0-9._-]+")

    required = ("device.json", "capabilities.json", "unlock-recipe.md", "thought-chain.md", "progress.md")
    for fname in required:
        fp = dev_dir / fname
        if not fp.is_file() or fp.stat().st_size == 0:
            errors.append(f"{rel_dir}: missing or empty required file `{fname}`")

    # 1. Validate thought-chain.md (MANDATORY reverse-engineering reasoning log with >=5 headings!)
    tc_path = dev_dir / "thought-chain.md"
    if tc_path.is_file():
        tc_text = tc_path.read_text(encoding="utf-8", errors="replace")
        if len(tc_text.strip()) < 400:
            errors.append(f"{rel_dir}/thought-chain.md: too short (<400 chars); must document real reverse-engineering thought chain")
        if PLACEHOLDER_RE.search(tc_text):
            errors.append(f"{rel_dir}/thought-chain.md: contains unresolved placeholder/TODO text")
        headings = re.findall(r"(?m)^#{1,4}\s+\S+", tc_text)
        if len(headings) < 5:
            errors.append(f"{rel_dir}/thought-chain.md: must contain at least 5 structured section headings (found {len(headings)})")
        for label, pat in THOUGHT_CHAIN_PILLARS:
            if not pat.search(tc_text):
                errors.append(f"{rel_dir}/thought-chain.md: missing required reasoning section `{label}`")

    # 1b. Validate progress.md (MANDATORY honest progress log: Completed + Not Started / Uncompleted!)
    prog_path = dev_dir / "progress.md"
    if prog_path.is_file():
        prog_text = prog_path.read_text(encoding="utf-8", errors="replace")
        if len(prog_text.strip()) < 200:
            errors.append(f"{rel_dir}/progress.md: too short (<200 chars); must list both completed and uncompleted/not-started items")
        if PROGRESS_PLACEHOLDER_RE.search(prog_text):
            errors.append(f"{rel_dir}/progress.md: contains unresolved placeholder/TBD/FIXME text")
        prog_headings = re.findall(r"(?m)^#{1,4}\s+\S+", prog_text)
        if len(prog_headings) < 2:
            errors.append(f"{rel_dir}/progress.md: must contain at least 2 structured section headings separating completed vs uncompleted items (found {len(prog_headings)})")
        prog_items = re.findall(r"(?m)^\s*(?:[-*]\s+(?:\[[ xX]\]\s+)?\S+|\d+\.\s+\S+|\|\s*[^-|][^|]*\|)", prog_text)
        if len(prog_items) < 2:
            errors.append(f"{rel_dir}/progress.md: must contain structured checklist/bullet/table items for completed and uncompleted work (found {len(prog_items)})")
        for label, pat in PROGRESS_LOG_PILLARS:
            if not pat.search(prog_text):
                errors.append(f"{rel_dir}/progress.md: missing required section `{label}`")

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
    cam_ids: set[str] = set()
    dev_path = dev_dir / "device.json"
    if dev_path.is_file():
        try:
            dev_data = json.loads(dev_path.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"{rel_dir}/device.json: invalid JSON ({exc})")
    if isinstance(dev_data, dict):
        if not is_schema_v1(dev_data.get("schemaVersion")):
            errors.append(f"{rel_dir}/device.json: schemaVersion must be integer 1")
        for k in ("brand", "model", "socVendor", "soc", "halStack", "firmwareVersion"):
            if not non_empty_str(dev_data.get(k)):
                errors.append(f"{rel_dir}/device.json: `{k}` must be a non-empty non-placeholder string")
        dstat = dev_data.get("verificationStatus")
        if not isinstance(dstat, str) or dstat not in VALID_STATUSES:
            errors.append(f"{rel_dir}/device.json: invalid verificationStatus {dstat!r}")
        tenv = dev_data.get("testEnvironment")
        if not isinstance(tenv, dict):
            errors.append(f"{rel_dir}/device.json: `testEnvironment` must be a JSON object")
        else:
            for tk in ("androidVersion", "rootMethod", "probeTool"):
                if not non_empty_str(tenv.get(tk)):
                    errors.append(f"{rel_dir}/device.json: testEnvironment.{tk} missing/placeholder")
        cams = dev_data.get("cameras")
        if not isinstance(cams, list) or not cams:
            errors.append(f"{rel_dir}/device.json: `cameras` must be a non-empty list")
        else:
            for idx, cam in enumerate(cams):
                if not isinstance(cam, dict):
                    errors.append(f"{rel_dir}/device.json: cameras[{idx}] must be an object")
                    continue
                raw_cid = cam.get("cameraId")
                cid = raw_cid.strip() if isinstance(raw_cid, str) else ""
                if not cid or cid in cam_ids:
                    errors.append(f"{rel_dir}/device.json: cameras[{idx}] missing or duplicate string cameraId {raw_cid!r}")
                else:
                    cam_ids.add(cid)
                facing = cam.get("facing")
                if not isinstance(facing, str) or facing not in VALID_FACINGS:
                    errors.append(f"{rel_dir}/device.json: cameras[{cid}].facing invalid ({facing!r})")
                for ck in ("role", "sensorModel", "nativeResolution"):
                    if not non_empty_str(cam.get(ck)):
                        errors.append(f"{rel_dir}/device.json: cameras[{cid}].{ck} missing/placeholder")

        sv = dev_data.get("socVendor")
        sc = dev_data.get("soc")
        if non_empty_str(sv) and non_empty_str(sc):
            soc_readme = REPO_ROOT / "hardware-database" / str(sv) / str(sc) / "README.md"
            if not soc_readme.is_file() or soc_readme.stat().st_size < 100:
                errors.append(f"{rel_dir}: missing matching SoC platform doc `hardware-database/{sv}/{sc}/README.md`")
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
        if not is_schema_v1(cap_data.get("schemaVersion")):
            errors.append(f"{rel_dir}/capabilities.json: schemaVersion must be integer 1")
        cstat = cap_data.get("verificationStatus")
        if not isinstance(cstat, str) or cstat not in VALID_STATUSES:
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
        live_mode_count = 0
        if not isinstance(modes, list) or not modes:
            errors.append(f"{rel_dir}/capabilities.json: `modes` must be a non-empty list")
        else:
            seen_mids: set[str] = set()
            for idx, m in enumerate(modes):
                if not isinstance(m, dict):
                    errors.append(f"{rel_dir}/capabilities.json: modes[{idx}] must be an object")
                    continue
                raw_mid = m.get("modeId")
                mid = raw_mid.strip() if isinstance(raw_mid, str) else ""
                if not mid or mid in seen_mids:
                    errors.append(f"{rel_dir}/capabilities.json: modes[{idx}] missing/duplicate string modeId {raw_mid!r}")
                else:
                    seen_mids.add(mid)
                raw_mcid = m.get("cameraId")
                mcid = raw_mcid.strip() if isinstance(raw_mcid, str) else ""
                if not mcid:
                    errors.append(f"{rel_dir}/capabilities.json: {mid} missing string `cameraId`")
                elif cam_ids and mcid not in cam_ids:
                    errors.append(f"{rel_dir}/capabilities.json: {mid}.cameraId {mcid!r} not found in device.json cameras {sorted(cam_ids)}")

                tier = m.get("tier")
                if not isinstance(tier, str) or tier not in VALID_TIERS:
                    errors.append(f"{rel_dir}/capabilities.json: {mid} invalid tier {tier!r}")
                mpath = m.get("path")
                if not isinstance(mpath, str) or mpath not in VALID_PATHS:
                    errors.append(f"{rel_dir}/capabilities.json: {mid} invalid path {mpath!r}")
                mst = m.get("verificationStatus")
                if not isinstance(mst, str) or mst not in VALID_STATUSES:
                    errors.append(f"{rel_dir}/capabilities.json: {mid} invalid verificationStatus {mst!r}")
                if cstat != "live_verified" and mst == "live_verified":
                    errors.append(f"{rel_dir}/capabilities.json: {mid} cannot claim `live_verified` when file status is {cstat!r}")
                if mst == "live_verified":
                    live_mode_count += 1

                # Width & height always required; fll/llp/stockFps/achievedFps required on live_verified (nullable on draft/candidate)
                for nf in ("width", "height"):
                    if not is_num(m.get(nf)) or m[nf] <= 0:
                        errors.append(f"{rel_dir}/capabilities.json: {mid}.{nf} must be a positive number")
                for nf in ("fll", "llp", "stockFps", "achievedFps"):
                    val = m.get(nf)
                    if mst == "live_verified":
                        if not is_num(val) or val <= 0:
                            errors.append(f"{rel_dir}/capabilities.json: {mid}.{nf} must be a positive number for live_verified")
                    elif val is not None and (not is_num(val) or val <= 0):
                        errors.append(f"{rel_dir}/capabilities.json: {mid}.{nf} must be null or a positive number")

                retail = m.get("retailSpecFps")
                if retail is not None and (not is_num(retail) or retail <= 0):
                    errors.append(f"{rel_dir}/capabilities.json: {mid}.retailSpecFps must be null or a positive number (got {retail!r})")

                if is_num(m.get("width")) and is_num(m.get("height")):
                    long_edge = max(float(m["width"]), float(m["height"]))
                    if tier == "4k" and long_edge < 3840:
                        errors.append(f"{rel_dir}/capabilities.json: {mid} claims `4k` with {m['width']}x{m['height']} (<3840)")
                    if tier == "8k" and long_edge < 7000:
                        errors.append(f"{rel_dir}/capabilities.json: {mid} claims `8k` with {m['width']}x{m['height']} (<7000)")

                if is_num(m.get("achievedFps")) and is_num(m.get("stockFps")):
                    if float(m["achievedFps"]) > float(m["stockFps"]) + 1e-6:
                        has_oc = True
                    if mst == "live_verified":
                        floor_fps = max(float(retail) if is_num(retail) else 0.0, float(m["stockFps"]))
                        if float(m["achievedFps"]) + FPS_TOLERANCE < floor_fps:
                            errors.append(
                                f"{rel_dir}/capabilities.json: {mid} live_verified achievedFps={m['achievedFps']} < floor={floor_fps} (tol={FPS_TOLERANCE})"
                            )

                nb_raw = m.get("nativeBitDepth")
                nb = nb_raw.lower() if isinstance(nb_raw, str) else ""
                if m.get("dcg") is True or any(tok in nb for tok in ("dcg16", "12-bit", "14-bit", "16-bit", "raw12", "raw14", "raw16")):
                    nb_ev = m.get("nativeBitDepthEvidence")
                    nb_ev_l = nb_ev.lower() if isinstance(nb_ev, str) else ""
                    has_real_proof = bool(re.search(r"(histogram|code[- ]?level|adc|register|lbit|dcg|seninf|dt=0x2[cde])", nb_ev_l))
                    if not non_empty_str(nb_ev) or not has_real_proof:
                        errors.append(
                            f"{rel_dir}/capabilities.json: {mid} claims DCG/high native bit-depth ({nb_raw!r}) without genuine sensor/histogram/register `nativeBitDepthEvidence`"
                        )

        if cstat == "live_verified" and live_mode_count == 0:
            errors.append(f"{rel_dir}/capabilities.json: `live_verified` file must contain at least one `live_verified` mode")

        if cstat == "live_verified" and has_oc:
            walls = cap_data.get("overclockWalls")
            if not isinstance(walls, list) or not walls:
                errors.append(f"{rel_dir}/capabilities.json: overclocked `live_verified` entry requires non-empty `overclockWalls`")
            else:
                for wi, w in enumerate(walls):
                    if not isinstance(w, dict) or not all(non_empty_str(w.get(k)) for k in ("cameraId", "lastCleanPoint", "firstHardwareWall", "productionTarget")):
                        errors.append(f"{rel_dir}/capabilities.json: overclockWalls[{wi}] missing required fields")
                    elif cam_ids and w.get("cameraId").strip() not in cam_ids:
                        errors.append(f"{rel_dir}/capabilities.json: overclockWalls[{wi}].cameraId {w.get('cameraId')!r} not in device.json cameras")
    elif cap_path.is_file():
        errors.append(f"{rel_dir}/capabilities.json: root must be a JSON object")


class _HtmlAnchorParser(html.parser.HTMLParser):
    """Collect real `<a href>` targets (ignoring `data-href`) and DOM `id`/`name` anchors."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.hrefs: list[str] = []
        self.anchors: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        href_val = None
        for k, v in attrs:
            kl = k.lower()
            if kl in ("id", "name") and v:
                self.anchors.add(v)
            if tag.lower() == "a" and kl == "href" and v is not None:
                href_val = v.strip()
        if href_val is not None:
            self.hrefs.append(href_val)


def _verify_full_png_chunks(png_path: Path, rel_dir: str, errors: list[str]) -> None:
    """Walk all PNG chunks, verify CRC32, IHDR=2160px width, non-empty IDAT, and IEND at EOF."""
    raw = png_path.read_bytes()
    if len(raw) < 33 or raw[:8] != b"\x89PNG\r\n\x1a\n":
        errors.append(f"{rel_dir}/{png_path.name}: invalid or truncated PNG signature")
        return
    pos = 8
    chunks: list[bytes] = []
    idat_bytes = 0
    width = height = 0
    while pos + 12 <= len(raw):
        length = struct.unpack(">I", raw[pos : pos + 4])[0]
        ctype = raw[pos + 4 : pos + 8]
        end = pos + 12 + length
        if end > len(raw):
            errors.append(f"{rel_dir}/{png_path.name}: truncated PNG chunk {ctype!r}")
            return
        cdata = raw[pos + 8 : pos + 8 + length]
        expected_crc = struct.unpack(">I", raw[pos + 8 + length : end])[0]
        if (zlib.crc32(ctype + cdata) & 0xFFFFFFFF) != expected_crc:
            errors.append(f"{rel_dir}/{png_path.name}: CRC32 mismatch in chunk {ctype!r}")
            return
        chunks.append(ctype)
        if ctype == b"IHDR":
            if length < 13:
                errors.append(f"{rel_dir}/{png_path.name}: malformed IHDR chunk")
                return
            width, height = struct.unpack(">II", cdata[:8])
        elif ctype == b"IDAT":
            idat_bytes += length
        pos = end
        if ctype == b"IEND":
            break
    if pos != len(raw) or not chunks or chunks[0] != b"IHDR" or chunks[-1] != b"IEND" or idat_bytes <= 0:
        errors.append(f"{rel_dir}/{png_path.name}: corrupt PNG chunk sequence or missing IDAT/IEND")
        return
    if width != 2160 or height <= 0:
        errors.append(f"{rel_dir}/{png_path.name}: infographic PNG must be 2160px wide (got {width}x{height})")


def validate_offline_atlas_dir(atlas_dir: Path, errors: list[str], exact_paths: set[str]) -> None:
    """Validate pure offline bilingual v2_unified mode-atlas folders under offline-mode-atlases/<Brand-Model>/."""
    rel_dir = atlas_dir.relative_to(REPO_ROOT).as_posix()
    if not ASCII_DIR_RE.fullmatch(atlas_dir.name):
        errors.append(f"{rel_dir}: directory name {atlas_dir.name!r} must use ASCII [A-Za-z0-9._-]+")

    # Mandatory interactive HTML, dual ZH+EN 2160px PNG infographics, analysis report, verification.json, progress.md, thought-chain.md
    htmls = sorted(p for p in atlas_dir.iterdir() if p.is_file() and p.suffix.lower() == ".html" and p.stat().st_size > 0)
    pngs = sorted(p for p in atlas_dir.iterdir() if p.is_file() and p.suffix.lower() == ".png" and p.stat().st_size > 0)
    reports = sorted(
        p for p in atlas_dir.iterdir()
        if p.is_file() and p.suffix.lower() == ".md" and p.name not in {"progress.md", "thought-chain.md"} and p.stat().st_size > 200
    )
    if not htmls:
        errors.append(f"{rel_dir}: missing non-empty standalone HTML mode atlas")
    else:
        external_re = re.compile(r"^(?:https?:|mailto:|ftp:|javascript:|data:|//)", re.I)
        for html_path in htmls:
            htxt = html_path.read_text(encoding="utf-8", errors="replace")
            parser = _HtmlAnchorParser()
            parser.feed(htxt)
            parser.close()
            for tgt in parser.hrefs:
                if not tgt or external_re.match(tgt):
                    continue
                if tgt.startswith("#"):
                    frag = unquote(tgt[1:])
                    if frag and frag not in parser.anchors:
                        errors.append(f"BROKEN_HTML_FRAGMENT: {rel_dir}/{html_path.name} -> {tgt}")
                    continue
                target_path = unquote(re.split(r"[?#]", tgt, maxsplit=1)[0])
                if "\\" in tgt or "\\" in target_path:
                    errors.append(f"INVALID_HTML_BACKSLASH_HREF: {rel_dir}/{html_path.name} -> {tgt}")
                    continue
                if not target_path:
                    continue
                if re.match(r"^[A-Za-z]:", target_path) or target_path.lower().startswith("file:"):
                    errors.append(f"BROKEN_OR_ESCAPING_HTML_HREF: {rel_dir}/{html_path.name} -> {tgt}")
                    continue
                normalized = posixpath.normpath(posixpath.join(rel_dir, target_path))
                if normalized == ".." or normalized.startswith(("../", "/")):
                    errors.append(f"BROKEN_OR_ESCAPING_HTML_HREF: {rel_dir}/{html_path.name} -> {tgt}")
                    continue
                if normalized not in exact_paths:
                    errors.append(f"BROKEN_HTML_HREF: {rel_dir}/{html_path.name} -> {tgt}")
                    continue
                res = (html_path.parent / target_path).resolve()
                if not res.is_relative_to(REPO_ROOT) or not res.exists():
                    errors.append(f"BROKEN_OR_ESCAPING_HTML_HREF: {rel_dir}/{html_path.name} -> {tgt}")

    if len(pngs) < 2:
        errors.append(f"{rel_dir}: v2_unified requires >=2 2160px PNG infographics (ZH + EN; found {len(pngs)})")
    else:
        has_en_png = any("_EN_" in p.name or p.name.endswith("_EN.png") for p in pngs)
        has_zh_png = any("_EN_" not in p.name and not p.name.endswith("_EN.png") for p in pngs)
        if not (has_en_png and has_zh_png):
            errors.append(f"{rel_dir}: v2_unified requires both ZH and EN PNG infographics")
        for png_path in pngs:
            _verify_full_png_chunks(png_path, rel_dir, errors)
    if not reports:
        errors.append(f"{rel_dir}: missing independent Markdown analysis report")

    vpath = atlas_dir / "verification.json"
    if not vpath.is_file() or vpath.stat().st_size == 0:
        errors.append(f"{rel_dir}: missing or empty required file `verification.json`")
    else:
        json_ok = True
        try:
            vdata = json.loads(vpath.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"{rel_dir}/verification.json: invalid JSON ({exc})")
            json_ok = False
            vdata = None
        if json_ok and not isinstance(vdata, dict):
            errors.append(f"{rel_dir}/verification.json: root must be a JSON object")
        elif isinstance(vdata, dict):
            if vdata.get("atlasStandard") != "v2_unified":
                errors.append(f"{rel_dir}/verification.json: atlasStandard must be 'v2_unified' (got {vdata.get('atlasStandard')!r})")
            if vdata.get("bilingual") is not True:
                errors.append(f"{rel_dir}/verification.json: bilingual must be true")
            ext_req = vdata.get("externalRequests")
            if type(ext_req) is not int or ext_req != 0:
                errors.append(f"{rel_dir}/verification.json: externalRequests must be integer 0")
            page_errs = vdata.get("pageErrors")
            if not isinstance(page_errs, list) or len(page_errs) != 0:
                errors.append(f"{rel_dir}/verification.json: pageErrors must be an empty list []")

            html_meta = vdata.get("html")
            if not isinstance(html_meta, dict):
                errors.append(f"{rel_dir}/verification.json: missing `html` verification block")
            else:
                h_rows = html_meta.get("rows")
                h_cells = html_meta.get("cells")
                h_trace = html_meta.get("traceChecks")
                if type(h_rows) is not int or h_rows <= 0:
                    errors.append(f"{rel_dir}/verification.json: html.rows must be a positive integer")
                if type(h_cells) is not int or (type(h_rows) is int and h_cells < h_rows * 14):
                    errors.append(f"{rel_dir}/verification.json: html.cells must be >= rows * 14")
                if type(h_trace) is not int or (type(h_rows) is int and h_trace < h_rows * 2):
                    errors.append(f"{rel_dir}/verification.json: html.traceChecks must be >= rows * 2")
                if html_meta.get("interactive") != "PASS":
                    errors.append(f"{rel_dir}/verification.json: html.interactive must be 'PASS'")
                if html_meta.get("queryLangEn") is not True:
                    errors.append(f"{rel_dir}/verification.json: html.queryLangEn must be true")
                if type(html_meta.get("brokenLinks")) is not int or html_meta["brokenLinks"] != 0:
                    errors.append(f"{rel_dir}/verification.json: html.brokenLinks must be integer 0")
                if html_meta.get("bilingualTogglePassed") is not True:
                    errors.append(f"{rel_dir}/verification.json: html.bilingualTogglePassed must be true")
                if html_meta.get("hits"):
                    errors.append(f"{rel_dir}/verification.json: html.hits must be empty")

            for png_key in ("png", "pngEn"):
                png_meta = vdata.get(png_key)
                if not isinstance(png_meta, dict):
                    errors.append(f"{rel_dir}/verification.json: missing `{png_key}` render verification block")
                    continue
                if png_meta.get("exactSecondRender") is not True:
                    errors.append(f"{rel_dir}/verification.json: {png_key}.exactSecondRender must be true")
                procs = png_meta.get("independentBrowserProcesses")
                if type(procs) is not int or procs < 2:
                    errors.append(f"{rel_dir}/verification.json: {png_key}.independentBrowserProcesses must be >= 2")
                if png_meta.get("hits"):
                    errors.append(f"{rel_dir}/verification.json: {png_key}.hits must be empty")
                layout = png_meta.get("layout")
                if not isinstance(layout, dict):
                    errors.append(f"{rel_dir}/verification.json: {png_key}.layout must be an object")
                else:
                    if layout.get("width") != 2160:
                        errors.append(f"{rel_dir}/verification.json: {png_key}.layout.width must be 2160")
                    if layout.get("hits") or layout.get("hitCount", 0) != 0:
                        errors.append(f"{rel_dir}/verification.json: {png_key}.layout overflow hits must be empty")
                psha = png_meta.get("pixelsSha256") or png_meta.get("rgbSha256")
                if not isinstance(psha, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", psha):
                    errors.append(f"{rel_dir}/verification.json: {png_key} missing valid 64-hex pixel SHA-256 hash")
                s_psha = png_meta.get("secondPixelsSha256")
                if not isinstance(s_psha, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", s_psha):
                    errors.append(f"{rel_dir}/verification.json: {png_key}.secondPixelsSha256 missing/invalid")
                elif isinstance(psha, str) and s_psha.lower() != psha.lower():
                    errors.append(f"{rel_dir}/verification.json: {png_key}.secondPixelsSha256 mismatch")

            outputs_meta = vdata.get("outputs")
            if not isinstance(outputs_meta, dict) or not outputs_meta:
                errors.append(f"{rel_dir}/verification.json: missing non-empty `outputs` SHA-256 manifest")
            else:
                for req_out in [p.name for p in htmls] + [p.name for p in pngs] + [p.name for p in reports]:
                    if req_out not in outputs_meta:
                        errors.append(f"{rel_dir}/verification.json: output `{req_out}` missing from `outputs` manifest")
                for fname, finfo in outputs_meta.items():
                    if not isinstance(finfo, dict):
                        errors.append(f"{rel_dir}/verification.json: outputs[{fname!r}] must be a JSON object")
                        continue
                    fp = atlas_dir / fname
                    if not fp.is_file():
                        errors.append(f"{rel_dir}/verification.json: listed output `{fname}` missing")
                        continue
                    bval = finfo.get("bytes")
                    hval = finfo.get("sha256")
                    if type(bval) is not int or bval <= 0:
                        errors.append(f"{rel_dir}/verification.json: `{fname}` missing valid integer `bytes`")
                    if not isinstance(hval, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", hval):
                        errors.append(f"{rel_dir}/verification.json: `{fname}` missing valid 64-hex `sha256`")
                    raw = fp.read_bytes()
                    if type(bval) is int and len(raw) != bval:
                        errors.append(f"{rel_dir}/verification.json: `{fname}` size mismatch ({len(raw)} != {bval})")
                    if isinstance(hval, str) and len(hval) == 64 and hashlib.sha256(raw).hexdigest().lower() != hval.lower():
                        errors.append(f"{rel_dir}/verification.json: `{fname}` sha256 mismatch")

    for fname in ("progress.md", "thought-chain.md"):
        fp = atlas_dir / fname
        if not fp.is_file() or fp.stat().st_size == 0:
            errors.append(f"{rel_dir}: missing or empty required file `{fname}`")

    tc_path = atlas_dir / "thought-chain.md"
    if tc_path.is_file():
        tc_text = tc_path.read_text(encoding="utf-8", errors="replace")
        if len(tc_text.strip()) < 400:
            errors.append(f"{rel_dir}/thought-chain.md: too short (<400 chars)")
        if PLACEHOLDER_RE.search(tc_text):
            errors.append(f"{rel_dir}/thought-chain.md: contains unresolved placeholder/TODO text")
        headings = re.findall(r"(?m)^#{1,4}\s+\S+", tc_text)
        if len(headings) < 5:
            errors.append(f"{rel_dir}/thought-chain.md: must contain at least 5 structured section headings (found {len(headings)})")
        for label, pat in THOUGHT_CHAIN_PILLARS:
            if not pat.search(tc_text):
                errors.append(f"{rel_dir}/thought-chain.md: missing required reasoning section `{label}`")

    prog_path = atlas_dir / "progress.md"
    if prog_path.is_file():
        prog_text = prog_path.read_text(encoding="utf-8", errors="replace")
        if len(prog_text.strip()) < 200:
            errors.append(f"{rel_dir}/progress.md: too short (<200 chars)")
        if PROGRESS_PLACEHOLDER_RE.search(prog_text):
            errors.append(f"{rel_dir}/progress.md: contains unresolved placeholder/TBD/FIXME text")
        prog_headings = re.findall(r"(?m)^#{1,4}\s+\S+", prog_text)
        if len(prog_headings) < 2:
            errors.append(f"{rel_dir}/progress.md: must contain at least 2 headings separating completed vs uncompleted items (found {len(prog_headings)})")
        prog_items = re.findall(r"(?m)^\s*(?:[-*]\s+(?:\[[ xX]\]\s+)?\S+|\d+\.\s+\S+|\|\s*[^-|][^|]*\|)", prog_text)
        if len(prog_items) < 2:
            errors.append(f"{rel_dir}/progress.md: must contain structured checklist/bullet/table items (found {len(prog_items)})")
        for label, pat in PROGRESS_LOG_PILLARS:
            if not pat.search(prog_text):
                errors.append(f"{rel_dir}/progress.md: missing required section `{label}`")


def main() -> int:
    errors: list[str] = []

    for req_root in ("CONTRIBUTING.md", "HARDWARE_DATABASE_SCHEMA.md", ".github/PULL_REQUEST_TEMPLATE.md"):
        if not (REPO_ROOT / req_root).is_file():
            errors.append(f"Missing required community governance file: {req_root}")

    exact_paths = check_repo_hygiene(errors)

    hw_root = REPO_ROOT / "hardware-database"
    dev_root = REPO_ROOT / "devices"

    soc_count = 0
    if hw_root.is_dir():
        for vendor_dir in sorted(p for p in hw_root.iterdir() if p.is_dir()):
            if not ASCII_DIR_RE.fullmatch(vendor_dir.name):
                errors.append(f"hardware-database/{vendor_dir.name}: vendor dir must use ASCII [A-Za-z0-9._-]+")
            for soc_dir in sorted(p for p in vendor_dir.iterdir() if p.is_dir()):
                if not ASCII_DIR_RE.fullmatch(soc_dir.name):
                    errors.append(f"{soc_dir.relative_to(REPO_ROOT).as_posix()}: SoC dir must use ASCII [A-Za-z0-9._-]+")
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

    atlas_count = 0
    atlas_root = REPO_ROOT / "offline-mode-atlases"
    if atlas_root.is_dir():
        atlas_readme = atlas_root / "README.md"
        if not atlas_readme.is_file() or atlas_readme.stat().st_size < 200:
            errors.append("offline-mode-atlases/README.md: missing or too short")
        for atlas_dir in sorted(p for p in atlas_root.iterdir() if p.is_dir()):
            atlas_count += 1
            validate_offline_atlas_dir(atlas_dir, errors, exact_paths)

    print(f"[validate_hardware_db] soc_entries={soc_count} device_entries={dev_count} offline_atlases={atlas_count} errors={len(errors)}")
    for e in errors:
        print(f"  FAIL: {e}")
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
