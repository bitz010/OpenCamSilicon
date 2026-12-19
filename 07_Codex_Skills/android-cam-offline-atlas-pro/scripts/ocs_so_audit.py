#!/usr/bin/env python3
"""
ocs_so_audit.py — Pro-Edition ARM64 Sensor Driver (.so) Deep Forensics Auditor
Designed for 1M-context frontier models (DeepSeek V4.1F / Claude / Gemini / GPT)
running android-cam-offline-atlas-pro.

Capabilities (zero external Python dependencies; optional objdump / WSL objdump):
  1. Scans every `com.qti.sensor.*.so` (and MTK `imgsensor*.ko` if present) under <INPUT_DIR>.
  2. Extracts ELF64 sections, exported symbols, `.data` initial global gain ceilings
     (e.g. MaxRealGain=256.0/128.0), and `.rodata` per-mode float64 lookup tables.
  3. Extracts all HDR / DCG / TCG / LOFIC / Gain / Ratio / Quad / ISZ strings with exact file offsets.
  4. Runs `aarch64-linux-gnu-objdump` or `llvm-objdump` (native on Linux/macOS, or via WSL on Windows)
     to automatically isolate and print disassembly of:
       - Functions referencing DCG / LOFIC / UpdateMaxAnalogGain / DCGHDRRatio / MaxRealGain strings,
       - Compact floating-point gain conversion / clamp functions (`fdiv` / `fmul` / `fcmp` / `fmov`),
       - Dynamic I2C register write immediates (`0x0204`, `0x0216`, `0x0E10..0x0E24`, `0x3170..0x3191`,
         `0x320B`, `0x3823`, `0x3E08`, `0x0B30`, `0x5002`, `0x6A03`, etc.),
       - Automatic `udiv` DCG-ratio (`LCG = HCG / DCGHDRRatio`) detection!
  5. Outputs a clean Markdown dossier (`--out <WORK_DIR>/so_forensics.md`) ready for 1M-context analysis.
"""

from __future__ import annotations

import argparse
import os
import platform
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path
from typing import Any


GAIN_DCG_STR_RE = re.compile(
    rb"(UpdateMaxAnalogGain|GetMaxRealGain|MaxRealGain|MaxRegisterGain|DCGHDRRatio|SensorFusion_DCG|"
    rb"RealToRegisterGain|RegisterToRealGain|minAnalogGain|maxAnalogGain|DCGCombine|DCG1_[0-9]+|"
    rb"LOFIC|TCG|DXG|DAG|SHDR|Stagger|Quad|Remosaic|ISZ|InSensorZoom|GetReadoutLength|shortLinecount|"
    rb"shortAnalogGain|shortRegGain|CalculateExposure|FillExposure)",
    re.IGNORECASE,
)

KEY_I2C_IMMS = {
    0x0202, 0x0204, 0x020E, 0x0216, 0x0224, 0x0260, 0x0340, 0x0342,
    0x0702, 0x0704, 0x0B30, 0x0E10, 0x0E12, 0x0E16, 0x0E1E, 0x0E20, 0x0E24,
    0x3170, 0x3171, 0x3172, 0x3180, 0x3181, 0x3182, 0x3190, 0x320B, 0x320D,
    0x3500, 0x3506, 0x3508, 0x350C, 0x350D, 0x3823, 0x3E00, 0x3E06, 0x3E08,
    0x5000, 0x5002, 0x6A03, 0xFCFC,
}


def _find_objdump() -> tuple[str, list[str]] | None:
    """Return (mode, cmd_prefix) where mode is 'native' or 'wsl', or None if unavailable."""
    for tool in ("aarch64-linux-gnu-objdump", "llvm-objdump", "objdump"):
        found = shutil.which(tool)
        if found:
            return ("native", [found])
    if platform.system() == "Windows" and shutil.which("wsl"):
        try:
            out = subprocess.check_output(
                ["wsl", "bash", "-lc", "command -v aarch64-linux-gnu-objdump || command -v llvm-objdump"],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=8,
            ).strip()
            if out:
                return ("wsl", ["wsl", out.splitlines()[-1].strip()])
        except Exception:
            pass
    return None


