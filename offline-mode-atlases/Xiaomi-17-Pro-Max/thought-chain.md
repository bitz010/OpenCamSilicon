# Xiaomi 17 Pro Max (`popsicle`) — 离线逆向思维链与排坑日志

## 1. 现象与基线诊断（Phenomenon & Baseline）
- 小米 17 Pro Max（`popsicle`，SM8850）主摄搭载与 17 Pro 同源的思特威 `STX9500U`（39 档主摄模式 `M00–M38`），早期仅从用户提供的单主摄压缩包提取了主摄 `sensormodule` 与 `sensor.so`，缺少潜望长焦、超广角、前摄及全套 `tuned.bin`。
- 实机刷入实时 DCG 滑块模块（`v2.2`）并在 MotionCam 验证暗部降噪效果后，需先将已有主摄模式表归档到独立离线专区，并诚实暴露“副摄不全”的缺口，待随后拉取完整官方 OTA 补齐四镜头。

## 2. 逆向锚点与推理过程（Reverse-Engineering Anchors & Deduction）
- **同源主摄适配锚点**：通过比对 `popsicle` 与 `pandora` 的 `STX9500U` 驱动回调结构与模式表，确认二者主摄增益编码（Q7）、三路寄存器布局与 `1.40×` LOFIC 底限高度一致，从而使实时 DCG 比率控制模块去除机型/版本校验后直接兼容 17 Pro 与 17 Pro Max。
- **DCG 16× 满血 ISO 分档推导**：通过拆解 `CalculateExposure` 里的 HCG 硬件防呆上限与 `ISO = 100 × G / ISO100Gain`，澄清了为何 17 Pro Max 上普通 DCG 档可满血到 **ISO 797**、4:3 LOFIC M4 满血到 **ISO 300**、ISZ DCG 满血到 **ISO 199**——本质取决于该档 HCG 物理模拟上限除以 16，并非驱动漏算。

## 3. 排除的路径与踩坑记录（Ruled-Out Paths & Pitfalls）
- **踩坑 1：误把 17 Pro 的副摄数据混进 17 Pro Max 表格**：初版制作网页时曾被用户当场纠偏“只给了 17 Pro Max 的主摄，副摄数据不能拿 17 Pro 冒充”；随后严格裁剪为纯主摄 39 档表（`M00–M38`），并立项后续直接从 `popsicle` 官方完整 OTA 拉取全部四镜头补全。
- **踩坑 2：控制 App 显示“未挂载”误判驱动失效**：排查后确认为控制软件未授予 Root 权限，赋权后立即正常识别并实拍验证 DCG16 滑块大幅降低暗部彩噪。

## 4. 硬件边界与当前缺口（Hardware Walls & Current Gaps）
- **当前明确缺口**：潜望长焦、超广角、前摄三颗副摄的传感器型号、模式表、寄存器回调与原厂 `ISO100Gain` 标尺**均尚未从 `popsicle` 完整 OTA 提取**。
- **主摄边界**：目前仅完成 DCG 比率与 LOFIC 增益底限分析；LOFIC 双流融合、静态 LOFIC 寄存器全集、50MP/ISZ/超频均未完成。

## 5. 最小验证闭环（Minimal Verification Loop）
1. 核对当前归档的主摄模式表 HTML（[Xiaomi17ProMax_模式表_Astra版.html](Xiaomi17ProMax_模式表_Astra版.html)）与 `2160 × 4942 px` 介绍图（[Xiaomi17ProMax_传感器模式介绍图.png](Xiaomi17ProMax_传感器模式介绍图.png)）字节数与 SHA-256（[verification.json](verification.json)）。
2. 确认不含任何未经 `popsicle` 原厂固件核验的副摄臆测数据；完整四镜头 OTA 拉取与 14 列双重渲染重制将在本轮推送后立即启动。
