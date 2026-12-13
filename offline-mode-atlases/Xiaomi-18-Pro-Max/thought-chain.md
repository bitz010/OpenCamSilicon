# Xiaomi 18 Pro Max (`madrid`) — 离线逆向思维链与排坑日志

## 1. 现象与基线诊断（Phenomenon & Baseline）
- 目标为官方国行 OTA `OS4.0.36.0.XEOCNXM`（高通 SM8950 `art`，Chromatix 7.0.0），在无真机条件下，需要对全部 4 颗镜头、9 个传感器模组（含主摄 4 变体 `wide_a/b/c/d`）、13 张 `sensorVersion` 表共 **281 档模式** 建立零遗漏的 14 列硬件模式图谱，并查明 18 系列中究竟哪颗芯片真正支持硬件 LOFIC 及完整控制寄存器与倍率模型。
- 初始解包即发现主摄存在两组完全不同的 ChipID：`wide_a/b` 为 `0xBF89`（27+26 档，`maxAnalogGain=128×`），而 `wide_c/d` 为 `0xBFA1`（27+27 档，`maxAnalogGain=32×`），且对应的 `com.qti.tuned.madrid_wide_c/d.bin` 比 `wide_a/b` 多出 `6,743,782 B`。

## 2. 逆向锚点与推理过程（Reverse-Engineering Anchors & Deduction）
- **原厂 ISO 标尺锚点**：从全部 9 份 `com.qti.tuned.madrid_*.bin` 定位 `aecxarbitration → ISO → previewISO100Gain`（目录 hash `0xA6D760AFE8EFA89B`），并反汇编 `camera.qcom.core.so`（`0xF189A8 / 0xFA5EB4 / 0xFA5FF8 FCVTAS`），实锤主摄/超广/前摄 `ISO100Gain = 2.0`（`1× = ISO 50`），HP5 长焦 `ISO100Gain = 5.0`（`1× = ISO 20`）。
- **真 LOFIC vs DCG+VS 硬件锚点**：将原版 `com.qti.sensor.madrid_wide_c/d.so`（20 个函数、2,971 条指令全扫描）接入 Unicorn 串联回放 `CalculateExposure@0x402C → FillExposureSettings@0x502C`（C/D 各 60,180 次）：
  - `M04 (纯 DCG)` 每帧写 **14 个寄存器**；
  - `M05 (DCG+VS)` 每帧写 **21 个寄存器**，包含独立短快门曝光时间 **`0x3E22 / 0x3E04 / 0x3E05`**，短路增益下限 `0x0080 (1×)`；
  - **`M06 / M12 / M17 (真 LOFIC，枚举 `DCGCOMBINELOFIC`)`** 每帧固定写 **18 个寄存器**，**完全不写 `0x3E22/04/05`**（单次曝光电荷溢出铁证），LOFIC 通路 `0x3E12/13` 浮点底限 `1.17f` → 实写底码 `0x0095 (149/128 = 1.1640625×)`，反解回报 `0x0096 (150/128 = 1.171875×)`，上限 `M06/M12 = 16× (0x0800)`、`M17 type 8 = 8× (0x0400)`。
- **LOFIC 增益倍率公式锚点**：反汇编 `0x4C5C / 0x4CC0` 与 `.rodata 0x868` 并用 Unicorn 捕获 `Invalid HDR decline ratio` 日志实参，证实 `hdrDeclineRatio` 不是固定 1–4×，而是动态衰减倍率：`C < 1.000001` 回退 `1.0×`，否则上限为 **`V / 1.17f`**（例如 `V=4, C=4/8` 时钳位到 `3.41880345×`）；三路耦合下 `HCG / LOFIC` 模拟码比最高可达 `54.98×`。`ConvertSensorCGRatio@0x67D8` 仅做 OTP 校准换算（默认 `CGRatio=2.5`、`LoficRatio=9.7`），不直接写增益。

