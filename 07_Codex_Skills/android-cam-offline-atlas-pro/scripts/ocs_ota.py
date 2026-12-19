#!/usr/bin/env python3
"""OpenCamSilicon Deterministic OTA Partition Stream-Fetcher & Camera Blob Unpacker (ocs_ota.py).

Zero-guess, bandwidth-saving OTA tool for local 35B & cloud agents:
  1. `lookup`: Look up official Xiaomi/Redmi/POCO OTA download URLs by codename or model name
               (uses XiaomiFirmwareUpdater/miui-updates-tracker YAML).
  2. `fetch`:  HTTP-Range stream-extract ONLY the camera-relevant partitions from any Android A/B
               `payload.bin` OTA ZIP (never wastes time/disk downloading system/product/my_bigball!):
                 - Qualcomm (`--platform qcom`, default): `vendor`, `odm`
                 - MediaTek (`--platform mtk`):           `vendor`, `odm`, `vendor_dlkm`
                 - Huawei   (`--platform huawei`):        `vendor`, `odm`, `product`
  3. `unpack`: Auto-detect EROFS vs EXT4 partition images and extract ONLY camera blobs
               (`com.qti.sensormodule.*.bin`, `com.qti.sensor.*.so`, `camera.qcom*.so`,
                `com.qti.chi.override.so`, `aispsensormodesettings.json`, MTK `imgsensor*.ko` /
                `libmtkcam_metastore.so`) via native Linux or WSL (`fsck.erofs` / `debugfs`).
"""
from __future__ import annotations

import argparse
import bz2
import concurrent.futures
import json
import lzma
import os
from pathlib import Path
import re
import shutil
import ssl
import struct
import subprocess
import sys
import tempfile
import time
from typing import Any
import urllib.request


PLATFORM_PARTITIONS: dict[str, tuple[str, ...]] = {
    "qcom": ("vendor", "odm"),
    "mtk": ("vendor", "odm", "vendor_dlkm"),
    "huawei": ("vendor", "odm", "product"),
}


def _detect_proxy(cli_proxy: str | None) -> str | None:
    if cli_proxy == "none":
        return None
    if cli_proxy:
        return cli_proxy
    for k in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy"):
        v = os.environ.get(k, "").strip()
        if v:
            return v
    if os.name == "nt":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Internet Settings") as key:
                en, _ = winreg.QueryValueEx(key, "ProxyEnable")
                srv, _ = winreg.QueryValueEx(key, "ProxyServer")
                if en and srv:
                    s = str(srv).strip()
                    if "=" in s:
                        for part in s.split(";"):
                            if part.lower().startswith("https=") or part.lower().startswith("http="):
                                s = part.split("=", 1)[1].strip()
                                break
                    if not s.startswith("http"):
                        s = "http://" + s
                    return s
        except Exception:
            pass
    return None


