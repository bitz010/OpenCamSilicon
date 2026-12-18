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

Now read `<WORK_DIR>/summary.md` AND [Card 4: CMOS & HDR Dictionary](card-4-sensor-hdr-dictionary.md).

Check every lens and every non-trivial mode (especially `IMG >= 2`, `RAW14/16`, `DCG_Type19`, `DCGCombine`, `SHDR`, `VideoNight`):
1. Are dual-supplier modules (e.g., `ofilm` vs `sunny`) identical in mode count, resolution, and HDR registers? Note any difference.
2. Check every `ON_CHIP_DCG14` / `SPLIT_DXG_2X10B` / `STAGGER2_DOL2` / `TCG_LOFIC` hint against Card 4's Hard Decision Table AND the sibling `.so` HDR strings shown in `summary.md`.
3. If an `aispsensormodesettings.json` file exists in `<INPUT_DIR>`, inspect it quickly to cross-check mode IDs (e.g. `dxg`, `dol2`, `quad`).

---

## Step 3 — Write Compact `review.json` (~50–100 Lines) & Finalize

Create `<WORK_DIR>/review.json` with ONLY the metadata, mode overrides/notes, and 5 thought-chain sections:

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
