# 11　实机完整案例：Xiaomi 17 Ultra（高通 SM8850 · OV50X LOFIC+DCG16 与全镜头解锁）

> [!IMPORTANT]
> **完整思维链与跨机型索引**  
> 本章记录 **OpenCamSilicon 第三个实机定版旗舰案例**（Xiaomi 17 Ultra / `nezha` / Qualcomm SM8850 / HyperOS `OS4.0.4.0.XPACNXM`）。  
> - 设备数据库四件套：[device.json](../devices/Xiaomi/17-Ultra/device.json) · [capabilities.json](../devices/Xiaomi/17-Ultra/capabilities.json) · [unlock-recipe.md](../devices/Xiaomi/17-Ultra/unlock-recipe.md) · [thought-chain.md](../devices/Xiaomi/17-Ultra/thought-chain.md) · [中文思维链](../devices/Xiaomi/17-Ultra/thought-chain.zh-CN.md)  
> - 完整工程源码与日志：[08_Xiaomi_17_Ultra_SM8850_LOFIC全镜头](../08_Xiaomi_17_Ultra_SM8850_LOFIC全镜头/README_项目进度.md)  
> - OV50X 全芯片寄存器与多传感器图谱：[OV50X 寄存器总览](../hardware-database/OmniVision/OV50X/README.md) · [S5KHPE](../hardware-database/Samsung/S5KHPE/README.md) · [S5KJN5](../hardware-database/Samsung/S5KJN5/README.md) · [OV50M](../hardware-database/OmniVision/OV50M/README.md)

---

## 1. 现象与核心目标

Xiaomi 17 Ultra 主摄搭载 1 英寸豪威 `OV50X`（Light Fusion 1050L，硬件 LOFIC 电容 + 14-bit DCG16），其余三摄分别为前置 `OV50M`（50MP）、超广角 `S5KJN5`（50MP）、潜望长焦 `S5KHPE`（200MP）。本项目通过 **X17U CamUnlock v1.0（默认档 `exp-12-60`）** 达成以下实机闭环：

| 镜头 / Camera ID | 传感器 | 实机验收成果 | 实测指标与边界 |
|---|---|---|---|
| **Camera 9（虚拟融合）** | `OV50X` Mode 5 双流 (`RAW14 DCG16 + RAW12 LOFIC`) | 默认 `exp-12-60` 16-bit RAW @ **54.6–60.2 fps** / `30.0 fps`，全 ISO 非线性 HDR & DCG16 底噪匹配纯线性双曲线实时切换 | `OK_FULL quad=256/256/256/256 err=0`；Adreno 840 展平 Vulkan Shader 与 CPU 重放 `err>1 = 0` |
| **Camera 2 / 0（主摄）** | `OV50X` (`0x565058`) | 物理 `Cam 2`：50MP `8192×6144` @ `30.0 fps`、`8K` `7680×4320` @ `30.0 fps`、`4K120` @ `120.2 fps`；逻辑 `Cam 0`：`4K60/120`；`Cam 5` ISZ `60fps` | 8K RAW14 DAG (`M31` `opClkHz=1,714,285,714 Hz` / `7.999999998 Gbps` PHY) 证实 `IPP_0 w:0 h:0` 硬件墙 |
| **Camera 1（前置）** | `OV50M` (`0x56504D`) | 50MP `8192×6144` RAW10 @ `11.0–11.5 fps`、`4K60`、`1080p120` | 四象限满幅 |
| **Camera 3（超广角）** | `S5KJN5` (`0x38E5`) | 50MP `8192×6144` RAW10 @ `12.0 fps`、`4K60`、`1080p240` (`228.3–239.7 fps`) | 四象限满幅 |
| **Camera 4（长焦）** | `S5KHPE` (`0x1B7E`) | 原厂相机双 IFE `2亿` (`16320×12288`, `47.6 MB`) 100% 原生无损；第三方 Camera2 50MP `8160×6144@24`、`8K@30.1`、`22MP@24.1`、`4K60/120` 全部 `OK_FULL` | 同进程与原厂 `2亿` 共存（`0x568ee0` & `0x5690a8` 双 NOP 放行 `82200002/81ba0000`）；严禁魔改 `camera.qcom.sm8850.so` |

---

## 2. 关键逆向突破与思维链复盘

### 2.1 OV50X `0x3280–0x3288` 929 寄存器 SRAM 引擎与每路位宽 `0x4697`
- 将内联模式 `M23`（1,124 寄存器）与 `(M5 显式 201 寄存器去 0x3288) ∪ (929 SRAM 地址)` 逐项比对，实现 **`1116 / 1116` 零对称差完全重合**，彻底解开 `B0..B4` 五组驻留 Bank。
- 定位每路位宽寄存器 `0x4697`：`0x1F` = `14+10`、`0x2F` = `14+12`（默认）、`0x3F` = `14+14`。

