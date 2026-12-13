# Xiaomi 17 Pro Max (`popsicle` · SM8850) 离线逆向进度日志 / Progress Log

> **Last Updated**: 2026-12-13  
> **Verification Status**: `offline_only`（纯国行官方全量 OTA 固件离线逆向 + ARM64 Unicorn 指令级回放；**主摄实时 DCG16 滑块已在实机项目区另案验证，本离线四镜头全量图谱本身仍归属 `offline_only`**）  
> **Firmware Baseline**: `OS4.0.10.0.XPBCNXM`（SM8850，376/376 原厂相机与平台文件 SHA-256 只读封存校验通过）  
> **Atlas Standard**: `v2_unified`（中英双语交互网页 + 点击模式号直看 Fill 写列 + 双语 2160px 超清长图）

---

## 1. Completed / 已完成（纯离线固件级）

- [x] **国行全量 OTA 提取与四镜头原件补全**：拉取完整 `OS4.0.10.0.XPBCNXM` 官方 OTA，完成 `odm` / `vendor` / `dtbo` 分区按需提取与 376/376 文件 SHA-256 校验，补齐此前缺失的潜望长焦、超广角、前摄与全套 `tuned.bin`、`camera.qcom.core.so`（临时映像已清理）。
- [x] **4 镜头 / 6 模组 / 132 档全量解码与 9,084 组 ARM64 回放**：覆盖主摄 `STX9500U`（`0xB77D`，欧菲光/SEMCO 各 39 档）、潜望长焦 **`S5KGN8`**（`0x08E8`，欧菲光/SEMCO 各 17 档）、超广 `OV50M`（`0x504D`，12 档）、前摄 `OV50M`（`0x504D`，8 档）；双解码器交叉核对 96,136 条静态写记录，串联回放累计 120,936 条稳定写入。
- [x] **原厂 ISO 标尺与直读区间实锤**：从全部 `tuned.bin`（`ISO100Gain = 2.0`）+ `camera.qcom.core.so`（`0x12F5660 FDIV → FMUL → FCVTAS`）完成 422 次换算，实锤四镜头全系 `1× = ISO 50`：
  - 主摄 `STX9500U`：4 档双流 LOFIC（`M04/M12/M18/M27`，`LOFIC ISO 70–797`）+ `M38` 单路 RAW12 LOFIC；满血 16× 上限按档为 `≤ ISO 797 / 300 / 199`；实锤 `M29` 主路从 `2.5× = ISO 125` 起跳。
  - 潜望长焦 `S5KGN8`：实锤常规 AG 写 `0x0204`（上限 `16× = ISO 800` 或 `64× = ISO 3200`）、`M03/M10` LBMF 稳态 `0x0E20/0x0E12`、`M14/M15/M16` 4K120/1080p240/720p480、`M07` RAW12 单 AG DSG 候选；欧菲光/SEMCO 全 17 档共 190 处静态写值差异，长图分表保留。
  - 超广/前摄 `OV50M`：`M03` RAW14 双路 AG（`主路 ISO 50–319 / HCG ISO 125–797`），最大实码比 `15.9375:1`。
- [x] **双语 `v2_unified` 14 列交互网页与中英双版 2160px 超清图验收通过**：
  - 交互网页 [Xiaomi17ProMax_全镜头模式表_Astra版.html](Xiaomi17ProMax_全镜头模式表_Astra版.html)：132 行、`中文 / EN` 一键切换 + `?lang=en` + 点击模式号直看中英双语 Fill I²C 写列，0 死链、0 外部请求；
  - 中文长图 [Xiaomi17ProMax_传感器模式介绍图_Astra版.png](Xiaomi17ProMax_传感器模式介绍图_Astra版.png)（`2160 × 15370 px`，93 行）与英文长图 [Xiaomi17ProMax_Sensor_Mode_Atlas_EN_Astra.png](Xiaomi17ProMax_Sensor_Mode_Atlas_EN_Astra.png)（`2160 × 15495 px`，93 行）均通过双 Chrome 进程像素级一致校验、55,162 字形零溢出（[verification.json](verification.json)）。

---

## 2. Not Started / Uncompleted / 未开始与待实机验证

- [ ] **潜望长焦 `S5KGN8`、超广/前摄 `OV50M` 真机实拍与总线探测核对**：尚未在真机确认装机供应商（欧菲光 vs SEMCO）、长焦 `M07` RAW12 是否具备片内 DSG 及 `M14/M15/M16` 高帧率实机稳定帧率。
- [ ] **主摄 LOFIC 双流采集与静态控制寄存器实机定性**：主摄 DCG16 实时滑块已在 `09_Xiaomi_17_Pro_Series_SM8850_STX9500U实时DCG/` 验证，但 `VC[2,3] RAW12` LOFIC 独立抓流与静态私有寄存器逐位开关尚未完成实机闭环。
- [ ] **全镜头高像素 / ISZ / 8K / 4K120 / 240fps / 480fps 解锁与行频超频压测**：尚未开始副摄 `.bin` / `.so` 实机解锁模块及硬件物理墙实测（注意 `tele_a` `.text → .plt` 间隙为 `0 B`）。
