#!/usr/bin/env python3
"""Authoritative Machine-Computed Stage Gate & 2-Pass Adversarial Red-Team Scorer (v7.2).

Closes every P0 bypass & multi-lens hardware-limit omission:
1. Re-parses raw `dumpsys_media_camera.txt` directly from disk to reconcile ALL logical + physical lenses
   and detect truncated dumpsys (`declaredCameraCount`) or incomplete `missingRequested` pulls.
2. Strict schema & type validation (no silent `continue` on bad types, rejects bool-as-number / NaN / Inf,
   rejects workspace-escaping paths on checkpoints, artifacts, manifests, and evidence files).
3. Mode-Level Coverage Matrix (`modes[]` per lens in 03-capabilities.json) enforcing:
   - Front lens explicitly evaluates `4k` tier (real >=3840 dimension, or negative-evidence `not_applicable` with reason)
   - Every Rear lens explicitly evaluates `full_res`, `4k`/`16x9`/`isz`, AND `1080p_hfr` (>=1920, >=60fps)
   - Dual-track `raw` + `video` coverage (active non-N/A modes only!)
   - Retail-Spec & Stock-FPS Floor (`achievedFps`/`measuredFps` < max(retailSpecFps, stockFps) -> HARD FAIL!)
   - Native bit-depth guard (cannot claim DCG16/12-bit/14-bit purely from Android `RAW16` container or nonexistent file!)
4. Same-Sensor Line-Rate Consistency Law (`L = FLL * achievedFps` per `(lens, readoutGroup)`):
   - Any mode lagging >10% behind its own sensor/readout-group `L_max` without verified `wallEvidencePath`
     + `lineRateGapReason` -> HARD FAIL `LINE_RATE_UNDERUTILIZED`!
5. Mandatory Hardware-Wall & Anti-Regression Gate on BOTH `unlocked_live_verified` AND `verified_at_ceiling`:
   - Blocks stopping before hitting a real wall or dropping >15% below `lastCleanFps` without `mergeBisectProofPath`.
6. Deep Final ZIP + Full CamXv6 decode + `customize.sh` hash-comparison & abort check + Complete `SHA256SUMS` coverage
   + Exact `artifactSha256` / `capabilitiesSha256` / `experimentsSha256` binding in `06-verification.json` + per-mode captures.
7. Machine-computes and writes input-hash-bound `ADVERSARIAL_PASS_1.json` (Coverage & Retail Floor) and
   `ADVERSARIAL_PASS_2.json` (Line-Rate Physics, Walls & Live Binding) plus `AUDIT_SCORECARD.md` (real /100 denominator).
"""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys
import zipfile


SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import cam_recon  # noqa: E402
import qti_v6_inspect  # noqa: E402


VERSION = "7.2"
STAGES = ("baseline", "inventory", "capabilities", "package", "live-verified")
REQUIRED_CAP_KEYS = (
    "raw_formats",
    "multi_aspect_raw",
    "full_res_isz_dcg",
    "analog_digital_gain",
    "long_exposure_fll",
    "fps_blanking_oc",
    "video_codecs",
)
VALID_CAP_STATUSES = {
    "unlocked_live_verified",
    "candidate_offline_ready",
    "verified_at_ceiling",
    "deferred_readonly",
    "blocked_hardware",
    "not_applicable",
}
VALID_MODE_TIERS = {"full_res", "isz", "4k", "16x9", "binned", "1080p_hfr", "other"}
VALID_MODE_PATHS = {"raw", "video"}
PLACEHOLDER_RE = re.compile(r"(<[^>]{2,40}>|\bTODO\b|\bTBD\b|\bFIXME\b|\bplaceholder\b)", re.IGNORECASE)


def is_num(val: object) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(val)


def load_json(path: Path, label: str, errors: list[str], ws_root: Path | None = None) -> dict | None:
    if not path.is_file():
        errors.append(f"Missing required stage checkpoint: {label} ({path.name})")
        return None
    if ws_root is not None:
        try:
            resolved = path.resolve()
            root_res = ws_root.resolve()
            if resolved != root_res and root_res not in resolved.parents:
                errors.append(f"{label}: resolved path escapes workspace root")
                return None
        except OSError:
            errors.append(f"{label}: cannot resolve path inside workspace")
            return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            errors.append(f"{label}: expected JSON object")
            return None
        return data
    except Exception as exc:
        errors.append(f"{label}: invalid JSON ({exc})")
        return None


def resolve_evidence(ws: Path, rel_or_abs: object) -> Path | None:
    """Resolve evidence file strictly INSIDE workspace root (rejects escapes & placeholders)."""
    if not isinstance(rel_or_abs, str) or not rel_or_abs.strip():
        return None
    if PLACEHOLDER_RE.search(rel_or_abs):
        return None
    p = Path(rel_or_abs)
    if not p.is_absolute():
        p = ws / p
    try:
        resolved = p.resolve()
        ws_root = ws.resolve()
    except OSError:
        return None
    if resolved != ws_root and ws_root not in resolved.parents:
        return None
    return resolved if resolved.is_file() and resolved.stat().st_size > 0 else None


def strip_sh_comments(txt: str) -> str:
    return "\n".join(ln for ln in txt.splitlines() if not ln.lstrip().startswith("#"))