## 3. 排除的路径与踩坑记录（Ruled-Out Paths & Pitfalls）
- **踩坑 1：直接整包下载 6 GB `odm.img` 频繁断流**：改写按需分页的 Sparse EROFS HTTP Range 提取器，仅拉取所需块即在 71 秒内集齐全部 167 份原厂相机文件。
- **踩坑 2：GNU `objcopy --dump-section` 就地改写原版 `.so` 的坑**：早期直接对原文件运行 `objcopy --dump-section .gnu_debugdata=...` 导致 GNU binutils 顺带将 `SHT_ANDROID_RELA` 重写为 `SHT_RELA` 并改变了 ELF 尾部对齐。发现后立即从 OTA 字节级恢复全部 9 份原版 `.so` 并留存逐段取证，确保 167/167 SHA-256 恢复 100% 一致。
- **踩坑 3：初版差分遗漏 `M05 vs M06` 纯净对照与 `preModeSettings` 反例**：早期直接把 `M02/M04/M06/M08` 混排，既掩盖了 `M05(DCG+VS)` 与 `M06(真LOFIC)` 的纯净差分，又漏掉了 `v0 M15/M16/M17` 前置的 **2,165 写 `preModeSettings`**。重新用 `v1` 完整表做严格隔离后，精准分离出 260 个三档真 LOFIC 共变地址（含 `0x3250: 00→FF`、`0x32BA/BB: 01/F6`、`0x4F7F: 56→CD`），并排除了 `0x3287`（M04 与 LOFIC 均为 `92`，非 LOFIC 独占）和 `v0 M15/16` `preModeSettings` 写入 `0x3250=FF` 的单开关误判。
- **踩坑 4：误把 `tuned.bin` 增量或关闭的 HybridHDR 当成 LOFIC 亮度曲线**：逐段拆解 `wide_c/d` 多出的 `6,743,782 B` 发现增量主要在 `ltm212 / lenr102 / colorlut20`；常规 `aecxhdrsensor` 中 `enableHybridHDR=0`，167 份归档中不存在独立 `MI_AEC` 亮度门限表，故诚实留空不臆造。

## 4. 硬件物理边界与改写限制（Hardware Walls & Patching Limits）
- **芯片分界**：18 系列中**仅 18 Pro Max 的 `0xBFA1 (wide_c/d)` 具备硬件 LOFIC**；本机 `wide_a/b (0xBF89)` 以及 18/18 Pro 均无硬件 LOFIC。
- **动态增益上限**：`wide_c/d` 主路 DCG 档 `HCG 2–64× / LCG 1–32×`（DCG16 首次打满在常规档为 **ISO 200**，ISZ 纯 DCG `M11` 为 ISO 162.5/163，ISZ DCG+VS `M08` 为 ISO 100）；`M23` 4K120 在 C/D 实写双组 AG，而在 A/B 仅写单组 AG。
- **`.text → .plt` 代码空洞墙**：`wide_a/b` 为 **0 B**，`wide_c/d` 仅 **4 B** 对齐间隙，无法像 17 Pro 那样塞入尾部跳板。已通过 Unicorn 验证在 `0x478C`（DCG 比率）、`0x4BCC`（HDR 衰减请求）、`0x4D40`（LOFIC 模拟增益目标）做原位定值修改可行；若需实机滑块热调，必须走控制参数传递或 ELF 新增 `PT_LOAD` 扩段。

## 5. 最小验证闭环（Minimal Verification Loop）
1. 原厂固件完整性：167/167 文件 SHA-256 校验通过，9 份模组 BIN CRC64 通过。
2. 192,347 条 BIN 原始寄存器记录全量复核；`wide_c` 与 `wide_d` 各完成 60,180 次 `Calculate → Fill` 串联回放（`R/D/H/L/S` 100% 校验），并验证 3 处 Unicorn 原位补丁生效（8/8 自动化测试通过）。
3. 交付图表自动验收（`v2_unified` 中英双语版）：HTML 281 行 / 3,934 格 / 34,638 项双语值核对 + 562 次 Fill 抽屉对账全过，0 死链、0 外部请求；中文长图 `2160 × 29776 px`（173 行）与英文长图 `2160 × 29761 px`（173 行）均经两轮独立 Chrome 进程渲染像素 SHA-256 完全一致，全计 112,486 字形零裁切、零溢出（[verification.json](verification.json)）。
