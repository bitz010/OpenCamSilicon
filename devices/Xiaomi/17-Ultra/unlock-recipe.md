# Xiaomi 17 Ultra (`nezha`, SM8850) Unlock & Fusion Recipe

> **Compliance Notice**: This recipe documents reproducible reverse-engineering parameters, CamX overrides, Vulkan shader rules, and open-source module scripts. Zero OEM `.so`/`.bin`/`.apk` binaries are distributed inside this git tree.

## 1. Architecture Overview (X17U CamUnlock v1.0 — Default `exp-12-60`)
- **Virtual Camera 9 (`provider_exp.so` + `linear16_multi.spv`)**: Intercepts Camera 9 and runs OV50X Mode 5 (`4096×3072`) dual-stream capture (`DT=0x2D` RAW14 DCG16 + `DT=0x2C` RAW12 LOFIC at `60.2 fps`) with per-frame `xiaomi.hdr.stg.exposureInfo` (80-byte `ACAMERA_TYPE_BYTE`) calibration.
- **Two User-Selectable 16-bit Curves** (switchable live via WebUI, floating overlay `X17-Control`, or `x17ctl curve hdr|linear`):
  1. **Full-ISO Nonlinear HDR (default)**: Linear uncompressed shadows below `knee` (`0.00 bit` measured shadow loss at ISO 50) with C1 color-preserving highlight log compression only above `knee`, plus ISO-adaptive delayed LOFIC blend (`12000..15000` → `14739..16096`).
  2. **DCG16 Read-Noise-Matched Pure Linear 16-bit**: Caps quantization step to `step_cap = min(0.68 + 1.17 * g, 12.0)` (`g = clamp(high / 192448.0, 1.0, 16.0)`), keeping shadow DR loss `<= 0.125 stops` across ISO 50–797 while delivering ~15.82–16.44 stops of pure linear 16-bit RAW.
- **All-Lens Full-Resolution Unlock (Round 10 Same-PID `PID=27479` Verified)**:
  - Logical Main (`ID 0`): `4096×3072@60` (`59.0 fps`) & `4096×2304@120` (`108.7 fps`); MaxRes 50MP is on physical `ID 2` (logical `ID 0` MaxRes `8192×6144` returns `FAIL_SESSION -10000`).
  - Physical Wide `OV50X` (`ID 2`): MaxRes `8192×6144` RAW10 @ `30.0 fps` (historical Round 5: `23.8 fps`), `8192×4608` @ `30.0 fps`, `8K 7680×4320` @ `30.0 fps`, `5888×4416` @ `30.0 fps`, `4K60` (`60.1 fps`), `4K120` (`120.2 fps`); `ID 5` ISZ `4096×3072@60` (`59.2 fps`).
  - Front `OV50M` (`ID 1`): MaxRes `8192×6144` RAW10 @ `11.0 fps` (historical Round 5/9: `11.5 fps`), `4K60` (`60.1 fps`), `1080p120` (`120.2 fps`).
  - Ultrawide `S5KJN5` (`ID 3`): MaxRes `8192×6144` RAW10 @ `12.0 fps` (historical Round 5: `24.0 fps`), `4K60` (`60.1 fps`), `1080p240` (`228.3 fps`).
  - Telephoto `S5KHPE` (`ID 4`): Stock Camera dual-IFE `200MP` (`cid=4`, JPEG SOF `16320×12288`, `47.6 MB`) stays 100% native alongside third-party Camera2 MaxRes `50MP 8160×6144@24.0 fps`, `8160×4608@24.1 fps`, `8K 7680×4320@30.1 fps`, `5440×4096@24.1 fps`, `4080×3072@60.1 fps`, and `4080×2304@111.0 fps`.
  - Virtual `Camera 9` (`OV50X` Mode 5 14+12): Round 10 same-PID measured `54.6 fps@60` & `30.0 fps@30` (Round 5/7 standalone measured `60.2 fps`).

