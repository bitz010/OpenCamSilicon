# Pro Deep-Audit Checklist (1M-Context Frontier Models)

Use this reference alongside `SKILL.md` and `card-4-sensor-hdr-dictionary.md` during Phase 2 and Phase 4.

---

## 1. Reading `so_forensics.md` (ARM64 `.so` Ground-Truth Guide)

Never trust `.bin` global `maxAnalogGain` blindly. Every Qualcomm `com.qti.sensor.<name>.so` is a tiny (~40–90 KB) AArch64 ELF shared library containing the real runtime gain, exposure, and HDR equations. When reading `so_forensics.md`, verify these 5 exact signatures:

1. **Per-Mode `UpdateMaxAnalogGain` & `.data` Global Ceiling**:
   - Look for `str d0, [xN, #off]` (`UpdateMaxAnalogGain`) and `.data` initial `float64` (e.g. `256.0`, `128.0`, `64.0`).
   - Check if `CalculateExposure` clamps against a **hardcoded immediate** (`fmov dN, #64.0` or `#96.0`) in DCG/LOFIC/Quad modes — that reveals hidden software gain walls not obvious in `.bin`!
2. **DCG Ratio Division (`udiv` / `fdiv`) Proof**:
   - Look for **`udiv wDst, wGain, wRatio`** (or `fdiv dLcg, dHcg, dRatio`) right next to `DCGHDRRatio` / `SensorFusion_DCG` / `DCGCombine`!
   - Example (`S5KHP9` `com.qti.sensor.s5khp9sp.so @ 0x52ec`): `udiv w17, w16, w11` divides requested register gain by `DCGHDRRatio` and writes LCG gain to `0x0E12`, while HCG gain goes to `0x0E1E`.
   - Combine `.so` `DCGHDRRatio` with OEM `sensormode-selector/*.json` (`DCG1_4`, `DCG1_8`, `DCG1_16`) or Sony static ratio reg (`0x3172` / `0x3182 = 0x10 → 16×`) to compute the **exact effective LCG vs HCG gain & ISO windows**:
     - `LCG_min = minAG`, `LCG_max = HCG_max / R`
     - `HCG_min = minAG × R`, `HCG_max = mode_maxAG`
     - `ISO = Gain × nominal_1x_ISO`
3. **`.rodata` Per-Mode `float64` Lookup Tables**:
   - Contiguous arrays of 10–40 `float64` values (e.g. `[8, 6, 16, 16, 8, ...]` or `[21888, 10400, ...]`) indexed by `modeIndex` (`ldr d1, [x8, wMode, uxtw #3]`) encode per-mode `minLineCount`, readout time margins, gain ceilings, or shutter limits.
4. **Dynamic I²C Register Writes Inside `.text`**:
   - Check the `Dynamic I²C Register Immediates` list in `so_forensics.md`:
     - Sony: `0x0204/0205` (AG), `0x0216/0217` (short AG), `0x0202/0203` (CIT), `0x0224/0225` (short CIT), `0x3170..0x3191` (DCG/DOL).
     - Samsung: `0x0202/0204` (linear CIT/AG), `0x0E10/0E12/0E16/0E1E/0E24` (DCG/SHDR dual-bank CIT & AG), `0x0702/0704` (HDR enable/mode), `0x0B30`.
     - OmniVision: `0x3500..0x350D` (L/M/S CIT & AG), `0x3823`, `0x5002`, `0x6A03`.
     - SmartSens: `0x3E00..0x3E26` (HCG/LCG/LOFIC AG & CIT).
5. **Gain-to-Register Formula & Floor (`minAnalogGain`)**:
   - Sony: `reg = 1024 - 1024 / realGain` (or `16384 - 16384 / realGain`);
   - Samsung: `reg = realGain × 32` (1/32× step);
   - OmniVision: `reg = realGain × 16` or `× 256` (fractional gain);
   - SmartSens / LOFIC: check if `minAnalogGain` is `1.0×` vs `1.4×` / `1.775×` LOFIC floor!

---

## 2. ISZ (`2× / 4×`) + `HW-RMSC` vs `Non-RMSC` Deep Audit

- **Optical ISZ Formula**: `ISZ_Zoom = FullSensorWidth / (OutputWidth × bin_X)`
  - 200MP (`FullW ≈ 16320`): `4080×4=16320` (`1×`), `4080×2=8160` (**`2× ISZ`**), `4080×1=4080` (**`4× ISZ`**) — applies to BOTH 200MP Main AND 200MP Periscope Tele!
  - 50MP (`FullW ≈ 8192`): `4096×2=8192` (`1×`), `4096×1=4096` (**`2× ISZ`**).
