# 离线逆向模式表专区（Offline Reverse-Engineered Sensor Mode Atlases）

> **定位声明**：本目录独立于主项目的已实机解锁库（`devices/` 与 `01–09` 实机案例），专门收录**基于原厂 OTA 固件离线解包 + ARM64 驱动指令级仿真回放**产出的**统一中英双语 `v2_unified`** 全镜头传感器模式图谱、增益/ISO/DCG/LOFIC 深度审计、进度日志与排坑思维链。  
> **红线边界**：所有条目均为 **`offline_only`（纯固件离线分析）**，**不等同于实机解锁验证通过**；任何离线条目必须拿到真机并完成可逆部署、像素纯净度与实拍闭环后，方可按 [CONTRIBUTING.zh-CN.md](../CONTRIBUTING.zh-CN.md) 规范晋升至 `devices/` 主硬件库。

---

## 一、离线逆向模式表统一双语 `v2_unified` 规范（硬性准入标准）

提交或维护本专区内的任何机型，必须满足以下 **6 条硬性标准**（`scripts/validate_hardware_db.py` 将在本地与 GitHub Actions 自动强制校验，**零豁免**）：

1. **原件完整性与零原厂二进制合规**
   - 必须从对应机型官方 OTA 完整提取全部 `com.qti.sensormodule.*.bin`、`com.qti.sensor.*.so`、`com.qti.tuned.*.bin` 及 `camera.qcom.core.so`（或联发科对应驱动/调参原件），并在分析过程中校验全量 SHA-256 与容器 CRC64。
   - **严禁向本仓库提交任何原厂私有 `.so` / `.bin` / `.ko` / `.img` / `.apk` / `.zip` / `.raw` / `.mcraw` 文件**，且不得泄露个人主机绝对路径或 ADB 序列号。
2. **全镜头、全模组、全 Selector、全供应商无遗漏覆盖**
   - 必须覆盖全部后置/前置镜头、全部多供应商变体（如 `wide_a/b/c/d`、`sunny/ofilm/semco/aac`）以及全部 `sensorVersion` / `selector` 表（`v0` / `v1` / `v2`）。
   - 长图仅允许合并 **14 列逐格 100% 完全一致** 的双供显示行并注明合并依据；只要任意一格存在差异（如 `ADC` 配置、静态写值、次级 selector 槽位变化），必须分开完整保留。
3. **统一 14 列全字段 + 第 13 列直读 ISO 区间（拒绝心算换算、拒绝残缺摘要表）**
   - 每一档模式必须完整呈现以下 14 列实证字段：
     1. **模式 / 能力**（模式号、200MP / 50MP / 8K / ISZ / ★ 真 LOFIC / DCG+VS / 纯 DCG / LBMF / 4K120 / 240fps / 480fps / 线性）
     2. **输出 / 比例**（宽 × 高与约分宽高比）
     3. **FPS**（名义帧率）
     4. **LLP / FLL**（`lineLengthPixelClock` / `frameLengthLines`）
     5. **行频 / 行周期 / 有效读出时间**（`fline = FLL × FPS`、`1 / fline`、`T_read = H / fline`；严禁用 `OPClk / LLP` 误算行频）
     6. **OP MHz / PHY**（`outputPixelClock`、C-PHY trio / D-PHY lane）
     7. **主图像流**（VC / DT / 位宽 / 宽 × 高）
     8. **短图像流**（VC / DT / 位宽 / 宽 × 高，无则标 `—`）
     9. **PDAF 流**（VC / DT / 位宽 / 宽 × 高）
     10. **META 流**（VC / DT / 位宽 / 宽 × 高）
     11. **模拟增益 / 实写寄存器与码**（单路 AG 或 HCG / LCG / LOFIC / VS 分路真实上下限、16 进制寄存器地址与实写码）
     12. **片上数字增益（DG）**（倍数与 16 进制码）
     13. **实写 ISO 区间 / DCG16**（由 `tuned.bin` 真实 `ISO100Gain` + HAL `FCVTAS` 整数路径直接换算的**直读范围**：`主路 ISO min–max`、`LOFIC / VS / HCG ISO min–max`、**`满血 16× ≤ ISO xxx`** 与 `1×` 基准 ISO，一眼看懂、无需心算）
     14. **静态写数 / 模式标志**（`resSettings` 条数、能力枚举与双供差异标识）
