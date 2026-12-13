# Xiaomi 17 Pro (`pandora`) — 离线逆向思维链与排坑日志

## 1. 现象与基线诊断（Phenomenon & Baseline）
- 小米 17 Pro（`pandora`，SM8850）主摄搭载思特威定制 `STX9500U`（50MP 阵列，双供各 39 档 `M00–M38`，含 4 档双流 LOFIC + M38 单路 RAW12 LOFIC + 6 档纯 DCG14），同时配备长焦（双供各 15 档）、超广角（12 档）与前摄（8 档），合计 4 颗镜头 / 6 份模组 / 128 档模式。
- 原始离线分析阶段需厘清 `STX9500U` 真实 DCG 比率上限、不同模式下 DCG 16× 满血等效 ISO 为何差异巨大（如 ISO 797 vs ISO 300 vs ISO 199），以及 LOFIC 增益倍率范围。

## 2. 逆向锚点与推理过程（Reverse-Engineering Anchors & Deduction）
- **三路 Q7 增益与动态 CG 锚点**：反汇编 `com.qti.sensor.pandora_*_stx9500u_wide_*.so` 的 `CalculateExposure` 与 `FillExposureSettings` 并在 Unicorn 仿真回放，证实 HCG / LCG / LOFIC 三路均使用 Q7 模拟编码，且原厂将 LOFIC 通路模拟增益底限钳在 `1.40×`。
- **分模式满血 ISO 差异锚点**：对比不同 DCG 模式的 HCG 硬件防呆上限（`255×` vs `96×` vs `63.75×`），推导出为何同锁 DCG `16×` 时，`M3/11/12/17/18/27` 满血至 **ISO 797**，`M4/M26` 满血至 **ISO 300**，而 ISZ 档 `M14/M29` 满血至 **ISO 199**（超过硬件 HCG 上限后继续拉高 ISO 只会走 ISP 数字增益，不再提升传感器物理模拟增益）。
- **静态双流特征位锚点**：在主摄 39 档静态模式表差分中发现 `0x3250` 在四档双流 LOFIC（M4/M12/M18/M27）与单路 LOFIC（M38）统一置为 `0x7F`、其余 34 档为 `0x00`（该思特威族谱特征后续在小米 18 Pro Max `0xBFA1` 上再次复现为 `0x00 → 0xFF`）。

## 3. 排除的路径与踩坑记录（Ruled-Out Paths & Pitfalls）
- **踩坑 1：误以为全模式 DCG16 满血 ISO 固定为 200**：通过实测各档 HCG 模拟上限澄清了“物理模拟上限 / 16 = 满血 LCG ISO”，超过上限后的更高 ISO 属于 ISP 增益而非物理增益。
- **踩坑 2：静态 LOFIC 控制寄存器未一次找全**：早期仅关注动态增益与少量显著静态位（如 `0x3250`），未做全地址页纯净隔离；因此在本仓库明确声明 17 Pro 静态 LOFIC 寄存器不可作为完整性基准（完整双流控制寄存器对标请参见 17 Ultra 成品与 18 Pro Max 专表）。
- **踩坑 3：主摄代码空洞不具跨代通用性**：17 Pro `.so` 尾部存在可用代码空洞以承载零重启实时调参跳板，但后续 18 系列同厂驱动尾部已收紧至 `0–4 B`。

## 4. 硬件边界与改写限制（Hardware Walls & Patching Limits）
- `STX9500U` 各 DCG 档受独立 HCG 模拟增益上限约束（`255× / 96× / 63.75×`）；LOFIC 静态/动态控制寄存器及双流融合链路尚未完成实机闭环。
- 副摄三颗镜头（长焦、超广角、前摄）当前仅完成离线模式表解码，尚未进行真机超频或硬件物理墙测试。

## 5. 最小验证闭环（Minimal Verification Loop）
1. 校验 17 Pro 离线解包产物及四镜头模式表（[Xiaomi17Pro_全镜头模式表.html](Xiaomi17Pro_全镜头模式表.html) 与 `2160 × 4778 px` [Xiaomi17Pro_传感器模式介绍图.png](Xiaomi17Pro_传感器模式介绍图.png)）的文件完整性与 SHA-256（[verification.json](verification.json)）。
2. 主摄实时 DCG 比率补丁逻辑已在 Unicorn 完成全覆盖回放，并在同主摄 `STX9500U` 的小米 17 Pro Max 实机 MotionCam 中验证了滑块切换有效；完整思维链与脚本见主项目 `09_Xiaomi_17_Pro_Series_SM8850_STX9500U实时DCG/`。