def _to_wsl_path(p: Path) -> str:
    res = p.resolve()
    drive = res.drive.rstrip(":").lower()
    rel = str(res)[len(res.drive) :].lstrip("\\/").replace("\\", "/")
    return f"/mnt/{drive}/{rel}"


def _parse_elf64_sections(raw: bytes) -> dict[str, tuple[int, int, int]]:
    """Return {section_name: (vaddr, file_off, size)} for ELF64 little-endian binaries."""
    secs: dict[str, tuple[int, int, int]] = {}
    if len(raw) < 64 or not raw.startswith(b"\x7fELF") or raw[4] != 2 or raw[5] != 1:
        return secs
    e_shoff = struct.unpack_from("<Q", raw, 0x28)[0]
    e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", raw, 0x3A)
    if not e_shoff or not e_shnum or e_shoff + e_shnum * e_shentsize > len(raw):
        return secs
    shstr_off, shstr_sz = struct.unpack_from("<QQ", raw, e_shoff + e_shstrndx * e_shentsize + 24)
    shstr = raw[shstr_off : shstr_off + shstr_sz]
    for i in range(e_shnum):
        off = e_shoff + i * e_shentsize
        sh_name, _sh_type, _flags, sh_addr, sh_off, sh_sz = struct.unpack_from("<IIQQQQ", raw, off)
        if sh_name < len(shstr):
            name = shstr[sh_name:].split(b"\0", 1)[0].decode("ascii", errors="ignore")
            secs[name] = (sh_addr, sh_off, sh_sz)
    return secs


def _extract_f64_constants(raw: bytes, vaddr: int, foff: int, size: int, is_data: bool = False) -> list[dict[str, Any]]:
    """Extract clean non-ASCII float64 constants and contiguous per-mode lookup arrays."""
    hits: list[dict[str, Any]] = []
    end = min(len(raw), foff + size)
    for off in range(foff, end - 7, 8):
        bs = raw[off : off + 8]
        # Skip ASCII text strings
        if sum(32 <= c < 127 for c in bs) >= 6:
            continue
        val = struct.unpack_from("<d", raw, off)[0]
        if not (val == val):  # NaN
            continue
        if (0.05 <= abs(val) <= 65536.0) and abs(val - round(val, 4)) < 1e-4:
            if is_data and not (0.5 <= val <= 1024.0):
                continue
            hits.append({"vaddr": f"0x{vaddr + (off - foff):X}", "off": off, "val": round(val, 4)})
    return hits


