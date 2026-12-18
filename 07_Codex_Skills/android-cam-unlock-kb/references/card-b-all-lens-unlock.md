# Card B: All-Lens Full-Res, ISZ & High-FPS Unlock Playbook (Stage 3–4)

> **Goal**: Unlock EVERY physical lens (Main + Ultra-Wide + Tele/Periscope + Front) to its true CMOS hardware ceiling (Full-Res 50MP/200MP, 4K60/120, 8K, ISZ, 1080p HFR, BOTH RAW & Video tracks) via a **100% reversible KernelSU / Magisk module** — never bricking `/vendor` and never shipping below retail FPS!

---

## Step 1 — Mandatory Full-Lens Matrix (`03-capabilities.json`)

Before editing a single byte, fill `<WS>/03-capabilities.json` covering **EVERY physical & logical camera ID**:
- **Front camera**: MUST evaluate `4k` (`>= 3840` width — never spoof 1080p as 4K!).
- **Every Rear camera (Main, Ultra, Tele 2×/3×/5×)**: MUST cover `full_res` (50MP/200MP Quad) + `4k`/`16x9`/`isz` + `1080p_hfr` (`>= 60fps`), tracking **BOTH `raw` and `video` paths**!
- **200MP 2× & 4× ISZ Optical Zoom Formula (BOTH 200MP Main AND 200MP Tele/Periscope)**:
  - Compute `ISZ_Zoom = FullW / (W_out × bin_X)` (where `FullW = max(W × bin_X)`):
    - **200MP (`FullW ≈ 16320`)**: `bin=4×4` → **1× full-frame** (`128×` AG); `bin=2×2` → **`2× ISZ`** (`64×` AG); `bin=1×1` → **`4× ISZ`** (`16×` AG). **NEVER stop after unlocking only 2× ISZ on a 200MP lens — check BOTH 2× ISZ and 4× ISZ!**
    - **50MP (`FullW ≈ 8192`)**: `bin=2×2` → **1× full-frame**; `bin=1×1` → **`2× ISZ`**.
  - **Pick HW-RMSC（片上硬件重排列）for Third-Party RAW Apps**: 50MP (`2×2` Quad) & 200MP (`4×4` Tetra²) sensors physically group same-color pixels instead of standard RGGB Bayer; converting them back to RGGB is **Remosaic (RMSC / 重排列)**. Among same-zoom ISZ slots, prefer **`Cap 33` (`BayerOut_RMSC`, without `Cap 29`) + `hasPdafStream=True`** (sensor's built-in on-chip hardware remosaic outputs standard RGGB Bayer directly → normal color + working AF in MotionCam, e.g. Xiaomi 15U `LYT-900 M03`, `S5KHP9 M38` 2×, `M39` 4×) over **`Cap 29`** (`NonRMSC_SensorCrop`, raw un-remosaiced Quad/Tetra² blocks relying on ISP software remosaic, which turns purple/grid in 3rd-party RAW apps).
- **Retail/Stock Floor Law**: `achievedFps` and live `measuredFps` MUST NEVER drop below `max(retailSpecFps, stockFps)`.
- **Line-Rate Conservation Law (`L = FLL × fps`)**: Within the same sensor readout group, if any mode's line rate trails `L_max` by `> 10%`, either optimize its FLL/timing or prove a real physical hardware wall (CSI bandwidth / PGA GBW / corrupted lines).

Run gate:
`<PYTHON> <SKILL_DIR>/scripts/audit_gate.py --workspace <WS> --through capabilities --scope <SCOPE>`

---

## Step 2 — Platform-Specific Reversible Unlock Ladder (Test Single Variables First!)

### Path 1: Qualcomm CamX / CHI (`SM8550` / `SM8650` / `SM8750` / `SM8850` / `SM8950`)
1. **FIRST TRY (Zero Binary Patch — Reversible Prop Test)**:
   - Record original value (`UNSET` / `EMPTY` / `SET`) of `persist.vendor.camera.maxRAWSizes`.
   - Test live A/B/A with `resetprop -n persist.vendor.camera.maxRAWSizes 55` and restart `vendor.camera-provider` (restore via `resetprop --delete` on `off`).
   - **FORBIDDEN**: Never binary-patch `camera.qcom.core.so` unless `04-experiments.json` proves `maxRAWSizes=55` failed after provider restart!
2. **Sensor Mode Unlock & Overclock (`com.qti.sensormodule.*.bin`)**:
   - **CRITICAL CamX v6 Rule**: **NEVER patch a shared `symbolID` in-place**! Shared `symbolID` register tables are referenced by multiple modes — always clone/append a new payload or verify zero cross-mode pollution (`qti_v6_inspect.py` checks shared symbols automatically).
   - Always recompute container CRC (**CRC32** on v3, **CRC64** on v5/v6) before deploying via KSU bind-mount overlay — otherwise CamX rejects the `.bin` and the lens goes black!
   - Keep stock dual-IFE 200MP paths intact (never overwrite stock 200MP mode slots blindly).
3. **High-FPS / Overclock Physics**:
   - Prefer reducing `FLL` down to `height + verticalOffset` while keeping `LLP` / `OP_clk` within verified MIPI CSI-2 C-PHY/D-PHY limits.
   - If combined-module FPS drops `> 15%` below single-variable test, bisect immediately (`FindBestSensorMode` rounding or shared `symbolID` collision).

### Path 2: MediaTek HAL3 (`MT6985` / Dimensity)
1. **Do NOT rely on `maxRAWSizes`** (that is Qualcomm-only).
2. Expose full-res / ISZ / HFR modes in static `libmtkcam_metastore.so` (via reversible KSU overlay) + runtime kernel `imgsensor` / reversible LKM `kprobe` (see `<KB_ROOT>/04_内核驱动源码/x90_dcg_helper_v4.c` & `<KB_ROOT>/01_通用移植教程/09_实机完整案例_vivo_X90_Pro_全镜头高像素与DCG16.md`).

---

## Step 3 — Reversible KernelSU Module Packaging (`--through package`)

- Reuse clean KSU script templates from `<KB_ROOT>/03_KSU模块与发布包/` (`customize.sh`, `post-fs-data.sh`, `service.sh`, reversible `on / off / status` control script).
- **NEVER flash `/vendor` or `/odm` directly** — always use KernelSU / Magisk mount overlay so disabling the module restores stock 100%.
- Generate `<WS>/dist/<module>.zip`, `dist/SHA256SUMS`, `CAPABILITY_GAP_AND_DELIVERY.md`, and `THOUGHT_CHAIN_AND_PITFALLS.md`, then pass:
  `<PYTHON> <SKILL_DIR>/scripts/audit_gate.py --workspace <WS> --through package --scope <SCOPE> --artifact <WS>/dist/<module>.zip`

Next: proceed to **Card C** (`references/card-c-hdr-dcg-verify.md`) for Hardware HDR / DCG / LOFIC unlocking & live pixel-purity verification.
