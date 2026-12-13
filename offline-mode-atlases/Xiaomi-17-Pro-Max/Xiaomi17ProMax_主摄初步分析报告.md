# Xiaomi 17 Pro Max（`popsicle`）主摄离线模式初版报告（待全固件补全）

> **重要范围声明**：本目录当前归档的 [Xiaomi17ProMax_模式表_Astra版.html](Xiaomi17ProMax_模式表_Astra版.html) 与 `2160 × 4942 px` [Xiaomi17ProMax_传感器模式介绍图.png](Xiaomi17ProMax_传感器模式介绍图.png) **仅基于早期主摄单独提取包（`STX9500U` 主摄 39 档模式 `M00–M38`）制作，缺少潜望长焦、超广角、前摄三颗副摄及全套 `com.qti.tuned.popsicle_*.bin` / `camera.qcom.core.so` 原厂调参核验**。  
> **下一步计划**：即将由 `gpt-6.3-astra` 重新从小米 17 Pro Max（`popsicle`）官方国行完整 OTA 固件中提取全 4 镜头全部 `sensormodule`、`sensor.so`、`tuned.bin` 与 `camera.qcom.core.so`，补齐为与 18 Pro Max / 18 Pro / 18 / 17 完全一致的 14 列全镜头金标准图谱与完整报告。

## 当前已核实主摄核心数据（`STX9500U`）

- **传感器与总线**：主摄与小米 17 Pro 同源思特威 `STX9500U`（50MP `8192×6144` 阵列，39 档主摄模式 `M00–M38`），支持 10 档 RAW14 DCG / LOFIC 模式（`M3/4/11/12/14/17/18/26/27/29`）及 `M38` 单路 RAW12 LOFIC。
- **分模式 DCG 16× 满血等效 ISO 边界**：
  - `M3 / M11 / M12 / M17 / M18 / M27`（HCG 上限 `255×`）：DCG 16× 满血至 **ISO 797**；
  - `M4 / M26`（HCG 上限 `96×`）：DCG 16× 满血至 **ISO 300**；
  - `M14 / M29`（ISZ，HCG 上限 `63.75×`）：DCG 16× 满血至 **ISO 199**。
- **LOFIC 模拟增益底限**：原厂钳位在 `1.40×`（可随主项目 `v2.2` 实时控制模块在 `1×–4×` 范围调节；该实时滑块模块已在小米 17 Pro Max 真机 MotionCam 实测验证 DCG16 暗部降噪生效，见主项目 `09_Xiaomi_17_Pro_Series_SM8850_STX9500U实时DCG/`）。
- **明确缺失项（待完整 OTA 补全）**：潜望长焦、超广角、前摄全部模式表与驱动回调回放、全镜头原厂 `ISO100Gain` 标尺与 `camera.qcom.core.so` 反汇编验证、以及全镜头 14 列双重 Chrome 渲染验收。