- **Per-Mode Gain Drop Check on Quad & ISZ**:
  - Verify `GAIN_AUDIT` in `summary.md`:
    - `50MP Quad` & `2× ISZ` typically drop from `256×/128×` down to **`64×`** (`ISO 50–3200`).
    - `4× ISZ` (1×1 unbinned 200MP crop!) typically drops all the way down to **`16×`** (`ISO 50–800`)!
  - If `FLAT_GAIN_SUSPECT` triggers, check `.bin` per-mode `ResolutionData` tail offsets (`0x118..0x188`) AND `.so` `UpdateMaxAnalogGain`.
- **On-Chip Hardware Remosaic (`HW-RMSC`) vs Raw Quad/Tetra² (`Non-RMSC`)**:
  - `Cap 33` (`BayerOut_RMSC`, without `Cap 29`) = **片上硬件重排列（`HW-RMSC`）**, standard RGGB Bayer output (third-party RAW apps like MotionCam work out-of-the-box without purple grid artifacts).
  - `Cap 29` (`NonRMSC_SensorCrop`) = **无硬重排（`Non-RMSC`）**, raw Quad/Tetra² CFA output (needs software/DSP remosaic).

---

## 3. OEM HAL Config Secondary Cross-Mapping

After decoding all `.bin` and `.so` files, inspect extracted `sensormode-selector/*.json`, `aispsensormodesettings.json`, and `camera_config*.xml`:
- Map camera IDs (`0/1/2/3/...`), physical lens roles, focal lengths, apertures, and dual-supplier variants (`std/cnc`, `ofilm/sunny`, `semco/qtech`).
- Cross-check every `DCGHDR*` / `DCG_SENSORFUSION` / `DCG1_4` / `DCG1_16` / `SHDR` / `VideoNight` / `InSensorZoom` entry against your decoded `.bin` modes so ZERO on-chip 14-bit DCG modes are missed!
- Remember: OEM JSONs are **secondary evidence only** — if JSON claims a mode that doesn't exist in `.bin`, trust the `.bin` silicon table and explicitly note the discrepancy in `ruledOutAndPitfalls`.

---

## 4. 99-Point Adversarial Self-Audit (Run Before Final Delivery!)

Before reporting completion to the user, verify EVERY single box below:

1. **Lens & Channel Completeness**:
   - Every physical lens (`主摄 / 超广角 / 长焦 / 潜望长焦 / 前置`) has exact Chinese name + equivalent 35mm focal length + aperture + `ChipID@Reg`.
   - Every 0-register-write external ISP CSI bridge (`gc1`, `nova327`, MariSilicon, Surge, etc.) is separated as `COMPANION_ISP_CHANNEL` (zero fake `ISZ` or `Stagger2` badges).
2. **Dual-Supplier 14-Column Parity**:
   - Twin suppliers (`cnc` vs `std`, `sunny` vs `ofilm`) have distinct `supplier` tags (`DUPLICATE_UNMERGED_SUPPLIER` = 0 errors) and 100%-identical pairs auto-merge cleanly in HTML/PNG.
3. **Zero Missed `1× RAW12/14/16` DCG/LOFIC & Zero False Claims**:
   - Every `1× RAW12/14/16` mode was audited via `RAW12/14 DETECTIVE` (`sharedWith2x` / `coMutatedWith2x`), `so_forensics.md`, `OEM_CONFIG_HDR_HITS`, and cross-generation KB register maps (checking for `+0x10` / shifted register banks!).
   - Every `ON_CHIP_DCG*` claim cites BOTH concrete `.bin` hex registers AND `.so` / KB / OEM cross-check.
4. **DCG / ISZ / Quad Gain & ISO Accuracy**:
   - Every `ON_CHIP_DCG*` and `SPLIT_DXG_*` mode specifies `dcgRatio` / `dcgRatios` (or explicitly documents dynamic ratio) so rendered tables show **`LCG` vs `HCG` gain & ISO windows**, never misleadingly showing `1×–256×` as full-DCG ISO!
   - Every `Quad` / `2× ISZ` / `4× ISZ` mode reflects its true per-mode `maxAnalogGain` (e.g. `64×` / `16×`), NOT a blindly copied global `256×/128×`.
5. **Deterministic Gate & Visual Verification**:
   - `ocs_atlas.py sanity --strict-final` exits `errors=0 warnings=0 VERDICT=PASS`.
   - `ocs_render.py --v2-unified` reports `html=PASS zhExact=True enExact=True` with non-zero PNG/HTML/MD outputs.
   - Visually inspect ZH PNG (if image-read tool is available) to verify layout, merged headers, DCG `LCG/HCG` ISO columns, and badge colors.
   - Final reply copies exact sensor IDs, AG caps, and mode IDs verbatim from `VERIFIED LENS FACTS TABLE`, with clickable `file:///` links and zero workstation path leaks.