4. **原厂 ARM64 指令级回放实证（禁止静态猜表）**
   - 必须对原版 `sensor.so` 的 `CalculateExposure → FillExposureSettings` 执行逐档指令级回放，严格区分**“回调回报值”**与**“I²C 实际下发寄存器/码”**（防止被单写 AG 的伪双增益槽、移位写码或回报倍率误导）。
   - **硬件 LOFIC 判定红线**：必须同时具备硬件模式枚举（如 `DCGCOMBINELOFIC`）、实写增益底码/控制寄存器差分与单曝光不写独立短快门等硬证据；严禁将 `DCG+VS`（`DCGCOMBINEVERYSHORT`）、双路 RAW 流或 HAL 软件别名混称为硬件 LOFIC。
5. **双语六件套完整交付物（中英双语 + 进度日志 + 排坑思维链）**
   - 每台离线机型目录 `offline-mode-atlases/<Brand-Model>/` 必须齐备：
     1. **纯离线双语 14 列交互网页（`*.html`）**：`0` 外部网络请求、`0` 死链，内置 **`中文 / EN` 一键切换（兼容 `?lang=en`）**、**点击模式号直开中英双语 Fill I²C 实写抽屉**、镜头/模组/selector 切换、能力筛选、实时搜索与 390px 移动端表格横向滚动；
     2. **中英双版 2160px 超清传感器模式介绍图（中文 `*_传感器模式介绍图_Astra版.png` + 英文 `*_Sensor_Mode_Atlas_EN_Astra.png`）**：两版图均经两轮独立 Headless Chrome 进程渲染像素 SHA-256 100% 一致（`exactSecondRender: true`），全字形零裁切、零溢出、零重叠（`hits: []`）；
     3. **独立深度分析报告（`*.md`）**：含全模式表、原厂 `ISO100Gain` / HAL 反汇编证据、`.text → .plt` 代码空洞评估以及 LOFIC 动态控制寄存器与增益倍率分析（旗舰新平台可选单列对标实机成品的 LOFIC 双流控制寄存器专表，如 18 Pro Max）；
     4. **`verification.json`（必填）**：声明 `atlasStandard: "v2_unified"`、`bilingual: true`、`externalRequests: 0`，含 `html`、`png`、`pngEn` 双重渲染与全量 `outputs` SHA-256 清单；
     5. **`progress.md`（必填）**：诚实区分**已完成（离线）**与**未开始 / 待实机验证**项；
     6. **`thought-chain.md`（必填）**：记录完整离线逆向过程、锚点推理、排除的误判与踩坑、物理/驱动边界与自动化验证闭环（至少 5 大核心章节）。
6. **自动验收门槛**
   - HTML（中/英）与双版 PNG 的每一个单元格文本必须与独立解码 + 回放数据源逐格比对零误差，并在仓库提交前通过 `python scripts/validate_hardware_db.py`。

---

## 二、已收录离线逆向机型总览（全 14 机已统一至双语 `v2_unified` 标准）

