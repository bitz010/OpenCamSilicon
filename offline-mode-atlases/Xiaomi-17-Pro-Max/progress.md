# Xiaomi 17 Pro Max (`popsicle` · SM8850) 离线逆向进度日志 / Progress Log

> **Last Updated**: 2026-12-13  
> **Verification Status**: `offline_only`（**当前仅主摄初版模式表，副摄与完整 OTA 调优尚未补全**；主摄实时 DCG16 滑块实拍见主项目 `09_Xiaomi_17_Pro_Series_SM8850_STX9500U实时DCG/`）

---

## 1. Completed / 已完成

- [x] **主摄 `STX9500U` 39 档（`M00–M38`）模式表解码与初版图谱**：完成主摄模式表 HTML（[Xiaomi17ProMax_模式表_Astra版.html](Xiaomi17ProMax_模式表_Astra版.html)）与 `2160 × 4942 px` 介绍图（[Xiaomi17ProMax_传感器模式介绍图.png](Xiaomi17ProMax_传感器模式介绍图.png)）。
- [x] **主摄分模式 DCG 16× 满血 ISO 边界核实**：区分不同模式 HCG 物理模拟上限（`255× → ISO 797`、`96× → ISO 300`、`63.75× → ISO 199`）与 ISP 数字增益，并在真机 MotionCam 中验证实时 DCG16 滑块生效。

---

## 2. Not Started / Uncompleted / 未开始与待全固件补全

- [ ] **完整官方 OTA 相机固件拉取与校验（最高优先级）**：当前只有主摄单模块提取包，**缺少潜望长焦、超广角、前摄全部 `sensormodule` / `sensor.so`、全套 `com.qti.tuned.popsicle_*.bin` 及 `camera.qcom.core.so`**，即将由 `gpt-6.3-astra` 重新拉取官方完整 OTA 补全。
- [ ] **升级为全 4 镜头 14 列 Astra 金标准图谱**：补全四镜头全 selector 模式表、ARM64 `Calculate → Fill` 串联回放、真实 `ISO100Gain` 标尺与 Chrome 双重渲染 `exactSecondRender: true` 验收。
- [ ] **LOFIC 双流融合、50MP / ISZ / 视频流与超频压测**：尚未开始。
