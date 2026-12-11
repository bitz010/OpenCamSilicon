# X17 Ultra X17U CamUnlock v1.0 开发与真机验证日志

## Current Final Release Identity

- 模块包 `x17u-camunlock-v1.0.zip`
- 最终 ZIP SHA-256 **`f6d11f8341ece6184e42f1ae481f6e123f4bd60e7b4873e54350549b85629baa`**
- 最终 ZIP 字节数 **`29,310,420` bytes**
- Round 10 结束并运行 `apply_phase2_batch1.py` + `finalize_v85_release.py` 后填入最终 ZIP 的 SHA-256 与字节数。下文的散列均属于对应轮次的历史构建。
- 测试设备为 Xiaomi 17 Ultra（`nezha`，SM8850，`OS4.0.4.0.XPACNXM`，ADB 标识 `nezha-test-unit`）。
- Round 7 已移除 `camera.qcom.sm8850.200mp.so`，[Round 9](#round-9) 撤除长焦 `S5KHPE` `M00`（200MP）能力改写（重建精确原厂体积 `1,202,878 B`），[Round 10](#round-10) 进一步将全部 13 个传感器 `.bin` 的 `+0x130` 能力对 100% 恢复原厂 OS4、同步给孪生库 `libchifeature2.so` 与 `com.qti.chi.override.so` 加装 `.bss [0x7c2878] bit 2` 门控并加装 Core `w28 <= 8192` 门控，且在 `camera.qcom.core.highres_hfr.so` 放行 `0x568ee0`（前摄）与 `0x5690a8`（后摄）保留 `quadra_cfa (82200002)` 与 `xiaomi.scaler (81ba0000)` 全尺寸表，实现**原厂相机 `2亿` (`16320×12288`) + `徕卡一瞬` + 全焦段变焦与第三方全镜头 50MP/8K/120-240fps/Cam 9 60fps 在同一 `vendor.camera-provider` 进程零故障共存**。

### 历史 ZIP 身份

| 阶段 | 字节数 | SHA-256 |
|---|---:|---|
| Round 3 | 29,999,992 | `999b49a57b7604ea4d5698365bed4cacc6ff52b25826e3457b14eec77e884be0` |
| Round 4 | 30,002,322 | `44a0de75f2f40e962f587edc0b35359999418d7ebf0d90c9e54c8af584c444f0` |
| Round 5 | — | 当轮日志仅记录本地打包，未记录独立的摘要或字节数 |
| Round 6 | 30,007,760 | `5c66b8a9a2040c45363bbbf200aeb88e53d10de2963db746c5a448d7eaf60b99` |
| Round 7 后、Round 8 定版前的审计快照 | 25,925,175 | `6ab6a0388656db20bf22f0170da05bc69918d9c900ffe97f8b5ab213f6a22791` |
| Round 8（Astra 终审 + 苹果圆角悬浮窗） | 25,928,929 | `a3d0ebb5f5ade544a4ff249fd01932a30d60107ff73ab28fc28cfb9a93dd4b1e` |
| Round 9（彻底撤除全部 200MP 补丁 + 通用原厂相机 ID-9 过滤） | 25,732,621 | `749185da19c4f4e4ef9279d25f497f85f0a43861c4078095310a04bfdf3b3535` |
| Round 10（全 13 `.bin` 原厂能力对恢复 + `libchifeature2` 孪生同步 + CHI `.bss bit 2` / Core `<=8192` + `0x568ee0/0x5690a8` `quadra_cfa` 双路放行） | 29,310,420 | `f6d11f8341ece6184e42f1ae481f6e123f4bd60e7b4873e54350549b85629baa` |

---

## Rounds 1 and 2

2026-12-09 的初始自动化矩阵见 `corpus/sony/PERMANENT_ARCHIVE_OV50X_9AGENT_MERGER/09_unified_v85_release/LIVE_VERIFY_cam_matrix_report_phase2_final.md`。原表有 **51 项 PASS、5 项零帧或 provider 错误**，以及另列的 **1 项 Camera 9 裁切异常**。本轮的失败与后续实机复测如下。

| 初始异常 | 后续实测或硬件边界 |
|---|---|
| Camera 0、2、5 的 `4096×3072@60` RAW10 均为 `FAIL_0FRAME`，选中预修复的 Wide M23 | [Round 3](#round-3) 恢复原 M23 描述符，连续 56 次跨镜头切换后 Camera 9 仍正常输出。发布版主摄 60fps 实测对应 DCG14；原矩阵的 RAW10 行保留其初始判定。 |
| Camera 3 50MP @ 12fps 报 `CRASH_PROVIDER(FAIL_DEVERR)` | [Round 5](#round-5) 实测 Camera 3 50MP 满画幅 @ 24.0fps。 |
| Camera 4 200MP 普通 Camera2 路径在 provider 错误后未出帧。后续实验复现单路 IPP 溢出 | [Round 5](#round-5) 记录长焦 200MP @ 10.0fps；[Round 7](#round-7) 移除 SM8850 实验挂载，保留原厂 200MP 双 IFE。普通第三方 Camera2 仍受单路 IPP 行宽限制。 |
| Camera 9 另列 `FAKE_CROP`，60.1fps 但四象限为 `256/256/0/0` | [Round 5](#round-5) 修复 Mode 5 下半幅归零，HDR 和 Linear 均为四象限满幅 60.2fps；[Round 6](#round-6) 复测五档 ISO 均为满幅；[Round 7](#round-7) 在默认 `exp-12-60` 重测双曲线和原厂相机首帧。 |

---

## Round 3

前两轮定位的模式选择、200MP 实验和 Camera 9 修复，以及 Round 3 构建的验证记录。

### 1. 根治“除主摄外其他镜头高分辨率全是两个不同色彩小画面” (MotionCam Ultra 默认 30fps 退化 Bug)
- **现象与复现**:
  - 主摄 (`OV50X`) 所有高分辨率模式均为 30fps，因此在 MotionCam Ultra / OpenCamera 默认请求 `AE_TARGET_FPS_RANGE=[30, 30]` 时正常满画幅；
  - 长焦 (`S5KHPE`) 50MP/37MP/22MP 为 `24fps`，超广 (`S5KJN5`) 50MP 为 `12fps`，前置 (`OV50M`) 50MP 为 `11.5fps`。
  - 真机抓帧复现：`--test 4 8160 6144 37 30 0` 时内核切到了 `M4 4080×3072@30`，将 12MP RAW10 数据线性填进 50MP buffer 导致偶/奇 Bayer 行落入左上/右上两象限 (`quad=128/128/0/0`)，呈现出“两个不同色彩的小画面”；而 `--test 4 8160 6144 37 24 0` 直接 `quad=256/256/256/256` (`M1 8160×6144@24`)。
- **逆向定位**:
  - `com.qti.chi.override.isz.so` 中 `ChxSensorModeSelect::FindBestSensorMode` (`0x5fe0a0`) 的 Condition 0 内联帧率判定位于 `0x5fea38..0x5fea60`（独立函数 `IsMatchingFrameRate` 在 `0x5fbc80`，单修导出函数无法覆盖主循环）。
  - 原逻辑执行 `fabs(effectiveModeFPS - desiredFPS) < 0.5f`，在默认 30fps 请求下直接淘汰 24/12/11.5fps 高分辨率候选。
- **最终补丁 (`com.qti.chi.override.isz.so`, 40 bytes 原地替换, 零代码洞, Unicorn 3,456 组全通过)**:
  - 文件偏移 `0x5fea3c..0x5fea60`：
    - `desired.optimalWidth <= 4096`：保持原行为，调用 `bl #0x5fbc80` (`IsMatchingFrameRate`) 并回跳 `0x5fe864`，对 30/60/120/240fps 低分模式 0 回归；
    - `desired.optimalWidth > 4096`：改用 `ldur x9, [x21, #0x14]; cmp x9, x8; cset w24, eq`，强制精确匹配 `(width, height)`，杜绝 30fps 12MP 顶替高分辨率。
  - **补丁后 SHA-256**: `b180ee2b219f87ae7b48335fbab4abbadbf47ebe0a008a9517ec4f420a926ffa`
- **真机实测结果 (全部请求默认 `30fps`!)**:
  - 长焦 50MP (`8160×6144 @30fps 请求`) → `OK_FULL 24.0fps quad=256/256/256/256 hw=M1 8160x6144@24`
  - 长焦 37MP (`8160×4608 @30fps 请求`) → `OK_FULL 24.3fps quad=256/256/256/256 hw=M13 8160x4608@24`
  - 长焦 22MP (`5440×4096 @30fps 请求`) → `OK_FULL 24.1fps quad=256/255/256/256 hw=M3 5440x4096@24`
  - 超广 50MP (`8192×6144 @30fps 请求`) → `OK_FULL 12.0fps quad=256/256/256/256 hw=M0 8192x6144@12`
  - 前置 50MP (`8192×6144 @30fps 请求`) → `OK_FULL 11.5fps quad=256/256/256/256 hw=M0 8192x6144@11`

### 2. 消除逻辑主摄 (`Cam 0`) 与多摄 (`Cam 5`) 高分辨率 `SIGABRT` 崩溃
- **文件**: `com.qti.chi.override.isz.so`
- **补丁**: `0x592024`: `cbz w7, #0x5927b8` → `cbz w7, #0x591ff4`；`0x59204c`: `b #0x5927b8` → `b #0x591ff4`（跳过未匹配 XCFA 内部流的 `abort()`，直接推进循环）。
- **验证**：Cam 0 与 Cam 5 的十项高分辨率及高帧率用例（含 `8192×6144`、`8192×4608`、`7680×4320`、`5888×4416`、`4096×2304@120`）均出帧且无崩溃。早期 `4096×3072@60` RAW10 零帧单独记录于 [Rounds 1–2](#rounds-1-and-2)。

### 3. 解锁 `>60fps` 静态流能力与最小帧时长 (`availableMinFrameDurations`) 写入
- **文件**: `camera.qcom.core.200mp.so` (SHA-256: `5d57f9be04e23274fdf890297293ae36732f9dd674f156fd6b9ff15cfd4f0a44`)
- **补丁**:
  - `0x54d2ac`: `b.gt #0x54dd84` → `nop`（移除 `InitializeScalerStaticCaps` 中硬编码的 `>60fps` 过滤，使 120/240fps 正常注册进静态表）；
  - `0x54db74`: `cbz w0, #0x54db1c` → `cbz w0, #0x54d8dc`，在经 Astra-2 全函数 6,644 条指令反汇编证实绝对不可达的 164 字节空洞 `0x54d8dc..0x54d97c` 写入 41 条 ARM64 指令：在遇到同 `(fmt, w, h)` 更高帧率模式时，严格校验位深匹配 (`RAW10=10b`, `RAW12=12b`, `RAW14=14b`) 并以 `min(old, 1e9/fps)` 更新 `availableMinFrameDurations`。
- **真机实测**:
  - 主摄 (`Cam 0/2/5`) `4096×2304@120` → **`120.2fps`** (`M32`)
  - 长焦 (`Cam 4`) `4080×3072@60` → **`60.1fps`** (`M11`)，`4080×2304@120` → **`117.1fps`** (`M32`)
  - 超广 (`Cam 3`) `1920×1080@240` → **`239.7fps`** (`M11`)，`4096×2560@60` → **`60.1fps`** (`M8`)
  - 前置 (`Cam 1`) `1920×1080@120` → **`120.2fps`** (`M6`)，`4096×2304@60` → **`60.1fps`** (`M5`)

### 4. SM8850 200MP (`16320×12288`) 深度逆向与实机铁证结论
- **Round 3 实验挂载 (`camera.qcom.sm8850.200mp.so`)**。当轮曾将补丁纳入历史 `baseline.sha256` 和 12 份非 stock 计划，并在真机挂载。
  - Stock SHA-256: `4facc59bdfa0659536e15c4ee6eb266b514854a2af630ff3aef3b96994f8c3e9`
  - Patched SHA-256: `80ebb865593a33fec471d34edb14203e0a58d85274d67eb9663bbae80d9f3be1`
  - `0x25f244` (`MCIFENode::FetchSensorInfo`): `ldr w10, [x4, #0xc]` → `mov w10, #0x4000` (`16384`)
  - `0x26be6c` (`MCTFENode::FetchSensorInfo`): `ldr w8, [x4, #0xc]` → `mov w8, #0x4000` (`16384`)
- **实机验证链条与物理硬件结论**:
  1. 补丁生效后彻底绕过 `IPP Path input width 16320 Out-of limit 14016`，`S5KHPE` 成功切入 `M0 16320×12288@7.5` (`2949.41Msps`, C-PHY `6741504000`) 并产生 `EVENT_SOF frame_id: 1`；
  2. 在第三方普通 Camera2 (`OpMode 0x0`) 无论单流、双流 RAW10+RAW10 还是在 `camxoverridesettings` 中同时开启 `enableDualTFE=1` + `forceDualTFEOn=1` + `enableDualIFE=1` + `forceDualIFEOn=1`（已验证被 CamX 读入生效），CHI 仍将 `OpMode 0x0` 路由至 `MultiCamera → RealTimeMCX → RealtimeDefault0` 单路 `IPP_0`，在第一帧 EOF 前触发 `CSID[2] OVERFLOW_RECOVERY` (`Backpressure downstream`, `VFE[2] sof_cnt:0 src_clk:480MHz`)；
  3. 逆向小米原厂 `odm/etc/camera/xiaomi/mivivendorstreamconfig.json` 证实：小米 200MP RAW10 是通过专属会话 **`OpMode 0x9004 (StreamConfigModeAlgoQcfaMfnr)` + `stream_use_case = 524550 (0x80106)` + `com.xiaomi.control.qcfa.isSuperRemosaic=1`** 走 `RDI-only` (`RealTimeFeatureNZSLSnapshotRDI`) 绕开单路 IPP 14016 硬件行缓存的；
  4. 该构建曾保留实验挂载用于私有会话研究。[Round 7](#round-7) 从全部计划和载荷移除了该文件，以完整保留原厂 200MP 双 IFE 路径。

### 5. `Cam 9` 60fps 稳定共存与各档位实机验证 (`all-lens-v84` / `exp-10-60` / `exp-12-60` / `exp-14-60` / `DAG`)
- **`Wide M23` 与 `Cam 9 M05` 冲突根治**:
  - Astra-2 定位 `tombstone_02` 根因：Batch #1.5 用原厂非 SHDR 的 `stock M23` 覆盖了 Phase 1 原版 `M23` 的 103 字节描述符（`stream symbol 1181 → 25661`），导致切到 `Cam 9` 时触发 `M23 → M05` `cam_isp_blob_vfe_out_update_v2: Invalid index:9 (-EINVAL)` 崩溃；
  - 保留 Phase 1 原版 `M23` 描述符不动后，`Cam 9` 在连续跨 56 轮多镜头切换后依然稳跑 `60.1fps` **零崩溃**。
- **各档位实机验证汇总**:
  - **`all-lens-v84`（该阶段默认全解锁 + 6-mode ISZ）**。初始矩阵有 51 项通过，失败及复测见 [Rounds 1–2](#rounds-1-and-2)。恢复 Wide M23 后，Camera 9 以 60.1fps 连续切换无崩溃；下半幅修复见 [Round 5](#round-5)。
  - **`exp-10-60` (14+10 @ 60fps + 全镜头)**: `Cam 9` 实测 **`OK_FULL 60.1fps quad=256/256/256/256`** (`25,165,824 bytes`, `hw=M5 4096x3072@60`)，且与长焦 50MP@30 / 主摄 12MP@30 连续互切零崩溃；
  - **`exp-12-60` (14+12 @ 60fps + 全镜头)**: `Cam 9` 实测 **`OK_FULL 60.2fps quad=256/256/256/256`** (`25,165,824 bytes`, `hw=M5 4096x3072@60`)；
  - **`exp-14-60` (14+14 @ 60fps)**: 传感器切入 `M5@60` 但 14+14 带宽超标导致 0 帧（符合前期硬件带宽结论）；
  - **`exp-50mp-dag-20` & `exp-8k-dag-30`**: 传感器成功切入 `M0 8192x6144@20 (DT 0x2d 14-bit)` 与 `M31 7680x4320@30 (DT 0x2d 14-bit)`，但普通 `RAW_SENSOR (fmt=32)` 单流返回 0 帧（仍需专用 14-bit 解包链路，暂保留为实验档位）。
- **已规避的硬件红线**:
  - **720p (`Wide M34`, `Tele M35`, `Ultra M10/M12`)**: SM8850 `FrontEndAECBE` 硬件硬性要求 IPP 高度 `>= 768`，保持原厂 `caps=[1]` (HFR)，不暴露到普通 RAW 模式；
  - **1080p 240/480fps (`Wide M33`, `Tele M34`)**: 保持原厂 `caps=[1]` (HFR)，保护原相机慢动作且避免普通 Camera2 绑定崩溃；超广 `M09/M11 (1080p@120/240)` 与前置 `M06 (1080p@120)` 实测完美全速 `PASS`。

---

### Round 3 构建产物 SHA-256

- `x17u-camunlock-v1.0.zip`: `999b49a57b7604ea4d5698365bed4cacc6ff52b25826e3457b14eec77e884be0`
- `payload/chi/com.qti.chi.override.isz.so`: `b180ee2b219f87ae7b48335fbab4abbadbf47ebe0a008a9517ec4f420a926ffa`
- `payload/core/camera.qcom.core.200mp.so`: `5d57f9be04e23274fdf890297293ae36732f9dd674f156fd6b9ff15cfd4f0a44`
- `payload/hw/camera.qcom.sm8850.200mp.so`: `80ebb865593a33fec471d34edb14203e0a58d85274d67eb9663bbae80d9f3be1`
- 全部 13 份 `.plan` + `baseline.sha256` (23 项白名单) + `daemon.sh` (已移除自动回滚，纯 LF 换行) 均通过 100% 校验。


---

## Round 4

2026-12-09 22:20

### 1. Linear 16-bit HDR (`exp_native` / `provider_exp.so`) — 3 Root Causes Fixed & Live-Verified to 6 Significant Digits
- **Root Cause #1 (Static Ratio Off by 3×–15×)**: Replaced static `scale_lofic=68.4` with live per-frame hardware calibration (`ov50x_exposure_ratio.h` -> `capture.cpp::prepare_frame_linear()`) parsing `xiaomi.hdr.stg.exposureInfo` (80 bytes), matching `v84`'s `make_los_port_calibration @ 0x775c8 & 0x776a4` (single-exposure LOFIC: both DCG and LOFIC use `[0x10] main_exp_ns`, `lines = max(1, round(main_exp_ns / 30681.42))`).
- **Root Cause #2 (4.2× Shadow Crush in `linear16.h`)**: Removed bogus `-black_lofic * scale_lofic` from `low` (LOFIC weight is `0` in dark shadows below `12000`) and capped `radiance_per_code` (`step <= 16.0`, preserving 100% unclipped LOFIC at ISO 50–400 and >=960 linear DCG codes + 6.07 stops LOFIC headroom at extreme ISO 1600+).
- **Root Cause #3 (12/14-bit Unpack Bug in `signal_alignment.h`)**: Generalized unpacker and black-level window to 10/12/14-bit and regenerated `parameters_14_{10,12,14}.bin` (whitelisted in `profile-transaction.sh`).
- **Live Verification (`nezha-test-unit`)**:
  - `exp-10-60` (14+10 @ 60fps): `OK_FULL quad=256/256/256/256`, `main_gain=2.9219 target_gain=1.0000 exp_ratio=0.99756 ratios=613.215,612.506,612.275,608.205` (**0.0000% diff vs `v84` live `613.214783..608.204773`**), `step=9.1159`.
  - `exp-12-60` (14+12 @ 60fps): `OK_FULL quad=256/256/256/256`, `ratios=153.304,153.126,153.069,152.051` (**exact 1/4 of 10-bit**), `step=9.1230`.

### 2. 8K DAG (`M31` `7680×4320` RAW14) — Timing and Framing
- Patched Bank4 LUT (369 regs), M25→M29 non-`0x3288` RAW14 DAG scalars (`0x3546/37E4/3E81/3F00/4506/4697/4745/4808/4813/4844/5000/5002/6101/62E0/62E1/6380..82`), AND fixed `M31 opClkHz` (`0x10B9D9`: `2400000000 -> 1714285714`), bringing CSIPHY from mismatched `11.2 Gbps` down to exact **`7.999999998 Gbps` (3500 Msps C-PHY)**.
- 将 `opClkHz` 修正为 `1,714,285,714 Hz` 后，C-PHY 链路速率为 `7.999999998 Gbps`（`3500 Msps`）。观测到正常的 `SOF → 18.394 ms → EOF`，但 `CSID[2] IPP_0` 仍报告 `w:0 h:0`，表明收到的 MIPI 包、VC/DT 或像素流未匹配 IPP 帧格式。**首要硬件假设**是缺少 ROM 未随附的 8K-DAG SRAM 微码，或缺少专有 8K-DAG mux 初始化。标准 8K RAW10 @ 30fps 已实测正常出帧。

### 3. Display Rename (`LOS -> HDR`) & Non-Root Vendor Session Research
- Renamed user-facing UI/install strings (`webroot/index.html`, `webroot/app.js`, `customize.sh`) from `LOS` to `HDR` while keeping binary-internal filenames (`los-full-port.cl`, `los-full-enable`, CLI `curve los`) intact for zero regression.
- Archived the non-root Xiaomi vendor private-session report (`sol_xiaomi_vendor_private_session_nonroot.md`).
- **Round 4 local ZIP**. Size `30,002,322 bytes` and SHA-256 `44a0de75f2f40e962f587edc0b35359999418d7ebf0d90c9e54c8af584c444f0`.


---

## Round 5

Full-frame Camera 9, Full-ISO HDR and Astra audit fixes (recorded 2026-12-10). The Round 3 SM8850 mount experiment was superseded by the [Round 7](#round-7) removal.

### 1. 4-Quadrant Full Frame + Adreno 840 Zero-Error Shader + Stock Camera 100% Recovery
- **ID 9 Dual-Quadrant / Bottom-Half Zeroing Root Cause**: `enableFullsizeQuadRaw=1` in `payload/camx/camxoverridesettings_raw55_bw{4,5,6}.txt` zeroed `y >= 1536` on Mode 5. Changed to `enableFullsizeQuadRaw=0`, restoring full 4-quadrant 4096×3072 (`quad=256/256/256/256`) at both 30fps and 60fps while keeping all 4 lenses high-res intact (Wide 50MP `23.8fps`, Front 50MP `11.5fps`, Ultra 50MP `24.0fps`, Tele 200MP `10.0fps`).
- **Adreno 840 SPIR-V Odd-Lane Miscompilation**: Rewrote `exp_native/native/linear16/linear16.comp` flat-inline with zero `OpFunctionCall` and zero `OpBitFieldUExtract` (`spirv-val` pass, `bad_ops=0`). CPU replay across 12,582,912 pixels dropped errors from `1,597,891` down to **`max_err=0` (HDR) / `max_err=1` (Linear), `err>1 = 0`**.
- **Stock Camera (`com.android.camera`)**: Clean reboot cleared wedged `941b000.qcom,cci0` bus (`Number of camera devices: 10`). Live-verified `com.android.camera` opens cleanly with `All available camera ids: [0..8]` and `first_frame_arrived` on both `all-lens-v84` and `exp-12-60`.

### 2. Shadow Loss Root Cause Proved & Unified Full-ISO Nonlinear HDR ("暗部不压、只压亮部") Across ALL Profiles
- **Hardware Proof (`1/2000s, ISO 50` manual probe)**:
  - Unfused `DCG14` dark patch (`Gb`): `mean=6.16, std=3.33, uniq=28, SNR=1.85`;
  - Pure Linear 16-bit (`step=2.98..16.0`): crushes shadows to `2..4` unique codes (`-2.74..-4.00 bits` lost);
  - **Unified Full-ISO Nonlinear HDR (DEFAULT across `all-lens-v84` AND `exp-10/12/14` 30/60fps)**: `mean=6.16, std=3.32, uniq=28, SNR=1.86, max_adu_err=0.0963` (**0.00 bit shadow loss!**). Below `knee` (50% of 16-bit at ISO 50 -> 70.1% at ISO 3200), 1 DCG14 ADU maps uncompressed to `4.20` RAW16 codes; above `knee`, smooth C1 color-preserving cell-gain log roll-off compresses highlights only, with high-ISO delayed LOFIC merge (`12000..15000` -> `14739..16096`).
- **Unified Curve Formula Synced in Both `provider_v84` (`60fps` + `30fps` + `provider.so`) AND `provider_exp.so`**:
  - `g = clamp(dr_raw / 13.136, 1, 64)`, `t = (g - 1) / (g + 5)`, `dr_eff = min(dr_raw, 13.136 + 34.864 * t)`, `knee_ratio = min(0.50 + 0.22 * t, 0.72)`, `merge_start = min(12000 + 3000 * t, 15500)`, `merge_end = min(15000 + 1200 * t, 16250)`.
  - DCG16 clarification: "DCG14" is OV50X's 14-bit MIPI ADC width; "DCG16" is the 1:16 HCG/LCG analog gain ratio, confirmed active (`dcg16_lease=1`).

### 3. Complete `los -> hdr` Underlying Rename + ROM Gate Removal + Fresh-Install Fix
- Removed ROM build-version SHA gate (`baseline.sha256`), merged `libcamera2ndk.so` lazy-umount fix, and bootstrapped `/data/vendor/camera/x17-camera9/{telemetry,observations,control}` (with child symlink guards) in `customize.sh` & `boot-start.sh`.
- Renamed `los-full-port.cl` -> `hdr-full-port.cl`, `los-full-enable` -> `hdr-full-enable` across all 13 `profiles/*.plan`, `profile-transaction.sh`, `variant.json`, `webroot/app.js`, `webroot/index.html`, AND patched `.rodata` + ARM64 inline immediates (`0x6f6c/0x73` -> `0x6468/0x72`, `0x4f4c/0x53` -> `0x4448/0x52`) across `payload/x17ctl`, `payload/v84/provider_v84_6mode_isz_60fps.so`, `payload/v84/provider_v84_6mode_isz.so`, and `payload/provider.so`.

### 4. Astra (`gpt-6.2-astra` High Reasoning) Read-Only Audit & 100% Fix Closure
The Round 5 audit recorded five P1 findings and seven P2 findings. The changes were:
1. **P1 #1 (WebUI & `x17ctl` curve `hdr` switch)**: Fixed `app.js:144` (`LOS -> HDR`) and patched all 4 inline `"los"/"LOS"` ARM64 compares + `.rodata 0x86c5` in `x17ctl` and `0x7c5e0` in all 3 v84 providers.
2. **P1 #2 (4 DAG plans using unpatched `provider_v84_6mode_isz.so`)**: Transferred all 367 Full-ISO HDR + `hdr-full-*` bytes plus `0x7c5e0` inline `"hdr"` patch onto `provider_v84_6mode_isz.so` while preserving its 15-byte 30fps table.
3. **P1 #3 (OTA prior-boot journal leaving stock provider stopped)**: Updated `profile-transaction.sh` (`stock_baseline` & `restore_target`) to relax stale-boot hash comparison after reboot/OTA while keeping strict same-boot hash + inode checks.
4. **P1 #4 (Mid-recording curve tearing / non-zero initial frame)**: Latched `requested_curve_linear_ = read_curve_is_linear()` once inside `CaptureBridge::configure()` in `capture.cpp`.
5. **P1 #5 (`~FramePerformance()` overwriting `telemetry/performance.applied`)**: Unified telemetry emission into a single authoritative `~FramePerformance()` write with `provider_build=v84-offline-preview15-cl-color`, real `applied=copy`, `raw_copy_bytes`, `curve_configured/applied`, `signal_white`, `result_iso/exposure_ns`.
6. **P2 Fixes**: Widened HDR `width` packing from Q4 to **Q1** (`0..32767.5 ADU`, zero clamping at low DR); enforced explicit HDR bit depth (`10/12/14`) in `validate_linear16_push`; added exact common-guide HDR inverse (`expm1`) in `linear_preview.h` + `capture.cpp`; redirected `runtime-control.sh stock` recovery/cleanup logs to stderr so stdout is pure JSON; journaled & restored `vendor.camera.aux.packagelist`; added child-dir symlink validation in `customize.sh` & `boot-start.sh`; updated `variant.json`.

### 5. Final End-to-End Live Silicon Verification (`nezha-test-unit`, `1/2000s ISO 50`)
- **`all-lens-v84` (14+10)**:
  - `x17ctl curve hdr` -> `OK_FULL 60.2fps quad=256/256/256/256 err=0`, `knee=7679.5 width=1618.12`, live `x17ctl curve status`: **`curveRequested:"hdr", curveObserved:"hdr", signalWhite:15359, engineObserved:"vulkan"`**;
  - `x17ctl curve linear` -> `OK_FULL 60.2fps quad=256/256/256/256 err=0`, `width=0`, live `x17ctl curve status`: **`curveRequested:"linear", curveObserved:"linear", signalWhite:192331.859, engineObserved:"vulkan"`**.
- **`exp-12-60` (14+12 @ 60fps)**:
  - `x17ctl curve hdr` -> `OK_FULL 60.2fps quad=256/256/256/256 err=0`, `configure latched fusion_curve=hdr`, `HDR_CURVE curve=hdr bits=14+12 knee=7679.5 width=1618.00 step=0.23808`, `x17ctl curve status`: **`curveRequested:"hdr", curveObserved:"hdr", signalWhite:15359, raw_copy_bytes=25165824`**;
  - `x17ctl curve linear` -> `OK_FULL 60.2fps quad=256/256/256/256 err=0`, `configure latched fusion_curve=linear`, `HDR_CURVE curve=linear bits=14+12 step=2.9837`, `x17ctl curve status`: **`curveRequested:"linear", curveObserved:"linear", signalWhite:192482.281, raw_copy_bytes=25165824`**.
- **`runtime-control.sh stock`**: Pure single-line JSON on stdout (`{"ok":true,"mode":"stock",...}`).
- **Stock Camera (`com.android.camera`)**: Opens cleanly (`All available camera ids: [0..8]`, `first_frame_arrived`).
- **Round 5 local ZIP**. The round recorded packaging and an archive copy. Its byte count and SHA-256 were not recorded in this log.

---

## Round 6

DCG16 read-noise characterization, noise-matched Linear 16-bit and register atlas packaging (recorded 2026-12-10).

### 1. Live Silicon OV50X DCG16 Read-Noise Measurement (`nezha-test-unit`, `10us` Dark Frames)
- **Hardware Gain Ceiling Confirmed**: With `dcg16_lease = 1` (on-chip 1:16 HCG/LCG ratio), requesting ISO 1600 caps cleanly at `result_iso = 797` (`main_gain = 15.9375`).
- **Measured Unfused `DCG14` Read Noise (Gb channel adjacent-pixel spatial diff / sqrt(2) on `10us` dark frames)**:
  - `ISO 50 (g=1.00)`: `mean_above_1024 = +0.39 ADU`, **`sigma_read = 1.228 ADU`**, `DCG14 DR = 13.61 stops`, `mod4 = [47162, 31702, 21374, 19762]` (all 4 LSBs live — zero bit skipping).
  - `ISO 100 (g=2.00)`: `mean_above_1024 = +0.78 ADU`, **`sigma_read = 2.007 ADU`**, `DCG14 DR = 12.90 stops`.
  - `ISO 200 (g=4.00)`: `mean_above_1024 = +1.62 ADU`, **`sigma_read = 3.560 ADU`**, `DCG14 DR = 12.08 stops`.
  - Linear fit `sigma_read(g) ≈ 0.45 + 0.78*g` ADU. ISO 400 (~6.69 ADU) and the ISO 797 ceiling (~12.88 ADU) use model extrapolation.

### 2. Noise-Matched Pure Linear 16-bit Quantization Unified Across `exp_native` & All 3 `provider_v84` Binaries
- **Formula**: `g = clamp(high / 192448.0, 1.0, 16.0)`, `step_cap = min(0.68 + 1.17 * g, 12.0)`, `step = min(raw_step, step_cap)`.
- The measured points give `sigma_q / sigma_read` of about `0.434–0.435` and a shadow DR loss of `0.125` stops. The cap bounds modeled shadow loss to **≤ 0.13 stops** over ISO 50–797. The modeled linear DR is about `16.44` stops through ISO 400 and `15.82` stops at ISO 797. Specular highlights above `64511 * step_cap` clip in Linear at the cap. Full-ISO HDR retains the LOFIC headroom using log roll-off above the knee, with `0.00 bit` shadow loss measured at ISO 50.
- **Live Silicon Verification (`nezha-test-unit`, `1/2000s`, `curve=linear`, `OK_FULL 60.2fps quad=256/256/256/256 err=0`)**:
  - `ISO 50 (g=1.00)`: `exp-12-60` `step=1.850, signal_white=119,358.8` | `all-lens-v84` `signal_white=119,345.3` (`0.01%` delta)
  - `ISO 100 (g=2.00)`: `exp-12-60` `step=3.0204, signal_white=194,850.1` | `all-lens-v84` `signal_white=194,732.1` (`0.06%` delta)
  - `ISO 200 (g=4.00)`: `exp-12-60` `step=5.3608, signal_white=345,832.8` | `all-lens-v84` `signal_white=345,596.8` (`0.07%` delta)
  - `ISO 400 (g=8.00)`: `exp-12-60` `step=10.0417, signal_white=647,798.0` | `all-lens-v84` `signal_white=647,326.1` (`0.07%` delta)
  - `ISO 797 (g=15.94)`: `exp-12-60` `step=12.0000, signal_white=774,132.1` | `all-lens-v84` `signal_white=774,132.0` (`0.00%` delta)
- Phone restored cleanly to default `all-lens-v84` + `fusion-curve = hdr`.

### 3. Open-Source Documentation, General Tutorial & Full Multi-Sensor Register Atlas Packaged Locally
- `docs/README_OPEN_SOURCE_DRAFT.md` — Publication-ready open-source README with full live-verified matrix & honest hardware boundary disclosures.
- `docs/GENERAL_PORTING_AND_RE_TUTORIAL.md` — General SM8x50 / HyperOS / LOFIC 16-bit reverse-engineering & noise-matched quantization engineering tutorial.
- `docs/registers/README_REGISTER_ATLAS_INDEX.md` + complete bundled register tables (`ov50x/` 444-register live atlas + 43-mode JSONs, `x17u_other_lenses/` S5KHPE/S5KJN5/OV50M reports, `other_sensors_corpus/` 45 OmniVision + automotive 16-bit PWL + 51 Sony + 25 MTK flagship + MIPI CCS register tables).
- **Round 6 local ZIP**. `x17u-camunlock-v1.0.zip` (`30,007,760 bytes`, SHA-256 `5c66b8a9a2040c45363bbbf200aeb88e53d10de2963db746c5a448d7eaf60b99`).

---

## Round 7

Default `exp-12-60`, stock 200MP preservation, log cleanup, faster profile switching and the new WebUI (recorded 2026-12-10).

### 1. 100GB+ Camera Log Bloat Bug — Permanently Eliminated at All 4 Sources
- **Live Disk Audit (`nezha-test-unit`)**: Discovered **`23.57 GB`** of `MiAECDebug_*.log` (50 MB × 131+ files) in `/data/vendor/camera/offlinelog`, **`285.9 MB`** in `/data/vendor/camera/x17-camera9/` (56 orphaned `camera-preflight.*` dumpsys dirs @ 6.5 MB each + unbounded `ksu-service.log` spamming `CONTROL_BROKER_ALREADY_RUNNING` every 10s), and **`24.9 MB`** in `IPEDumps` / `aftersalelog`.
- **Fixes Applied**:
  1. Disabled CamX offline text/dump logging in `payload/camx/camxoverridesettings_raw55_bw{4,5,6}.txt` (`enableTxtLogging=0`, `offlineLogNumber=0`, `xiaomiBinLogNumber=0`, `xiaomiBinConfigLogNumber=0`, `enableDumpRfiRecordToAftersalelog=FALSE`, `enableDoCaptureZoomDump=FALSE`).
  2. Added `module_v85/cleanup-logs.sh` (`status|clean|quiet`, pure single-line JSON output) invoked on boot, daemon startup, periodically (~10m), and via one-tap WebUI button — **live-verified freeing `22.78 GB` (`23,881,808 KB`) in 1 second**, leaving `330 KB` total.
  3. Updated `camera-idle-check.sh` to immediately delete `$work` on idle success and keep at most 2 dirs on failure.
  4. Updated `daemon.sh` to check broker PID liveness before calling `control-service.sh`, eliminating 8,640×/day log spam.

### 2. Default Profile Switched to `exp-12-60` (14+12 @ 60fps + All-Lens + Dual Curves)
- Updated default profile in `boot-start.sh`, `runtime-control.sh`, `customize.sh`, `variant.json`, and WebUI.
- Fixed `action.sh` redundant `enumerate` double-pass so `exp-12-60` consistently reports **`ready: true`** and full `auxApplied`.
- Live-verified on `exp-12-60`: `OK_FULL 60.2fps quad=256/256/256/256 err=0`, `curveObserved: "hdr"` (`signalWhite=15359`), `curveObserved: "linear"` (`signalWhite=119358.8` at ISO 50), and Stock Camera `com.android.camera` opens cleanly (`first_frame_arrived`).

### 3. Profile Switch Speedup (`59s -> 34s`) & Complete Leica-Dark WebUI Rewrite
- Eliminated `control-service.sh:scan_others()` 1,000-fork per-PID `grep` loop (replaced with single-pass `grep -a -l -F`, ~400× faster), parallelized `close_camera_apps()` only for live camera PIDs, added Fusion->Fusion `recover_stock handoff` skipping redundant intermediate stock provider boot, and switched readiness loops to `0.25s` polling.
- Rewrote `webroot/index.html`, `webroot/style.css`, and `webroot/app.js` from scratch: 100% offline obsidian dark UI with Leica crimson accents, instant non-blocking `<60ms` `HDR / 纯线性 16bit` segmented toggle, live `0.1s` switch progress timer, built-in **日志防膨胀守护** card with live MB display & one-tap clean, and collapsible advanced drawer (exposure presets, DCG/LOFIC sliders, engine, diagnostics).

### 4. Stock 200MP Path and Release Snapshot

- Removed `camera.qcom.sm8850.200mp.so` from every mount plan and the package payload. Stock Camera continues to use the original SM8850 library and its full native 200MP dual-IFE path. The original Camera 4 single-IPP overflow result applies to the ordinary third-party Camera2 session.
- The pre-Round-8 audit checked matching workspace and archive ZIP snapshots of `25,925,175 bytes` and 93 files, with SHA-256 `6ab6a0388656db20bf22f0170da05bc69918d9c900ffe97f8b5ab213f6a22791`.


---

## Round 8: Pre-Open-Source Astra Strict Audit Closure & Apple-Rounded Floating Overlay (2026-12-10)

### 1. Native `X17-Control.apk` Floating Overlay Refactor
- Rebuilt `com.x17uleica.control` (`OverlayService`, `ControlView`, `MainActivity`, `OverlayStatus`) with JDK 21 + Android SDK `d8`, preserving all 34 Xposed hook classes (`org.x17u.os4.current20261024.*`) intact.
- **Apple-style Rounded Corners & Zero-Clipping Fixed Layout**: Expanded window `198×224dp` with `26dp` continuous card corner radius (`~13.1%` short-edge proportion), `1dp` hairline border, `setClipToOutline(true)`, opaque-frosted `#F611141B` surface, collapsed pill `104×32dp` (`16dp` full capsule), and non-scrolling `overflow: hidden` body showing both DCG and LOFIC sliders in full with zero scrollbar and zero clipping.
- Synced `CURVE (GET|HDR|LINEAR)` bridge command and updated standalone APK UI to hide KSU-shell-only buttons (`ksu-only`).

### 2. Full Closure of Astra Pre-Open-Source Audit Findings (P0 / P1 / P2)
- **P0 (`controller-app.sh`)**: Restricted `INSTALL_FAILED_UPDATE_INCOMPATIBLE` uninstall-reinstall strictly to `ORIGIN=module`; externally installed controller packages and their data are now always preserved on signature mismatch.
- **P1 Runtime & WebUI**:
  - Removed user-mutable `fusion-engine` from the immutable mount journal (`profile-defaults.sh`) so live engine toggles never trigger daemon integrity rollback; disabled OpenCL option on Vulkan-only `exp-*` profiles in WebUI.
  - Unified `exp_native` gain control (`gain_request_source.h` now reads `/data/vendor/camera/x17-camera9/control/request` written by `x17ctl set`, falling back to `sensor-gains`) and live observation feedback (`capture.cpp` publishes `/data/vendor/camera/x17-camera9/control/observed.json` alongside `observations/observed.json`).
  - Added strict `ACAMERA_TYPE_BYTE` (`type == 0`, `count == 0x50`) validation on `xiaomi.hdr.stg.exposureInfo` in `capture.cpp` with explicit DCG-only fallback (`HDR_CURVE_FALLBACK`) when calibration metadata is absent/malformed.
  - Added `getprop` readback verification before clearing `vendor-aux-property-owned` on stock recovery (`profile-transaction.sh`).
  - Switched `cleanup-logs.sh` log trimming to in-place inode rewrite (`cat "$tmp" > "$f"`) so active daemon file descriptors stay attached and `0600` mode is preserved.
  - Removed `camera.qcom.sm8850.200mp.so` generation from `tools/apply_phase2_batch1.py`, enforced a hard packaging guard in `tools/finalize_v85_release.py`, and aligned `tools/package_v85.py` and `module_v85/README.md` to default profile `exp-12-60` and `hdr-full-*` names.
  - Updated `webroot/app.js` with per-request unique detached switch markers, `150s` deadline (`> 120s` backend budget), clearing `switching` before final status refresh, and immediate curve rollback on failed writes.
- **P2 Native Test & Public Docs**:
  - Updated `exp_native/test_exp.cpp` regression oracle to match the DCG16 noise-matched step cap and populated real per-frame `exposure_mode`, `requested_iso`, and `requested_exposure_ns` in `FramePerformance`.
  - Sanitized all 29 files under `docs/` (zero device serials, zero local workstation paths, 102 validated relative links, recomputed per-ISO noise/DR tables, corrected Camera2 IDs `0/1/3/4/9`, separated `opClkHz` vs PHY Gbps, and labeled unshipped 8K-DAG SRAM microcode as a hardware hypothesis).

### 3. Round 8 归档快照
- **Archive**: `x17u-camunlock-v1.0.zip`
- **Size**: `25,928,929` bytes
- **SHA-256**: `a3d0ebb5f5ade544a4ff249fd01932a30d60107ff73ab28fc28cfb9a93dd4b1e`

---

## Round 9

Complete 200MP hack withdrawal & Stock Telephoto M00 recovery (2026-12-10).

### 1. Root Cause Found & Fixed: Residual `S5KHPE` M00 (`[4] -> [0]`) Cap Flip
- **Discovery**: Deep symbol audit comparing stock OS4 `/odm/lib64/camera/com.qti.sensormodule.nezha_semco_s5khpe_tele_i.bin` (`1,202,878 B`, `46,790` symbols) against legacy `tele_i_m24_dt45_fix.bin` (`1,764,378 B`, `46,791` symbols) revealed two residual issues:
  1. Legacy `backup_phase1` had already flipped `M00` (`16320×12288`, 200MP) from stock `REMOSAIC [4]` (`sid=559`) to `NORMAL [0]` (`sid=66`), so omitting `M00` in Phase 2 never restored it — breaking Stock Camera's 200MP `REMOSAIC` mode lookup!
  2. The legacy file also carried `561.5 KB` of unused append bloat (`sym 46790`) plus an unused `tele_i_m24_and_m06_39fps.bin` duplicate.
- **Clean Rebuild**:
  1. Rebuilt `payload/modes/semco-tele-i/tele_i_m24_dt45_fix.bin` directly from clean stock OS4 (`1,202,878 B`, exact `46,790` symbols, valid CRC64 `0xA8692A70528D4336`), keeping **`M00` strictly at stock `REMOSAIC [4]` (`(1, 559)`)**, preserving only the 2-byte `M24` RAW14 DT fix (`0xbf569: 0x2b->0x2d`, `0xbf57e: 0x0a->0x0e`) and non-200MP telephoto unlocks (`M01/M03/M11/M13/M32/M33`).
  2. Renamed `payload/core/camera.qcom.core.200mp.so` → `payload/core/camera.qcom.core.highres_hfr.so` across all 12 non-stock `.plan` files and build scripts; removed unused `tele_i_m24_and_m06_39fps.bin`.
  3. Upgraded `finalize_v85_release.py` assertions to reject any `*200mp*` filename/bind AND strictly verify `len(tele_bin) == 1202878` and `M00 cap == (1, 559)` on every build.
- **Note on Stock Camera Downgrade Recovery**: Confirmed via LSPosed logs that `com.android.camera` (`6.7.000280.0`) startup crash (`Resources$NotFoundException: #0x7f140b84` / `unspecified hdr`) after reverting from a modded `6.8` camera APK was caused by an external Camera 6.8 LSPosed hook (`com.instant.video`, `Camera68HookEntry`), unrelated to `X17U CamUnlock` (whose optional hook cleanly skipped on SHA mismatch).

### 2. Full Live Silicon Verification (`exp-12-60`, Zero 200MP Hacks)
- `runtime-control.sh apply exp-12-60`: `ok: true`, `ready: true`, `recoveryPending: false`, zero `sm8850` or `*200mp*` mounts.
- `cam2_matrix_probe --list`: **zero `16320` (200MP) entries** across all Camera2 IDs.
- All physical lenses verified `OK_FULL err=0`:
  - **Cam 9 (OV50X LOFIC 14+12 60fps)**: `OK_FULL frames=21 meas_fps=60.0 bytes=25165824 quad=256/256/256/256 err=0`
  - **Cam 0 (Wide 50MP `8192×6144`)**: `OK_FULL frames=11 meas_fps=30.0 bytes=100663296 quad=256/256/256/256 err=0`
  - **Cam 3 (Ultra 50MP `8192×6144`)**: `OK_FULL frames=5 meas_fps=12.0 bytes=100663296 quad=256/256/256/256 err=0`
  - **Cam 1 (Front 50MP `8192×6144`)**: `OK_FULL frames=4 meas_fps=11.5 bytes=100663296 quad=256/256/256/256 err=0`
  - **Cam 4 (Tele 50MP `8160×6144`)**: `OK_FULL frames=11 meas_fps=21.5 bytes=100270080 quad=256/256/256/256 err=0`
  - **Cam 4 (Tele 8K `7680×4320`)**: `OK_FULL frames=11 meas_fps=30.1 bytes=66355200 quad=256/256/256/256 err=0`
  - **Cam 4 (Tele Open-Gate `4080×3072`)**: `OK_FULL frames=21 meas_fps=30.1 bytes=25067520 quad=256/256/256/256 err=0`

- **Stock Camera 6.7 (`6.7.000280.0`) Freeze Root Cause & Universal Fix (`Camera9FilterHook.java`)**:
  - Original `CurrentCameraEnumerationHook` in `X17-Control.apk` gated Camera 9 filtering behind 5 hardcoded APK SHA-256 hashes, skipping Stock Camera `6.7.000280.0` (`4637b77d...`). Without filtering, `com.android.camera` received 10 IDs (`[0..9]`), failed `cameraIdList.length == usableCameraIdNum (9)` (`Some camera id may be lost, try again later! All available camera ids: []`), and froze.
  - Added version-independent `com.x17uleica.control.Camera9FilterHook` (registered in `assets/xposed_init`, zero APK SHA-256 gate, zero obfuscated MiuiCamera classes) hooking standard Android framework `CameraManager.getCameraIdList()` & `getCameraIdListNoLazy()` exclusively inside `com.android.camera` to hide virtual `"9"` whenever `ids.length > 9`.
  - **Live Verified (`exp-12-60` active)**: Stock Camera `6.7.000280.0` cold-launched in **`372 ms`** (`onOpened: cid = 5`, `first_frame_arrived`, `dismiss_blur_cover`, 109 smooth preview frames).

### 3. Round 9 归档快照
- **Archive**: `x17u-camunlock-v1.0.zip`
- **Size**: `25,732,621` bytes
- **SHA-256**: `749185da19c4f4e4ef9279d25f497f85f0a43861c4078095310a04bfdf3b3535`

---

## Round 10

原厂相机全焦段/徕卡一瞬零卡死零 SMMU 页表故障 + `2亿` 模式退化 50MP 终极破案 + 同进程全量闭环验证（2026-12-10）。

### 1. 坑点 10A：原厂相机 6.7 切焦段花屏、`徕卡一瞬` 卡死与内核 SMMU Page Fault 根治
- **现象与复现**：
  - Round 9 解决原厂相机 `6.7.000280.0` 冷启动闪退后，继续在原厂相机内切换变焦（`0.6x / 1x / 2x / 3.2x / 4.3x / 8.6x`）尤其是切入 `徕卡一瞬` 模式时，取景器立刻卡死/花屏并触发 `vendor.camera-provider` 崩溃与内核 SMMU Page Fault。
- **逆向排查与双层根因**：
  1. **传感器 `.bin` `+0x130` 能力对被改写污染了原厂相机的模式匹配**：此前为暴露高像素/高帧率而把部分模式的 `capability` 改写为 `NORMAL [0]`，导致原厂相机（尤其 `徕卡一瞬` 等小米私有 `OpMode`）误匹配到本不该被选中的第三方解锁模式，产生输出尺寸与后端缓冲不匹配及 SMMU 越界读。
  2. **`com.qti.chi.override.so` 与早加载孪生库 `libchifeature2.so` 状态不同步 + `.bss [0x7c2878] bit 2` 跨会话污染**：小米 HyperOS 4 同时加载了 `/odm/lib64/libchifeature2.so` 与 `/odm/lib64/hw/com.qti.chi.override.so`，二者包含同一套 `ChxSensorModeSelect` 代码；且自定义 CHI 代码洞未按原厂/第三方会话位（`.bss` 标志 `[0x7c2878] bit 2`）做隔离门控。
- **根治方案（`tools/apply_phase2_batch1.py`）**：
  1. **全部 13 个传感器 `.bin` `+0x130` 能力对 100% 恢复原厂 OS4**：
     - `semco-wide-i`（10 个 `.bin`，43 组模式能力对全部原厂 OS4，其中 6 个标准 Wide 档位直接从原厂 `2,179,662 B` 容器重建并仅拷贝 Mode 5 与 `sym 5625/5660`，4 个 DAG `.bin` 恢复全部 43 组能力对与原厂 Mode 23）；
     - `semco-tele-i`（`1,202,878 B`，37 组能力对全部原厂 OS4，仅保留 `M24` 2 字节 DT 修复 `0xbf569=0x2d, 0xbf57e=0x0e`）；
     - `ofilm-ultra-i`（`1,126,117 B`，与原厂 OS4 逐字节一致，19 组能力对全部原厂）；
     - `sunny-front-i`（8 组能力对全部原厂 OS4）；
     - 第三方高像素/高帧率静态流枚举全部改由 `camera.qcom.core.highres_hfr.so` 的无侵入代码洞（`0x54d464` / `0x54dcd4` / `0x54dd84`）基于原厂能力对精确匹配暴露，彻底不再篡改任何传感器 `.bin` 的模式能力标签。
  2. **双孪生库同步加装 `.bss [0x7c2878] bit 2` 门控**：
     - `com.qti.chi.override.isz.so` 与 `libchifeature2.isz.so` 施以完全相同的补丁并同步加入全部非 stock `.plan`；
     - 在 `0x59217c` 跳至 `0x591ff4` 释放的日志区写入 23 条指令的 bit-2 门控 XCFA 代码洞（`0x592180..0x5921dc`），并在 `0x5fcaa8..0x5fcc3c`（101/114 条指令）集成 bit-2 门控组合模式选择代码洞：原厂会话置位 `bit 2` 时 100% 走原生路径，第三方 Camera2 请求才启用我们的高分/高帧匹配规则。
- **验证结果**：`徕卡一瞬` 准确锁定原厂 `res index: 1 (4096×3072)`，实拍 `23,121,125 B` JPEG（`4096×3072`），全焦段 `0.6x~8.6x` 切换流畅，0 冻结、0 SMMU Page Fault。

### 2. 坑点 10B：原厂相机 `2亿` 模式静默退化为 5000 万像素（`PixelModule` 误选 `cid=2` 而非 `cid=4`）的完整破案思维链
- **现象与复现**：
  - 修复 `徕卡一瞬` 后实测原厂相机 `2亿` 模式（`PixelModule`, `mid=175`），发现拍出的照片变成 5000 万像素；抓 `logcat` 证实 `PixelModule` 启动时调用了 `openCamera: cid: 5 -> 2`（主摄 `OV50X 8192×6144`）而非 `cid: 5 -> 4`（长焦 `S5KHPE 16320×12288`）。
- **四步渐进式 A/B 排除与终极定位（核心思维链）**：
  1. **第一轮（Core `w28 <= 8192` 门控隔离）**：
     - 怀疑 `camera.qcom.core.highres_hfr.so` 的 `maxW/maxH (0x54d51c)` 和 `active-array (0x54d58c)` 绕过误放行了 `16320×12288`。通过将 `0x54d53c/0x54d548` 重定向至 `0x54dd64` 释放 `0x54d9c0..0x54da38`（30 槽日志区），写入 6 条指令的 `cmp w28, #0x2000 (8192)` 门控洞（`0x54d9c0..0x54d9d8`），使 `> 8192` 100% 走原厂逻辑。
     - 实机验证：仅挂载 `Core + CHI + libchifeature2`（不挂载自定义 `camxoverridesettings.txt`）时，原厂相机 `2亿` 立刻恢复 `openCamera: cid: 5 -> 4`！说明**元凶在 `camxoverridesettings.txt` 中，而非 CHI/Core 选模逻辑**。
  2. **第二轮（单变量锁定 `exposeXiaomiFullSizeForQCFA=1`，暴露“鱼与熊掌”矛盾）**：
     - 逐项二分 `camxoverridesettings.txt` 后单变量证实：**仅去掉 `exposeXiaomiFullSizeForQCFA=1`**，原厂相机 `2亿` 立刻拍出 `47,793,520 B` 原生 `16320×12288` JPEG，`徕卡一瞬` 同步正常；
     - **但副作用致命**：去掉 `exposeXiaomiFullSizeForQCFA=1` 后，第三方 Camera2 全部 `> 4096` 模式（`Cam 2 50MP/8K/5.9K`、`Cam 4 50MP`）全部失败（`FAIL_SESSION code=-10000` 或 `MCTFE0_cam3 SIGABRT`），因为高通 CamX 不再向 AOSP 静态元数据写入 `d0014..d0017` (`MaximumResolution`) 能力表。
  3. **第三轮（反汇编 `StaticSettings+0x8e8` + 逐组排除 + 全量 `dumpsys media.camera` Diff）**：
     - 在 `com.qti.settings.sm8850.so`（`0x2eb24`, hash `0xD43204D2`）确认 `exposeXiaomiFullSizeForQCFA` 对应 `StaticSettings` 偏移 `+0x8e8`。
     - 逐组构建实验 `core_*.so` 进行实机 A/B 排除：先后排除了 `0x56bbd0/0x56be70`、Group 2（`1c0003..5` HEIC / `210003..5` JPEGR MaxRes）、Group 1A（`8000e/f`, `c000c/d`）、Group 1B（`d0014..17`, `f000b..e`, `e001f` — 同时反向证明 `d0014..17` 是第三方 50MP 必需前提）、`0x56c490`，以及仅 NOP `0x568ee0`（仅恢复了前置 `vendor_qti/1` 的 `82200002`，后置仍全缺失）。
     - 随后对 `QCFA=0` 与 `QCFA=1` 两次启动的 `dumpsys media.camera` 做逐摄像头、逐 Tag 全量比对，真相瞬间浮出水面：
       * 当 `exposeXiaomiFullSizeForQCFA=1` 时，`vendor_qti/0, 2, 3, 4, 5, 6`（全部后置镜头）的 **`org.codeaurora.qcamera3.quadra_cfa.availableStreamConfigurations (82200002)`** 从 `int32[408..456]` 直接变成 **`<ABSENT>`**；
       * 同时 `vendor_qti/4`（长焦 `S5KHPE`）的 **`xiaomi.scaler.availableStreamConfigurations (81ba0000)`** 中 `[33/34/35 16320 12288 0/1]` 条目被删空（`int32[2908] -> int32[2848]`）！
       * 原因：`com.android.camera` 的 `PixelModule` 并非查询 AOSP `d0014`，而是直接检查 `81ba0000` / `82200002` 是否存在 `16320×12288`；一旦这两张表被清空，原厂相机判定长焦不支持 2 亿像素，于是静默退回到主摄 `cid=2`（50MP）！
  4. **第四轮（定位后置循环 `0x5690a8` + 双 NOP 8 字节根治）**：
     - 反汇编 `camera.qcom.core.so` 的 `quadra_cfa` 与 `xiaomi.scaler` 填充循环，发现前置（`[x2, #0x20]` 为 `1/3`）走 **`0x568edc..0x568ee0`（`ldr w3, [x17, #0x8e8]; cbnz w3, #0x568ebc`）**，而后置（`0/2`）走 **`0x569098..0x5690a8`（`ldr w1, [x5, #0x8e8]; cmp w1, #0; csinc w10, w27, wzr, ne; tbz w10, #0, #0x56906c`）** —— 这也是此前单改 `0x568ee0` 仅恢复前摄而漏掉后摄的精确原因！
     - **最终手术**：在 `camera.qcom.core.highres_hfr.so`（终版 SHA-256 `413e9dd3f523de6f44921c2cd6234a68624dea90d0f135ff635a3aee0fc0a55f`）中将 **`0x568ee0` (`e3feff35`) 与 `0x5690a8` (`2afe0736`) 同时改为 `NOP` (`1f2003d5`)**，并在 `camxoverridesettings_raw55_bw{4,5,6}.txt` 恢复 `exposeXiaomiFullSizeForQCFA=1`。
     - 效果：高通 CamX **同时保留** AOSP `d0014..17`（供第三方 Camera2 50MP/8K）与小米 `82200002` + `81ba0000`（含 `[33/34/35 16320 12288]`，供原厂相机 `2亿` `cid=4`）！

### 3. Round 10 单进程全量真机终验（同一 `vendor.camera-provider` PID=27479）
- **基线与健康指标**：
  - 模块状态：`exp-12-60` 通过终版 `x17u-camunlock-v1.0.zip`（`ksud module install` + `runtime-control.sh force-apply exp-12-60`）干净部署；
  - Provider 存活：`PID_BEFORE=27479` → `PID_MID1=27479` → `PID_MID2=27479` → `PID_FINAL=27479`（**全程同一进程，0 重启**）；
  - 崩溃与内核健康：`TB_BEFORE=64` → `TB_FINAL=64`（**0 新增 Tombstone**），`dmesg` **0 SMMU Page Fault**；
  - 手机防日志膨胀实检：`offlinelog=7.5 KB`、`aftersalelog=7.5 KB`、`IPEDumps=86 KB`、`cleanup-logs.sh status` 合计 `498 KB`（`preflightCount=0`）、`persist.vendor.camera.*Log*Mask` 全 `0`、临时 `vendor.debug.camera.chiLogVerboseMask` 清零。
- **原厂相机全流程实测（`PID=27479`）**：
  - `0.6x → 2.0x → 3.2x → 4.3x → 8.6x → 1.0x` 变焦轮巡：流畅无花屏无卡死；
  - `2亿` 模式（`PixelModule`, `mid=175`, `cid=4`）：实拍 `IMG_20261210_202317.jpg`，字节数 **`47,604,124 B`**，拉取校验 JPEG SOF 分辨率 **`16320×12288`**；
  - `徕卡一瞬` 模式：实拍 `IMG_20261210_202339.jpg`，字节数 **`23,121,125 B`**，拉取校验 JPEG SOF 分辨率 **`4096×3072`**。
- **同进程第三方 Camera2 全矩阵实测（`PID=27479`，共 25 项：23 项 `OK_FULL err=0`，2 项非目标边界 `FAIL_SESSION(-10000)` 如实单列）**：
  - `Cam 9`（OV50X 14+12 LOFIC 融合，`fmt=32`）：`4096×3072@60` → **`OK_FULL 54.6 fps`**（`25,165,824 B`）；`4096×3072@30` → **`OK_FULL 30.0 fps`**；
  - `Cam 0`（逻辑主摄）：`4096×3072@60` → **`OK_FULL 59.0 fps`**；`4096×2304@120` → **`OK_FULL 108.7 fps`**（注：逻辑双摄 `Cam 0` 的 `maxRes=1` 50MP 未在静态表暴露，物理 50MP 走 `Cam 2`）；
  - `Cam 1`（前置 `OV50M`）：`4096×2304@60` → **`OK_FULL 60.1 fps`**；`1920×1080@120` → **`OK_FULL 120.2 fps`**；`8192×6144@11 maxRes=1` → **`OK_FULL 11.0 fps`**（`62,914,560 B`）；
  - `Cam 2`（物理主摄 `OV50X`）：`4096×3072@60` → **`OK_FULL 60.1 fps`**；`4096×2304@120` → **`OK_FULL 120.2 fps`**；`8192×6144 maxRes=1` → **`OK_FULL 30.0 fps`**（`62,914,560 B`）；`8192×4608 maxRes=1` → **`OK_FULL 30.0 fps`**；`7680×4320 maxRes=1` → **`OK_FULL 30.0 fps`**；`5888×4416 maxRes=1` → **`OK_FULL 30.0 fps`**；
  - `Cam 3`（超广角 `S5KJN5`）：`4096×2560@60` → **`OK_FULL 60.1 fps`**；`1920×1080@240` → **`OK_FULL 228.3 fps`**；`8192×6144@12 maxRes=1` → **`OK_FULL 12.0 fps`**（`62,914,560 B`）；
  - `Cam 4`（长焦 `S5KHPE`）：`4080×3072@60` → **`OK_FULL 60.1 fps`**；`4080×2304@120` → **`OK_FULL 111.0 fps`**；`8160×6144 maxRes=1` → **`OK_FULL 24.0 fps`**（`62,914,560 B`）；`5440×4096 maxRes=1` → **`OK_FULL 24.1 fps`**；`8160×4608 maxRes=1` → **`OK_FULL 24.1 fps`**；`7680×4320 maxRes=1` → **`OK_FULL 30.1 fps`**；
  - `Cam 5`（主摄 ISZ）：`4096×3072@60` → **`OK_FULL 59.2 fps`**（注：`Cam 6` 在 `4096×3072@60` 报 `FAIL_SESSION code=-10000`，长焦 ISZ 建议走 `Cam 4` 对应焦段模式）。

### 4. Final Verified Release Identity (Round 10 定版)
- **Archive**: `x17u-camunlock-v1.0.zip`
- **Size**: `29,310,420` bytes
- **SHA-256**: `f6d11f8341ece6184e42f1ae481f6e123f4bd60e7b4873e54350549b85629baa`
- **`camera.qcom.core.highres_hfr.so` SHA-256**: `413e9dd3f523de6f44921c2cd6234a68624dea90d0f135ff635a3aee0fc0a55f`


---

## Round 11

晴天户外全 ISO (50–800) HDR 曲线实拍重调、ISO 50–800 硬件限幅、`+15 EV` 极限暗部整数共振排雷与 32-bit 浮点纯无损线性 DNG 悬浮窗直出（2026-12-11）。

### 1. 晴天实拍 ISO 50 HDR 高光发灰发平破案（`v84` 同源公式拆解）
- **现象**：晴天户外实拍同参数 HDR (`ISO 55, 1/160s`) vs 纯线性 (`ISO 80, 1/160s`)，HDR 室内暗部正常但玻璃门外整片日光建筑/树/地面发灰发平。
- **反汇编对比 `v84` 与像素分析**：
  - 核实原版 `v84` 在 ISO 50 与我方初版公式完全一致：`signal_ref = 1.0× white_dcg (15359)`、`knee = 0.50× white_dcg (7680)`。
  - 底部以 `4.20 codes/ADU` 过度采样 `0.92 ADU` 读出噪声，将 `+4.7 EV (13.14×)` 日光高光强塞进上半段（`1× DCG` 斜率仅 `0.172`，`2× DCG` 仅 `0.065`，反差砍掉 93.5%），叠加 MotionCam/Lightroom 按线性 DNG 元数据施加的二次 Filmic/sRGB 滚降导致户外起雾。
- **ISO 50 修复与实机确认**：将 ISO 50 `signal_ref` 提升至 **`3.00× white_dcg`**、`knee_ratio = 0.62`（`0..1.86× DCG` 全段 1:1 纯线性不压，`2× DCG` 斜率提升至 `0.693`，暗部步长 `0.714 ADU/code` 仍保持近似 0.00-bit 暗部损失），实机户外拍摄确认 ISO 50 通透自然。

### 2. ISO 800 实拍砖墙漂白与全 ISO (50–800) 真 HDR 统一拟合
- **现象**：ISO 797 (`1/1404s`) 同参数对比中，若高 ISO 沿用 `ref ≈ 3.71× DCG`、`knee_ratio = 0.68`、`dr_eff = 38×`，比纯线性亮 `+3.8 EV`，导致 `13.5×..20× DCG` 的阳光砖墙被压死在 94%~97% 漂白区；反之若把高 ISO 白点直接按读出噪声拉到 `31.5× DCG`，暗部又会退化得几乎与纯线性无异。
- **终版全 ISO 真 HDR 公式（`linear16.h` + `linear16.comp` + `capture.cpp`）**：
  - `g = clamp(dr_raw / 13.136, 1.0, 16.0)`，`u = clamp(log2(g) / 4.0, 0.0, 1.0)`；
  - `ref_mult = min(3.0 * pow(g, 0.30), dr_raw)`（ISO 50 `3.00×` → ISO 100 `3.69×` → ISO 200 `4.55×` → ISO 400 `5.60×` → ISO 800 `6.89× DCG`，高 ISO 暗部比纯线性保持 **`+2.3 ~ +2.9 EV`** 提亮，暗部损失 `<=0.02` 档）；
  - `knee_ratio = 0.62 - 0.22 * u`（`0.62 -> 0.40`，线性区覆盖 `0..1.86× ~ 2.76× DCG`）；
  - 取消 `38×` 人为截断，吃满全量 `full_eff = dr_raw * white_dcg`（ISO 800 完整保留 **`210.2× DCG`** 高光余量，阳光砖墙回落至 `74%`，同时归一化肩部宽度在全 ISO 稳定保持 `~6800` 码）；
  - **`reserved[1]` 升级为码值空间打包 (`knee_codes | (width_codes << 16)`)**：彻底消除高 ISO 下 `uint16` 溢出风险，Shader 保持扁平内联（零 `OpFunctionCall`、零 `OpBitFieldUExtract`），预览解码器同步反算。
- **ISO 硬件上限限幅**：在 `provider.cpp` 覆写 `ACAMERA_SENSOR_INFO_SENSITIVITY_RANGE = [50, 800]`、`ACAMERA_SENSOR_MAX_ANALOG_SENSITIVITY = 800`（保留 1/3 档 UI 800 刻度，硬件自然落在 797），在 `capture.cpp` 对外发请求超过 800 自动限幅。

### 3. `+15 EV` 极限欠曝实测揭露纯线性 `step=1.85` 整数共振坑
- **实测发现**：对 `ISO 50, 1/5000s` 极暗帧拉 `+15 EV` 对比发现，纯线性 (`step=1.85`) 三个纯黑角无偏噪底比 HDR (`step=0.714`) 高出 **`0.67 ~ 0.72` 档**（远超连续高斯模型预估的 `0.12` 档）。
- **直方图定位根因**：OV50X ISO 50 原生整数暗部噪底仅 `0.92 ADU`，当 `step=1.85` 时 `1/1.85 = 0.5405 > 0.5`，占全画面 45% 的 `±1 ADU` 暗部整数噪点全部进位映射为 `±1` 码（还原为 `±1.85 ADU`，强行放大 85%）。
- **修复**：`make_linear16_push` 调整为 `step_cap = min(0.55 + 0.95 * g, 12.0)`（ISO 50 精确 `1.500`），避开 `1.85` 共振雷区，暗部损失砍半至 `<=0.25` 档并保留 `+2.66 EV`（`6.30× DCG`）线性高光。

### 4. 新增 32-bit IEEE 浮点纯无损线性 DNG 悬浮窗一键直出（实机验证可用）
- **底层写入器 (`float32_dng.h` + `capture.cpp`)**：监听 `/data/vendor/camera/x17-camera9/floatdng/trigger` 单次触发标记（立即 `unlink` 防连拍塞爆存储），在独立后台线程把原始 `14-bit DCG + 10/12/14-bit LOFIC` 融合成标准 Adobe DNG 1.4 32-bit IEEE 浮点无压缩线性 RAW（`SampleFormat=3, BitsPerSample=32, BlackLevel=0, WhiteLevel=1, BaselineExposure=+log2(full_raw/white_dcg)`，内置实测小米 17 Ultra OV50X `ColorMatrix1`/`ForwardMatrix1` 与实时白平衡/EXIF），实现 **暗部 0.000 损失 + 100% 全量 LOFIC 高光不裁切**。
- **悬浮窗一键抓拍与安全传输 (`x17floatd.cpp` + `float-dng.sh` + `OverlayService.java` + `ControlView.java`)**：
  - 新增 `payload/x17floatd`（校验 `SO_PEERCRED` 仅放行 `X17-Control` UID，随 `control-service.sh` 启停），收到 `SNAP` 后调用 `float-dng.sh snap` 并立刻搬运至 `/sdcard/DCIM/X17-FloatDNG/` + 刷新 MediaStore（`/data` 零残留）；
  - `X17-Control.apk` 悬浮窗扩至 `204×260dp`（苹果 26dp 圆角、零滚动无裁切），新增 **`◉ 32-bit 无损抓拍`** 按钮与完成状态反馈，保留全部 34 个 Xposed Hook 类并通过 `apksigner verify`。
- **主机全量测试与打包**：WSL Vulkan lavapipe 逐像素验证通过 `14+10 / 14+12 / 14+14` 的线性 (`1.50`) + HDR (ISO 50..800) + Float32 DNG 格式/位深校验；所有修改后的脚本通过纯 LF 与 `sh -n` 检查。

### 5. 诚实披露未完成项与已知限制（同步写入 `TODO_ROADMAP.md`）
- 视频流整体仍与原厂一致（未实现高像素/高帧率 DCG 或 LOFIC 视频流）；
- 片门全开 60fps (`4096×3072 @ 60fps`) 虽有选项，但实机打开会卡死（稳态请用 30fps）；
- 低分辨率高帧率（`1080p/720p 240/480fps`）、`50MP/8K` GPU 实时超采样 `12.5MP/4K` 全彩视频流、传感器超频、免 Root 私有会话与第三方双 IFE 2 亿像素均已归档至 `TODO_ROADMAP.md` 供社区接力。

### 6. Round 11 / v1.2.0 归档快照
- **Archive**: `x17u-camunlock-v1.2.zip` (`x17u-camunlock-v1.0.zip`)
- **Size**: `29,877,918` bytes
- **SHA-256**: `2104e705479d8b206b7bd7aaa17d9f303fea086523bc5071a092af63746f2db1`
