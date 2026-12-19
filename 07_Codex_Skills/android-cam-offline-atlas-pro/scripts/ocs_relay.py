#!/usr/bin/env python3
"""
ocs_relay.py — Fresh-Context 3-Stage Relay Runner for Local AI (Codex CLI)

Why this exists:
  Small/local MoE models (e.g. Qwen 35B-A3B on 64K hot KV budgets) suffer context
  drift and post-compaction amnesia when a single long session combines OTA download,
  unknown-container probing, and full HDR/DCG auditing.

  This runner splits the pipeline into 3 short, clean, 0-token-start Codex sessions:
    Stage 1 (~10K tok): Fetch & unpack ONLY camera partitions into <WORK>/extracted/
    Stage 2 (~15K tok): Run ocs_atlas.py scan -> extract -> summary (stops cleanly on Card 3 handoff)
    Stage 3 (~20K tok): Audit summary.md + .so + KB -> write review.json -> finalize -> ocs_render.py

  Only compact artifacts on disk (WORK_STATE.md <=40 lines, summary.md, review.json)
  pass between stages — each stage stays far below 48K tokens and runs at full speed.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path


def detect_codex_bin(explicit: str | None) -> str:
    if explicit:
        return explicit
    cfg = Path.home() / ".codex" / "config.toml"
    if cfg.is_file():
        txt = cfg.read_text(encoding="utf-8", errors="ignore")
        m = re.search(r"CODEX_CLI_PATH\s*=\s*['\"]([^'\"]+)['\"]", txt)
        if m and Path(m.group(1)).is_file():
            return m.group(1)
    found = shutil.which("codex") or shutil.which("codex.exe")
    if found:
        return found
    raise FileNotFoundError(
        "Could not locate codex executable. Pass --codex <path/to/codex> or set CODEX_CLI_PATH in ~/.codex/config.toml."
    )


def has_camera_binaries(extracted_dir: Path) -> bool:
    if not extracted_dir.is_dir():
        return False
    for p in extracted_dir.rglob("*"):
        if not p.is_file():
            continue
        low = p.name.lower()
        if ("sensormodule" in low and low.endswith(".bin")) or (
            "imgsensor" in low and low.endswith(".ko")
        ):
            return True
    return False


def build_stage_prompts(args: argparse.Namespace, work: Path, skill_dir: Path) -> dict[int, str]:
    py_exe = sys.executable
    atlas_py = skill_dir / "scripts" / "ocs_atlas.py"
    render_py = skill_dir / "scripts" / "ocs_render.py"
    ota_py = skill_dir / "scripts" / "ocs_ota.py"
    extracted = Path(args.extracted).resolve() if args.extracted else (work / "extracted")
    atlas_work = work / "atlas_work"
    out_dir = work / "output"
    state_md = atlas_work / "WORK_STATE.md"

    device_desc = f"{args.brand} {args.device}".strip()
    if args.codename:
        device_desc += f" (codename={args.codename})"
    if args.soc:
        device_desc += f" [SoC={args.soc}]"

    source_hint = ""
    if args.zip:
        source_hint = f"Local OTA zip is already provided at: {Path(args.zip).resolve()} (use `ocs_ota.py fetch --zip` directly)."
    elif args.ota_url:
        source_hint = f"Official OTA URL is provided: {args.ota_url} (use `ocs_ota.py fetch --url` directly)."
    else:
        source_hint = f"Look up the official China/stable OTA URL for `{device_desc}` via `ocs_ota.py lookup`."

    iso_flag = f" --iso1x {args.iso1x}" if args.iso1x is not None else ""
    v2_flag = " --v2-unified" if args.v2_unified else ""

    stage1 = f"""You are running **STAGE 1 ONLY (OTA Fetch & Camera Partition Extract)** of `android-cam-offline-atlas` for **{device_desc}**.
Workspace: `{work}` | Python: `{py_exe}` | Tool: `{ota_py}`

STRICT SCOPE — DO ONLY THIS STAGE AND STOP:
1. {source_hint}
2. Stream-fetch ONLY camera-relevant partitions (`vendor + odm` on Qualcomm, or `vendor + odm + vendor_dlkm` on MediaTek — NEVER unpack full system.img) and extract camera `.bin`/`.so`/`.ko`/configs into `{extracted}`.
3. Keep terminal stdout <= 60 lines per command (redirect verbose output to `{atlas_work}/stage1.log` if needed).
4. Overwrite `{state_md}` (<= 40 lines) with:
   - `STAGE_DONE: 1 (OTA_FETCH_UNPACK)`
   - Firmware version & URL/source
   - List of extracted sensor `.bin`/`.ko` and `.so` filenames
   - `NEXT_STAGE: 2 (SCAN_EXTRACT_SUMMARY)`
