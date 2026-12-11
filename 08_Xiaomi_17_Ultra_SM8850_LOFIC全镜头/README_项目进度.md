# Xiaomi 17 Ultra (`nezha`, SM8850 / HyperOS OS4) 项目进度与 X17U CamUnlock v1.2.0 发布说明

> **设备四件套与思维链**：[device.json](../devices/Xiaomi/17-Ultra/device.json) · [capabilities.json](../devices/Xiaomi/17-Ultra/capabilities.json) · [unlock-recipe.md](../devices/Xiaomi/17-Ultra/unlock-recipe.md) · [thought-chain.md](../devices/Xiaomi/17-Ultra/thought-chain.md) · [中文思维链](../devices/Xiaomi/17-Ultra/thought-chain.zh-CN.md)  
> **未完成项与社区接力清单（必看）**：[TODO_ROADMAP.md](TODO_ROADMAP.md)  
> **通用教程完整案例章**：[11 · Xiaomi 17 Ultra SM8850 OV50X LOFIC+DCG16 与全镜头解锁](../01_通用移植教程/11_实机完整案例_Xiaomi_17_Ultra_SM8850_OV50X_LOFIC与全镜头解锁.md)

## 当前定版（X17U CamUnlock v1.2.0 · 2026-12-11）

- **离线刷机包（GitHub Release `v1.2.0` 附件，本地暂存于 `.gitignore` 忽略目录 `03_KSU模块与发布包/staged_module/`）**：
  - 文件：`x17u-camunlock-v1.2.zip`（本地镜像同为 `x17u-camunlock-v1.0.zip`）
  - 大小：`29,877,918` bytes
  - SHA-256：`2104e705479d8b206b7bd7aaa17d9f303fea086523bc5071a092af63746f2db1`
- **v1.2.0 核心新增与实拍修复（Round 11）**：
  1. **全 ISO (50 ~ 800) 真 HDR 非线性曲线重调**：经晴天户外实拍 ISO 50 与 ISO 800 对比 DNG 验证，修复旧版 `ref=1.0×, knee=0.50` 晴天中间调以上发灰发平、以及高 ISO `ref=3.7×` 阳光砖墙漂白问题。新公式 `ref_mult = 3.0 * g^0.30`（`3.00× -> 6.89× DCG`）、`knee_ratio = 0.62 - 0.22 * log2(g)/4`（`0.62 -> 0.40`）、取消 `38×` 截断完整吃下 `13.14× ~ 210.2×` 全量 LOFIC 高光，并改用码值空间无溢出位打包（`knee_codes | (width_codes << 16)`）。
  2. **Camera 9 ISO 硬件上限对齐**：覆写 `ACAMERA_SENSOR_INFO_SENSITIVITY_RANGE = [50, 800]`、`ACAMERA_SENSOR_MAX_ANALOG_SENSITIVITY = 800`，请求侧自动限幅至 800（实机硬件落在 797 纯模拟增益），HDR 与线性曲线增益上限统一锁死 `g <= 16.0`。
  3. **16-bit 纯线性避坑优化（`+15 EV` 极限欠曝实测抓出整数共振坑）**：实拍 `ISO 50, 1/5000s` 拉 `+15 EV` 发现 `step=1.85` 因 `1/1.85 = 0.54 > 0.5` 将 45% 暗部 `±1 ADU` 噪点放大 85%（真实损失 `0.69` 档）；调整为 `step_cap = min(0.55 + 0.95*g, 12.0)`（ISO 50 为 `1.50`），损失砍半至 `<=0.25` 档并保留 `+2.66 EV` 纯线性高光。
  4. **新增 32-bit IEEE 浮点纯无损线性 DNG 悬浮窗一键直出**：新增 `float32_dng.h` + `payload/x17floatd`（`SO_PEERCRED` 仅放行 `X17-Control` UID）+ `float-dng.sh` + 悬浮窗 `204×260dp` 苹果圆角新布局（内置 **`◉ 32-bit 无损抓拍`** 按钮），实机已验证可用：暗部 `0.000` 损失 + 吃满 100% LOFIC 高光，自动写入 `BaselineExposure` 与小米 17 Ultra OV50X 色彩矩阵，自动搬运至 `/sdcard/DCIM/X17-FloatDNG/` 且 `/data` 零残留。