## 2. Critical CamX Overrides & Anti-Regression Rules
1. **`enableFullsizeQuadRaw=0`**: Must be `0` in `camxoverridesettings_raw55_bw{4,5,6}.txt`; setting `1` zeros `y >= 1536` (half-frame corruption) on OV50X Mode 5.
2. **Disable CamX Offline Log Bloat**: Set `enableTxtLogging=0`, `offlineLogNumber=0`, `enableXiaomiBinLogging=0`, `enableBinaryConfigLogging=0`, `xiaomiBinLogNumber=0`, `xiaomiBinConfigLogNumber=0`, `offlineLoggerEnableBackupLog=FALSE`, `enableDumpRfiRecordToAftersalelog=FALSE`, `enableDoCaptureZoomDump=FALSE` to prevent `/data/vendor/camera/offlinelog/` from accumulating 20–100+ GB of 50 MB `MiAECDebug_*.log` files.
3. **Never Patch `camera.qcom.sm8850.so` or Mutate Sensor `.bin` `+0x130` Capabilities (Including Tele `M00`)**: Keep stock `/odm/lib64/hw/camera.qcom.sm8850.so` untouched (dual-IFE 200MP requires `16320 > 14016`), and retain 100% clean stock OS4 `+0x130` capability tables across all 13 sensor `.bin` payloads (including `S5KHPE` `M00 = REMOSAIC [4]` `(1, 559)`, exact `1,202,878 B` with only the 2-byte M24 DT fix `0xbf569=0x2d, 0xbf57e=0x0e`).
4. **Twin CHI Library `.bss [0x7c2878] bit 2` Gating & Core `w28 <= 8192` Gate**: Patch BOTH `/odm/lib64/hw/com.qti.chi.override.so` and its early-loaded twin `/odm/lib64/libchifeature2.so` identically with `.bss [0x7c2878] bit 2` gating (`0x592180..0x5921dc` & `0x5fcaa8..0x5fcc3c`) and keep `camera.qcom.core.highres_hfr.so` high-res overrides gated to `w28 <= 8192` (`0x54d9c0..0x54d9d8`) so Stock Camera `Leica Instant` and `200MP` never freeze or SMMU-fault.
5. **Pair `exposeXiaomiFullSizeForQCFA=1` with Core `0x568ee0` & `0x5690a8` Dual-NOP**: `exposeXiaomiFullSizeForQCFA=1` is required to expose AOSP `d0014..d0017` MaxRes for third-party 50MP/8K, but stock `camera.qcom.core.so` uses it (`StaticSettings+0x8e8`) at `0x568ee0` (front) and `0x5690a8` (rear) to skip writing `quadra_cfa (82200002)` and `xiaomi.scaler (81ba0000)` `16320×12288` entries — breaking Stock Camera `PixelModule` `cid=4` selection. NOPing BOTH `0x568ee0` and `0x5690a8` preserves both metadata sets simultaneously.
6. **Adreno 840 SPIR-V Compilation Rule**: Keep `linear16.comp` flat-inlined with **zero `OpFunctionCall`** and **zero `OpBitFieldUExtract`** (validated via `spirv-val`) to eliminate Adreno 840 odd-lane miscompilation.
7. **ODM Linker Namespace for `provider_exp.so`**: Link with `-ldl -lnativewindow -lvulkan -lbinder_ndk -llog -Wl,-z,defs -Wl,--exclude-libs,ALL` (never `-landroid`, which is inaccessible in the ODM linker namespace).

## 3. Source & Build References
- Native provider & Vulkan shader sources: [04_原生Provider与悬浮窗源码/exp_native](../../../08_Xiaomi_17_Ultra_SM8850_LOFIC全镜头/04_原生Provider与悬浮窗源码/exp_native/)
- Apple-rounded floating overlay Java sources: [04_原生Provider与悬浮窗源码/controller-app](../../../08_Xiaomi_17_Ultra_SM8850_LOFIC全镜头/04_原生Provider与悬浮窗源码/controller-app/)
- Reversible KernelSU module scripts & WebUI: [03_KSU模块与发布包/module_src](../../../08_Xiaomi_17_Ultra_SM8850_LOFIC全镜头/03_KSU模块与发布包/module_src/)
- Full deep-dive tutorial & verification logs: [Chapter 11 Case Blueprint](../../../01_通用移植教程/11_实机完整案例_Xiaomi_17_Ultra_SM8850_OV50X_LOFIC与全镜头解锁.md)
