# Card 2: Standard Pipeline (Built-In Decoder Ready)

Use this card ONLY when `ocs_atlas.py scan` printed `ROUTE : CARD_2_STANDARD_PIPELINE`.

Do NOT write custom binary parsers. Follow these **exact 4 steps** in order.

---

## Step 1 — Deterministic Extraction (`extract`)

Run:

```bash
<PYTHON> <SKILL_DIR>/scripts/ocs_atlas.py extract "<INPUT_DIR>" \
  --out "<WORK_DIR>/draft.json" \
  --brand "<Brand>" --model "<Model>" --codename "<Codename>" --soc "<SoC>" \
  --iso1x 50
```

*(If you know the device's real nominal `1×` base ISO from OEM UI or Camera2 — e.g. `50` on Xiaomi/Huawei or `63` on some Sony/OV sensors — pass `--iso1x <N>`. If unknown, omit `--iso1x` and state `1× = nominal base (unmeasured offline)` in notes.)*

---

## Step 2 — Read the Compact Digest (`summary`)

Do NOT open the huge `draft.json` file directly. Instead generate and read the compact digest:

```bash
<PYTHON> <SKILL_DIR>/scripts/ocs_atlas.py summary "<WORK_DIR>/draft.json" --out "<WORK_DIR>/summary.md"
```

Now read `<WORK_DIR>/summary.md`, [Card 4: CMOS & HDR Dictionary](card-4-sensor-hdr-dictionary.md), and **`<KB_ROOT>/hardware-database/BABY_QUICK_INDEX.md`** (1-page cross-vendor register & trap cheat sheet — **MANDATORY single-file read!**).

Check every lens and every non-trivial mode (especially **`bitWidth >= 12`** single streams, **`IMG >= 2`** multi-streams, `DCG_Type19`, `DCGCombine`, `SHDR`, `VideoNight`):
1. **NEVER assume 12/14-bit single stream or multi-stream = DCG — AND NEVER LAZILY DISMISS `1× RAW12/14` EITHER!** (`ocs_atlas.py sanity --strict-final` enforces `ANTI_LAZINESS_MULTISTREAM`, `ANTI_LAZINESS_RAW12_14`, and `ANTI_LAZINESS_KB_CROSSCHECK` — every `IMG >= 2` AND every physical `1× RAW12/14/16` mode MUST cite concrete hex register proof!) Always inspect the **`RAW12/14 DETECTIVE`** (`sharedWith2x` / `coMutatedWith2x` — catches brand-new or `+0x10`-shifted DCG registers automatically!) and **`OEM_CONFIG_HDR_HITS`** blocks printed right inside `summary.md`, and apply Card 4's **4-Way Cross-Verification Rule**:
   - Compare static registers against **`<KB_ROOT>/hardware-database/BABY_QUICK_INDEX.md`**, Card 4 Table 2.2, and targeted `<KB_ROOT>/hardware-database/<Vendor>/Common-Register-Map/` docs (e.g. OmniVision `OVX9000/OVX9100/OVX9500/OV50X/OV50M`, Samsung `S5KJN5/S5KHPE/S5KGN8/S5K3K1`, Sony `IMX989/IMX858/IMX800/IMX866`, SmartSens `STX9500U`). **NEVER run a blind recursive search (`Get-ChildItem -Recurse` / `grep -r`) across the entire `<KB_ROOT>`**, because local workspaces may contain multi-GB unpacked firmware folders that will stall your shell — read `BABY_QUICK_INDEX.md` first, then open targeted vendor files directly;
   - Compare against same-sensor `crossModeHdrDiffs` and `RAW12/14 DETECTIVE` (`sharedWith2x` / `coMutatedWith2x`) in `summary.md`;
   - Cross-check sibling `.so` ARM64 callbacks & HDR strings + `OEM_CONFIG_HDR_HITS` (positive cross-check only — never replace `.bin` decoding!);
   - Cross-check official CMOS vendor spec / product page description (or honestly note `vendor spec unverified offline` when offline).
2. **Check `GAIN_AUDIT`, `FLAT_GAIN_SUSPECT`, `DCG_RATIO_DETECTED`, and `.so Gain/DCG strings` in `summary.md`**:
   - **DCG / Split-DXG Gain & ISO**: NEVER report raw global `1×–MaxAG` as full-DCG ISO! Check `0x3172/0x3182`, `.so` `DCGHDRRatio` / `MaxRealGain`, and `OEM_CONFIG_HDR_HITS` (`DCG1_4`, `DCG1_16`), then set `"dcgRatio": 16` or `"dcgRatios": [4, 16]` in `review.json` `modeOverrides` (enforced by `DCG_GAIN_ISO_AUDIT`) so `ocs_render.py` splits `LCG = HCG / R` vs `HCG` automatically!
   - **Quad / `2× ISZ` / `4× ISZ` Gain Caps**: Verify per-mode `maxAnalogGain` (`Quad` and `2× ISZ` often drop to `64×`, `4× ISZ` often drops to `16×`!). If `FLAT_GAIN_SUSPECT` appears, inspect `.bin` per-mode gain offset + `.so` `UpdateMaxAnalogGain`.
3. Are dual-supplier modules (e.g., `ofilm` vs `sunny`, `std` vs `cnc`) identical across ALL 14 columns? Check `SUPPLIER_PARITY` in `summary.md` and keep distinct `supplier` tags so `ocs_render.py` merges 100%-identical twins cleanly (`DUPLICATE_UNMERGED_SUPPLIER` blocks collisions).
4. If `COMPANION_ISP_DETECTED` appears (0 I²C register writes across all modes), keep `hdrCategory = "COMPANION_ISP_CHANNEL"` — never label an external ISP virtual CSI bridge as a physical lens, `ISZ`, or `Stagger2/DOL2`!
5. **Convergence Cap (Avoid Over-Probing Loops)**: Write **at most 2** tiny inspection scripts after reading `summary.md` (1 for lens roles/focal lengths, 1 for cross-mode register diffs). As soon as you have register + `.so` evidence, proceed directly to Step 3 (`review.json` → `finalize`) instead of writing 10+ exploratory scripts!

---

## Step 3 — Write Compact `review.json` (~50–100 Lines) & Finalize

Create `<WORK_DIR>/review.json` with ONLY the metadata, optional `lensMetadata` (Chinese/English lens names + 35mm equivalent focal lengths such as `主摄 23mm` / `超广角 14mm` / `3.2× 浮动长焦 75mm` / `前置` so rendered HTML/PNG/MD tables show Chinese lens headers with focal lengths in natural `主摄 → 超广角 → 长焦 → 前置` order), mode overrides/notes, and 5 thought-chain sections:

```json
{
  "device": {
    "brand": "Xiaomi",
    "model": "Xiaomi 15",
    "codename": "dada",
    "soc": "SM8750",
    "osStack": "Android / Qualcomm CamX (Chromatix v5)",
    "referenceIso1xDefault": 50
  },
  "lensMetadata": {
    "wide":   { "labelZh": "主摄",     "labelEn": "Wide",       "equivFocalMm": 23 },
    "ultra":  { "labelZh": "超广角",   "labelEn": "Ultra-Wide", "equivFocalMm": 14 },
    "tele":   { "labelZh": "3.2× 长焦", "labelEn": "3.2× Tele",  "equivFocalMm": 75 },
    "front":  { "labelZh": "前置",     "labelEn": "Front" }
  },
  "markAllReviewed": true,
  "modeOverrides": {
    "*ovx9100*/M20": {
      "hdrCategory": "ON_CHIP_DCG14",
      "evidenceNote": "1x RAW14 (DT 0x2D), caps=[VideoNight, DCGCombine], static 0x3823=0x06 + 0x5002=0x41 + 0x6A03=0x41; sibling .so confirms DXG combine branch."
    },
    "*ovx9100*/M04": {
      "hdrCategory": "SPLIT_DXG_2X10B",
      "evidenceNote": "2x RAW10 (IMAGE + IMAGE_SHORT), Type 19 DCG cap, 0x3823=0x06 with 0x5002=0x00 & 0x6A03=0x00 (on-chip combine OFF)."
    }
  },
  "analysisNotes": {
    "phenomenonAndBaseline": ">=40 chars explaining decoded lens inventory, dual suppliers, container version, and total modes.",
    "anchorsAndDeduction": ">=40 chars explaining exact binary anchors, key static registers (e.g. 0x3823/0x5002/0x6A03), cross-mode diffs, and .so strings.",
    "ruledOutAndPitfalls": ">=40 chars explaining what was ruled out (e.g. 2x RAW10 Type 19 is Split DXG, NOT On-Chip DCG14; no hardware LOFIC evidence).",
    "hardwareLimits": ">=40 chars summarizing per-lens maxAnalogGain, maxDigitalGain, bit depth, and nominal ISO ceilings.",
    "verificationLoop": ">=40 chars stating deterministic CRC verification, sanity gate pass, and remaining live-device verification items.",
    "completedItems": [
      "Deterministic Chromatix decoding and CRC verification for all lens modules",
      "Cross-mode register diff and sibling .so HDR string verification",
      "Strict physics & anti-hallucination sanity check and bilingual HTML/MD rendering"
    ],
    "uncompletedItems": [
      "Physical device Camera2 RAW16 capture and I2C register readback verification"
    ]
  }
}
```

Apply the patch and run the strict sanity gate in one command:

```bash
<PYTHON> <SKILL_DIR>/scripts/ocs_atlas.py finalize "<WORK_DIR>/draft.json" \
  --patch "<WORK_DIR>/review.json" \
  --out "<WORK_DIR>/final.json"
```

- If `VERDICT=FAIL`: read each `FAIL:` line, fix ONLY the named field in `review.json`, and re-run `finalize` until `VERDICT=PASS`.

---

## Step 4 — Deterministic Render (`ocs_render.py`)

Once `finalize` prints `VERDICT=PASS`, render the canonical 14-column bilingual deliverables:

- **Default fast mode (for local AI / daily offline analysis — 1 second, no browser/PNG needed)**:
```bash
<PYTHON> <SKILL_DIR>/scripts/ocs_render.py "<WORK_DIR>/final.json" --out-dir "<WORK_DIR>/deliverables"
```

- **Optional `--v2-unified` publish mode (for adding a device into `offline-mode-atlases/<Brand-Model>/` and passing GitHub CI)**:
```bash
<PYTHON> <SKILL_DIR>/scripts/ocs_render.py "<WORK_DIR>/final.json" --out-dir "<WORK_DIR>/v2_unified" --v2-unified
```
*(In `--v2-unified` mode, Python drives local Headless Chrome directly to render both 2160px ZH + EN PNGs in 2 independent processes and emits `verification.json` — the AI NEVER draws images or writes HTML by hand!)*

Verify `render_manifest.json` (or `verification.json`) lists every output with non-zero byte counts.
When writing your final summary table to the user, **copy exact `ID`, `globalMaxAG`, `quadAG`, and HDR mode IDs directly from the `VERIFIED LENS FACTS TABLE` printed by `ocs_render.py`** — never paraphrase sensor IDs or mix up Quad vs Binned `maxAnalogGain` from memory!