def _build_opener(proxy: str | None) -> urllib.request.OpenerDirector:
    ctx = ssl.create_default_context()
    handlers: list[Any] = [urllib.request.HTTPSHandler(context=ctx)]
    if proxy:
        handlers.insert(0, urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    else:
        handlers.insert(0, urllib.request.ProxyHandler({}))
    return urllib.request.build_opener(*handlers)


def _http_get_text(url: str, proxy: str | None, timeout: int = 20) -> str:
    tried: list[str] = []
    candidates = [proxy, None] if proxy else [None]
    for p in candidates:
        try:
            opener = _build_opener(p)
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 OpenCamSilicon/1.0"})
            with opener.open(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as exc:
            tried.append(f"proxy={p}: {exc}")
    raise RuntimeError(f"HTTP GET failed for {url}: " + " | ".join(tried))


def _parse_miui_yaml_blocks(text: str) -> list[dict[str, str]]:
    """Minimal zero-dependency parser for miui-updates-tracker YAML lists."""
    items: list[dict[str, str]] = []
    cur: dict[str, str] | None = None
    for raw_line in text.splitlines():
        line = raw_line.rstrip()
        if not line or line.lstrip().startswith("#"):
            continue
        if re.match(r"^\s*-\s+\w+:", line):
            if cur:
                items.append(cur)
            cur = {}
            line = re.sub(r"^\s*-\s+", "", line)
        elif cur is None:
            continue
        m = re.match(r"^\s*([A-Za-z0-9_]+)\s*:\s*(.*)$", line)
        if m:
            k, v = m.group(1), m.group(2).strip().strip("'\"")
            cur[k] = v
    if cur:
        items.append(cur)
    return items


def cmd_lookup(args: argparse.Namespace) -> int:
    proxy = _detect_proxy(args.proxy)
    codename = (args.codename or "").strip().lower()
    query = (args.query or "").strip().lower()
    region = (args.region or "cn").strip().lower()

    urls = []
    if codename:
        urls.append(f"https://raw.githubusercontent.com/XiaomiFirmwareUpdater/miui-updates-tracker/master/data/devices/{codename}.yml")
    urls.append("https://raw.githubusercontent.com/XiaomiFirmwareUpdater/miui-updates-tracker/master/data/latest.yml")

    entries: list[dict[str, str]] = []
    used_src = ""
    for u in urls:
        try:
            txt = _http_get_text(u, proxy)
            parsed = _parse_miui_yaml_blocks(txt)
            if parsed:
                entries = parsed
                used_src = u
                break
        except Exception:
            continue

    if not entries:
        print("ERROR: Could not fetch XiaomiFirmwareUpdater YAML (check network/proxy).", file=sys.stderr)
        return 2

    matches = []
    for e in entries:
        cn = e.get("codename", "").lower()
        name = e.get("name", "").lower()
        link = e.get("link", "")
        if not link.endswith(".zip"):
            continue
        if codename and not (cn == codename or cn.startswith(codename + "_")):
            continue
        if query and not (all(tok in f"{cn} {name}" for tok in query.split())):
            continue
        if e.get("method", "").lower() not in ("recovery", ""):
            continue
        matches.append(e)

    def _score(e: dict[str, str]) -> tuple[int, int, str]:
        cn = e.get("codename", "").lower()
        name = e.get("name", "").lower()
        reg_ok = 0
        if region == "cn":
            reg_ok = 2 if ("china" in name or (codename and cn == codename)) else 0
        elif region == "global":
            reg_ok = 2 if "global" in name else 0
        stable = 1 if "stable" in e.get("branch", "").lower() else 0
        return (reg_ok, stable, e.get("date", "") + " " + e.get("version", ""))

    matches.sort(key=_score, reverse=True)
    if not matches:
        print(f"NO_MATCHES found for codename={codename!r} query={query!r} in {used_src}", file=sys.stderr)
        return 1

    print(f"=== OCS_OTA LOOKUP ({len(matches)} recovery ZIPs from {used_src.rsplit('/', 1)[-1]}) ===")
    for idx, e in enumerate(matches[:8], 1):
        print(
            f"  [{idx}] {e.get('name', '?')} | codename={e.get('codename', '?')} | "
            f"ver={e.get('version', '?')} | android={e.get('android', '?')} | date={e.get('date', '?')}"
        )
        print(f"      URL: {e.get('link', '')}")
    best = matches[0]
    print(f"BEST_URL={best.get('link', '')}")
    if args.out_json:
        Path(args.out_json).write_text(json.dumps(matches[:10], indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


# ---------------------------------------------------------------------------
# Subcommand 2: fetch (HTTP-Range stream-extract ONLY target partitions)
# ---------------------------------------------------------------------------
def _pb_fields(buf: bytes):
    i, n = 0, len(buf)
    while i < n:
        key = shift = 0
        while True:
            b = buf[i]; i += 1; key |= (b & 0x7F) << shift
            if not (b & 0x80): break
            shift += 7
        fn, wt = key >> 3, key & 7
        if wt == 0:
            v = shift = 0
            while True:
                b = buf[i]; i += 1; v |= (b & 0x7F) << shift
                if not (b & 0x80): break
                shift += 7
            yield fn, wt, v
        elif wt == 2:
            ln = shift = 0
            while True:
                b = buf[i]; i += 1; ln |= (b & 0x7F) << shift
                if not (b & 0x80): break
                shift += 7
            yield fn, wt, buf[i : i + ln]; i += ln
        elif wt == 1:
            yield fn, wt, buf[i : i + 8]; i += 8
        elif wt == 5:
            yield fn, wt, buf[i : i + 4]; i += 4


def _http_range(url: str, start: int, end: int, proxy: str | None, retries: int = 5) -> bytes:
    opener = _build_opener(proxy)
    expected = end - start + 1
    for attempt in range(retries):
        try:
            req = urllib.request.Request(
                url,
                headers={"Range": f"bytes={start}-{end}", "User-Agent": "Mozilla/5.0 OpenCamSilicon/1.0"},
            )
            with opener.open(req, timeout=35) as r:
                data = r.read()
            if len(data) == expected:
                return data
            if attempt == retries - 1:
                raise RuntimeError(f"Short read {len(data)} != {expected} for {start}-{end}")
        except Exception:
            if attempt == retries - 1:
                raise
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"Range failed {start}-{end}")


def _http_head_size(url: str, proxy: str | None) -> int | None:
    opener = _build_opener(proxy)
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "Mozilla/5.0 OpenCamSilicon/1.0"})
        with opener.open(req, timeout=20) as r:
            cl = r.headers.get("Content-Length")
            return int(cl) if cl and cl.isdigit() else None
    except Exception:
        return None


def _locate_payload_offset(url: str, proxy: str | None) -> int:
    # Fast path: CrAU header in first 128 KB (true for almost all modern Android A/B OTAs)
    head = _http_range(url, 0, 131071, proxy)
    pos = head.find(b"CrAU\x00\x00\x00\x00\x00\x00\x00\x02")
    if pos >= 0:
        return pos
    pos = head.find(b"CrAU")
    if pos >= 0:
        return pos

    # Fallback: read ZIP End-of-Central-Directory to find payload.bin local header offset
    total_sz = _http_head_size(url, proxy)
    if total_sz and total_sz > 65536:
        tail_sz = min(65536, total_sz)
        tail = _http_range(url, total_sz - tail_sz, total_sz - 1, proxy)
        eocd = tail.rfind(b"PK\x05\x06")
        if eocd >= 0:
            cd_size, cd_off = struct.unpack_from("<II", tail, eocd + 12)
            # Check ZIP64 EOCD locator if values are 0xFFFFFFFF
            if cd_off == 0xFFFFFFFF or cd_size == 0xFFFFFFFF:
                loc = tail.rfind(b"PK\x06\x07")
                if loc >= 0:
                    z64_off = struct.unpack_from("<Q", tail, loc + 8)[0]
                    z64 = _http_range(url, z64_off, z64_off + 55, proxy)
                    cd_size, cd_off = struct.unpack_from("<QQ", z64, 40)
            cd = _http_range(url, cd_off, cd_off + min(cd_size, 524288) - 1, proxy)
            i = 0
            while i + 46 <= len(cd) and cd[i : i + 4] == b"PK\x01\x02":
                nlen, xlen, clen = struct.unpack_from("<HHH", cd, i + 28)
                lhoff = struct.unpack_from("<I", cd, i + 42)[0]
                fname = cd[i + 46 : i + 46 + nlen].decode("utf-8", "replace")
                if fname == "payload.bin":
                    if lhoff == 0xFFFFFFFF:
                        extra = cd[i + 46 + nlen : i + 46 + nlen + xlen]
                        ep = 0
                        while ep + 4 <= len(extra):
                            eid, esz = struct.unpack_from("<HH", extra, ep)
                            if eid == 0x0001 and esz >= 8:
                                lhoff = struct.unpack_from("<Q", extra, ep + esz - 4)[0] if esz == 8 else struct.unpack_from("<Q", extra, ep + 4)[0]
                            ep += 4 + esz
                    lh = _http_range(url, lhoff, lhoff + 1023, proxy)
                    ln2, lx2 = struct.unpack_from("<HH", lh, 26)
                    data_off = lhoff + 30 + ln2 + lx2
                    magic = _http_range(url, data_off, data_off + 15, proxy)
                    if magic.startswith(b"CrAU"):
                        return data_off
                i += 46 + nlen + xlen + clen

    raise RuntimeError(
        "Could not locate `payload.bin` (CrAU header) in remote OTA ZIP. "
        "This may be a non-A/B OTA (`vendor.new.dat.br`) or an invalid/expired URL."
    )


def _decompress_zstd(comp: bytes) -> bytes:
    try:
        import zstandard  # type: ignore
        return zstandard.ZstdDecompressor().decompress(comp)
    except Exception:
        pass
    cmd = ["wsl.exe", "zstd", "-dc"] if os.name == "nt" else ["zstd", "-dc"]
    proc = subprocess.run(cmd, input=comp, capture_output=True)
    if proc.returncode != 0:
        raise RuntimeError(f"zstd decompress failed: {proc.stderr.decode('utf-8', 'replace')[:200]}")
    return proc.stdout


MIUI_MIRROR_HOSTS: tuple[str, ...] = (
    "https://bkt-sgp-miui-ota-update-alisgp.oss-ap-southeast-1.aliyuncs.com",
    "https://cdnorg.d.miui.com",
    "https://bigota.d.miui.com",
)


def _pick_fastest_mirror(url: str, proxy: str | None) -> tuple[str, str | None]:
    """For *.d.miui.com URLs, race official Xiaomi mirrors (proxy vs direct) on a 512KB range
    so throttled edge nodes (e.g. 10 KB/s on cdnorg) never stall the agent!"""
    m = re.match(r"^(https?://[^/]+)(/.*)$", url)
    if not m:
        return url, proxy
    orig_host, path = m.group(1), m.group(2)
    cand_urls = [url]
    if "d.miui.com" in orig_host.lower() or "miui-ota" in orig_host.lower():
        for mh in MIUI_MIRROR_HOSTS:
            u2 = mh + path
            if u2 not in cand_urls:
                cand_urls.append(u2)
    proxies = [proxy, None] if proxy else [None]
    probe_bytes = 512 * 1024

    def _probe(item: tuple[str, str | None]) -> tuple[float, str, str | None]:
        u, p = item
        t0 = time.time()
        try:
            op = _build_opener(p)
            req = urllib.request.Request(
                u,
                headers={"Range": f"bytes=0-{probe_bytes - 1}", "User-Agent": "Mozilla/5.0 OpenCamSilicon/1.0"},
            )
            with op.open(req, timeout=6) as r:
                if r.status not in (200, 206):
                    return (0.0, u, p)
                data = r.read(probe_bytes)
            dt = max(time.time() - t0, 0.001)
            if len(data) < 65536:
                return (0.0, u, p)
            return (len(data) / 1048576.0 / dt, u, p)
        except Exception:
            return (0.0, u, p)

    jobs = [(u, p) for u in cand_urls for p in proxies]
    best = (0.0, url, proxy)
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(jobs)) as ex:
        for res in ex.map(_probe, jobs):
            if res[0] > best[0]:
                best = res
    if best[0] > 0:
        host_disp = best[1].split("/", 3)[2]
        print(f"MIRROR_SELECTED: {host_disp} (proxy={best[2] or 'direct'}, probe={best[0]:.2f} MB/s)", flush=True)
        return best[1], best[2]
    return url, proxy