5. **STOP IMMEDIATELY once `{extracted}` contains the sensor binaries and `{state_md}` is written.** Do NOT run `scan`, `extract`, `review.json`, or `render` in Stage 1.
"""

    stage2 = f"""You are running **STAGE 2 ONLY (Scan, Decode & Compact Summary)** of `android-cam-offline-atlas` for **{device_desc}**.
Workspace: `{work}` | Extracted Dir: `{extracted}` | Python: `{py_exe}` | Tool: `{atlas_py}`

STRICT SCOPE — DO ONLY THIS STAGE AND STOP:
1. First read `{state_md}` (if it exists).
2. Run:
   `"{py_exe}" "{atlas_py}" scan "{extracted}" --out "{atlas_work}/scan.json"`
3. Obey the printed `ROUTE`:
   - If `CARD_2_STANDARD_PIPELINE`: run `extract` into `{atlas_work}/draft.json` (passing `--brand "{args.brand}" --model "{args.device}" --codename "{args.codename}" --soc "{args.soc}"{iso_flag}`), then run `summary "{atlas_work}/draft.json" --all --out "{atlas_work}/summary.md"`.
   - If `CARD_3_NO_DECODER_PLAYBOOK`: strictly follow Card 3 (`probe --deep --emit-layout` -> max 3 rounds of `extract --layout --breaker-state "{atlas_work}/breaker.json"` -> `sanity`). If Round 3 fails or binary is non-Chromatix, run `handoff` into `{atlas_work}/handoff_bundle`, write `STATUS=HANDOFF_READY` into `{state_md}`, and **STOP IMMEDIATELY** (do NOT hand-write `probe*.py` loops!).
4. Keep stdout <= 60 lines per command. NEVER open the huge `draft.json` directly.
5. Overwrite `{state_md}` (<= 40 lines) with `STAGE_DONE: 2`, exact decoded module count / mode count (or `STATUS=HANDOFF_READY`), and `NEXT_STAGE: 3 (AUDIT_REVIEW_RENDER)`.
6. **STOP IMMEDIATELY once `{atlas_work}/summary.md` (or `handoff_bundle/HANDOFF_REPORT.md`) is written.** Do NOT write `review.json` or render in Stage 2.
"""

    stage3 = f"""You are running **STAGE 3 ONLY (Domain Audit, Finalize & Render)** of `android-cam-offline-atlas` for **{device_desc}**.
Workspace: `{work}` | Python: `{py_exe}` | Tools: `{atlas_py}`, `{render_py}`

HARD ANTI-LOOP RULES (NEVER BREAK):
- **FORBIDDEN: NEVER read `ocs_atlas.py` or `ocs_render.py` source code!** (Reading 3,000-line scripts floods context and causes compaction amnesia. Just run `finalize` — its stdout tells you every exact FAIL line!)
- **FORBIDDEN: NEVER write a custom preflight validator script!** Write `{atlas_work}/review.json` within your first 3–4 tool calls, then let `ocs_atlas.py finalize` validate it directly!
- **Keep stdout <= 60 lines** and edit at most **1** tiny read-only helper script ONLY if a specific register/so value is missing from `summary.md`.

STRICT SCOPE — FINISH ALL FINAL DELIVERABLES AND STOP:
1. Read ONLY these compact files first:
   - `{state_md}`
   - `{atlas_work}/summary.md`
   - `{skill_dir / "references" / "card-4-sensor-hdr-dictionary.md"}`
   - `BABY_QUICK_INDEX.md` (if a local OpenCamSilicon knowledge base is accessible; NEVER run blind recursive grep across huge folders!).