def _group_contiguous_f64_arrays(hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Group contiguous 8-byte float64 runs (len >= 4) into probable per-mode LUTs."""
    arrays: list[dict[str, Any]] = []
    if not hits:
        return arrays
    run = [hits[0]]
    for h in hits[1:]:
        if h["off"] == run[-1]["off"] + 8:
            run.append(h)
        else:
            if len(run) >= 4:
                arrays.append({"startVaddr": run[0]["vaddr"], "count": len(run), "values": [x["val"] for x in run]})
            run = [h]
    if len(run) >= 4:
        arrays.append({"startVaddr": run[0]["vaddr"], "count": len(run), "values": [x["val"] for x in run]})
    return arrays


def _extract_strings_with_offsets(raw: bytes) -> list[tuple[int, str]]:
    out: list[tuple[int, str]] = []
    seen: set[str] = set()
    for m in re.finditer(rb"[\x20-\x7e]{5,140}", raw):
        s = m.group(0)
        if GAIN_DCG_STR_RE.search(s):
            txt = s.decode("ascii", errors="ignore").strip()
            if txt.startswith(("_Z", "__", "/")):
                continue
            if txt not in seen:
                seen.add(txt)
                out.append((m.start(), txt))
    return out


def _disassemble_and_audit(so_path: Path, raw: bytes, str_hits: list[tuple[int, str]], objdump_cfg: tuple[str, list[str]] | None, max_funcs: int) -> dict[str, Any]:
    res: dict[str, Any] = {
        "disasmAvailable": False,
        "totalFunctions": 0,
        "interestingFunctions": [],
        "i2cImmWrites": [],
        "udivSites": [],
    }
    if objdump_cfg is None:
        return res
    mode, prefix = objdump_cfg
    target_arg = _to_wsl_path(so_path) if mode == "wsl" else str(so_path)
    try:
        dis_out = subprocess.check_output(
            prefix + ["-d", target_arg],
            text=True,
            stderr=subprocess.DEVNULL,
            errors="replace",
            timeout=30,
        )
    except Exception as exc:
        res["error"] = str(exc)
        return res

    res["disasmAvailable"] = True
    lines = dis_out.splitlines()

    # Map low-12-bit offsets of key DCG/Gain strings for fast ADRP+ADD xref detection
    str_by_lo12: dict[int, list[str]] = {}
    for off, txt in str_hits:
        str_by_lo12.setdefault(off & 0xFFF, []).append(txt[:80])

    # Split disassembly into functions using ARM64 prologues (`paciasp` or function header `<...>:`)
    funcs: list[tuple[int, int, str]] = []
    cur_s = None
    cur_name = ""
    for i, l in enumerate(lines):
        m_hdr = re.match(r"^[0-9a-f]+\s+<([^>]+)>:", l)
        if m_hdr:
            if cur_s is not None and i > cur_s:
                funcs.append((cur_s, i, cur_name))
            cur_s = i
            cur_name = m_hdr.group(1)
            continue
        if "\tpaciasp" in l or "\tbti\tc" in l:
            if cur_s is not None and i - cur_s >= 4:
                funcs.append((cur_s, i, cur_name))
                cur_s = i
                cur_name = f"sub_{l.strip().split(':')[0]}"
    if cur_s is not None and len(lines) > cur_s:
        funcs.append((cur_s, len(lines), cur_name))
    res["totalFunctions"] = len(funcs)

    i2c_found: set[str] = set()
    udiv_notes: list[str] = []
    scored_funcs: list[tuple[int, dict[str, Any]]] = []

    for s, e, fname in funcs:
        chunk_lines = lines[s:e]
        chunk = "\n".join(chunk_lines)
        # Skip PLT stubs
        if "@plt" in fname or len(chunk_lines) < 6:
            continue
        first_addr_m = re.search(r"^\s*([0-9a-f]+):", chunk_lines[0])
        if not first_addr_m and len(chunk_lines) > 1:
            first_addr_m = re.search(r"^\s*([0-9a-f]+):", chunk_lines[1])
        start_addr = first_addr_m.group(1) if first_addr_m else "?"

        matched_strs: list[str] = []
        for m_add in re.finditer(r"add\s+x\d+,\s*x\d+,\s*#0x([0-9a-f]+)", chunk):
            lo = int(m_add.group(1), 16)
            if lo in str_by_lo12:
                for st in str_by_lo12[lo]:
                    if st not in matched_strs:
                        matched_strs.append(st)

        # Find key sensor I2C register immediates (`mov wN, #0xXXXX`)
        func_i2cs: list[str] = []
        for m_imm in re.finditer(r"\bmov\s+w\d+,\s*#0x([0-9a-f]+)", chunk):
            iv = int(m_imm.group(1), 16)
            if iv in KEY_I2C_IMMS:
                hx = f"0x{iv:04X}"
                if hx not in func_i2cs:
                    func_i2cs.append(hx)
                i2c_found.add(hx)

        # Detect udiv/fdiv gain ratio math
        func_udivs: list[str] = []
        for ci, cl in enumerate(chunk_lines):
            if "\tudiv\t" in cl or "\tfdiv\t" in cl:
                ctx = " | ".join(x.strip() for x in chunk_lines[max(0, ci - 2) : min(len(chunk_lines), ci + 2)])
                func_udivs.append(ctx)
                if "\tudiv\t" in cl:
                    udiv_notes.append(f"{fname}@{start_addr}: {ctx[:180]}")

        fmovs = re.findall(r"fmov\s+[ds]\d+,\s*#[^\s]+", chunk)
        has_fp = bool(re.search(r"\b(fdiv|fmul|fcmp|fmov)\b", chunk))

        score = 0
        if matched_strs:
            score += 50 + min(30, len(matched_strs) * 10)
        if func_i2cs:
            score += 20 + min(20, len(func_i2cs) * 4)
        if func_udivs:
            score += 25
        if has_fp and len(chunk_lines) <= 220:
            score += 15
        if score < 20:
            continue

        # Build compact focused snippet (strip repetitive ChiLog/android_log_print boilerplate if long)
        if len(chunk_lines) <= 85:
            snippet = chunk_lines
        else:
            # Keep lines near fmov/fdiv/fmul/fcmp/udiv/str/i2c/matched string xrefs
            keep_idx: set[int] = set(range(min(18, len(chunk_lines))))
            for ci, cl in enumerate(chunk_lines):
                if any(k in cl for k in ("\tfdiv\t", "\tfmul\t", "\tfcmp\t", "\tfmov\t", "\tudiv\t", "\tfcsel\t", "#0x")) and "android_log" not in cl:
                    if re.search(r"#0x([0-9a-f]{3,4})", cl) or any(k in cl for k in ("\tfdiv\t", "\tfmul\t", "\tfcmp\t", "\tfmov\t", "\tudiv\t")):
                        for k in range(max(0, ci - 3), min(len(chunk_lines), ci + 4)):
                            keep_idx.add(k)
            sorted_idx = sorted(keep_idx)[:95]
            snippet = []
            prev = -2
            for idx_k in sorted_idx:
                if idx_k > prev + 1 and snippet:
                    snippet.append("    ; ... (log/boilerplate omitted) ...")
                snippet.append(chunk_lines[idx_k])
                prev = idx_k

        scored_funcs.append((score, {
            "name": fname,
            "startAddr": f"0x{start_addr}",
            "insnCount": len(chunk_lines),
            "matchedStrings": matched_strs[:8],
            "i2cImms": func_i2cs[:16],
            "fmovs": fmovs[:8],
            "udivOrFdiv": func_udivs[:6],
            "snippet": snippet,
        }))

    scored_funcs.sort(key=lambda x: (-x[0], x[1]["startAddr"]))
    res["interestingFunctions"] = [x[1] for x in scored_funcs[:max_funcs]]
    res["i2cImmWrites"] = sorted(i2c_found)
    res["udivSites"] = udiv_notes[:12]
    return res


def audit_directory(root: Path, max_funcs: int = 5) -> str:
    objdump_cfg = _find_objdump()
    so_files = sorted(
        p for p in root.rglob("*.so")
        if p.is_file() and (
            p.name.lower().startswith("com.qti.sensor.")
            or "imgsensor" in p.name.lower()
            or "sensordriver" in p.name.lower()
        )
    )
    ko_files = sorted(p for p in root.rglob("*.ko") if p.is_file() and "imgsensor" in p.name.lower())
    targets = so_files + ko_files

    lines = [
        "# OCS Pro ARM64 Sensor Driver Forensics Dossier",
        "",
        f"- **Scanned Root**: `{root.name}`",
        f"- **Matched Driver Binaries**: {len(targets)} (`.so`: {len(so_files)}, `.ko`: {len(ko_files)})",
        f"- **ARM64 Disassembler**: `{objdump_cfg[0]}:{objdump_cfg[1][-1]}`" if objdump_cfg else "- **ARM64 Disassembler**: Unavailable (pure-Python ELF64 `.rodata`/`.data`/string fallback)",
        "",
    ]
    if not targets:
        lines.append("> No `com.qti.sensor.*.so` or `imgsensor*.ko` binaries found under input directory.")
        return "\n".join(lines) + "\n"

    for p in targets:
        raw = p.read_bytes()
        secs = _parse_elf64_sections(raw)
        str_hits = _extract_strings_with_offsets(raw)

        data_consts: list[dict[str, Any]] = []
        ro_arrays: list[dict[str, Any]] = []
        if ".data" in secs:
            va, fo, sz = secs[".data"]
            data_consts = _extract_f64_constants(raw, va, fo, sz, is_data=True)
        if ".rodata" in secs:
            va, fo, sz = secs[".rodata"]
            ro_hits = _extract_f64_constants(raw, va, fo, sz, is_data=False)
            ro_arrays = _group_contiguous_f64_arrays(ro_hits)

        dis = _disassemble_and_audit(p, raw, str_hits, objdump_cfg, max_funcs=max_funcs)

        lines.append(f"## `{p.name}` ({len(raw):,} B)")
        if data_consts:
            dc_s = ", ".join(f"`{x['vaddr']}={x['val']:g}`" for x in data_consts[:12])
            lines.append(f"- **`.data` Initial Global Gain/Float64 Constants**: {dc_s}")
        if ro_arrays:
            for arr in ro_arrays[:4]:
                vals_s = ", ".join(f"{v:g}" for v in arr["values"][:28])
                if len(arr["values"]) > 28:
                    vals_s += ", ..."
                lines.append(f"- **`.rodata` Per-Mode Float64 Table `{arr['startVaddr']}` ({arr['count']} entries)**: `[{vals_s}]`")
        if dis["i2cImmWrites"]:
            lines.append(f"- **Dynamic I²C Register Immediates Found in `.text`**: `{', '.join(dis['i2cImmWrites'])}`")
        if dis["udivSites"]:
            lines.append("- **Integer Division (`udiv`) Sites (Check `LCG = HCG / DCGHDRRatio`!)**:")
            for u in dis["udivSites"][:4]:
                lines.append(f"  - `{u}`")
        if str_hits:
            lines.append("- **Key Gain / DCG / HDR Strings**:")
            for off, txt in str_hits[:18]:
                lines.append(f"  - `@0x{off:X}`: `{txt}`")
        if dis["interestingFunctions"]:
            lines.append("")
            lines.append("### Key ARM64 Exposure / Gain / DCG Functions")
            for fn in dis["interestingFunctions"]:
                meta = [f"{fn['insnCount']} insns"]
                if fn["i2cImms"]:
                    meta.append(f"I2C={','.join(fn['i2cImms'][:8])}")
                if fn["fmovs"]:
                    meta.append(f"FP={','.join(fn['fmovs'][:4])}")
                lines.append(f"#### `{fn['name']}` @ `{fn['startAddr']}` ({' | '.join(meta)})")
                if fn["matchedStrings"]:
                    lines.append(f"- String xrefs: `{'; '.join(fn['matchedStrings'][:5])}`")
                lines.append("```asm")
                lines.extend(fn["snippet"])
                lines.append("```")
        lines.append("")

    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description="Pro-Edition ARM64 Sensor Driver (.so) Deep Forensics Auditor")
    ap.add_argument("input_dir", help="Unpacked firmware directory containing com.qti.sensor.*.so")
    ap.add_argument("--out", required=True, help="Output Markdown forensics dossier path")
    ap.add_argument("--max-funcs", type=int, default=5, help="Max interesting functions to print per .so (default: 5)")
    args = ap.parse_args()

    root = Path(args.input_dir).resolve()
    if not root.is_dir():
        print(f"ERROR: input directory not found: {root}", file=sys.stderr)
        return 2

    report = audit_directory(root, max_funcs=args.max_funcs)
    out_p = Path(args.out).resolve()
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(report, encoding="utf-8", newline="\n")
    print(f"OCS_SO_AUDIT_COMPLETE: {out_p.name} ({len(report.splitlines())} lines, {len(report.encode('utf-8')):,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