def _extract_one_partition(
    url: str,
    proxy: str | None,
    out_dir: Path,
    pname: str,
    ops: list[tuple[int, int, int, list[tuple[int, int]]]],
    blob_base: int,
    block_size: int,
    workers: int,
) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{pname}.img"
    max_blk = max((sb + nb for _, _, _, exts in ops for sb, nb in exts), default=0)
    out_size = max_blk * block_size
    non_empty = [o for o in ops if o[2] > 0]
    min_off = min(o[1] for o in non_empty)
    max_end = max(o[1] + o[2] for o in non_empty)
    span_len = max_end - min_off
    print(
        f"[{pname}] ops={len(ops)} | stream={span_len/1048576:.1f} MB -> raw={out_size/1048576:.1f} MB -> {out_path.name}",
        flush=True,
    )

    chunk_sz = 4 * 1024 * 1024
    ranges = []
    pos = min_off
    while pos < max_end:
        end = min(pos + chunk_sz - 1, max_end - 1)
        ranges.append((pos - min_off, blob_base + pos, blob_base + end))
        pos = end + 1

    raw_comp = bytearray(span_len)
    t0 = time.time()
    done_bytes = 0

    def dl(item: tuple[int, int, int]) -> tuple[int, bytes]:
        rel, rs, re_ = item
        return rel, _http_range(url, rs, re_, proxy)

    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
        for idx, (rel, chunk) in enumerate(ex.map(dl, ranges), 1):
            raw_comp[rel : rel + len(chunk)] = chunk
            done_bytes += len(chunk)
            if idx % 10 == 0 or idx == len(ranges):
                dt = max(time.time() - t0, 0.01)
                print(
                    f"  [{pname}] {done_bytes/1048576:.1f}/{span_len/1048576:.1f} MB ({done_bytes/1048576/dt:.2f} MB/s)",
                    flush=True,
                )

    with open(out_path, "wb") as f:
        f.truncate(out_size)
        for otype, doff, dlen, exts in ops:
            if otype == 6:  # ZERO
                continue
            comp = bytes(raw_comp[doff - min_off : doff - min_off + dlen])
            if otype == 0:
                dec = comp
            elif otype == 1:
                dec = bz2.decompress(comp)
            elif otype == 8:
                dec = lzma.decompress(comp)
            elif otype == 14:
                dec = _decompress_zstd(comp)
            else:
                raise RuntimeError(f"Unsupported payload op type {otype} in partition {pname}")
            cursor = 0
            for sb, nb in exts:
                seg_len = nb * block_size
                f.seek(sb * block_size)
                f.write(dec[cursor : cursor + seg_len])
                cursor += seg_len

    print(f"[{pname}] DONE: {out_path} ({out_path.stat().st_size} bytes)", flush=True)
    return out_path


