# Xiaomi 18 (`venice`) — 离线逆向思维链与排坑日志

## 1. 现象与基线诊断（Phenomenon & Baseline）
- 目标固件为国行 `OS4.0.6.0.XEQCNXM`（SM8950 `art`，Chromatix 7.0.0），共 4 颗镜头、6 个模组、8 张 selector 表、161 档模式。
- 小米 18 与 18 Pro 共享同款 `0xBF89`（CS590XS）200MP 主摄与 HP5（`0x1B75`）长焦，但超广角 ChipID 为 `0x504D` 且前摄仅单 `v0`（无 `front_temp`），需要独立从原厂二进制做全量 21,224 次 ARM64 回调验证，排查旧表误差与硬件 LOFIC 边界。

## 2. 逆向锚点与推理过程（Reverse-Engineering Anchors & Deduction）
- **硬件 LOFIC 阴性锚点**：主摄 `wide_a/b` 均为 `0xBF89`，模式枚举中完全不存在 `DCGCOMBINELOFIC`；`M05/M08` 跑的是 `DCGCOMBINEVERYSHORT`（DCG+VS），原版 Fill 回放实写 `0x3E12/13` 底码 `0x0080 (1×)`。共享 schema 枚举字典与 HAL 中的 `LoficFormat` 字符串不能作为硬件启用依据，实锤小米 18 **无硬件 LOFIC**。
- **双供细微差异锚点**：对 `wide_a` 与 `wide_b` 全部 14 列字段做逐格比对，发现二者 `v1` 表完全一致，但 **`v0` 表的 `M05` 存在真实 `ADC 0 / 1` 标志差异**，因此长图拒绝盲目合并，将 `wide_a v0` 与 `wide_b v0` 双表完整保留。
- **原厂 ISO 与多芯片写码锚点**：从 6 份 `tuned.bin` 实证主/超广/前摄 `1× = ISO 50`、HP5 长焦 `1× = ISO 20`；串联回放确认 BF89 为 Q7、HP5 为 Q5、OV 两路为 Q8，并实测出输入 `r=16` 时超广实写 `15.9375×`、前摄实写 `8×`（首次封顶）以及前摄 `M00` Fill 将 AG 码左移 1 位的细节。

## 3. 排除的路径与踩坑记录（Ruled-Out Paths & Pitfalls）
- **踩坑 1：`M23 (4K120)` 回报码误导**：`CalculateExposure` 虽给出辅助回报码，但原厂 `FillExposureSettings` 仅写 `0x3E08/09` 一组 AG，不写低路 LCG AG，因此 `DCG16` 必须留空。
- **踩坑 2：HP5 BIN 声明槽与 Fill 实际写址分离**：BIN 主槽声明积分/AG 为 `0x0226 / 0x0206`，但原厂 Fill 默认回放实际写入 **`0x0202 / 0x0204`**；`M04/M07` 双曝光改写 AEB LUT；`M05/M09` 的 `16×` 仅为回报值而非双 AG，ISO 640 是单 AG 上限。
- **踩坑 3：超广配置文件与硬件 ChipID 冲突**：`smartae_hardware_config.json` 文案写了 `OV51D`，但原厂模组 ChipID 为 `0x504D`（`OV50M` 特征），报告与图谱明确标为 `OV50M 候选` 并如实记录该文本冲突，不强行编造定论。

## 4. 硬件边界与改写限制（Hardware Walls & Patching Limits）
- **无硬件 LOFIC**：主摄 `0xBF89` 仅具备 DCG / DCG+VS 能力，不具备 18 Pro Max `0xBFA1` 的硬件溢出电容路径。
- **`.text → .plt` 间隙**：主摄 A/B 为 **12 B**、长焦 A/B 为 **0 B**、超广 **4 B**、前摄 **8 B**（全为 `00` 填充），均不足以直接塞入完整实时热调跳板，后续实机改造需走原位常量补丁或 ELF 扩段。

## 5. 最小验证闭环（Minimal Verification Loop）
1. 原厂固件完整性：1,835/1,835 文件前后 SHA-256 100% 一致，6 份模组 BIN CRC64 通过。
2. 21,224 次 ARM64 `Calculate → Fill` 回放、1,191,678 个标量零差异对账、130,007 项 schema 对照及 7 项自动验收测试全部通过。
3. 交付图表自动验收（`v2_unified` 中英双语版）：HTML 161 行 / 2,254 格 / 71,082 项双语值核对 + 322 次 Fill 抽屉对账全过，0 死链、0 外部请求；中文长图 `2160 × 23292 px`（117 行）与英文长图 `2160 × 23285 px`（117 行）均经两轮独立 Chrome 进程渲染像素 SHA-256 完全一致，全计 79,150 字形零裁切、零溢出（[verification.json](verification.json)）。
