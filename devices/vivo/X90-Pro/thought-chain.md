> **Language**: **English** | [简体中文](thought-chain.zh-CN.md)

# vivo X90 Pro — Reverse-Engineering Thought Chain & Pitfalls Log

## 1. Phenomenon & Baseline
- Out of the box on MediaTek Dimensity 9200 (`MT6985`), the vivo X90 Pro pairs a 1-inch `Sony IMX989` main sensor, `IMX758` 50MP telephoto, `IMX663` ultrawide, and `S5KGD2` 32MP front sensor—yet third-party Camera2 apps only see 12.5MP 10-bit RAW on the main lens. Auxiliary cameras (`ID 2/3`) are blocked as `system only device` in `CameraService`, while 50MP full-res, ISZ, true 14-bit DCG16, 4K+ 120fps, and 300 Mbps HEVC are hidden.

## 2. Reverse-Engineering Anchors & Deduction
- **Static Stream & Visibility Anchor**: Inspecting `libmtkcam_metastore.so`, `libmtkcam.logicalmodule.so`, and `libmtkcam_hal_core_featurepolicy.so` proved that auxiliary-camera hiding and 50MP TG cropping stem from vendor metadata and `PlatformEnvironImpl::isPublicDevice`, not silicon limitations.
- **End-to-End 14-bit DCG16 Pipeline Anchor**: Injecting IMX989 DCG16 registers into kernel `mode 20` alone produced dark-shadow blue tint and purple concentric rings in Log video. Tracing the ISP pipeline end-to-end led to `libccd.so` 14/16-bit LBIT gating, `OBC=-256`, `LSC_R1/R1W/T1` bypass, `AAO pregain1>>4`, dual-mode Möbius `LTM/GGM` tone curves, and fixing a `TNC_TGGM_END_VAR` highlight flicker race—achieving clean native 14-bit RAW and Log video on dedicated Camera `ID 9`.
- **Pure VTS Overclock & `adaptor_ctx` Sync**: Using a reversible `kprobe` LKM (`x90_dcg_helper_v4.c`) to rewrite `mode 7`/`mode 18` blanking registers and synchronize `adaptor_ctx` frame timing achieved zero-flash `4096x2304 @ 119.42 fps` (0 drops, `1 µs` jitter, `275.5 Mbps`).

## 3. Ruled-Out Paths & Pitfalls
- **Ruled Out Stock Camera APK Patching**: Modifying `com.android.camera` breaks on app updates. Solving isolation strictly in the vendor layer kept `ID 0` stock RAW16 untouched and enabled 100% hot coexistence with all 23 unlocked endpoints.
- **Pitfall 1 — Android `RAW16` Container != Native 14-bit**: Standard 10-bit sensors also output inside Android's `RAW_SENSOR (RAW16)` container. True 14-bit DCG must be proven via native ADC step histograms, sensor register tables, and ISP LBIT bit-width verification.
- **Pitfall 2 — Retrospective Coverage Gaps (Codified into OpenCamSilicon v7.2 Gates)**:
  1. **Retail-Spec Floor**: Secondary telephoto/ultrawide 4K modes initially stopped at `4K48` (2× 8K24 line timing) instead of pushing past the official retail `4K60` floor.
  2. **Same-Sensor Line-Rate Conservation (`L = FLL × fps`)**: Main 50MP 30fps and 2× ISZ 60fps both reached `~184k lines/s`, whereas 1.4× ISZ 50fps sat at `~162k lines/s` (>10% lag, leaving ~56fps headroom unprobed).
  3. **Low-Res & Front Tiers**: Early focus on peak resolutions omitted front 4K30 and rear 1080p high-FPS rows. All three lessons are now mechanically enforced by `audit_gate.py v7.2` and `validate_hardware_db.py` so future devices never repeat them.

## 4. Hardware Walls & OC Limits
- `IMX989` 1×1 full-res row-readout ceiling sits around `~184k lines/s`; 2×2 binned 4K+ pure VTS overclock holds `120 fps` (`119.42 fps`, 0 drops), and 4:3 Open-Gate holds `60 fps` video (up to `80 fps` RAW tested).
- Hardware HEVC encoder unlocked to `300 Mbps / 4,608,000 blocks/s`, verified at `275.5–288.25 Mbps` without encoder drops.

## 5. Minimal Verification Loop
1. Run `/data/adb/modules/dcg16_50mp/dcg.sh on | status | off` to confirm instant reversible toggling with zero partition flashing.
2. With `STATE=on`, simultaneously verify stock camera (`0.6x/1x/2x` photo/video + front), MotionCam Pro (17 RAW endpoints), and `mcpro24fps` (`4096x2304@120` + `ID 9` DCG16 Log).
3. Inspect captured stream stats (actual FPS, dropped frames, frame-interval jitter, highlight `max_f2f`, and native 14-bit histogram levels).