def _extract_from_local_zip(zip_path: Path, out_dir: Path, want: list[str]) -> int:
    """Extract ONLY requested partitions from payload.bin inside a local OTA .zip (zero wasted disk!)."""
    import zipfile

    with zipfile.ZipFile(zip_path, "r") as zf:
        if "payload.bin" not in zf.namelist():
            raise RuntimeError(f"payload.bin not found in local ZIP: {zip_path.name}")
        with zf.open("payload.bin", "r") as pf:
            hdr = pf.read(24)
            magic, _ver, manifest_len, meta_sig_len = struct.unpack(">4sQQI", hdr)
            if magic != b"CrAU":
                raise RuntimeError(f"Invalid CrAU magic in local payload.bin: {magic!r}")
            manifest = pf.read(manifest_len)
            _sig = pf.read(meta_sig_len)

        block_size = 4096
        all_names: list[str] = []
        parts: dict[str, list[tuple[int, int, int, list[tuple[int, int]]]]] = {}
        for fn, wt, val in _pb_fields(manifest):
            if fn == 3 and wt == 0:
                block_size = val
            elif fn == 13 and wt == 2:
                pname = ""
                ops = []
                for pfn, pwt, pval in _pb_fields(val):
                    if pfn == 1 and pwt == 2:
                        pname = pval.decode()
                    elif pfn == 8 and pwt == 2:
                        otype = doff = dlen = 0
                        exts = []
                        for ofn, owt, oval in _pb_fields(pval):
                            if ofn == 1:
                                otype = oval
                            elif ofn == 2:
                                doff = oval
                            elif ofn == 3:
                                dlen = oval
                            elif ofn == 6 and owt == 2:
                                sb = nb = 0
                                for efn, _ewt, eval_ in _pb_fields(oval):
                                    if efn == 1:
                                        sb = eval_
                                    elif efn == 2:
                                        nb = eval_
                                exts.append((sb, nb))
                        ops.append((otype, doff, dlen, exts))
                all_names.append(pname)
                if pname in want:
                    parts[pname] = ops

        print(f"Local ZIP payload.bin | Available partitions ({len(all_names)}): {', '.join(all_names)}", flush=True)
        print(f"Selected partitions: {list(parts.keys())} (requested={want})", flush=True)
        if not parts:
            print(f"ERROR: None of requested partitions {want} found in local payload.bin!", file=sys.stderr)
            return 1

        # Compute file offset of stored payload.bin inside the ZIP for O(1) seeking (fallback to streaming if compressed)
        zinfo = zf.getinfo("payload.bin")
        out_dir.mkdir(parents=True, exist_ok=True)
        if zinfo.compress_type == zipfile.ZIP_STORED:
            with open(zip_path, "rb") as rawf:
                rawf.seek(zinfo.header_offset)
                lh = rawf.read(30)
                nlen, xlen = struct.unpack_from("<HH", lh, 26)
                blob_base = zinfo.header_offset + 30 + nlen + xlen + 24 + manifest_len + meta_sig_len
                for pname in want:
                    if pname not in parts:
                        continue
                    ops = parts[pname]
                    out_path = out_dir / f"{pname}.img"
                    max_blk = max((sb + nb for _, _, _, exts in ops for sb, nb in exts), default=0)
                    out_size = max_blk * block_size
                    print(f"[{pname}] local-extract ops={len(ops)} -> raw={out_size/1048576:.1f} MB -> {out_path.name}", flush=True)
                    with open(out_path, "wb") as outf:
                        outf.truncate(out_size)
                        for otype, doff, dlen, exts in ops:
                            if otype == 6:
                                continue
                            rawf.seek(blob_base + doff)
                            comp = rawf.read(dlen)
                            if otype == 0:
                                dec = comp
                            elif otype == 1:
                                dec = bz2.decompress(comp)
                            elif otype == 8:
                                dec = lzma.decompress(comp)
                            elif otype == 14:
                                dec = _decompress_zstd(comp)
                            else:
                                raise RuntimeError(f"Unsupported payload op type {otype} in {pname}")
                            cursor = 0
                            for sb, nb in exts:
                                seg_len = nb * block_size
                                outf.seek(sb * block_size)
                                outf.write(dec[cursor : cursor + seg_len])
                                cursor += seg_len
                    print(f"[{pname}] DONE: {out_path} ({out_path.stat().st_size} bytes)", flush=True)
        else:
            raise RuntimeError("Compressed payload.bin inside ZIP is uncommon; unzip payload.bin first.")
    print(f"FETCH_COMPLETE: {out_dir}")
    return 0


