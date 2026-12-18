# Card A: One-Click Live Recon & Baby-Proof KB Lookup (Stage 0–1)

> **Goal**: Pull a complete, read-only baseline of EVERY physical camera lens on the rooted Android phone, then look up ONLY the matching platform/sensor facts in `<KB_ROOT>` without wasting context or running recursive folder scans.

## Step 1 — Resolve Tools (Never Use Low-Space `C:` for Dumps!)

- `<PYTHON>`: `python3`, `python`, `py -3`, or local Python 3.10+.
- `<ADB>`: `adb` in `PATH`, else `~/adb/platform-tools/adb.exe` or `%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe`.
- `<WS>`: A roomy workspace OUTSIDE `<KB_ROOT>` (e.g. `G:\live_unlock_<codename>\`).

## Step 2 — Run Read-Only Baseline Recon (`cam_recon.py`)

```bash
<PYTHON> <SKILL_DIR>/scripts/cam_recon.py --out <WS>/recon --pull-artifacts
<PYTHON> <SKILL_DIR>/scripts/audit_gate.py --workspace <WS> --through baseline --scope <SCOPE>
```

**Hard Safety Rules**:
- **NEVER pipe `dumpsys media.camera` into `head`** (`SIGPIPE` kills `vendor.camera-provider`!). Always let `cam_recon.py` capture full `dumpsys_media_camera.txt`.
- **NEVER delete or omit secondary/front cameras** from `01-baseline.json` (`audit_gate.py` cross-checks against raw `dumpsys_media_camera.txt`!).
- Do NOT reboot the device during read-only recon.

## Step 3 — Targeted KB Lookup (ZERO Recursive Grep!)

Read ONLY these 2–3 compact files based on the SoC & sensor brands printed by `cam_recon.py`:
1. **`<KB_ROOT>/hardware-database/BABY_QUICK_INDEX.md`** (**ALWAYS read first!** Contains all 4 CMOS vendor register maps, 6 deadly cross-gen traps, and SoC rules in 1 page).
2. **`<KB_ROOT>/hardware-database/<SoC_Vendor>/<SoC>/README.md`** (e.g. `Qualcomm/SM8850/README.md`, `Qualcomm/SM8650/README.md`, `MediaTek/MT6985/README.md`).
3. If the exact phone exists in `<KB_ROOT>/offline-mode-atlases/<Brand-Model>/` or `<KB_ROOT>/devices/<Brand>/<Model>/`, read ONLY its `thought-chain.md` and `*_传感器模式与增益分析报告.md` (NEVER blind-copy another OTA's binary offsets — always re-verify against `<WS>/recon/pulled/`!).

## Step 4 — Binary Inventory (`02-inventory.json`)

- **Qualcomm (`SM8550` / `SM8650` / `SM8750` / `SM8850` / `SM8950`)**:
  - Run `<SKILL_DIR>/../android-cam-offline-atlas/scripts/ocs_atlas.py scan <WS>/recon/pulled` + `extract` + `summary --all` (supports Chromatix **v3, v5, v6** cleanly!) AND/OR `<SKILL_DIR>/scripts/qti_v6_inspect.py --diff-modes` on every active `sensormodule.*.bin`.
  - Disassemble active `com.qti.sensor.*.so` via `<SKILL_DIR>/scripts/elf_arm64_inspect.py`.
  - Check `/vendor/etc/media_codecs_c2.xml` / `media_codecs.xml` `<Include href=...>` chain for video encoder ceilings.
- **MediaTek (`MT6985` / Dimensity)**:
  - Inspect `libmtkcam_metastore.so`, `libcam.halsensor*.so`, `libmtkcam_hal_core_featurepolicy.so`, and kernel `imgsensor` drivers.
- Write `<WS>/02-inventory.json` and pass:
  `<PYTHON> <SKILL_DIR>/scripts/audit_gate.py --workspace <WS> --through inventory --scope <SCOPE>`

Once `VERDICT=PASS`, proceed immediately to **Card B** (`references/card-b-all-lens-unlock.md`).
