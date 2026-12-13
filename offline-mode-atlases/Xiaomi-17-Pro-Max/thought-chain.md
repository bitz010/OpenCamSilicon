# Xiaomi 17 Pro Max (`popsicle` · SM8850) 离线逆向思维链 / Thought Chain

> **Verification Status**: `offline_only`（基于国行官方全量 OTA `OS4.0.10.0.XPBCNXM`，376/376 原厂文件 SHA-256 冻结校验，零实机总线写入）

---

## 1. 现象与基线（Phenomenon & Baseline）

此前仅基于用户上传的 `dcg-popsicle-stock.zip` 完成了主摄 `STX9500U`（39 档 `M00–M38`）初版分析，缺少潜望长焦、超广角、前摄三颗副摄的 `sensormodule` / `sensor.so` 与全套 `tuned.bin`、`camera.qcom.core.so`，且旧版图谱与 18 系列 14 列规范不统一。  
本次通过拉取小米 17 Pro Max 完整国行官方 OTA `OS4.0.10.0.XPBCNXM`，校验 `pre-device=popsicle`、三个分区摘要与 DTBO 的 SM8850 平台标识后，一次性补齐全部 4 镜头 6 模组原件并按统一中英双语 `v2_unified` 标准完成全量离线逆向。

---

## 2. 锚点与推理（Anchors & Deduction）

1. **模组身份与全链配对**：对照 `cameradfx_config.json` 与 `sensormodule` 头结构，严格按相同 `driver` 名称将 6 套 `sensormodule`、6 份 `sensor.so` 与对应 `tuned.bin` 绑定：
   - 主摄 `wide_a / wide_b`：`STX9500U`（`0xB77D @ 0x3107`，欧菲光 / SEMCO，各 39 档）；
   - 潜望长焦 `tele_a / tele_b`：**三星 `S5KGN8`**（`0x08E8 @ 0x0000`，欧菲光 / SEMCO，各 17 档，7 位 I²C `0x2D`）；
   - 超广 `ultra_a` & 前摄 `front_a`：`OV50M`（`0x504D @ 0x300B`，分别 12 档与 8 档，7 位 I²C `0x36 / 0x10`）。
2. **双解码器静态核验**：按 CamX v6 实际 `selector`（6 套模组均为 `v0`）、472 B 模式记录、89 B 流描述符与 60 B 写记录解析，并以第二套独立解码器逐条核对全部 **96,136 条**有序静态写记录与全部 6 份 BIN CRC64，确认零偏移误读。
3. **ARM64 回调串联回放与 HAL ISO 标尺**：
   - 执行 `GetSensorLibraryAPIs` 读取 `+0x10 (CalculateExposure)` 与 `+0x18 (FillExposureSettings)`，在原始 ELF 加载段上完成 **9,084 组**请求串联回放（累计 120,936 条稳定 I²C 写列）。
   - 在 `camera.qcom.core.so` 定位 `ISO100Gain` 加载器（`0x70FC30`，读 `+0x44` 写 `+0x40`，通过替换为 `10.375` 的内存对照实验命中同一路径）与换算指令链 `0x12F5660 FDIV → 0x12F566C FMUL → 0x12F5670 FCVTAS`，配合全部 6 份 `tuned.bin`（`ISO100Gain = 2.0`）证实四镜头全系 `1× = ISO 50`（含 422 次逐档换算）。

---

## 3. 排除路径与踩坑记录（Ruled-Out Paths & Pitfalls）

1. **排除“主摄 `M29` 从 ISO 50 起步”的误判**：`M29`（4096×2560 60fps ISZ DCG）在 `1×` 请求下实写底限钳在 `0x0140`（`2.5×`），模拟等效主路起点为 **`ISO 125`**（满血 16× 截止于 `ISO 199`），不可按名义请求值写成 ISO 50。
2. **排除“把主摄 `M06/M07/M20/M21` 或 `M38` 混作双流 LOFIC”**：`M06/M20` 与 `M07/M21` 为双 RAW10 LBMF 双曝光（含独立短快门 `0x3E04`），`M38` 仅单路 RAW12（写 `0x3E12/13` 与孤立 `0x3E83` 低字节）；真双流 LOFIC 仅 `M04/M12/M18/M27`，且 `M04` 满血 16× 上限为 `ISO 300`，而 `M12/M18/M27` 为 `ISO 797`。
3. **排除“长焦 `S5KGN8` 双供完全一致可合并”与“`0x0704/0x0702` 是 DG”**：欧菲光与 SEMCO 全 17 档虽写数相同但存在 **190 处写值差异**（首个差异 `0x4B4A / 0x4B56 / 0x4B46`），因此长图严格分表保留；同时确认 `0x0704/0x0702` 为移位寄存器，`Calculate` 的 DG 回报并未变成 `0x020E` 写入；`M07` RAW12 在 `0x45C4` 单独分支但 Fill 仅单写 AG（最高 `16×`），未见独立 DSG 标志，故诚实标为候选。
4. **排除“OV50M `M03` 可达精确 16:1 DCG”**：`0x3548`（L `1–6.375×`）与 `0x3508`（H `2.5–15.9375×`）最高实码比为 `4080 / 256 = 15.9375:1`，不存在精确 `16:1` 有效工作段。

---

## 4. 硬件墙与驱动边界（Hardware Walls & Driver Limits）

- **主摄 `STX9500U` 三段 DCG16 模拟天花板**：`M03/11/12/17/18/27` 顶码 `0x7F80 (255×)` → 满血 16× ≤ `ISO 797`；`M04/M26` 顶码 `0x3000 (96×)` → ≤ `ISO 300`；`M14/M29` 顶码 `0x1FE0 (63.75×)` → ≤ `ISO 199`。LOFIC 通路码域 `0x00B3–0x07F8`（`1.3984375–15.9375×` = `ISO 70–797`），受 `sensorLoficRatio`（`+0x7C`）与 `hdrDeclineRatio`（`+0x98`）动态调节。
- **ELF `.text → .plt` 原位补丁空间边界**：`wide_a/b` 为 `8 B`、`tele_a` 为 **`0 B`**、`tele_b` 为 `8 B`、`ultra_a/front_a` 为 `12 B`；潜望长焦欧菲光版无原位代码空洞，后续实机修改需考虑扩段或复用空闲分支。
- **行频与读出物理口径**：严格按 `fline = FLL × FPS`、`T_read = H / fline` 计算（禁止用 `OPClk / LLP` 替代）；主摄 `M27` 60fps LOFIC 读出仅 `5.082 ms`，长焦 `M14/M15/M16` 支持 4K120 / 1080p240 / 720p480。

---

## 5. 最小验证闭环（Minimal Verification Loop）

1. **原件完整性闭环**：376/376 提取文件全量 SHA-256 核对、6 份 `sensormodule` CRC64 通过，临时分区映像全部清理。
2. **数据与交互闭环**：双语 HTML（132 行）完成全部中英单元格逐格核验、264 次 Fill I²C 抽屉对账、0 死链、0 外部网络请求、390px 移动端与 `?lang=en` 实测通过。
3. **双语超清图渲染闭环**：中文长图（`2160 × 15370 px`，93 行）与英文长图（`2160 × 15495 px`，93 行）各自经两轮独立 Headless Chrome 进程渲染像素 SHA-256 100% 相同（`exactSecondRender: true`），全计 55,162 字形零裁切、零溢出、零重叠（`hits: []`），完整证据归档于 [verification.json](verification.json)。