def cmd_fetch(args: argparse.Namespace) -> int:
    out_dir = Path(args.out).resolve()
    if args.partitions:
        want = [p.strip() for p in args.partitions.split(",") if p.strip()]
    else:
        want = list(PLATFORM_PARTITIONS.get(args.platform, ("vendor", "odm")))

    if args.zip:
        zp = Path(args.zip).resolve()
        if not zp.is_file():
            print(f"ERROR: local OTA zip not found: {zp}", file=sys.stderr)
            return 2
        return _extract_from_local_zip(zp, out_dir, want)

    if not args.url:
        print("ERROR: specify either --url or --zip", file=sys.stderr)
        return 2

    proxy = _detect_proxy(args.proxy)
    url = args.url.strip()

    # Auto-race official Xiaomi mirrors + proxy/direct so throttled CDN edges never stall!
    url, used_proxy = _pick_fastest_mirror(url, proxy)
    try:
        payload_start = _locate_payload_offset(url, used_proxy)
    except Exception:
        if used_proxy is not None:
            used_proxy = None
            payload_start = _locate_payload_offset(url, None)
        else:
            raise

    print(f"Found payload.bin CrAU at byte offset {payload_start} (proxy={used_proxy or 'direct'})", flush=True)
    hdr = _http_range(url, payload_start, payload_start + 23, used_proxy)
    magic, _ver, manifest_len, meta_sig_len = struct.unpack(">4sQQI", hdr)
    if magic != b"CrAU":
        raise RuntimeError(f"Invalid CrAU magic: {magic!r}")
    manifest = _http_range(url, payload_start + 24, payload_start + 24 + manifest_len - 1, used_proxy)
    blob_base = payload_start + 24 + manifest_len + meta_sig_len

    block_size = 4096
    all_names: list[str] = []
    parts: dict[str, list[tuple[int, int, int, list[tuple[int, int]]]]] = {}
    for fn, wt, val in _pb_fields(manifest):
        if fn == 3 and wt == 0:
            block_size = val
        elif fn == 13 and wt == 2:
            pname = ""
            ops = []
            for pfn, pwt, pval in _pb_fields(val):
                if pfn == 1 and pwt == 2:
                    pname = pval.decode()
                elif pfn == 8 and pwt == 2:
                    otype = doff = dlen = 0
                    exts = []
                    for ofn, owt, oval in _pb_fields(pval):
                        if ofn == 1:
                            otype = oval
                        elif ofn == 2:
                            doff = oval
                        elif ofn == 3:
                            dlen = oval
                        elif ofn == 6 and owt == 2:
                            sb = nb = 0
                            for efn, _ewt, eval_ in _pb_fields(oval):
                                if efn == 1:
                                    sb = eval_
                                elif efn == 2:
                                    nb = eval_
                            exts.append((sb, nb))
                    ops.append((otype, doff, dlen, exts))
            all_names.append(pname)
            if pname in want:
                parts[pname] = ops

    print(f"Available partitions ({len(all_names)}): {', '.join(all_names)}", flush=True)
    print(f"Selected partitions: {list(parts.keys())} (requested={want})", flush=True)
    if not parts:
        print(f"ERROR: None of requested partitions {want} found in payload!", file=sys.stderr)
        return 1

    for pname in want:
        if pname in parts:
            _extract_one_partition(url, used_proxy, out_dir, pname, parts[pname], blob_base, block_size, args.workers)
    print(f"FETCH_COMPLETE: {out_dir}")
    return 0


