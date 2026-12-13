# Xiaomi 17 Pro (`pandora` · SM8850) 离线逆向进度日志 / Progress Log

> **Last Updated**: 2026-12-13  
> **Verification Status**: `offline_only`（纯原厂 OTA 固件离线逆向 + ARM64 Unicorn 指令级回放；主摄实时 DCG 模块另见 `09_Xiaomi_17_Pro_Series_SM8850_STX9500U实时DCG/`，本全镜头离线图谱严格归属 `offline_only`）  
> **Firmware Baseline**: `17OS4.0.261202.111725135.QCPECN.S`（SM8850，603/603 原厂相机文件 SHA-256 校验通过）  
> **Atlas Standard**: `v2_unified`（中英双语交互网页 + 点击模式号直看 Fill 写列 + 双语 2160px 超清长图）

---

## 1. Completed / 已完成（纯离线固件级）

- [x] **全套原厂相机原件校验与 `v2_unified` 彻底重构**：针对 603/603 份原厂相机文件完成 SHA-256 校验与 6 份 `sensormodule` CRC64 核验，全面替换早期缺少直读 ISO 与 14 列深度的旧版图谱，并修复早期 HTML 死链问题。
- [x] **4 镜头 / 6 模组 / 128 档全量解码与 9,108 组 ARM64 回放**：覆盖主摄 `STX9500U`（`0xB77D`，欧菲光/舜宇各 39 档）、长焦 `S5KJN5`（`0x38E5`，欧菲光/舜宇各 15 档）、超广 `OV50M`（`0x504D`，12 档）、前摄 `OV50M`（`0x504D`，8 档）；双解码器逐条核对 86,232 条静态写记录。
- [x] **关键勘误与原厂直读 ISO 标尺实锤**：
  - **长焦 `S5KJN5` RAW12 DSG 档号纠偏**：二进制反汇编与 ARM64 回放实锤 RAW12 DSG 为 **`M07`**（`0x4A28` 比较模式号 7、`0x4A8C` 指向 `DSG ModeSwitch`、`0x0204` 上限 `0x0280 = 20× = ISO 25–500`），纠正早期误标为 `M06`（`M06` 为 RAW10，`0x0200 = 16× = ISO 25–400`）；实锤常规写址为 `0x0204 / 0x0202 / 0x020E`（非声明槽 `0x0206 / 0x0226`），保留 `M12/M13/M14` 46/36/37 处双供静态差异；确认 `M14` 1080p 240.58 fps。
  - **主摄 `STX9500U`**：4 档双流 LOFIC（`M04/M12/M18/M27`，`LOFIC ISO 70–797`）+ `M38` 单路 RAW12 LOFIC；满血 16× 上限按档 `≤ ISO 797 / 300 / 199`；实锤 `M29` 主路实写起点为 `2.5× = ISO 125`。
  - **超广/前摄 `OV50M`**：`1× = ISO 50`，`M03` RAW14 双路 AG（`主路 ISO 50–319 / HCG ISO 125–797`），最大实码比 `15.9375:1`；前摄仅 `M01–M05` 带 PDAF，`M06` 1080p120。
- [x] **双语 `v2_unified` 14 列交互网页与中英双版 2160px 超清图验收通过**：
  - 交互网页 [Xiaomi17Pro_全镜头模式表_Astra版.html](Xiaomi17Pro_全镜头模式表_Astra版.html)：128 行、`中文 / EN` 一键切换 + `?lang=en` + 点击模式号直看中英双语 Fill I²C 写列，0 死链、0 外部请求；
  - 中文长图 [Xiaomi17Pro_传感器模式介绍图_Astra版.png](Xiaomi17Pro_传感器模式介绍图_Astra版.png)（`2160 × 13126 px`，77 行）与英文长图 [Xiaomi17Pro_Sensor_Mode_Atlas_EN_Astra.png](Xiaomi17Pro_Sensor_Mode_Atlas_EN_Astra.png)（`2160 × 13251 px`，77 行）均通过双 Chrome 进程像素级一致校验、46,777 字形零溢出（[verification.json](verification.json)）。

---

## 2. Not Started / Uncompleted / 未开始与待实机验证

- [ ] **小米 17 Pro 真机全镜头实测与 Camera2 枚举核对**：主摄 DCG 实时控模块已在同主摄 17 Pro Max 上实测生效，但小米 17 Pro 真机尚未运行 `dumpsys media.camera` 与四镜头逐档拉流验证。
- [ ] **主摄 LOFIC 双流实机抓流与对标 17 Ultra 的静态寄存器定性**：`VC[2,3] RAW12` LOFIC 流实机采集与静态溢出电容使能/黑电平寄存器逐位实测尚未开展。
- [ ] **长焦 `S5KJN5`（`M07` RAW12 DSG / `M14` 1080p240）与超广/前摄 `OV50M` 实机解锁与超频**：尚未开始副摄 `.bin`/`.so` 补丁、行频超频硬件墙探索与实拍像素纯净度验收。