- **诚实说明与未完成清单（严格区分 RAW 流 vs 视频流，详见 [TODO_ROADMAP.md](TODO_ROADMAP.md)）**：
  - ⚠️ **视频流（YUV / 录像流）**：目前视频流**一个都没有改**，与原厂完全一模一样；
  - ⚠️ **RAW 流已知卡死与未完成项**：片门全开 60fps (`4096×3072 @ 60fps`) RAW 流虽有菜单选项，但实机打开会卡死（日常稳态请用 `30fps`）；高像素/高帧率 DCG 或 LOFIC RAW 流也尚未落地；
  - 🚧 **待社区接力**：低分辨率高帧率（`1080p/720p 240/480fps`）、`50MP/8K` GPU 实时超采样 `12.5MP/4K` 全彩视频流、传感器超频、免 Root 厂商私有会话（`rawr` 操作码）与第三方双 IFE 2 亿像素等均已写入 [TODO_ROADMAP.md](TODO_ROADMAP.md)。

## 历史里程碑（Round 1–10）

1. **Camera 9 全四象限 16-bit RAW**：定位并修复 `enableFullsizeQuadRaw=1` 导致下半幅清零与 Adreno 840 SPIR-V 奇数通道错编（展平内联，零 `OpFunctionCall`、零 `OpBitFieldUExtract`）。
2. **全部 13 个传感器 `.bin` `+0x130` 能力对回归原厂 OS4 + 原厂相机零冲突共存**：撤除 `camera.qcom.sm8850.200mp.so`，补丁孪生库 `com.qti.chi.override.isz.so` + `libchifeature2.isz.so` 加装 `.bss [0x7c2878] bit 2` 门控洞，并在 Core 放行 `0x568ee0`/`0x5690a8` 恢复原厂 2 亿 (`16320×12288`) 与 `徕卡一瞬`。
3. **100GB+ 日志膨胀根治**：关闭 CamX 离线文本/二进制日志，新增 `cleanup-logs.sh` 原地裁剪，实机从 `23.57 GB` 清理并稳态保持 `<1 MB`。
4. **WebUI + 苹果圆角悬浮窗 + 版本无关原厂相机 ID-9 过滤 (`Camera9FilterHook`)**：完整兼容原版 6.7 相机。

## 目录索引

| 目录 / 文件 | 内容说明 |
|---|---|
| [TODO_ROADMAP.md](TODO_ROADMAP.md) | 实事求是的已验证状态表 + 未完成/已知卡死/社区接力清单（视频流、60fps 卡死、低分高帧、超采样、超频、免 Root 会话） |
| [02_逆向分析与思维链/](02_逆向分析与思维链/VERIFICATION_AND_COT_LOG.md) | 完整 Round 1–11 研发/排障思维链与真机验证日志、通用移植教程、单进程实机矩阵、非 Root 厂商私有会话分析与逆向脚本 |
| [03_KSU模块与发布包/](03_KSU模块与发布包/module_src/README.md) | 纯文本开源 KernelSU 模块脚本（含 `float-dng.sh`）、13 档 `.plan` 模板、WebUI 源码与打包脚本（零原厂二进制） |
| [04_原生Provider与悬浮窗源码/](04_原生Provider与悬浮窗源码/controller-app/README.md) | `provider_exp.so`（含 `float32_dng.h`、`x17floatd.cpp`）C++17 / Vulkan / GLSL 源码与苹果圆角悬浮窗 `X17-Control` Java 源码（零私有密钥） |