# ---------------------------------------------------------------------------
# Subcommand 3: unpack (Auto EROFS / EXT4 camera blob extraction)
# ---------------------------------------------------------------------------
def _win_to_wsl(p: Path) -> str:
    s = str(p.resolve())
    if len(s) >= 2 and s[1] == ":":
        drive = s[0].lower()
        rest = s[2:].replace("\\", "/")
        return f"/mnt/{drive}{rest}"
    return s.replace("\\", "/")


def _detect_fs_magic(img: Path) -> str:
    with open(img, "rb") as f:
        head = f.read(2048)
    if len(head) >= 4 and head[:4] == b"\x3a\xff\x26\xed":
        return "sparse"
    if len(head) >= 1028 and head[1024:1028] == b"\xe2\xe1\xf5\xe0":
        return "erofs"
    if len(head) >= 1082 and head[1080:1082] == b"\x53\xef":
        return "ext4"
    return "unknown"


def cmd_unpack(args: argparse.Namespace) -> int:
    part_dir = Path(args.partitions).resolve()
    out_dir = Path(args.out).resolve()
    if not part_dir.is_dir():
        print(f"ERROR: partitions dir not found: {part_dir}", file=sys.stderr)
        return 2

    imgs = sorted(part_dir.glob("*.img"))
    if not imgs:
        print(f"ERROR: no *.img files found in {part_dir}", file=sys.stderr)
        return 2

    for sub in ("module_bins", "sensor_libs", "hal", "config", "mtk_ko"):
        (out_dir / sub).mkdir(parents=True, exist_ok=True)

    is_win = os.name == "nt"
    out_posix = _win_to_wsl(out_dir) if is_win else str(out_dir)

    script_lines = [
        "set -e",
        f'OUT="{out_posix}"',
    ]
    for img in imgs:
        fstype = _detect_fs_magic(img)
        img_posix = _win_to_wsl(img) if is_win else str(img)
        pname = img.stem
        print(f"[{pname}.img] detected fs={fstype} ({img.stat().st_size/1048576:.1f} MB)", flush=True)
        script_lines.extend([
            f'TMP="/tmp/ocs_unpack_{pname}_$$"',
            'rm -rf "$TMP" && mkdir -p "$TMP"',
        ])
        if fstype == "erofs":
            # Fast path: read-only kernel EROFS loop mount (~1s for 5GB image!); fallback to fsck.erofs if mount unavailable
            script_lines.extend([
                f'MOUNTED=0',
                f'if mount -t erofs -o ro,loop "{img_posix}" "$TMP" 2>/dev/null; then MOUNTED=1; else fsck.erofs --extract="$TMP" "{img_posix}" >/dev/null 2>&1 || true; fi',
            ])
        elif fstype == "ext4":
            # Use debugfs rdump on key camera directories without needing root/loop mount!
            script_lines.extend([
                f'MOUNTED=0',
                f'for sub in lib64/camera lib/camera lib64/hw lib/hw etc/camera firmware lib/modules; do',
                f'  mkdir -p "$TMP/$sub"',
                f'  debugfs -R "rdump $sub $TMP/$sub" "{img_posix}" >/dev/null 2>&1 || true',
                'done',
            ])
        else:
            script_lines.extend([
                f'MOUNTED=0',
                f'echo "WARN: unknown fs magic in {pname}.img; attempting fsck.erofs"',
                f'fsck.erofs --extract="$TMP" "{img_posix}" >/dev/null 2>&1 || true',
            ])

        script_lines.extend([
            'find "$TMP" -type f -name "com.qti.sensormodule.*.bin" -exec cp -f {} "$OUT/module_bins/" \\;',
            'find "$TMP" -type f -name "com.qti.sensor.*.so" -exec cp -f {} "$OUT/sensor_libs/" \\;',
            'find "$TMP" -type f \\( -name "camera.qcom*.so" -o -name "com.qti.chi.override.so" -o -name "libmtkcam_metastore.so" -o -name "libcam.halsensor*.so" \\) -exec cp -f {} "$OUT/hal/" \\;',
            'find "$TMP" -type f \\( -name "aispsensormodesettings.json" -o -name "cameradfx_config.json" -o -path "*/sensormode-selector/*.json" -o -name "camera_config*.xml" \\) -exec cp -f {} "$OUT/config/" \\;',
            'find "$TMP" -type f -name "imgsensor*.ko" -exec cp -f {} "$OUT/mtk_ko/" \\;',
            'if [ "$MOUNTED" = "1" ]; then umount "$TMP" 2>/dev/null || true; rmdir "$TMP" 2>/dev/null || true; else rm -rf "$TMP"; fi',
        ])

    bash_script = "\n".join(script_lines) + "\n"
    if is_win:
        proc = subprocess.run(["wsl.exe", "bash", "-s"], input=bash_script.encode("utf-8"), capture_output=True)
    else:
        proc = subprocess.run(["bash", "-s"], input=bash_script.encode("utf-8"), capture_output=True)
    if proc.stdout:
        print(proc.stdout.decode("utf-8", "replace"), end="")
    if proc.returncode != 0:
        print(proc.stderr.decode("utf-8", "replace"), file=sys.stderr)
        return proc.returncode

    counts = {sub: len(list((out_dir / sub).glob("*"))) for sub in ("module_bins", "sensor_libs", "hal", "config", "mtk_ko")}
    print("=== OCS_OTA UNPACK COMPLETE ===")
    print(f"Output : {out_dir}")
    print(f"Counts : {counts}")
    for b in sorted((out_dir / "module_bins").glob("*")):
        print(f"  bin  : {b.name} ({b.stat().st_size} B)")
    for c in sorted((out_dir / "config").glob("*")):
        print(f"  cfg  : {c.name} ({c.stat().st_size} B)")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(prog="ocs_ota.py", description="OpenCamSilicon OTA Lookup, Partition Stream-Fetcher & Camera Unpacker")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_lk = sub.add_parser("lookup", help="Look up official Xiaomi/Redmi/POCO OTA Recovery ZIP URL")
    p_lk.add_argument("--codename", help="Device codename (e.g. thor, fuxi, houji, dada, xuanyuan)")
    p_lk.add_argument("--query", help="Model name search query (e.g. '12S Ultra')")
    p_lk.add_argument("--region", default="cn", choices=["cn", "global", "any"])
    p_lk.add_argument("--proxy", help="HTTP proxy URL or 'none' for direct")
    p_lk.add_argument("--out-json", help="Optional JSON output path")
    p_lk.set_defaults(func=cmd_lookup)

    p_ft = sub.add_parser("fetch", help="Extract ONLY camera partitions from remote OTA URL (Range) or local OTA .zip")
    p_ft.add_argument("--url", help="Direct HTTP(S) URL to OTA Recovery ZIP")
    p_ft.add_argument("--zip", help="Path to an already-downloaded local OTA Recovery ZIP")
    p_ft.add_argument("--out", required=True, help="Output folder for *.img partition files")
    p_ft.add_argument("--platform", default="qcom", choices=["qcom", "mtk", "huawei"], help="Default partition preset (qcom=vendor+odm, mtk=vendor+odm+vendor_dlkm)")
    p_ft.add_argument("--partitions", help="Comma-separated partition override (e.g. vendor,odm)")
    p_ft.add_argument("--workers", type=int, default=12, help="Parallel HTTP range workers")
    p_ft.add_argument("--proxy", help="HTTP proxy URL or 'none' for direct")
    p_ft.set_defaults(func=cmd_fetch)

    p_un = sub.add_parser("unpack", help="Auto-extract camera .bin/.so/.ko/json from EROFS or EXT4 *.img files")
    p_un.add_argument("--partitions", required=True, help="Folder containing vendor.img / odm.img / vendor_dlkm.img")
    p_un.add_argument("--out", required=True, help="Output folder for extracted camera blobs")
    p_un.set_defaults(func=cmd_unpack)

    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
