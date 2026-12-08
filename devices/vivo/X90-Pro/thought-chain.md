> **Language**: **English** | [简体中文](thought-chain.zh-CN.md)

# vivo X90 Pro — Reverse-Engineering Thought Chain & Pitfalls Log

## 1. Phenomenon & Baseline
- Out of the box on MediaTek Dimensity 9200 (`MT6985`, tested on Android 16 / SDK 36), the vivo X90 Pro pairs a 1-inch `Sony IMX989` main sensor (3-trio C-PHY), `IMX758` 50MP telephoto (4-lane D-PHY), `IMX663` ultrawide (4-lane D-PHY), and `S5KGD2` 32MP front sensor (4-lane D-PHY)—yet third-party Camera2 apps only see 12.5MP 10-bit RAW on the main lens. Auxiliary cameras (`ID 2/3`) are blocked as `system only device` in `CameraService`, while 50MP full-res, ISZ, 14-bit DCG16, 4K+ 120fps, Open-Gate 90fps, and 300 Mbps HEVC are hidden.

## 2. Reverse-Engineering Anchors & Deduction
- **Static Stream & Visibility Anchor**: Inspecting `libmtkcam_metastore.so`, `libmtkcam.logicalmodule.so`, and `libmtkcam_hal_core_featurepolicy.so` proved that auxiliary-camera hiding and 50MP TG cropping stem from vendor metadata and `PlatformEnvironImpl::isPublicDevice`, not silicon limitations.
- **End-to-End 14-bit DCG16 Pipeline Anchor**: Injecting IMX989 DCG16 registers into kernel `mode 20` alone produced dark-shadow blue tint and purple concentric rings in Log video. Tracing the ISP pipeline end-to-end led to `libccd.so` 14/16-bit LBIT gating, `OBC=-256`, `LSC_R1/R1W/T1` bypass, `AAO pregain1>>4`, dual-mode Möbius `LTM/GGM` tone curves, and fixing a `TNC_TGGM_END_VAR` highlight flicker race—achieving clean 14-bit effective RAW and Log video on dedicated Camera2 endpoint `ID 9` (up to `49.96 fps` median in v4.0).
- **Pure VTS Overclock & `adaptor_ctx` Sync**: Using a reversible `kprobe` LKM (`x90_dcg_helper_v4.c`) to rewrite scenario blanking/clock registers and synchronize `adaptor_ctx` frame timing achieved zero-flash `4096x2304 @ 119.90 fps` (HEVC recording verified `119.42 fps / 275.5 Mbps / 0 drops`), `4096x3072 @ 90.02 fps` Open-Gate, `8K @ 43.99 fps`, tele 4× ISZ `45.00 fps`, ultrawide 1080p `119.91 fps`, and front 3.2K `90.18 fps`.

## 3. Ruled-Out Paths & Pitfalls
- **Ruled Out Stock Camera APK Patching**: Modifying `com.android.camera` breaks on app updates. Solving isolation strictly in the vendor layer kept `ID 0` stock RAW16 untouched and enabled 100% hot coexistence (`VivoCamera 13.0.51.35` hot launch `680 ms`, 0 crashes) with all 23 unlocked endpoints.
- **Ruled Out C-PHY Switch on `IMX758`**: Attempting to switch `IMX758` from 4-lane D-PHY to C-PHY failed; both `IMX758` and `IMX663` remain 4-lane D-PHY.
- **Pitfall 1 — Android `RAW16` Container != Native 14-bit**: Standard 10-bit sensors also output inside Android's `RAW_SENSOR (RAW16)` container. True 14-bit DCG output must be proven via effective code-level histograms, sensor register tables, and ISP LBIT bit-width verification.
- **Pitfall 2 — Retrospective Coverage Lessons (Codified into OpenCamSilicon v7.2 Gates)**:
  1. **Secondary-Lens 4K60 Headroom**: Telephoto (`IMX758 m5`) and ultrawide (`IMX663 m5`) 4K video stopped at `4K48` (2× 8K24 line timing) while `55/60fps` sweeps were left incomplete; `audit_gate.py v7.2` now enforces per-lens retail/stock FPS floors so future devices never leave 4K60 headroom unexplored.
  2. **Same-Sensor Line-Rate Conservation (`L = FLL × fps`)**: Main 50MP 30fps and 2× ISZ 60fps both reached `~184k lines/s`, whereas 1.4× ISZ stabilized at `49.99 fps` (`~162k lines/s`; a `55 fps` request reached `54.969` fastest-frame equivalent but dropped to `27.484` median). `audit_gate.py v7.2` now flags `>10%` same-group line-rate gaps unless backed by explicit wall evidence.
  3. **Full Tier Coverage**: Early focus on peak resolutions omitted front 4K30 and rear main/tele 1080p high-FPS rows; `audit_gate.py v7.2` now enforces explicit per-facing tier coverage on every lens.

## 4. Hardware Walls & OC Limits
- `IMX989` 1×1 full-res row-readout ceiling sits around `~184k lines/s` (50MP `29.99 fps` from stock `15 fps`, 2× ISZ `60.00 fps`, 8K `43.99 fps`); 2×2 binned 4K+ holds `119.90 fps`, Open-Gate 4:3 holds `90.02 fps`, and DCG16 14-bit holds `49.96 fps` median.
- Hardware HEVC encoder unlocked to `300 Mbps / 6,000,000 blocks/s` in v4.0 (supporting 8K44 & 4:3 Open-Gate 90fps), verified at `275.5–288.25 Mbps` with 0 encoder drops.

## 5. Minimal Verification Loop
1. Run `/data/adb/modules/dcg16_50mp/dcg.sh on`, `/data/adb/modules/dcg16_50mp/dcg.sh status`, and `/data/adb/modules/dcg16_50mp/dcg.sh off` sequentially (not piped!) to confirm instant reversible toggling (`DRIVERS=none` when off) with zero partition flashing.
2. With `STATE=on` (23 Camera2 endpoints), verify stock camera (`VivoCamera` hot launch + `ID 0` 4K60 0 drops), MotionCam Pro RAW endpoints (`ID 9/11/12/14/15/18/19/20/21/22`), and `mcpro24fps` (`4096x2304@120` + `ID 9` DCG16 Log).
3. Inspect captured stream stats (`HW_FPS`, `DT_P50`, dropped frames, highlight `max_f2f`, and 14-bit histogram levels).
