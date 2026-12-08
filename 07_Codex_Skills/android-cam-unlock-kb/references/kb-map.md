# Open-Source Knowledge Base Map (`<KB_ROOT>`)

> Auto-resolved via `CAM_UNLOCK_KB_ROOT` env var, or `<SKILL_DIR>/../..` inside the cloned repository, or the current working directory if `01_通用移植教程/` is present.

## Freeze-First Isolation Rule (MANDATORY)
- **Before Stage 3 (`03-capabilities.json`) passes `audit_gate.py`**: ONLY read `01_通用移植教程\` generic methodology docs and reuse device-agnostic binaries (`cam2_oc_bench`). Do **NOT** read device-specific folders (`02_*`, `03_*`, `06_*`) or copy another device's offsets/register tables!
- **After Stage 3 is frozen**: You may cross-check historical device folders to compare platform differences, avoid known pitfalls, and prepare KB synchronization in Stage 6.

## Generic Methodology (`01_通用移植教程\` — Safe Before Stage 3)
- `README.md` — Knowledge base index and reading order.
- `00_逆向思维链与跨机型排障方法论.md` — Cross-device reverse-engineering thought chains, Qualcomm vs MediaTek divergences, and operational pitfalls.
- `01_传感器与内核驱动.md` — Sensor timing, PLL, registers, kernel driver integration.
- `02_CSI_ISP与相机HAL.md` — CSI-2 PHY, ISP, CamX/CHI vs MTK HAL3 architecture.
- `03_Camera2探测与RAW采集.md` — Camera2 metadata, RAW16/RAW10 verification.
- `04_全像素与传感器内变焦.md` — Full-pixel remosaic & ISZ unlocking.
- `05_双增益_HDR与低噪读出.md` — DCG16 / HDR / analog gain physics.
- `06_高速视频与曝光时序.md` — High-FPS overclocking, VT/OP decoupling, FLL extension.
- `07_对焦校准与多摄成像.md` — PDAF / actuator / multi-camera alignment.
- `08_实测与故障定位.md` — Benchmarking, pixel-purity metrics, failure triage.

## Device-Agnostic Reusable Tools (Safe Before Stage 3)
- `04_内核驱动源码/oc_work/cam2_oc_bench.cpp` — Standalone arm64 Android NDK Camera2 + RAW16/RAW10 capture & pixel-purity benchmark source (compile with `-O2 -std=c++17 -lcamera2ndk -lmediandk -landroid -static-libstdc++`; measures HW_FPS, frame drops, dark floor, std, Bayer ratios, edge energy on any arm64 Android device).

## Historical Device Case Archives (Consult ONLY After Stage 3 Freeze!)
- Cross-device index: `01_通用移植教程\案例索引.md` (contains historical device metrics — DO NOT open before Stage 3 freezes!).
- MediaTek case archive: `01_通用移植教程\09_实机完整案例_*.md`, `02_X90_Pro_项目文档与参考资料\`, `03_KSU模块与发布包\`.
- Qualcomm case archive: `01_通用移植教程\10_实机完整案例_*.md`, `06_OnePlus_Pad3Pro_高通平台\`.

## KB Sync & Upstream PR Checklist (Stage 6 — New Device / New Release)
1. Create or update `<KB_ROOT>/devices/<Brand>/<Model>/` following `HARDWARE_DATABASE_SCHEMA.md` with ALL 4 required files:
   - `device.json`
   - `capabilities.json`
   - `unlock-recipe.md`
   - `thought-chain.md` (**MANDATORY**: reverse-engineering thought chain & pitfalls log!)
2. Create or update `<KB_ROOT>/hardware-database/<SoC_Vendor>/<SoC>/README.md` with SoC-level platform notes and link the new device.
3. Update `01_通用移植教程/案例索引.md` with the new device row and key unlocked parameters, and append newly discovered platform divergences or pitfalls to `01_通用移植教程/00_逆向思维链与跨机型排障方法论.md`.
4. Validate before committing or opening an upstream Pull Request:
   - `python scripts/validate_hardware_db.py`
   - `python 07_Codex_Skills/tests/test_skill_tools.py`
5. Keep ALL temporary scratch workspaces, raw `.mcraw`/`.raw` captures, and proprietary OEM binaries outside the KB repository (e.g. `<WORK_DRIVE>/tmp_cam_work/`) and clean them up after syncing.
