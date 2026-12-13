# Haotian 进度 / Progress

## 2026-12-13 · OVX9100 复核 / Classification audit

- 双供各 32 档：M04/11/16/22 改为 DXG 分离双流（2×RAW10，次路 E1 ISO 50–3188）；仅 M20 为片上合成 DCG14。M19 为普通 RAW14，M05/12/17/23 与 M06/13 分属 Stagger2 和 Quad + DOL2。Only M20 combines on-chip; the four Split DXG modes output two separate RAW10 streams.
- 同画幅 M16/M20 核对 445/451 相同写入、六处差异与 OP Clock；对照两家 ELF、AISP、HAL 与五颗豪威的增益通道。静态、回调和像素证据分列在分析报告及排查记录中。The audit separates mode tables, driver writes and pixel evidence.

## 已完成（离线）/ Completed offline

- 核对官方 OTA 分区证据与 826 项冻结清单，按 DTBO 和 DFX 对应四个镜头位置、六个物理模组。 Verified the frozen manifest and mapped six physical modules to four board slots.
- 解析 v5 模组容器，核对 selector、模式、流与有序静态写表。 Decoded and cross-checked v5 selectors, modes, streams and static writes.
- 原厂 ARM64 回调串联回放，记录模拟增益、片上 DG 和写码。ISO 标尺经场景树和跨版本差分对齐，haotian 的取值与换算指令已回放。 Replayed the native ARM64 callbacks, aligned the scene calibration across loader revisions, and ran the target getter and conversion instructions.
- 前摄从原厂 BIN 解出 Group Hold，270 组回放均按序写入 On、Off、Launch。主摄两套模组的 M20 均复现 R16/Q10 5908 下 23× 首次封顶。 All 270 front-camera runs write the BIN-defined group hold sequence. Both wide modules hit the M20 R16 cap at 23× with Q10 5908.
- IMX858 双供保留驱动状态连续切换 M05/M11/M17，复现 Capture `0x0100` 和匹配请求窗口的非 Capture `0x0F00`。 The continuous IMX858 sequence verifies Capture and window-gated non-Capture digital gain on both variants.
- 从同版 OTA 单独补提并核对 7 个 ODM ELF，绑定 `camera.qcom.so@0x568260` 到 `libcamxcoreutils.so@0x413B10`。回放证实 45 条独立记录将 `+0x28` 写入对象 `+0x78`，覆盖 53 个目录条目，6 个默认 getter 均读回 `2.0`。 Same-build ARM64 replay verified 45 field writes across 53 directory entries and six native default getters.
- 留存 12 个官方 OTA 压缩操作块，逐块对齐 payload 清单 SHA-256，按 EROFS 区段重建并逐字节核对 7 个 ODM ELF。 Retained 12 official OTA operation blocks, checked their manifest hashes, and rebuilt seven byte-identical ODM ELFs through EROFS.
- 双语图谱的逐格、抽屉、PNG 边框像素与离线验收记录见 `verification.json`。 The browser and PNG results are recorded in `verification.json`.

- Astra 终审整改覆盖双语读表与溯源结构、首工况 CIT 写码、寄存器搜索、语言和 URL 同步，以及 1440px / 390px 矩阵实测。 The audit revision adds bilingual reading and provenance sections, first-case CIT codes, register search, language and URL synchronization, and matrix checks at both viewport widths.

## 未开始 / Not started on device

- M04/11/16/22 在 `0x3823=06` 下，固定照明、主 CIT、双路增益，只扫 `0x3540–42`，采集两路原始像素判断是否硬件强制同快门。Vary E1 CIT alone and measure both RAW streams to test for a hardware shutter lock.

- 真机识别装配供应商、Camera2 物理 ID 和 HAL 实际选模。 Identify the installed variants and mode selection on-device.
- 追踪 HAL 实际传给 M20 的 Calculate 输出 ABI `+0x80` 补偿值，以及 IMX858 的请求窗口和 Capture 标志。 Bind the production HAL values for M20 compensation and the IMX858 request-window controls.
- 用 RAW 帧与总线采样测同一档的时序、有效码级和增益响应。 Capture RAW and bus traces for measured timing, effective levels and gain response.
- 逐档测持续吞吐、掉帧、RAW / 视频路径和温控，并用曝光阶梯求 DCG、SHDR 或 LBMF 的动态范围。 Measure sustained capture, frame delivery, thermal behaviour and HDR response on-device.