2. Immediately write compact `{atlas_work}/review.json` (~80–150 lines) covering:
   - `device` + `lensMetadata` (Chinese lens names with 35mm equivalent focal lengths, e.g. `主摄 23mm`, `超广角 12mm`, `3.2× 长焦 75mm`, `5× 潜望长焦 120mm`, `前置自拍`).
   - `modeOverrides` for EVERY `bitWidth >= 12` single stream and EVERY `IMG >= 2` multi-stream citing concrete hex register proof (NEVER apply one CMOS vendor's registers to another CMOS vendor! For Sony DCG14/12 set `dcgRatio` from `0x3172`/`0x3182`, e.g. `0x04 -> 4`, `0x10 -> 16`; for non-DCG RAW14 single streams cite `0x3170=0x00` linear acquittal; for multi-stream DOL/Stagger cite `0x3180/0x3181` or vendor stagger reg).
   - `analysisNotes` (all 5 sections >=40 chars citing concrete hex registers + `completedItems` + `uncompletedItems`).
3. Run:
   `"{py_exe}" "{atlas_py}" finalize "{atlas_work}/draft.json" --patch "{atlas_work}/review.json" --out "{atlas_work}/final.json"`
   If `sanity` prints any `FAIL:` lines, fix ONLY those named fields in `review.json` and re-run `finalize` until `VERDICT=PASS` (max 3 retries).
4. Once `VERDICT=PASS`, run:
   `"{py_exe}" "{render_py}" "{atlas_work}/final.json" --out-dir "{out_dir}"{v2_flag}`
5. Update `{state_md}` with `STAGE_DONE: 3 (COMPLETE)` and print a concise per-lens summary copying exact IDs, AG caps, and HDR modes from `VERIFIED LENS FACTS TABLE`.
"""
    return {1: stage1, 2: stage2, 3: stage3}


def discover_codex_bloat_overrides() -> list[str]:
    """Read ~/.codex/config.toml and return -c overrides disabling unused MCPs/plugins for lean headless runs.
    Cuts Turn-1 prompt bloat from ~53K down to ~9K tokens without touching the user's interactive Codex config."""
    cfg = Path.home() / ".codex" / "config.toml"
    if not cfg.is_file():
        return []
    txt = cfg.read_text(encoding="utf-8", errors="ignore")
    flags: list[str] = []
    seen: set[str] = set()
    for m in re.finditer(r"^\s*\[mcp_servers\.([A-Za-z0-9_-]+)\]\s*$", txt, re.M):
        name = m.group(1)
        key = f"mcp_servers.{name}.enabled=false"
        if key not in seen:
            seen.add(key)
            flags.extend(["-c", key])
    for m in re.finditer(r'^\s*\[plugins\."([^"]+)"\]\s*$', txt, re.M):
        pname = m.group(1)
        key = f'plugins."{pname}".enabled=false'
        if key not in seen:
            seen.add(key)
            flags.extend(["-c", key])
    return flags


def run_stage(
    stage_num: int,
    prompt: str,
    codex_bin: str,
    work: Path,
    args: argparse.Namespace,
) -> int:
    atlas_work = work / "atlas_work"
    atlas_work.mkdir(parents=True, exist_ok=True)
    prompt_file = atlas_work / f"relay_stage{stage_num}_prompt.txt"
    log_file = atlas_work / f"relay_stage{stage_num}.log"
    prompt_file.write_text(prompt, encoding="utf-8")

    cmd = [
        codex_bin,
        "exec",
        "--sandbox",
        args.sandbox,
        "--ephemeral",
        "--skip-git-repo-check",
        "-C",
        str(work),
        "-c",
        f'model_reasoning_effort="{args.reasoning}"',
        "-c",
        f"model_auto_compact_token_limit={args.compact_limit}",
    ]
    if not args.keep_mcp_plugins:
        cmd.extend(discover_codex_bloat_overrides())
    if args.model:
        cmd.extend(["-m", args.model])
    cmd.append("-")

    print(f"\n================ [OCS_RELAY STAGE {stage_num}/3] ================")
    print(f"WorkDir : {work}")
    print(f"Prompt  : {prompt_file} ({len(prompt)} chars)")
    print(f"Log     : {log_file}")
    print(f"Timeout : {args.stage_timeout}s | Command: {' '.join(cmd)}")
    if args.dry_run:
        print("[DRY-RUN] Skipping execution.")
        return 0

    t0 = time.monotonic()
    with log_file.open("wb") as lf:
        try:
            proc = subprocess.run(
                cmd,
                input=prompt.encode("utf-8"),
                stdout=lf,
                stderr=subprocess.STDOUT,
                timeout=args.stage_timeout,
                cwd=str(work),
            )
            rc = proc.returncode
        except subprocess.TimeoutExpired:
            dt = time.monotonic() - t0
            print(f"[STAGE {stage_num}] TIMEOUT after {dt:.1f}s (hard cap {args.stage_timeout}s)!")
            return 124
    dt = time.monotonic() - t0
    print(f"[STAGE {stage_num}] FINISHED exit={rc} elapsed={dt:.1f}s")
    return rc


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Fresh-Context 3-Stage Relay Runner for Local AI (Anti-Amnesia Wrapper)"
    )
    ap.add_argument("--work", required=True, help="Clean working directory for this device")
    ap.add_argument("--brand", default="", help="Device brand (e.g. Xiaomi)")
    ap.add_argument("--device", required=True, help="Device model name (e.g. Xiaomi 14 Ultra)")
    ap.add_argument("--codename", default="", help="Device codename (e.g. aurora)")
    ap.add_argument("--soc", default="", help="SoC name (e.g. SM8650)")
    ap.add_argument("--ota-url", default="", help="Optional direct OTA URL")
    ap.add_argument("--zip", default="", help="Optional local OTA .zip path")
    ap.add_argument("--extracted", default="", help="Optional already-extracted camera dir (skips Stage 1)")
    ap.add_argument("--iso1x", type=float, default=None, help="Optional nominal 1x ISO (e.g. 50)")
    ap.add_argument("--v2-unified", action="store_true", help="Render 2160px ZH/EN PNGs + verification.json in Stage 3")
    ap.add_argument("--from-stage", type=int, choices=[1, 2, 3], default=1, help="Start or resume from stage 1/2/3")
    ap.add_argument("--stage-timeout", type=int, default=1200, help="Hard timeout in seconds per stage (default 1200s)")
    ap.add_argument("--reasoning", default="high", choices=["low", "medium", "high"], help="Codex reasoning effort")
    ap.add_argument("--compact-limit", type=int, default=60000, help="Auto-compact threshold for lean headless turns (default 60000 inside 64K hot KV)")
    ap.add_argument("--keep-mcp-plugins", action="store_true", help="Do not disable unrelated MCP servers / plugins from ~/.codex/config.toml")
    ap.add_argument("--sandbox", default="danger-full-access", help="Codex sandbox mode")
    ap.add_argument("--model", default="", help="Optional model override (defaults to ~/.codex/config.toml)")
    ap.add_argument("--codex", default="", help="Optional explicit path to codex executable")
    ap.add_argument("--dry-run", action="store_true", help="Write stage prompts and print plan without running Codex")
    args = ap.parse_args()

    work = Path(args.work).resolve()
    work.mkdir(parents=True, exist_ok=True)
    skill_dir = Path(__file__).resolve().parent.parent
    codex_bin = detect_codex_bin(args.codex or None) if not args.dry_run else (args.codex or "codex")
    prompts = build_stage_prompts(args, work, skill_dir)

    extracted = Path(args.extracted).resolve() if args.extracted else (work / "extracted")
    atlas_work = work / "atlas_work"
    handoff_report = atlas_work / "handoff_bundle" / "HANDOFF_REPORT.md"

    for stage in (1, 2, 3):
        if stage < args.from_stage:
            continue
        if stage == 1 and has_camera_binaries(extracted):
            print(f"[STAGE 1] Auto-skipped: camera binaries already present in {extracted}")
            continue
        rc = run_stage(stage, prompts[stage], codex_bin, work, args)
        if rc != 0:
            print(f"[OCS_RELAY] Aborted at Stage {stage} (exit={rc}). Inspect {atlas_work / f'relay_stage{stage}.log'}")
            return rc
        if stage == 2 and not args.dry_run:
            if handoff_report.is_file() and not (atlas_work / "summary.md").is_file():
                print(f"\n[OCS_RELAY] Stage 2 triggered clean 3-round circuit breaker handoff: {handoff_report}")
                print("[OCS_RELAY] Stopping cleanly before Stage 3 as designed.")
                return 0
            if not (atlas_work / "summary.md").is_file():
                print(f"[OCS_RELAY] Stage 2 did not produce {atlas_work / 'summary.md'}; stopping before Stage 3.")
                return 2

    print("\n=== OCS_RELAY COMPLETE ===")
    out_dir = work / "output"
    if out_dir.is_dir():
        for f in sorted(out_dir.iterdir()):
            if f.is_file():
                print(f"  - {f.name} ({f.stat().st_size} B)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
