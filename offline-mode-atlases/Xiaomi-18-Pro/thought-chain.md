# Xiaomi 18 Pro (`hongkong`) — 离线逆向思维链与排坑日志

## 1. 现象与基线诊断（Phenomenon & Baseline）
- 目标固件为国行 `OS4.0.36.0.XFRCNXM`（SM8950），共包含 4 颗镜头、7 份 `sensormodule` BIN、6 份 `sensor.so` 与 6 份 `com.qti.tuned.hongkong_*.bin`，合计 9 张 `sensorVersion` 表、174 档模式。
- 早期粗解码脚本曾将主摄双路流模式标记为 `loficSoftwarePath=true`，容易让人误以为小米 18 Pro 也具备硬件 LOFIC，因此必须从原厂二进制与 ARM64 回调出发重新独立复核。

## 2. 逆向锚点与推理过程（Reverse-Engineering Anchors & Deduction）
- **主摄芯片与 LOFIC 边界锚点**：从 `wide_a/b` 的 BIN 和 ELF 验证两套主摄 ChipID 均为 `0xBF89`（CS590XS），模式枚举中**不存在 `DCGCOMBINELOFIC`**；`M05` 为 `DCGCOMBINEVERYSHORT`，`M08` 为其 ISZ 变体。串联回放 `CalculateExposure → FillExposureSettings` 实测 `0x3E12/13` 写入下限为 `0x0080 (1×)`（而非 18 Pro Max `0xBFA1` 的 `1.17f / 0x0095`），彻底证实小米 18 Pro **没有硬件 LOFIC**。
- **第 7 份模组锚点**：比对 7 份 BIN 与 6 份 ELF 的绑定关系，查明多出的第 7 份是 `front_temp`，复用 `front_a` 的驱动 `.so` 与 `tuned.bin`，但绑定了独立 EEPROM 名。
- **原厂 ISO 与长焦寄存器锚点**：从 6 份 `tuned.bin` 抽取 `ISO100Gain` 并核对 `camera.qcom.core.so`，证实主/超广/前摄为 `1× = ISO 50`（`ISO100Gain=2.0`），HP5 潜望长焦为 `1× = ISO 20`（`ISO100Gain=5.0`）；反汇编并回放 HP5 驱动确认其真实 AG / CIT 写址与单 AG 上限行为。

## 3. 排除的路径与踩坑记录（Ruled-Out Paths & Pitfalls）
- **踩坑 1：把 `loficSoftwarePath=true` 误读为硬件 LOFIC**：旧报告中 8 条 `loficSoftwarePath=true` 仅为软件别名与双路 RAW 命名，无任何硬件溢出电容枚举或 `1.17f / 0x0095` 限幅路径，已全面清除误导性表述。
- **踩坑 2：`M23 (4K120)` 看似带 DCG 枚举实则单写 AG**：通过原厂 Fill 回放确认 `M23` 在主摄两张 selector 下均只写 `0x3E08/09` 一组 AG，不写低路 LCG AG，因此严禁臆填 DCG16 等效 ISO。
- **踩坑 3：旧报告误抄 HP5 寄存器地址与双 AG 上限**：实测复核纠正了 HP5 真实 AG / 积分地址为 `0x0206 / 0x0226`（非旧表 `0x0204 / 0x0202`），并明确 `M05/M09` 的 ISO 640 是固定 `16×` 回报下的**单 AG** 上限，不可混作双 AG 增益。

## 4. 硬件边界与改写限制（Hardware Walls & Patching Limits）
- **无硬件 LOFIC**：`0xBF89` 仅支持纯 DCG（`HCG 2–128× / LCG 1–64×`，DCG16 首次打满 ISO 400）与 DCG+VS（`M05` ISO 400 / `M08` ISZ ISO 200）。
- **`.text → .plt` 空洞墙**：全部 6 份 `.so` 的 `.text` 尾部紧接 `.plt`，间隙均为 **0 B**，未来实机若要修改 DCG 比率必须采用原位常量改写或 ELF 扩段。
- **次级 selector 槽位变化**：主摄 `v1`（26 档）相比 `v0`（27 档）将 720p480 从 `M26` 前移至 `M25`，长图与网页均保留双表以防索引错位。

## 5. 最小验证闭环（Minimal Verification Loop）
1. 原厂固件完整性：1,901/1,901 文件前后 SHA-256 完全一致，7 份 BIN CRC64 全部通过。
2. 历史解码交叉核对 **2,045,228** 个值零差异，6 项自动验收脚本全部 PASS。
3. 交付图表自动验收（`v2_unified` 中英双语版）：HTML 174 行 / 2,436 格 / 76,566 项双语值核对 + 348 次 Fill 抽屉对账全过，0 死链、0 外部请求；中文长图 `2160 × 18843 px`（94 行）与英文长图 `2160 × 18792 px`（94 行）均经两轮独立 Chrome 进程渲染像素 SHA-256 完全一致，全计 63,851 字形零裁切、零溢出（[verification.json](verification.json)）。