| 机型（代号 / SoC / 固件） | 硬件 LOFIC 核验结论与核心亮点 | 14 列双语交互网页（含 Fill 抽屉） | 2160px 超清长图（中 / 英） | 深度分析报告 | 进度日志 & 思维链 |
|---|---|---|---|---|---|
| **Huawei Mate 90 Pro Max** (`CMM-AL00` · Kirin 9050 · `7.0.0.111(SP12C00E111R6P4)`) | 首个鸿蒙机型 · HarmonyOS 7 / ANCO 117 键 · AP/HISP 双层选模；主摄 `TCG_2EXP`（`Loficbypass` 注释，非硬件开关证据）；长焦 M11 200MP RAW10 ≠ 200MP DNG；1× ISO 待标定 | [双语 HTML](Huawei-Mate-90-Pro-Max/HuaweiMate90ProMax_全镜头模式表_Astra版.html)（常规 324 + 产线 234 行） | [中文 PNG](Huawei-Mate-90-Pro-Max/HuaweiMate90ProMax_传感器模式介绍图_Astra版.png) · [EN PNG](Huawei-Mate-90-Pro-Max/HuaweiMate90ProMax_Sensor_Mode_Atlas_EN_Astra.png) | [CMM-AL00 报告](Huawei-Mate-90-Pro-Max/CMM-AL00_传感器模式与增益分析报告.md) | [progress.md](Huawei-Mate-90-Pro-Max/progress.md) · [thought-chain.md](Huawei-Mate-90-Pro-Max/thought-chain.md) · [verification.json](Huawei-Mate-90-Pro-Max/verification.json) |
| **vivo X200 Ultra** (`PD2454` · SM8750 · `15.0.20.4.W10.V000L1`) | **首个 vivo 高通旗舰离线图谱 · 双 LYT-818 + 2 亿 HP9 三摄全开 4K60 14-bit 片上 DCG14**（本地 SC117 盲测 + 独立硅级复核闭环；35mm 主摄 + 14mm 超广角双索尼 `LYT-818` `IMX06C` `0xA18C` `256×` 首次实证索尼 **`+0x10` 寄存器平移**：DCG14 `0x3180/81/82=01/00/10` + `320B/0D=01/01`、`M05` 4K60 / `M12(M10)` 4K30，Split-DXG `01/01/10`，DOL2 `0x3190=01`；85mm 2 亿潜望 `S5KHP9` `128×` 开 `M12` 4K60 / `M23` 4K30 片上 DCG14 `0x0B30=0x010F` + 4 档 Split-DXG + **2× & 4× ISZ** + 200MP 7.5fps + 720p480；前置 50MP `S5KJN1` 4K60；识别 `gc1/nova327` 蓝图外挂双芯通道；参考 `1×=ISO 50`） | [X200U 双语 HTML](vivo-X200-Ultra/vivoX200Ultra_全镜头模式表.html)（180 行） | [中文 PNG](vivo-X200-Ultra/vivoX200Ultra_传感器模式介绍图.png) · [EN PNG](vivo-X200-Ultra/vivoX200Ultra_Sensor_Mode_Atlas_EN.png) | [X200 Ultra 报告](vivo-X200-Ultra/PD2454_传感器模式与增益分析报告.md) | [progress.md](vivo-X200-Ultra/progress.md) · [thought-chain.md](vivo-X200-Ultra/thought-chain.md) · [verification.json](vivo-X200-Ultra/verification.json) |
| **Xiaomi 18 Pro Max** (`madrid` · SM8950 · `OS4.0.36.0.XEOCNXM`) | **18 系列唯一有硬件 LOFIC**（`0xBFA1 wide_c/d` M06/M12 `LOFIC ISO 58–800`、M17 `58–400`，动态 `hdrDeclineRatio` 上限 `V/1.17f`；`wide_a/b` `0xBF89` 无） | [18PM 双语 HTML](Xiaomi-18-Pro-Max/Xiaomi18ProMax_全镜头模式表_Astra版.html)（281 行） | [中文 PNG](Xiaomi-18-Pro-Max/Xiaomi18ProMax_传感器模式介绍图_Astra版.png) · [EN PNG](Xiaomi-18-Pro-Max/Xiaomi18ProMax_Sensor_Mode_Atlas_EN_Astra.png) | [主摄 LOFIC](Xiaomi-18-Pro-Max/Xiaomi18ProMax_madrid_主摄LOFIC深度分析.md) · [副摄调优](Xiaomi-18-Pro-Max/Xiaomi18ProMax_madrid_副摄与调优分析.md) · [LOFIC 寄存器与倍率专表（对标 17U）](Xiaomi-18-Pro-Max/Xiaomi18ProMax_LOFIC双流控制寄存器与增益倍率专表_对标17U.md) | [progress.md](Xiaomi-18-Pro-Max/progress.md) · [thought-chain.md](Xiaomi-18-Pro-Max/thought-chain.md) |
| **Xiaomi 18 Pro** (`hongkong` · SM8950 · `OS4.0.36.0.XFRCNXM`) | **无硬件 LOFIC**（`0xBF89` M05/M08 仅 DCG+VS，底码 `0x0080`；HP5 `1×=ISO 20`；第 7 模组为 `front_temp`） | [18P 双语 HTML](Xiaomi-18-Pro/Xiaomi18Pro_全镜头模式表_Astra版.html)（174 行） | [中文 PNG](Xiaomi-18-Pro/Xiaomi18Pro_传感器模式介绍图_Astra版.png) · [EN PNG](Xiaomi-18-Pro/Xiaomi18Pro_Sensor_Mode_Atlas_EN_Astra.png) | [18 Pro 报告](Xiaomi-18-Pro/hongkong_传感器模式与增益分析报告.md) | [progress.md](Xiaomi-18-Pro/progress.md) · [thought-chain.md](Xiaomi-18-Pro/thought-chain.md) |
| **Xiaomi 18** (`venice` · SM8950 `art` · `OS4.0.6.0.XEQCNXM`) | **无硬件 LOFIC**（`0xBF89` M05/M08 仅 DCG+VS；主摄 `wide_a/b v0 M05` 存在 `ADC 0/1` 差异；HP5 `1×=ISO 20`） | [18 双语 HTML](Xiaomi-18/Xiaomi18_全镜头模式表_Astra版.html)（161 行） | [中文 PNG](Xiaomi-18/Xiaomi18_传感器模式介绍图_Astra版.png) · [EN PNG](Xiaomi-18/Xiaomi18_Sensor_Mode_Atlas_EN_Astra.png) | [18 报告](Xiaomi-18/venice_传感器模式与增益分析报告.md) | [progress.md](Xiaomi-18/progress.md) · [thought-chain.md](Xiaomi-18/thought-chain.md) |
| **Xiaomi 17 Pro Max** (`popsicle` · SM8850 · `OS4.0.10.0.XPBCNXM`) | **主摄 `STX9500U` 有硬件 LOFIC**（4 档双流 LOFIC `ISO 70–797` + `M38` 单路；`M29` 起步 `ISO 125`；满血 16× `≤797/300/199`；潜望长焦实锤 **`S5KGN8`** 17×2 含 4K120/240/480fps） | [17PM 双语 HTML](Xiaomi-17-Pro-Max/Xiaomi17ProMax_全镜头模式表_Astra版.html)（132 行） | [中文 PNG](Xiaomi-17-Pro-Max/Xiaomi17ProMax_传感器模式介绍图_Astra版.png) · [EN PNG](Xiaomi-17-Pro-Max/Xiaomi17ProMax_Sensor_Mode_Atlas_EN_Astra.png) | [17 Pro Max 报告](Xiaomi-17-Pro-Max/popsicle_传感器模式与增益分析报告.md) | [progress.md](Xiaomi-17-Pro-Max/progress.md) · [thought-chain.md](Xiaomi-17-Pro-Max/thought-chain.md) |
| **Xiaomi 17 Pro** (`pandora` · SM8850 · `17OS4.0.261202...`) | **主摄 `STX9500U` 有硬件 LOFIC**（4 档双流 LOFIC `ISO 70–797` + `M38` 单路；`M29` 起步 `ISO 125`；长焦 `S5KJN5` 实锤 **`M07` 为 RAW12 DSG** `ISO 25–500`、`M06` 为 RAW10） | [17P 双语 HTML](Xiaomi-17-Pro/Xiaomi17Pro_全镜头模式表_Astra版.html)（128 行） | [中文 PNG](Xiaomi-17-Pro/Xiaomi17Pro_传感器模式介绍图_Astra版.png) · [EN PNG](Xiaomi-17-Pro/Xiaomi17Pro_Sensor_Mode_Atlas_EN_Astra.png) | [17 Pro 报告](Xiaomi-17-Pro/pandora_传感器模式与增益分析报告.md) | [progress.md](Xiaomi-17-Pro/progress.md) · [thought-chain.md](Xiaomi-17-Pro/thought-chain.md) |
| **Xiaomi 17** (`pudding` · SM8850 · `OS4.0.0.32.XPCCNXM`) | **无实证硬件 LOFIC**（`OVX9500` 5 档 RAW14 DCG，`1×=ISO 64`，8K `M17` `ISO 44–1020`，9 档起跳 `ISO 175`，满血 16× `≤1471`；`0x3588/89` 0 动态写） | [17 双语 HTML](Xiaomi-17/Xiaomi17_全镜头模式表_Astra版.html)（124 行） | [中文 PNG](Xiaomi-17/Xiaomi17_传感器模式介绍图_Astra版.png) · [EN PNG](Xiaomi-17/Xiaomi17_Sensor_Mode_Atlas_EN_Astra.png) | [17 报告](Xiaomi-17/pudding_传感器模式与增益分析报告.md) | [progress.md](Xiaomi-17/progress.md) · [thought-chain.md](Xiaomi-17/thought-chain.md) |
| **Xiaomi 15 Ultra** (`xuanyuan` · SM8750 · `OS4.0.5.0.XOACNXM`) | **无硬件 LOFIC**（本地 Qwen4-SC117-IQ3_S 零提示盲测 + 独立硅级复核闭环；主摄 23mm `LYT-900` 41 档含 3 档 `ON_CHIP_DCG14` `M04/M12/M24`（`3170=01/3171=00/3172=04/3214=01`）+ 5 档 `SPLIT_DXG_2X10B` + 10 档 DOL/LBMF + 4K120/480fps，`M23` 纯线性 RAW14；4.3× 2 亿潜望 100mm `S5KHP9` 42 档 `128×` 含 4 档 Split-DXG 含 4K60 `M32` + 8K30/4K120/240fps；3× 浮动长焦 70mm `IMX858` `22.38×`；超广角 14mm `S5KJN5` `160×`；前置 `OV32B40` `15.9×`；参考 `1×=ISO 50`） | [15U 双语 HTML](Xiaomi-15-Ultra/Xiaomi15Ultra_全镜头模式表.html)（204 行） | [中文 PNG](Xiaomi-15-Ultra/Xiaomi15Ultra_传感器模式介绍图.png) · [EN PNG](Xiaomi-15-Ultra/Xiaomi15Ultra_Sensor_Mode_Atlas_EN.png) | [15 Ultra 报告](Xiaomi-15-Ultra/xuanyuan_传感器模式与增益分析报告.md) | [progress.md](Xiaomi-15-Ultra/progress.md) · [thought-chain.md](Xiaomi-15-Ultra/thought-chain.md) · [verification.json](Xiaomi-15-Ultra/verification.json) |
| **Xiaomi 15 Pro** (`haotian` · SM8750 · `OS4.0.5.0.XOBCNXM`) | **无实证硬件 LOFIC**（`OVX9100` `M04/11/16/22` 为 DXG Timing 分离双流 2×10b，`M20` 为唯一片上合成 RAW14 DCG，R16 / Q10 5908 下 E0 首次限幅对应请求 `ISO 1150`，`M19` 单路 RAW14；`IMX858` 5× 潜望实写 `0x03DF` = `ISO 1552` 与 `1–15×` 非 Capture 窗内 DG；全系 `1×=ISO 50` 经 `libcamxcoreutils.so@0x413B10` 闭环） | [15P 双语 HTML](Xiaomi-15-Pro/Xiaomi15Pro_全镜头模式表_Astra版.html)（119 行） | [中文 PNG](Xiaomi-15-Pro/Xiaomi15Pro_传感器模式介绍图_Astra版.png) · [EN PNG](Xiaomi-15-Pro/Xiaomi15Pro_Sensor_Mode_Atlas_EN_Astra.png) | [15 Pro 报告](Xiaomi-15-Pro/haotian_传感器模式与增益分析报告.md) | [progress.md](Xiaomi-15-Pro/progress.md) · [thought-chain.md](Xiaomi-15-Pro/thought-chain.md) |
| **Xiaomi 15** (`dada` · SM8750 · `OS4.0.5.0.XOCCNXM`) | **无实证硬件 LOFIC**（首个由 `android-cam-offline-atlas` 工具链 + 本地 Qwen4 闭环交付；`OVX9100` 唯一片上 DCG14 为 `M20`，`M04/11/16/22` 为 DXG 分离双流 2×10b，`M19` 普通 RAW14；3× 长焦 `S5KJN5` `maxAG 160×` 含 `M08` Split-DXG 且实证 `ofilm`/`sunny` `M05` PDAF `VC1/VC2` 差异；参考 `1×=ISO 50`） | [15 双语 HTML](Xiaomi-15/Xiaomi15_全镜头模式表.html)（140 行） | [中文 PNG](Xiaomi-15/Xiaomi15_传感器模式介绍图.png) · [EN PNG](Xiaomi-15/Xiaomi15_Sensor_Mode_Atlas_EN.png) | [15 报告](Xiaomi-15/dada_传感器模式与增益分析报告.md) | [progress.md](Xiaomi-15/progress.md) · [thought-chain.md](Xiaomi-15/thought-chain.md) · [verification.json](Xiaomi-15/verification.json) |
| **Xiaomi 14** (`houji` · SM8650 · `OS4.0.2.0.XNCCNXM`) | **无实证硬件 LOFIC**（本地 Qwen4-35B-A3B 64K-KV 单会话全自动闭环交付；`OVX9000` 42 档中精准识别 8 档真片上合成 `ON_CHIP_DCG14`（`M05/14/20/27/31/33/35/37`，含 4K60，`3823=06 / 5002=41 / 6A03=41`）与 4 档 `STAGGER3_DOL3`（`M07/16/22/29`，`3823=C4`，`255×`），排除 16 档单路线性 RAW14 误判；双供 `wide`/`tele` 14 列逐格一致；中文镜头+焦段 `23/14/75mm`；参考 `1×=ISO 50`） | [14 双语 HTML](Xiaomi-14/Xiaomi14_全镜头模式表.html)（125 行） | [中文 PNG](Xiaomi-14/Xiaomi14_传感器模式介绍图.png) · [EN PNG](Xiaomi-14/Xiaomi14_Sensor_Mode_Atlas_EN.png) | [14 报告](Xiaomi-14/houji_传感器模式与增益分析报告.md) | [progress.md](Xiaomi-14/progress.md) · [thought-chain.md](Xiaomi-14/thought-chain.md) · [verification.json](Xiaomi-14/verification.json) |
| **Xiaomi 13** (`fuxi` · SM8550 · `OS3.0.310.0.WMCCNXM`) | **无实证硬件 LOFIC / 无片上 DCG14**（本地 Qwen4-35B-A3B 64K-KV 单会话 2 分 57 秒零误判闭环交付；主摄 `IMX800` 23mm 双供全 14 档 RAW10，`M08/09` `STAGGER2_DOL2` + `M10/11` `STAGGER3_DOL3`（`0x3170=0x01`），binned `64×` / 4K60 `M03` `45.07×` / Quad `16×`；超广角 `OV13B10` 15mm `15.5×`；3.2× 长焦 `S5K3K1` 75mm `16×`；前置 `OV32C` `15.9×`；`M01`/`S5K3K1 M00` `DAG_HDR` 准确排除误标；双供 14 列逐格一致；参考 `1×=ISO 50`） | [13 双语 HTML](Xiaomi-13/Xiaomi13_全镜头模式表.html)（45 行） | [中文 PNG](Xiaomi-13/Xiaomi13_传感器模式介绍图.png) · [EN PNG](Xiaomi-13/Xiaomi13_Sensor_Mode_Atlas_EN.png) | [13 报告](Xiaomi-13/fuxi_传感器模式与增益分析报告.md) | [progress.md](Xiaomi-13/progress.md) · [thought-chain.md](Xiaomi-13/thought-chain.md) · [verification.json](Xiaomi-13/verification.json) |
| **Xiaomi 12S Ultra** (`thor` · SM8475 · `OS3.0.6.0.VLACNXM`) | **无片上 DCG14 / 无硬件 LOFIC**（首个由本地 Qwen4-SC117 零人工干预全自动完成「找 OTA → 镜像竞速流式拉 `vendor+odm` → 自解 SM8475 Chromatix v3.4 56B 符号表 → 渲染 7 件套」；主摄 23mm `IMX989` 20 档 `64×` / Quad `16×` 含 4 档 DOL3 `M05/06/17/18` + 1 档 DOL2 `M19` + 480/960fps，全 20 档无 `0x3170-72` DCG 寄存器，`M11` 24fps `3584×1952` `DT=0x2D` 实写 `0x0112=0x0A` 与 `custom21` 慢行长一致诚实标待实测；超广角 12mm `IMX586` + 5× 潜望 120mm `IMX586` 均 `64×`；前置 `OV32C` `15.9×`；参考 `1×=ISO 50`） | [12SU 双语 HTML](Xiaomi-12S-Ultra/Xiaomi12SUltra_全镜头模式表.html)（49 行） | [中文 PNG](Xiaomi-12S-Ultra/Xiaomi12SUltra_传感器模式介绍图.png) · [EN PNG](Xiaomi-12S-Ultra/Xiaomi12SUltra_Sensor_Mode_Atlas_EN.png) | [12S Ultra 报告](Xiaomi-12S-Ultra/thor_传感器模式与增益分析报告.md) | [progress.md](Xiaomi-12S-Ultra/progress.md) · [thought-chain.md](Xiaomi-12S-Ultra/thought-chain.md) · [verification.json](Xiaomi-12S-Ultra/verification.json) |