def audit_shell_blob(name: str, raw: bytes, platform: str, scope: str, errors: list[str], notes: list[str]) -> str:
    if b"\r\n" in raw:
        errors.append(f"{name}: contains Windows CRLF line endings (Android mksh requires LF only)")
    txt = raw.decode("utf-8", errors="replace")
    code = strip_sh_comments(txt)

    if re.search(r"\bchcon\s+--reference\b", code):
        errors.append(f"{name}: uses `chcon --reference` (unsupported on Android Toybox; use `stat -c %C` + `chcon`)")
    if re.search(r"\bexec\s+[3-9]\s*>", code) and re.search(r"\bflock\b", code):
        errors.append(f"{name}: uses `exec N>` with `flock` (mksh O_CLOEXEC -> EBADF; use inline `}} 9>\"$LOCK\"`)")
    if re.search(r"\bdumpsys\b[^\n]*media\.camera[^\n]*\|\s*head\b", code):
        errors.append(f"{name}: pipes `dumpsys media.camera` into `head` (triggers SIGPIPE provider crash!)")
    if re.search(r"\bdumpsys\b[^\n]*media\.camera[^\n]*\|\s*awk\b[^\n]*\bexit\b", code):
        errors.append(f"{name}: pipes `dumpsys media.camera` into early-exit `awk` (triggers SIGPIPE provider crash!)")
    if re.search(r"\$\(\s*dumpsys\b[^\)]*media\.camera", code) and not re.search(r"\$\(\s*dumpsys\b[^\)]*media\.camera[^\)]*\|", code):
        errors.append(f"{name}: captures raw `dumpsys media.camera` directly into a variable (E2BIG risk!)")

    base = Path(name[4:] if name.startswith("zip:") else name).name.lower()
    if base == "post-fs-data.sh" and re.search(r"\b(stop|start|setprop\s+ctl\.)\b", code):
        errors.append(f"{name}: restarts services inside post-fs-data.sh (bootloop risk; move async to service.sh)")

    if base == "service.sh" and scope == "offline-readonly":
        has_cond_optin = bool(re.search(
            r"(\[\s*-f\b|\btest\s+-f\b|\bif\s+\[)[^\n]*(enabled|verified|allow_boot|optin|opt-in|autostart|BOOT_ENABLE)",
            code, re.IGNORECASE,
        ))
        calls_enable = bool(re.search(r"\b(on|boot|apply|enable)\b", code))
        if calls_enable and not has_cond_optin:
            errors.append(f"{name}: offline-readonly candidate auto-enables on boot without a conditional opt-in/verified file guard")

    if re.search(r"\bmount\b[^\n]*(--bind|-o\s+[^\n]*bind)", code):
        if not re.search(r"\bnsenter\b", code):
            errors.append(f"{name}: performs bind mount without `nsenter -t 1 -m`")
        for m in re.finditer(r"\bmount\b[^\n]*tmpfs[^\n]*", code):
            line = m.group(0)
            if not re.search(r"(?:^|[,\s=])exec(?:$|[,\s\"'])", line):
                errors.append(f"{name}: tmpfs mount missing explicit `exec` option (`noexec` breaks dlopen): {line.strip()}")
        if re.search(r"\bumount\b", code):
            stop_m = re.search(r"(\bstop\b|ctl\.stop)", code)
            umount_m = re.search(r"\bumount\b", code)
            if not stop_m:
                errors.append(f"{name}: calls `umount` without stopping camera provider first (dlopen EBUSY)")
            elif umount_m and stop_m.start() > umount_m.start() and not re.search(r"stop_provider|stop_hal", code):
                notes.append(f"{name}: verify stop_provider runs before umount in all code paths")

    return code


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--workspace", type=Path, required=True, help="Workspace directory containing stage JSONs and outputs")
    ap.add_argument("--through", choices=STAGES, required=True, help="Furthest pipeline stage to gate")
    ap.add_argument("--scope", choices=["offline-readonly", "live-probe", "live-deploy"], default="offline-readonly",
                    help="Execution scope of this run")
    ap.add_argument("--artifact", type=Path, help="Final KernelSU .zip archive (required for --through package or live-verified)")
    args = ap.parse_args()

    ws = args.workspace.resolve()
    target_idx = STAGES.index(args.through)
    errors: list[str] = []
    notes: list[str] = []
    scores: dict[str, tuple[int, str]] = {}

    # Scope/Stage legality
    if args.through == "live-verified" and args.scope != "live-deploy":
        errors.append(f"Illegal combination: --through live-verified requires --scope live-deploy (got --scope {args.scope})")

    # === STAGE 1: 01-baseline.json + Raw Dumpsys Reconciliation (D1) ===
    baseline = load_json(ws / "01-baseline.json", "01-baseline.json", errors, ws_root=ws)
    platform = "unknown"
    auth_cams: dict[str, dict] = {}  # id -> {"facing": ..., "physicalIds": ...}
    dumpsys_sha = ""
    if baseline is not None:
        d1_errs_before = len(errors)
        platform = str(baseline.get("platform", "unknown")).lower()
        if platform not in ("qualcomm", "mediatek"):
            errors.append(f"01-baseline.json: unrecognized platform {platform!r}")
        if baseline.get("unexpectedProviderRestart") is True:
            errors.append("01-baseline.json: unexpectedProviderRestart=true during read-only recon (check SIGPIPE/head)")
        root_chk = str(baseline.get("rootCheck", ""))
        if "uid=0(" not in root_chk:
            errors.append(f"01-baseline.json: missing verified uid=0 rootCheck (got {root_chk!r})")
        inv_cnt = baseline.get("inventoryCount")
        if not is_num(inv_cnt) or inv_cnt <= 0:
            errors.append("01-baseline.json: inventoryCount must be > 0")
        miss_req = baseline.get("missingRequested")
        omitted_pull = baseline.get("omittedDueToMaxPull")
        pull_sum = baseline.get("pulledArtifacts") or baseline.get("pullSummary") or baseline.get("artifactPull")
        if isinstance(pull_sum, dict):
            if not isinstance(miss_req, list):
                miss_req = pull_sum.get("missingRequested")
            if not isinstance(omitted_pull, list):
                omitted_pull = pull_sum.get("omittedDueToMaxPull")
        if isinstance(miss_req, list) and len(miss_req) > 0:
            errors.append(f"01-baseline.json: incomplete artifact collection — missingRequested is non-empty ({miss_req[:5]})")
        if isinstance(omitted_pull, list) and len(omitted_pull) > 0:
            errors.append(f"01-baseline.json: incomplete artifact collection — omittedDueToMaxPull is non-empty ({omitted_pull[:5]})")
        if platform == "qualcomm" and not baseline.get("maxRAWSizesState"):
            errors.append("01-baseline.json: missing 3-state maxRAWSizesState (UNSET/EMPTY/SET:...)")

        dumpsys_p = resolve_evidence(ws, baseline.get("dumpsysFile"))
        decl_sha = str(baseline.get("dumpsysSha256", "")).strip().lower()
        if not dumpsys_p:
            errors.append("01-baseline.json: dumpsysFile missing, empty, or outside workspace")
        elif not re.fullmatch(r"[0-9a-f]{64}", decl_sha):
            errors.append("01-baseline.json: missing valid 64-hex dumpsysSha256")
        else:
            dumpsys_sha = sha256(dumpsys_p.read_bytes()).hexdigest().lower()
            if dumpsys_sha != decl_sha:
                errors.append("01-baseline.json: dumpsysSha256 mismatch with file on disk")
            # Authoritative re-parse of raw dumpsys to catch omitted secondary/physical lenses & truncated dumps!
            raw_parsed = cam_recon.summarize_dumpsys(dumpsys_p.read_text(encoding="utf-8", errors="replace"))
            raw_cams = raw_parsed.get("cameras") or []
            decl_cnt = raw_parsed.get("declaredCameraCount")
            if not raw_cams:
                errors.append("01-baseline.json: raw dumpsys_media_camera.txt contains 0 parseable cameras")
            elif isinstance(decl_cnt, int) and len(raw_cams) < decl_cnt:
                errors.append(
                    f"01-baseline.json: truncated dumpsys_media_camera.txt (header declares {decl_cnt} camera devices, "
                    f"but only {len(raw_cams)} camera sections parsed)"
                )
            declared_cams = (baseline.get("cameraSummary") or {}).get("cameras") or []
            declared_ids = [str(c.get("id")) for c in declared_cams if isinstance(c, dict) and c.get("id") is not None]
            if len(declared_ids) != len(set(declared_ids)):
                errors.append("01-baseline.json: duplicate camera IDs in cameraSummary")
            raw_id_set = set()
            short_id_map: dict[str, str] = {}
            for rc in raw_cams:
                cid = str(rc["id"])
                sid = str(rc.get("shortId") or cid)
                raw_id_set.add(cid)
                short_id_map[sid] = cid
                auth_cams[cid] = {
                    "shortId": sid,
                    "facing": rc.get("facing", "unknown"),
                    "physicalIds": [str(x) for x in (rc.get("physicalIds") or [])],
                    "hfrCount": len(rc.get("highSpeedVideoConfigs") or []),
                }
            # Only add physical sub-camera IDs that are NOT already represented by an existing HAL entry's shortId!
            for rc in raw_cams:
                for pid in rc.get("physicalIds") or []:
                    pid_s = str(pid)
                    if pid_s not in auth_cams and pid_s not in short_id_map:
                        auth_cams[pid_s] = {
                            "shortId": pid_s,
                            "facing": rc.get("facing", "unknown"),
                            "physicalIds": [],
                            "isPhysicalSub": True,
                        }
            missing_in_baseline = sorted(raw_id_set - set(declared_ids))
            if missing_in_baseline:
                errors.append(f"01-baseline.json: missing camera ID(s) present in raw dumpsys: {missing_in_baseline}")
            # Inherit declared facing if raw dumpsys didn't include android.lens.facing
            for dc in declared_cams:
                if isinstance(dc, dict) and str(dc.get("id")) in auth_cams:
                    cid = str(dc["id"])
                    if auth_cams[cid]["facing"] == "unknown" and dc.get("facing"):
                        auth_cams[cid]["facing"] = str(dc["facing"]).lower()

        d1_ok = len(errors) == d1_errs_before and bool(auth_cams)
        scores["D1"] = (10 if d1_ok else 0, f"platform={platform}, authoritative_lenses={len(auth_cams)}, dumpsys_reconciled={d1_ok}")
    else:
        scores["D1"] = (0, "Missing 01-baseline.json")

    cam_ids = sorted(auth_cams.keys())

    # === STAGE 2: 02-inventory.json (D3 + D7) ===
    inv = None
    if target_idx >= STAGES.index("inventory"):
        inv = load_json(ws / "02-inventory.json", "02-inventory.json", errors, ws_root=ws)
        if inv is not None:
            d3_errs_before = len(errors)
            lenses = inv.get("lenses")
            if not isinstance(lenses, dict):
                errors.append("02-inventory.json: `lenses` must be a JSON object")
                lenses = {}
            missing_lenses = [cid for cid in cam_ids if cid not in lenses]
            if missing_lenses:
                errors.append(f"02-inventory.json: missing lens entries for authoritative camera IDs {missing_lenses}")
            for cid in cam_ids:
                entry = lenses.get(cid)
                if not isinstance(entry, dict):
                    if cid in lenses:
                        errors.append(f"02-inventory.json: lenses[{cid}] must be a JSON object (got {type(entry).__name__})")
                    continue
                for req_k in ("sensorName", "chipId", "decodedBinaryProof", "callbackDisasmProof"):
                    val = entry.get(req_k)
                    if not isinstance(val, str) or not val.strip() or PLACEHOLDER_RE.search(val):
                        errors.append(f"02-inventory.json: lenses[{cid}].{req_k} missing/placeholder")
                    elif req_k.endswith("Proof"):
                        evp = resolve_evidence(ws, val)
                        if not evp:
                            errors.append(f"02-inventory.json: lenses[{cid}].{req_k} missing or outside workspace ({val!r})")
                        else:
                            txt = evp.read_text(encoding="utf-8", errors="replace")
                            if req_k == "decodedBinaryProof" and not re.search(r"(crc64|sensorid|resolutiondata|imgsensor|metastore|scenario|schema)", txt, re.IGNORECASE):
                                errors.append(f"02-inventory.json: lenses[{cid}].decodedBinaryProof lacks binary/sensor decode content ({val!r})")
                            if req_k == "callbackDisasmProof" and not re.search(r"(0x[0-9a-f]{3,}|ret|ldr|str|adr|gain|shutter|exposure|symbol)", txt, re.IGNORECASE):
                                errors.append(f"02-inventory.json: lenses[{cid}].callbackDisasmProof lacks disassembly/symbol evidence ({val!r})")
            d3_ok = len(errors) == d3_errs_before

            d7_errs_before = len(errors)
            codec = inv.get("codecAudit")
            if not isinstance(codec, dict):
                errors.append("02-inventory.json: `codecAudit` must be an object")
                codec = {}
            codec_ev = resolve_evidence(ws, codec.get("evidencePath"))
            entry_xmls = codec.get("entryXmls")
            if not isinstance(entry_xmls, list) or not entry_xmls:
                errors.append("02-inventory.json: codecAudit.entryXmls must be a non-empty list")
            if not codec_ev:
                errors.append("02-inventory.json: codecAudit.evidencePath missing or outside workspace")
            else:
                ctxt = codec_ev.read_text(encoding="utf-8", errors="replace")
                if not re.search(r"(media_codecs|media_profiles|c2\.|video/avc|video/hevc|include)", ctxt, re.IGNORECASE):
                    errors.append("02-inventory.json: codecAudit.evidencePath lacks codec XML/encoder content")
            d7_ok = len(errors) == d7_errs_before
            scores["D3"] = (10 if d3_ok else 0, f"lenses_decoded={len(lenses)}/{len(cam_ids)}, proofs_verified={d3_ok}")
            scores["D7"] = (10 if d7_ok else 0, f"codec_entries={len(entry_xmls) if isinstance(entry_xmls, list) else 0}")
        else:
            scores["D3"] = (0, "Missing 02-inventory.json")
            scores["D7"] = (0, "Missing 02-inventory.json")

    # === STAGE 3: 03-capabilities.json + Mode Matrix + Retail Floor + Line-Rate Audit (D2, D4, D5, D6) ===
    caps = None
    caps_sha = ""
    pass1_findings: list[str] = []
    pass2_findings: list[str] = []
    line_rate_report: dict[str, dict] = {}
    live_claimed_modes: dict[tuple[str, str], dict] = {}
    unlocked_live_count = 0
    oc_obligation_lenses: set[str] = set()
    exp_sha = ""
    ver_sha_file = ""

    if target_idx >= STAGES.index("capabilities"):
        caps_path = ws / "03-capabilities.json"
        caps = load_json(caps_path, "03-capabilities.json", errors, ws_root=ws)
        if caps is not None:
            caps_sha = sha256(caps_path.read_bytes()).hexdigest().lower()
            c_lenses = caps.get("lenses")
            if not isinstance(c_lenses, dict):
                errors.append("03-capabilities.json: `lenses` must be a JSON object")
                c_lenses = {}
            missing_cap_lenses = [cid for cid in cam_ids if cid not in c_lenses]
            if missing_cap_lenses:
                msg = f"03-capabilities.json: missing authoritative camera IDs {missing_cap_lenses}"
                errors.append(msg)
                pass1_findings.append(msg)

            row_errs: dict[str, list[str]] = {k: [] for k in REQUIRED_CAP_KEYS}
            mode_errs: list[str] = []
            line_rate_errs: list[str] = []
            all_paths_seen: set[str] = set()

            for cid in cam_ids:
                if cid not in c_lenses:
                    continue
                ldata = c_lenses[cid]
                if not isinstance(ldata, dict):
                    msg = f"03-capabilities.json: lenses[{cid}] must be a JSON object (got {type(ldata).__name__})"
                    errors.append(msg)
                    pass1_findings.append(msg)
                    for k in REQUIRED_CAP_KEYS:
                        row_errs[k].append(msg)
                    continue

                # 7 summary rows
                for k in REQUIRED_CAP_KEYS:
                    row = ldata.get(k)
                    if not isinstance(row, dict):
                        row_errs[k].append(f"{cid}: missing/invalid row '{k}'")
                        continue
                    for fld in ("stock", "hardware_ceiling", "status", "evidence_path", "reason_or_next_probe"):
                        raw_v = row.get(fld)
                        if not isinstance(raw_v, str) or not raw_v.strip() or PLACEHOLDER_RE.search(raw_v):
                            row_errs[k].append(f"{cid}.{k}.{fld} empty/non-string/placeholder")
                    st = row.get("status")
                    if st not in VALID_CAP_STATUSES:
                        row_errs[k].append(f"{cid}.{k}.status invalid ({st!r})")
                    if not resolve_evidence(ws, row.get("evidence_path")):
                        row_errs[k].append(f"{cid}.{k}.evidence_path missing/outside workspace ({row.get('evidence_path')!r})")
                    if args.scope == "offline-readonly" and st == "unlocked_live_verified":
                        row_errs[k].append(f"{cid}.{k} claims unlocked_live_verified under offline-readonly scope")
                    if k == "fps_blanking_oc" and st in ("unlocked_live_verified", "verified_at_ceiling"):
                        oc_obligation_lenses.add(cid)

                # Authoritative facing from raw dumpsys (reject conflicting self-declared facing!)
                raw_facing = str(auth_cams[cid].get("facing") or "unknown").lower()
                decl_facing = str(ldata.get("facing") or "").lower()
                if raw_facing != "unknown" and decl_facing and decl_facing != raw_facing:
                    msg = f"FACING_CONFLICT: {cid} declared facing={decl_facing!r} conflicts with raw dumpsys facing={raw_facing!r}"
                    mode_errs.append(msg)
                    pass1_findings.append(msg)
                facing = raw_facing if raw_facing != "unknown" else (decl_facing or "unknown")
                modes = ldata.get("modes")
                if not isinstance(modes, list) or not modes:
                    msg = f"03-capabilities.json: lenses[{cid}] missing non-empty `modes` array (per-mode tier & line-rate matrix required)"
                    mode_errs.append(msg)
                    pass1_findings.append(msg)
                    continue

                tiers_seen: set[str] = set()
                mode_ids_seen: set[str] = set()
                groups: dict[str, list[dict]] = {}

                for idx_m, m in enumerate(modes):
                    if not isinstance(m, dict):
                        mode_errs.append(f"{cid}.modes[{idx_m}] must be an object")
                        continue
                    mid = m.get("modeId") if isinstance(m.get("modeId"), str) else ""
                    mid = mid.strip()
                    tier = m.get("tier").strip().lower() if isinstance(m.get("tier"), str) else ""
                    mpath = m.get("path").strip().lower() if isinstance(m.get("path"), str) else ""
                    rgrp = m.get("readoutGroup").strip() if isinstance(m.get("readoutGroup"), str) else ""
                    mst = m.get("status").strip() if isinstance(m.get("status"), str) else ""
                    if not mid or mid in mode_ids_seen:
                        mode_errs.append(f"{cid}.modes[{idx_m}]: missing or duplicate modeId {mid!r}")
                    else:
                        mode_ids_seen.add(mid)
                    if tier not in VALID_MODE_TIERS:
                        mode_errs.append(f"{cid}.{mid}: invalid tier {tier!r}")
                    if mpath not in VALID_MODE_PATHS:
                        mode_errs.append(f"{cid}.{mid}: invalid path {mpath!r} (expected 'raw' or 'video')")
                    elif mst != "not_applicable":
                        # Only active (non-N/A) modes satisfy dual-track RAW + Video coverage!
                        all_paths_seen.add(mpath)
                    if mst not in VALID_CAP_STATUSES:
                        mode_errs.append(f"{cid}.{mid}: invalid status {mst!r}")
                    if args.scope == "offline-readonly" and mst == "unlocked_live_verified":
                        mode_errs.append(f"{cid}.{mid}: cannot claim unlocked_live_verified under offline-readonly")
                    mode_ev = resolve_evidence(ws, m.get("evidencePath"))
                    if not mode_ev:
                        mode_errs.append(f"{cid}.{mid}: evidencePath missing/outside workspace ({m.get('evidencePath')!r})")

                    # Native bit-depth vs RAW16 container guard (strict isinstance + path existence check!)
                    nb_raw = m.get("nativeBitDepth")
                    bit_claim = f"{mid} {nb_raw if isinstance(nb_raw, str) else ''}".lower()
                    if any(tok in bit_claim for tok in ("dcg16", "raw12", "raw14", "12bit", "14bit", "12-bit", "14-bit", "16-bit")):
                        if mst != "not_applicable":
                            nb_ev = m.get("nativeBitDepthEvidence")
                            nb_ev_path = m.get("nativeBitDepthEvidencePath")
                            if not isinstance(nb_ev, str) or not nb_ev.strip() or PLACEHOLDER_RE.search(nb_ev) or "raw16 container" in nb_ev.lower():
                                msg = f"{cid}.{mid}: claims {bit_claim.strip()} without valid string `nativeBitDepthEvidence` (JSON null or RAW16 container rejected)"
                                mode_errs.append(msg)
                                pass2_findings.append(msg)
                            else:
                                # If nativeBitDepthEvidencePath is supplied OR nativeBitDepthEvidence cites a file path, it MUST exist inside workspace!
                                looks_like_path = bool(re.search(r"[/\\]|\.(txt|json|md|log|png|bin|raw|dng|tsv)\b", nb_ev, re.IGNORECASE))
                                if nb_ev_path is not None:
                                    if not resolve_evidence(ws, nb_ev_path):
                                        msg = f"{cid}.{mid}: nativeBitDepthEvidencePath missing/outside workspace ({nb_ev_path!r})"
                                        mode_errs.append(msg)
                                        pass2_findings.append(msg)
                                elif looks_like_path:
                                    # Extract path-like token if embedded, or test full string
                                    cand_tokens = [nb_ev.strip()] + re.findall(r"[A-Za-z0-9_.\-/\\]+\.(?:txt|json|md|log|png|bin|raw|dng|tsv)", nb_ev, re.IGNORECASE)
                                    if not any(resolve_evidence(ws, tok) for tok in cand_tokens):
                                        msg = f"{cid}.{mid}: nativeBitDepthEvidence references nonexistent/outside-workspace file ({nb_ev!r})"
                                        mode_errs.append(msg)
                                        pass2_findings.append(msg)

                    if mst == "not_applicable":
                        na_reason = next(
                            (m.get(rk).strip() for rk in ("reason", "notApplicableReason", "note", "reason_or_next_probe")
                             if isinstance(m.get(rk), str) and m.get(rk).strip()),
                            "",
                        )
                        if not na_reason or PLACEHOLDER_RE.search(na_reason) or not mode_ev:
                            msg = f"{cid}.{mid}: not_applicable tier requires non-placeholder `reason` AND verified `evidencePath` before satisfying coverage"
                            mode_errs.append(msg)
                            pass1_findings.append(msg)
                        elif tier in VALID_MODE_TIERS:
                            tiers_seen.add(tier)
                        continue

                    if not rgrp or PLACEHOLDER_RE.search(rgrp):
                        msg = f"{cid}.{mid}: active mode MUST specify non-empty `readoutGroup` (cannot opt out of line-rate audit)"
                        mode_errs.append(msg)
                        pass2_findings.append(msg)

                    dims_ok = True
                    for nf in ("width", "height", "fll", "llp", "stockFps", "achievedFps"):
                        if not is_num(m.get(nf)) or m[nf] <= 0:
                            mode_errs.append(f"{cid}.{mid}: `{nf}` must be a positive finite number")
                            dims_ok = False

                    # Tier geometry & HFR plausibility check (prevents 1920x1080 satisfying `4k`!)
                    tier_valid_geom = True
                    if dims_ok and tier in VALID_MODE_TIERS:
                        long_edge = max(float(m["width"]), float(m["height"]))
                        if tier == "8k" and long_edge < 7000:
                            msg = f"TIER_DIMENSION_MISMATCH: {cid}.{mid} claims tier `8k` with {m['width']}x{m['height']} (need long edge >= 7000)"
                            mode_errs.append(msg)
                            pass1_findings.append(msg)
                            tier_valid_geom = False
                        elif tier == "4k" and long_edge < 3840:
                            msg = f"TIER_DIMENSION_MISMATCH: {cid}.{mid} claims tier `4k` with {m['width']}x{m['height']} (need long edge >= 3840; otherwise mark `not_applicable` with hardware evidence!)"
                            mode_errs.append(msg)
                            pass1_findings.append(msg)
                            tier_valid_geom = False
                        elif tier == "1080p_hfr":
                            peak_fps = max(float(m["achievedFps"]), float(m["stockFps"]), float(m["retailSpecFps"]) if is_num(m.get("retailSpecFps")) else 0.0)
                            if long_edge < 1920 or peak_fps < 60.0:
                                msg = f"TIER_DIMENSION_MISMATCH: {cid}.{mid} claims tier `1080p_hfr` with {m['width']}x{m['height']}@{peak_fps}fps (need >=1920 and >=60fps)"
                                mode_errs.append(msg)
                                pass1_findings.append(msg)
                                tier_valid_geom = False
                        if tier_valid_geom:
                            tiers_seen.add(tier)

                    retail = m.get("retailSpecFps")
                    if retail is not None and (not is_num(retail) or retail <= 0):
                        mode_errs.append(f"{cid}.{mid}: `retailSpecFps` must be null or a positive number")
                    if dims_ok and mst in ("unlocked_live_verified", "verified_at_ceiling"):
                        floor_fps = max(float(retail) if is_num(retail) else 0.0, float(m["stockFps"]))
                        if float(m["achievedFps"]) + 1e-6 < floor_fps:
                            floor_src = "retailSpecFps" if (is_num(retail) and float(retail) >= float(m["stockFps"])) else "stockFps"
                            msg = (
                                f"BELOW_RETAIL_SPEC: {cid}.{mid} achievedFps={m['achievedFps']} < "
                                f"{floor_src}={floor_fps} (cannot mark {mst} below official retail/stock spec!)"
                            )
                            mode_errs.append(msg)
                            pass1_findings.append(msg)

                    if mst in ("unlocked_live_verified", "verified_at_ceiling"):
                        oc_obligation_lenses.add(cid)
                        live_claimed_modes[(cid, mid)] = m
                    if mst == "unlocked_live_verified":
                        unlocked_live_count += 1

                    if rgrp and is_num(m.get("fll")) and is_num(m.get("achievedFps")) and m["fll"] > 0 and m["achievedFps"] > 0:
                        groups.setdefault(rgrp, []).append(m)

                # Mandatory per-facing tier coverage (prevents forgetting Front 4K or Rear 1080p HFR!)
                if facing == "front":
                    if "full_res" not in tiers_seen:
                        msg = f"COVERAGE_GAP: front lens {cid} missing `full_res` tier in modes[]"
                        mode_errs.append(msg)
                        pass1_findings.append(msg)
                    if "4k" not in tiers_seen:
                        msg = f"COVERAGE_GAP: front lens {cid} missing explicit `4k` tier evaluation in modes[] (evaluate 4K30 or provide negative-evidence not_applicable)"
                        mode_errs.append(msg)
                        pass1_findings.append(msg)
                elif facing == "back":
                    if "full_res" not in tiers_seen:
                        msg = f"COVERAGE_GAP: back lens {cid} missing `full_res` tier in modes[]"
                        mode_errs.append(msg)
                        pass1_findings.append(msg)
                    if not (tiers_seen & {"4k", "16x9", "isz"}):
                        msg = f"COVERAGE_GAP: back lens {cid} missing `4k`/`16x9`/`isz` crop tier in modes[]"
                        mode_errs.append(msg)
                        pass1_findings.append(msg)
                    if "1080p_hfr" not in tiers_seen:
                        msg = f"COVERAGE_GAP: back lens {cid} missing explicit `1080p_hfr` tier in modes[] (low-res high-FPS HFR must not be omitted!)"
                        mode_errs.append(msg)
                        pass1_findings.append(msg)

                # Same-Sensor Cross-Mode Line-Rate Consistency Audit (Pass 2: L = FLL * fps)
                lens_lr = {}
                for rgrp, grp_modes in groups.items():
                    rates = [(m["modeId"], float(m["fll"]) * float(m["achievedFps"]), m) for m in grp_modes]
                    l_max = max(r[1] for r in rates)
                    ref_mid = max(rates, key=lambda r: r[1])[0]
                    grp_entries = []
                    for mid, l_val, m in rates:
                        lag_pct = (l_max - l_val) / l_max * 100.0 if l_max > 0 else 0.0
                        grp_entries.append({"modeId": mid, "lineRateHz": round(l_val, 1), "lagPctVsMax": round(lag_pct, 2)})
                        if l_val < 0.90 * l_max:
                            gap_reason = str(m.get("lineRateGapReason", "")).strip()
                            wall_ev = resolve_evidence(ws, m.get("wallEvidencePath"))
                            if not gap_reason or PLACEHOLDER_RE.search(gap_reason) or not wall_ev:
                                msg = (
                                    f"LINE_RATE_UNDERUTILIZED: {cid}.{mid} (readoutGroup={rgrp}) L={l_val:.0f} lines/s "
                                    f"lags {lag_pct:.1f}% behind {cid}.{ref_mid} L_max={l_max:.0f} lines/s (>10% gap without "
                                    f"`lineRateGapReason` + verified `wallEvidencePath`! Check inherited slow LLP/FLL!)"
                                )
                                line_rate_errs.append(msg)
                                pass2_findings.append(msg)
                    lens_lr[rgrp] = {"lMaxHz": round(l_max, 1), "refModeId": ref_mid, "modes": grp_entries}
                line_rate_report[cid] = lens_lr

            # Dual-track RAW + Video coverage check across device
            if "raw" not in all_paths_seen or "video" not in all_paths_seen:
                msg = f"DUAL_TRACK_GAP: modes[] must evaluate BOTH 'raw' AND 'video' paths (found only {sorted(all_paths_seen)})"
                mode_errs.append(msg)
                pass1_findings.append(msg)

            for k, errs in row_errs.items():
                if errs:
                    msg = f"03-capabilities.json [{k}]: " + "; ".join(errs[:5])
                    errors.append(msg)
                    pass1_findings.append(msg)
            errors.extend(mode_errs)
            errors.extend(line_rate_errs)

            d2_ok = not missing_cap_lenses and not row_errs["raw_formats"] and not row_errs["full_res_isz_dcg"] and not mode_errs
            d4_ok = not row_errs["multi_aspect_raw"]
            d5_ok = not row_errs["analog_digital_gain"] and not row_errs["long_exposure_fll"]
            d6_ok = not row_errs["fps_blanking_oc"] and not line_rate_errs
            scores["D2"] = (10 if d2_ok else 0, f"lenses={len(cam_ids)}, mode_matrix_and_retail_floor_ok={not mode_errs}")
            scores["D4"] = (10 if d4_ok else 0, f"multi_aspect_raw={d4_ok}")
            scores["D5"] = (10 if d5_ok else 0, f"gain_and_fll={d5_ok}")
            scores["D6"] = (10 if d6_ok else 0, f"fps_oc_and_line_rate_ok={d6_ok}")
        else:
            for k in ("D2", "D4", "D5", "D6"):
                scores[k] = (0, "Missing 03-capabilities.json")

    # === STAGE 4: Package & Deep ZIP Audit (D8 + D9 + D10) ===
    zip_sh_count = 0
    zip_has_core_so = False
    artifact_sha = ""
    if target_idx >= STAGES.index("package"):
        reports_ok = True
        for req_doc in ("CAPABILITY_GAP_AND_DELIVERY.md", "THOUGHT_CHAIN_AND_PITFALLS.md"):
            p = ws / req_doc
            if not p.is_file() or p.stat().st_size < 200:
                msg = f"Missing or trivially empty report: {req_doc}"
                errors.append(msg)
                pass2_findings.append(msg)
                reports_ok = False

        art_resolved = resolve_evidence(ws, str(args.artifact)) if args.artifact else None
        if not art_resolved:
            errors.append("--artifact <final.zip> is REQUIRED and MUST reside inside workspace for --through package / live-verified")
        else:
            artifact_sha = sha256(art_resolved.read_bytes()).hexdigest().lower()
            zip_errors_before = len(errors)
            combined_code = ""
            customize_code = None
            with zipfile.ZipFile(art_resolved, "r") as zf:
                names = zf.namelist()
                if len(names) != len(set(names)):
                    errors.append(f"{args.artifact.name}: duplicate ZIP member names detected")
                if "module.prop" not in names:
                    errors.append(f"{args.artifact.name}: missing module.prop")
                if "customize.sh" not in names:
                    errors.append(f"{args.artifact.name}: missing mandatory customize.sh installer with stock firmware SHA-256 verification")
                for member in names:
                    if member.startswith("/") or ".." in Path(member).parts:
                        errors.append(f"{args.artifact.name}: unsafe member path {member!r}")
                        continue
                    if member.endswith("/"):
                        continue
                    raw = zf.read(member)
                    low = member.lower()
                    if low.endswith(".sh"):
                        zip_sh_count += 1
                        sh_code = audit_shell_blob(f"zip:{member}", raw, platform, args.scope, errors, notes)
                        combined_code += "\n" + sh_code
                        if Path(member).name == "customize.sh":
                            customize_code = sh_code
                    if "camera.qcom.core.so" in low:
                        zip_has_core_so = True
                    if platform == "qualcomm" and "sensormodule" in low and low.endswith(".bin"):
                        try:
                            b = qti_v6_inspect.CamXv6Binary(raw, strict_crc=True)
                            drv = qti_v6_inspect.decode_sensor_driver(b)
                            if not drv.get("schemaSupported") or drv.get("partialDecode"):
                                errors.append(f"zip:{member}: CamX v6 full decode failed/partial ({drv.get('warnings')})")
                        except Exception as exc:
                            errors.append(f"zip:{member}: CamX v6 validation FAILED ({exc})")

                if customize_code is not None:
                    # Accept direct SHA-256 check in customize.sh OR delegation to a bundled helper script that performs SHA-256 comparison + abort
                    delegates_check = bool(re.search(r"(check[-_]stock|verify[-_]stock|sha256)", customize_code, re.IGNORECASE))
                    target_blob = customize_code if re.search(r"sha256", customize_code, re.IGNORECASE) else (combined_code if delegates_check else "")
                    if not target_blob or not re.search(r"sha256", target_blob, re.IGNORECASE):
                        errors.append("zip:customize.sh: missing mandatory stock firmware SHA-256 verification (direct or delegated)")
                    else:
                        has_cmp = bool(re.search(r"(!=|-ne\b|\bcase\b|\bgrep\b|\[\s*\"?\$)", target_blob))
                        has_abort = bool(re.search(r"\b(abort|exit\s+[1-9]|return\s+[1-9])\b", target_blob))
                        if not (has_cmp and has_abort):
                            errors.append(
                                "zip:customize.sh: mentions sha256 without an actual hash comparison + mismatch abort/exit guard"
                            )

                if zip_sh_count == 0:
                    errors.append(f"{args.artifact.name}: contains 0 shell scripts")
                if platform == "qualcomm":
                    if "persist.vendor.camera.maxRAWSizes" not in combined_code:
                        errors.append(f"{args.artifact.name}: Qualcomm module MISSING mandatory reversible persist.vendor.camera.maxRAWSizes=55")
                    elif not re.search(r"(--delete|\s-d\b)", combined_code):
                        errors.append(f"{args.artifact.name}: Qualcomm module sets maxRAWSizes but has no --delete/-d UNSET restore path")

                if zip_has_core_so:
                    exp_p = ws / "04-experiments.json"
                    exp = load_json(exp_p, "04-experiments.json", errors, ws_root=ws)
                    sv = exp.get("maxRAWSizesSingleVarTest") if isinstance(exp, dict) else None
                    snaps = sv.get("snapshots") if isinstance(sv, dict) else None
                    proved_prop_failed = bool(
                        isinstance(sv, dict)
                        and sv.get("executedLive") is True
                        and sv.get("propertySufficient") is False
                        and sv.get("providerRestarted") is True
                        and sv.get("allCameraIdsRestored") is True
                        and isinstance(snaps, dict) and {"A", "B", "A_RESTORED"}.issubset(snaps.keys())
                        and resolve_evidence(ws, sv.get("evidencePath"))
                    )
                    if not proved_prop_failed:
                        errors.append(
                            f"{args.artifact.name}: contains patched camera.qcom.core.so WITHOUT live single-variable A/B/A proof!"
                        )

                sha_files = [p for p in ws.rglob("SHA256SUMS") if not ({"recon", "stock"} & {x.lower() for x in p.relative_to(ws).parts})]
                if not sha_files:
                    errors.append("Missing SHA256SUMS manifest for release artifact")
                covered_artifact = False
                covered_zip_members: set[str] = set()
                file_members = {m for m in names if not m.endswith("/")}
                for sf in sha_files:
                    if not resolve_evidence(ws, str(sf)):
                        errors.append(f"SHA256SUMS manifest escapes workspace root: {sf}")
                        continue
                    valid_lines = 0
                    for idx, raw_ln in enumerate(sf.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                        ln = raw_ln.strip()
                        if not ln or ln.startswith("#"):
                            continue
                        m = re.match(r"^([0-9a-fA-F]{64})\s+\*?(.+)$", ln)
                        if not m:
                            errors.append(f"{sf.relative_to(ws)}:{idx}: malformed SHA256SUMS line: {ln!r}")
                            continue
                        valid_lines += 1
                        exp_hex = m.group(1).lower()
                        target = m.group(2).strip()
                        if target.startswith("zip:"):
                            mem = target[4:]
                            if mem not in names:
                                errors.append(f"{sf.relative_to(ws)}:{idx}: ZIP member {mem!r} missing from {args.artifact.name}")
                            else:
                                got = sha256(zf.read(mem)).hexdigest().lower()
                                if got != exp_hex:
                                    errors.append(f"{sf.relative_to(ws)}:{idx}: SHA-256 mismatch for {target}")
                                else:
                                    covered_zip_members.add(mem)
                        else:
                            cand = resolve_evidence(ws, str((sf.parent / target))) or resolve_evidence(ws, target)
                            if not cand:
                                errors.append(f"{sf.relative_to(ws)}:{idx}: file {target!r} missing or outside workspace")
                            else:
                                got = sha256(cand.read_bytes()).hexdigest().lower()
                                if got != exp_hex:
                                    errors.append(f"{sf.relative_to(ws)}:{idx}: SHA-256 mismatch for {target}")
                                elif cand.resolve() == art_resolved:
                                    covered_artifact = True
                    if valid_lines == 0:
                        errors.append(f"{sf.relative_to(ws)}: contains 0 checksum entries")
                if sha_files and not covered_artifact:
                    errors.append(f"SHA256SUMS does not cover release archive {args.artifact.name}")
                missing_zip_sums = sorted(file_members - covered_zip_members)
                if sha_files and missing_zip_sums:
                    errors.append(f"SHA256SUMS missing zip:<member> entries for {args.artifact.name}: {missing_zip_sums[:6]}")

            d8_ok = not [e for e in errors[zip_errors_before:] if e.startswith("zip:") or "maxRAWSizes" in e or "camera.qcom.core.so" in e or "customize.sh" in e]
            d9_ok = not [e for e in errors[zip_errors_before:] if "SHA256SUMS" in e or "CamX v6" in e or "module.prop" in e or "duplicate ZIP" in e]
            if len(errors) > zip_errors_before:
                pass2_findings.extend(errors[zip_errors_before:])
            d10_ok = reports_ok
            scores["D8"] = (10 if d8_ok else 0, f"zip_shell_scripts={zip_sh_count}, core_so={zip_has_core_so}")
            scores["D9"] = (10 if d9_ok else 0, f"artifact={args.artifact.name}, full_manifest_and_bin_ok={d9_ok}")
            scores["D10"] = (10 if d10_ok else 0, f"reports_valid={d10_ok}, scope={args.scope}")

    # === STAGE 5: Live Verification + Hardware Walls + Artifact/Capabilities/Experiments Binding ===
    if target_idx >= STAGES.index("live-verified"):
        exp_path = ws / "04-experiments.json"
        exp_live = None
        if exp_path.is_file() or oc_obligation_lenses:
            exp_live = load_json(exp_path, "04-experiments.json", errors, ws_root=ws)
            if exp_live is not None and resolve_evidence(ws, str(exp_path)):
                exp_sha = sha256(exp_path.read_bytes()).hexdigest().lower()

        ver_errs_before = len(errors)
        ver_path = ws / "06-verification.json"
        ver = load_json(ver_path, "06-verification.json", errors, ws_root=ws)
        if ver is not None and resolve_evidence(ws, str(ver_path)):
            ver_sha_file = sha256(ver_path.read_bytes()).hexdigest().lower()
        if ver is not None:
            for req_bool in ("onPassed", "offRestoredStock", "reEnablePassed", "mapFilesShaVerified"):
                if ver.get(req_bool) is not True:
                    msg = f"06-verification.json: {req_bool} must be true for live-verified"
                    errors.append(msg)
                    pass2_findings.append(msg)
            if not resolve_evidence(ws, ver.get("evidencePath")):
                msg = "06-verification.json: missing valid evidencePath inside workspace"
                errors.append(msg)
                pass2_findings.append(msg)
            ver_sha = str(ver.get("artifactSha256", "")).strip().lower() if isinstance(ver.get("artifactSha256"), str) else ""
            if artifact_sha and ver_sha != artifact_sha:
                msg = f"06-verification.json: artifactSha256 ({ver_sha[:12]!r}) != current ZIP ({artifact_sha[:12]}) — stale live verification!"
                errors.append(msg)
                pass2_findings.append(msg)
            ver_caps_sha = str(ver.get("capabilitiesSha256", "")).strip().lower() if isinstance(ver.get("capabilitiesSha256"), str) else ""
            if caps_sha and ver_caps_sha != caps_sha:
                msg = f"06-verification.json: capabilitiesSha256 ({ver_caps_sha[:12]!r}) != current 03-capabilities.json ({caps_sha[:12]}) — stale verification after capability edit!"
                errors.append(msg)
                pass2_findings.append(msg)
            ver_exp_sha = str(ver.get("experimentsSha256", "")).strip().lower() if isinstance(ver.get("experimentsSha256"), str) else ""
            if exp_sha and ver_exp_sha != exp_sha:
                msg = f"06-verification.json: experimentsSha256 ({ver_exp_sha[:12]!r}) != current 04-experiments.json ({exp_sha[:12]}) — stale verification after experiment edit!"
                errors.append(msg)
                pass2_findings.append(msg)
            if unlocked_live_count == 0:
                msg = "06-verification.json: --through live-verified requires at least one `unlocked_live_verified` mode in 03-capabilities.json"
                errors.append(msg)
                pass2_findings.append(msg)
            else:
                captures = ver.get("modeCaptures")
                if not isinstance(captures, list) or not captures:
                    msg = "06-verification.json: missing `modeCaptures` list proving live capture for unlocked/ceiling modes"
                    errors.append(msg)
                    pass2_findings.append(msg)
                else:
                    cap_map = {(str(c.get("cameraId")), str(c.get("modeId"))): c for c in captures if isinstance(c, dict)}
                    for (cid, mid), mdecl in live_claimed_modes.items():
                        mc = cap_map.get((cid, mid))
                        if not mc:
                            msg = f"06-verification.json: missing live modeCapture entry for {cid}.{mid}"
                            errors.append(msg)
                            pass2_findings.append(msg)
                            continue
                        mfps = mc.get("measuredFps")
                        mc_ev = resolve_evidence(ws, mc.get("evidencePath"))
                        if not is_num(mfps) or mfps <= 0 or not mc_ev:
                            msg = f"06-verification.json: invalid measuredFps or evidencePath for {cid}.{mid}"
                            errors.append(msg)
                            pass2_findings.append(msg)
                            continue
                        mc_txt = mc_ev.read_text(encoding="utf-8", errors="replace")
                        ev_fps_vals: list[float] = []
                        for fm in re.finditer(r"(?:hw_fps|measured_?fps|fps)\s*[=:]\s*(\d+(?:\.\d+)?)|(\d+(?:\.\d+)?)\s*fps\b", mc_txt, re.IGNORECASE):
                            ev_fps_vals.append(float(fm.group(1) or fm.group(2)))
                        for dm in re.finditer(r"(?:dt_p50|dt_ms)\s*[=:]\s*(\d+(?:\.\d+)?)\s*ms\b", mc_txt, re.IGNORECASE):
                            dt_v = float(dm.group(1))
                            if dt_v > 0:
                                ev_fps_vals.append(1000.0 / dt_v)
                        if not ev_fps_vals:
                            msg = f"06-verification.json: modeCapture evidence for {cid}.{mid} lacks numeric frame/FPS capture measurements ({mc.get('evidencePath')!r})"
                            errors.append(msg)
                            pass2_findings.append(msg)
                            continue
                        if not any(abs(v - float(mfps)) <= max(1.5, 0.05 * float(mfps)) for v in ev_fps_vals):
                            msg = (
                                f"CAPTURE_EVIDENCE_FPS_MISMATCH: {cid}.{mid} claims measuredFps={mfps} "
                                f"but {mc.get('evidencePath')!r} only reports FPS {ev_fps_vals[:5]}"
                            )
                            errors.append(msg)
                            pass2_findings.append(msg)
                        # Verify measured FPS against declared achievedFps AND max(retailSpecFps, stockFps)!
                        decl_fps = mdecl.get("achievedFps")
                        if is_num(decl_fps) and abs(mfps - decl_fps) > max(1.0, 0.03 * decl_fps):
                            msg = f"MEASURED_VS_DECLARED_MISMATCH: {cid}.{mid} measuredFps={mfps} contradicts declared achievedFps={decl_fps}"
                            errors.append(msg)
                            pass2_findings.append(msg)
                        retail_fps = mdecl.get("retailSpecFps")
                        stock_fps = mdecl.get("stockFps")
                        floor_fps = max(float(retail_fps) if is_num(retail_fps) else 0.0, float(stock_fps) if is_num(stock_fps) else 0.0)
                        if floor_fps > 0 and mfps + 0.5 < floor_fps:
                            msg = f"MEASURED_BELOW_RETAIL_SPEC: {cid}.{mid} measuredFps={mfps} < floor={floor_fps}"
                            errors.append(msg)
                            pass2_findings.append(msg)
        else:
            pass2_findings.append("Missing or invalid 06-verification.json")
        if len(errors) > ver_errs_before:
            scores["D9"] = (0, "LIVE_VERIFICATION_FAILED_OR_STALE (06-verification.json)")

        # Hardware-Wall & Anti-Regression check for EVERY lens claiming unlocked_live_verified OR verified_at_ceiling!
        if oc_obligation_lenses:
            wall_errs_before = len(errors)
            walls = (exp_live or {}).get("overclockWalls") if isinstance(exp_live, dict) else None
            if not isinstance(walls, dict):
                msg = "04-experiments.json: missing `overclockWalls` proving real hardware walls for overclocked/ceiling lenses"
                errors.append(msg)
                pass2_findings.append(msg)
            else:
                for cid in sorted(oc_obligation_lenses):
                    entry = walls.get(cid)
                    if not isinstance(entry, dict):
                        msg = f"04-experiments.json: overclockWalls missing entry for lens {cid}"
                        errors.append(msg)
                        pass2_findings.append(msg)
                        continue
                    for req_f in ("lastCleanPoint", "firstHardwareWall", "productionTarget"):
                        val = str(entry.get(req_f, "")).strip()
                        if not val or PLACEHOLDER_RE.search(val):
                            msg = f"04-experiments.json: overclockWalls[{cid}].{req_f} missing/placeholder"
                            errors.append(msg)
                            pass2_findings.append(msg)
                    if not resolve_evidence(ws, entry.get("wallEvidencePath")):
                        msg = f"04-experiments.json: overclockWalls[{cid}].wallEvidencePath missing/outside workspace"
                        errors.append(msg)
                        pass2_findings.append(msg)
                    lc_fps = entry.get("lastCleanFps")
                    prod_fps = entry.get("productionFps")
                    if not is_num(lc_fps) or not is_num(prod_fps) or lc_fps <= 0 or prod_fps <= 0:
                        msg = f"04-experiments.json: overclockWalls[{cid}] must include positive numeric `lastCleanFps` and `productionFps`"
                        errors.append(msg)
                        pass2_findings.append(msg)
                    elif prod_fps < 0.85 * lc_fps:
                        if not resolve_evidence(ws, entry.get("mergeBisectProofPath")):
                            msg = (
                                f"04-experiments.json: overclockWalls[{cid}] productionFps ({prod_fps}) dropped >15% below "
                                f"lastCleanFps ({lc_fps}) without verified `mergeBisectProofPath`!"
                            )
                            errors.append(msg)
                            pass2_findings.append(msg)
            if len(errors) > wall_errs_before:
                scores["D6"] = (0, "OVERCLOCK_HARDWARE_WALL_OR_RETENTION_FAILED")

    # === BUILT-IN 2-PASS ADVERSARIAL RED-TEAM AUDIT ARTIFACTS (at package / live-verified) ===
    pass1_verdict = "N/A"
    pass2_verdict = "N/A"
    if target_idx >= STAGES.index("package"):
        p1_doc = {
            "toolVersion": VERSION,
            "pass": "ADVERSARIAL_PASS_1_COVERAGE_AND_RETAIL_FLOOR",
            "scope": args.scope,
            "platform": platform,
            "inputHashes": {"dumpsysSha256": dumpsys_sha, "capabilitiesSha256": caps_sha, "artifactSha256": artifact_sha},
            "authoritativeLenses": cam_ids,
            "findings": pass1_findings,
            "verdict": "PASS" if not pass1_findings else "FAIL",
        }
        p1_path = ws / "ADVERSARIAL_PASS_1.json"
        p1_bytes = (json.dumps(p1_doc, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
        p1_path.write_bytes(p1_bytes)
        p1_sha = sha256(p1_bytes).hexdigest()
        pass1_verdict = p1_doc["verdict"]

        p2_doc = {
            "toolVersion": VERSION,
            "pass": "ADVERSARIAL_PASS_2_LINE_RATE_WALLS_AND_LIVE_BINDING",
            "pass1Sha256": p1_sha,
            "inputHashes": {
                "dumpsysSha256": dumpsys_sha,
                "capabilitiesSha256": caps_sha,
                "experimentsSha256": exp_sha,
                "verificationSha256": ver_sha_file,
                "artifactSha256": artifact_sha,
            },
            "lineRateAudit": line_rate_report,
            "findings": pass2_findings,
            "verdict": "PASS" if not pass2_findings else "FAIL",
        }
        p2_path = ws / "ADVERSARIAL_PASS_2.json"
        p2_path.write_text(json.dumps(p2_doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        pass2_verdict = p2_doc["verdict"]

    # Always score out of 100 (no fake 100/100 at Stage 1!)
    total_earned = sum(v[0] for v in scores.values())
    stage_possible = 10 * len(scores)
    stage_passed = (len(errors) == 0) and (stage_possible > 0) and (total_earned >= int(0.9 * stage_possible))
    if target_idx >= STAGES.index("package"):
        stage_passed = stage_passed and (total_earned >= 90) and (pass1_verdict == "PASS") and (pass2_verdict == "PASS")

    ver_level = (
        "LIVE_VERIFIED" if (args.through == "live-verified" and stage_passed)
        else "OFFLINE_CANDIDATE_VERIFIED" if (args.through == "package" and args.scope == "offline-readonly" and stage_passed)
        else "LIVE_PROBE_CANDIDATE_VERIFIED" if (args.through == "package" and args.scope == "live-probe" and stage_passed)
        else f"STAGE_{args.through.upper()}_OK" if stage_passed
        else "BLOCKED_FAIL"
    )

    md_lines = [
        f"# Machine-Generated Self-Audit Scorecard (`audit_gate.py v{VERSION}`)",
        "",
        f"- **Stage Gated**: `--through {args.through}`",
        f"- **Scope**: `{args.scope}`",
        f"- **Platform**: `{platform}`",
        f"- **Verification Level**: `{ver_level}`",
        f"- **Stage Score**: `{total_earned}/{stage_possible}` | **Overall Completion**: `{total_earned}/100`",
        f"- **Adversarial Pass 1 (Coverage & Retail Floor)**: `{pass1_verdict}`",
        f"- **Adversarial Pass 2 (Line-Rate & Walls)**: `{pass2_verdict}`",
        f"- **Verdict**: `{'PASS' if stage_passed else 'FAIL'}`",
        "",
        "## Dimension Breakdown",
    ]
    for dim in ("D1", "D2", "D3", "D4", "D5", "D6", "D7", "D8", "D9", "D10"):
        if dim in scores:
            sc, detail = scores[dim]
            md_lines.append(f"- **{dim}: {sc}/10** — {detail}")
        else:
            md_lines.append(f"- **{dim}: N/A** — not yet evaluated at `--through {args.through}`")
    if notes:
        md_lines.extend(["", "## Notes"] + [f"- {n}" for n in notes])
    if errors:
        md_lines.extend(["", "## Blocking Failures (Must Fix Before Exit)"] + [f"- {e}" for e in errors])

    sc_out = ws / "AUDIT_SCORECARD.md"
    sc_out.write_text("\n".join(md_lines) + "\n", encoding="utf-8", newline="\n")

    print(f"[audit_gate v{VERSION}] through={args.through} scope={args.scope} platform={platform} "
          f"stage={total_earned}/{stage_possible} overall={total_earned}/100 "
          f"pass1={pass1_verdict} pass2={pass2_verdict} level={ver_level}")
    for n in notes:
        print(f"  NOTE: {n}")
    for e in errors:
        print(f"  FAIL: {e}")
    print(f"[audit_gate v{VERSION}] wrote {sc_out} -> VERDICT={'PASS' if stage_passed else 'FAIL'}")
    return 0 if stage_passed else 1


if __name__ == "__main__":
    sys.exit(main())