### 2.2 逐帧 `xiaomi.hdr.stg.exposureInfo` 校准与 DCG16 硅片暗噪定律
- 废弃误差达 `3×–15×` 的静态 LOFIC 缩放系数，在 `provider_exp.so` 中严格校验 `ACAMERA_TYPE_BYTE` 80 字节 `xiaomi.hdr.stg.exposureInfo`（缺失时显式降级为 DCG-only 绝不静默混入未校准高光），跨 ISO 50–797 与 `v84` 实测偏差仅 `0.00%..0.07%`。
- **实机 `10 µs` 未合成 DCG14 暗帧实测**：`ISO 50 σ_read = 1.228 ADU`（DCG14 `13.61` 档）、`ISO 100 = 2.007 ADU`、`ISO 200 = 3.560 ADU`，DCG16 硬件模拟增益顶位于 `ISO 797 (15.9375×)`，经验拟合 `σ_read(g) ≈ 0.45 + 0.78 * g`。
- **双曲线定标**：
  - **全 ISO 非线性 HDR（默认）**：`knee` 以下线性无损映射（ISO 50 暗部损失 `0.00 bit`），`knee` 以上 C1 保色对数压高光 + 高 ISO 延迟 LOFIC 融合区（`12000..15000` → `14739..16096`）。
  - **DCG16 底噪匹配纯线性 16-bit**：`step_cap = min(0.68 + 1.17 * g, 12.0)`，全 ISO 50–797 暗部动态范围损失严控在 `<= 0.125 stops`（ISO 50–400 约 `16.44` 档线性 DR，ISO 797 约 `15.82` 档）。

### 2.3 七大高通 SM8850 / Adreno 840 / 原厂共存致命坑点
1. **`enableFullsizeQuadRaw=1` 半幅清零**：CamX 覆盖表里开启该项会把 Mode 5 `y >= 1536` 清零；设为 `0` 后四象限立即可用且不影响三摄 50MP。
2. **Adreno 840 SPIR-V 奇数通道错编**：`linear16.comp` 中任何 `OpFunctionCall` 或 `OpBitFieldUExtract` 都会在 Adreno 840 产出 159 万像素误差；彻底展平内联并通过 `spirv-val` 后 1258 万像素 `err>1 = 0`。
3. **原厂 200MP 裁切根因**：SM8850 单 IFE 硬件宽度墙为 `14016 px`，原厂相机依赖 `16320 > 14016` 触发双 IFE 双条带；魔改 `camera.qcom.sm8850.so` 伪造 `16384` 会破坏双 IFE 切分。保留原厂 `camera.qcom.sm8850.so` 零挂载即可根治。
4. **原厂 `徕卡一瞬` 卡死与 SMMU Page Fault**：修改传感器 `.bin` `+0x130` 能力对会误导原厂私有模式匹配，且 `libchifeature2.so` 与 `com.qti.chi.override.so` 为双孪生加载。将全部 13 个 `.bin` `+0x130` 恢复 100% 原厂 OS4，并给两个 CHI 孪生库同步加装 `.bss [0x7c2878] bit 2` 门控代码洞后彻底根治。
5. **原厂 `2亿` 退化 50MP 根因（`exposeXiaomiFullSizeForQCFA=1` 双杀）**：`QCFA=1` 虽为第三方暴露了 AOSP `d0014..d0017` MaxRes，但同时在 `camera.qcom.core.so` 的 `0x568ee0`（前摄）和 `0x5690a8`（后摄）跳过写入 `quadra_cfa (82200002)` 与 `xiaomi.scaler (81ba0000)` 的 `16320×12288` 条目，导致小米 `PixelModule` 找不到 200MP 镜头而退回主摄 `cid=2`（50MP）。将 `0x568ee0` 与 `0x5690a8` 双双改 `NOP` 即可让 AOSP MaxRes 与小米 200MP 元数据双双共存。
6. **100GB+ 离线日志膨胀根治**：关闭 `enableTxtLogging=0`、`offlineLogNumber=0`、`enableXiaomiBinLogging=0` 等开关，配合 `cleanup-logs.sh` 原地截断写回（不破坏守护进程打开的 inode），实机复检 `offlinelog=7.5 KB`、`cleanup-logs.sh` 汇总 `498 KB`。
7. **ODM 链接命名空间与无卡顿交互**：`provider_exp.so` 严禁链 `-landroid`，必须按 `-ldl -lnativewindow -lvulkan -lbinder_ndk -llog -Wl,-z,defs` 链接；`control-service.sh:scan_others()` 单次 `grep -a -l -F` 提速 ~400×，切档时间由 `59s` 缩短至 `34s`；重构离线暗黑 WebUI、苹果比例 `26dp` 连续圆角零滚动悬浮窗 App 及通用 `Camera9FilterHook`。

---

## 3. 延伸阅读与原始证据
- [详细跨机型移植与逆向教程（OV50X / LOFIC / Vulkan / SM8850）](../08_Xiaomi_17_Ultra_SM8850_LOFIC全镜头/02_逆向分析与思维链/GENERAL_PORTING_AND_RE_TUTORIAL.md)
- [Round 1–10 完整研发、排障思维链、Astra 终审与真机验证日志](../08_Xiaomi_17_Ultra_SM8850_LOFIC全镜头/02_逆向分析与思维链/VERIFICATION_AND_COT_LOG.md)
- [Camera2 实机矩阵与 Round 10 单进程联合验收报告](../08_Xiaomi_17_Ultra_SM8850_LOFIC全镜头/02_逆向分析与思维链/LIVE_VERIFY_cam_matrix_report_phase2_final.md)
- [返回跨平台案例索引](案例索引.md) · [返回通用主手册](README.md)
