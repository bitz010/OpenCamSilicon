# 逆向思维链与排障日志 — Xiaomi 17 Ultra (`nezha`, 高通 SM8850)

## 1. 观察到的现象与初始基线
- **目标硬件**：Xiaomi 17 Ultra（代号 `nezha`，骁龙 8 至尊版 Gen 5 / SM8850，HyperOS `OS4.0.4.0.XPACNXM`，Android 16），包含 `OV50X` 1 英寸 LOFIC+DCG16 主摄（`ID 0`）、`OV50M` 50MP 前置（`ID 1`）、`S5KJN5` 50MP 超广角（`ID 3`）、`S5KHPE` 200MP 潜望长焦（`ID 4`）与虚拟融合相机 `Camera 9`。
- **初始基线痛点**：
  1. 早期 `exp-12-60` / `exp-14-60` 存在下半幅清零（双象限）、暗部相对 DCG16 明显量化断层与静态倍率偏差 `3×–15×` 问题。
  2. 为尝试第三方 200MP 而魔改 `camera.qcom.sm8850.so`（将单 IFE 宽度上限 `14016 → 16384`），导致原厂相机 200MP 照片裁切异常，且第三方 `OpMode 0x0` 依旧无法出图。
  3. 长期开启后 `/data/vendor/camera/offlinelog/` 与 `camera-preflight.*` 静默膨胀达数十 GB 至 100+ GB。
  4. 切档耗时 ~59s，且 WebUI 因 CSS `[hidden]` 被覆盖及同步 `ksu.exec` 阻塞导致“切换中”转圈卡死，旧版悬浮窗直角裁切且未同步 `HDR` 曲线名。

## 2. 跨机型不变锚点与核心推导
- **OV50X 929-Reg 快速切换 SRAM 引擎全解码**：将 1,124 寄存器内联模式 `M23` 与 `(M5 显式 201 寄存器去掉 0x3288) ∪ (929 SRAM 地址)` 做对称差，达成 `1116 / 1116` 零误差精确重合，彻底解开 `B0..B4` 五组驻留 Bank 及每路位宽控制寄存器 `0x4697`（`0x1F`=14+10、`0x2F`=14+12、`0x3F`=14+14）。
- **逐帧硬件倍率校准**：解析 `xiaomi.hdr.stg.exposureInfo`（80 字节 `ACAMERA_TYPE_BYTE`）确认 Mode 5 为单曝光 LOFIC（偏移 `+0x10` `main_exp_ns`，`lines = max(1, round(main_exp_ns / 30681.42))`），实机跨 ISO 50–797 与基准 `v84` 偏差收敛至 `0.00%..0.07%`。
- **实机硅片暗噪定律与底噪匹配纯线性**：在实机抓拍未合成 `10 µs` 暗帧，实测 `ISO 50 σ_read = 1.228 ADU`（DCG14 `13.61` 档，4 个 LSB 全活）、`ISO 100 = 2.007`、`ISO 200 = 3.560`，建立线性底噪定律 `σ_read(g) ≈ 0.45 + 0.78 * g`（直达 DCG16 模拟封顶 `ISO 797 / 15.9375×`）。通过 `step_cap = min(0.68 + 1.17 * g, 12.0)`，将全 ISO 纯线性暗部动态范围损失严格压在 `<= 0.125 stops`。

## 3. 排除的分支与致命坑点复盘
- **彻底撤除全部 200MP 补丁（`camera.qcom.sm8850.200mp.so` 与 `S5KHPE` M00 `[4]->[0]` 改写）**：原厂 CamX 依赖 `16320 > 14016` 触发双 IFE 条带切分，且原厂 200MP 模式显式查找 `M00` 的 `REMOSAIC [4]`（`sid=559`）；伪造宽度或改写 `M00` 均会破坏原厂 200MP 且第三方普通流仍因单路 IPP 溢出不可用。现已彻底移除 `sm8850` 挂载、从原厂 OS4（`1,202,878 B`）重建 `tele_i_m24_dt45_fix.bin` 严格保持 `M00=(1, 559)`，并将 `camera.qcom.core` 更名为 `camera.qcom.core.highres_hfr.so`，同时在打包器中加入硬断言防回流。
- **排除 `enableFullsizeQuadRaw=1`**：A/B 单变量实测证实该开关会把 Mode 5 `y >= 1536` 清零；设为 `0` 后立即恢复完整 `4096×3072` 四象限且保留其余三摄 50MP/200MP。
- **排坑 Adreno 840 SPIR-V 奇数通道错编**：着色器中存在 `OpFunctionCall` / `OpBitFieldUExtract` 时 Adreno 840 产出 159 万像素错误；完全展平内联（`bad_ops = 0`，`spirv-val` 通过）后 1258 万像素与 CPU 逐像素重放误差降至 `err>1 = 0`。
- **排坑 ODM 链接命名空间**：`provider_exp.so` 误链 `-landroid` 会触发 `vendor.qti.camera.provider-service_64` `dlopen` 失败；改链 `-lnativewindow -lvulkan -lbinder_ndk -Wl,-z,defs` 后即刻加载成功。
- **排坑事务日志与日志裁剪**：将用户可改的 `fusion-engine` 移出不可变 `v85-transaction/rows` 避免改后端触发守护回滚；日志裁剪改为原地截断写回（`cat "$tmp" > "$f"`）避免守护进程持有已 unlink 的旧 inode。
- **排坑原厂相机 6.7 启动卡死（`Camera9FilterHook`）**：旧版 `CurrentCameraEnumerationHook` 仅对 5 个硬编码 APK SHA-256 过滤虚拟 ID 9，导致原版 `6.7.000280.0` 读到 10 个镜头（`!= usableCameraIdNum 9`）直接卡死；新增不限版本的 `CameraManager.getCameraIdList()` / `getCameraIdListNoLazy()` 过滤 Hook 后 `372 ms` 秒开。
- **排坑原厂相机切焦段花屏、`徕卡一瞬` 卡死与内核 SMMU Page Fault**：改写传感器 `.bin` 的 `+0x130` 能力对会污染小米私有 `OpMode` 的模式选择并触发 SMMU 越界，且 HyperOS 4 同时加载 `/odm/lib64/hw/com.qti.chi.override.so` 与早加载孪生库 `/odm/lib64/libchifeature2.so`。最终将全部 13 个传感器 `.bin` 的 `+0x130` 能力对 100% 回归原厂 OS4（第三方高分/高帧枚举全由 `camera.qcom.core.highres_hfr.so` 代码洞完成），双孪生 CHI 库同步打补丁并按 `.bss [0x7c2878] bit 2` 严格隔离原厂与第三方会话，彻底消灭卡死与 SMMU 页表故障。
- **排坑原厂相机 `2亿` 模式退化 5000 万（`cid=2` 而非 `cid=4`）**：
  1. 先在 `camera.qcom.core.highres_hfr.so` 写入 `w28 <= 8192` 门控代码洞（`0x54d9c0..0x54d9d8`）保护 `16320×12288` 走原厂过滤，再经单变量 A/B 锁定 `exposeXiaomiFullSizeForQCFA=1`（`StaticSettings+0x8e8`）是导致 `PixelModule (mid=175)` 误选主摄 `cid=2` 的唯一开关；但删掉它会导致第三方 Camera2 `>4096` 缺失 `d0014..d0017` 而全报 `FAIL_SESSION (-10000)`。
  2. 全量 Diff `QCFA=0` 与 `QCFA=1` 的 `dumpsys media.camera` 查明真相：`exposeXiaomiFullSizeForQCFA=1` 把全部后置摄像头的 `org.codeaurora.qcamera3.quadra_cfa.availableStreamConfigurations (82200002)` 整表清为 `<ABSENT>`，并删掉长焦 `vendor_qti/4` 在 `xiaomi.scaler.availableStreamConfigurations (81ba0000)` 中的 `[33/34/35 16320 12288]`——而小米原厂相机 `PixelModule` 正是查这两张表选长焦 200MP 的！
  3. 反汇编定位前摄循环 **`0x568ee0`**（`cbnz w3, #0x568ebc`）与后摄循环 **`0x5690a8`**（`tbz w10, #0, #0x56906c`），在 `camera.qcom.core.highres_hfr.so`（终版 SHA-256 `413e9dd3f523de6f44921c2cd6234a68624dea90d0f135ff635a3aee0fc0a55f`）中双双改为 `NOP` 并保留 `exposeXiaomiFullSizeForQCFA=1`。最终在同一 `vendor.camera-provider` 进程（`PID=27479`）中实现原厂 `2亿`（JPEG SOF `16320×12288`, `47.6 MB`）+ `徕卡一瞬`（`4096×3072`, `23.1 MB`）与第三方全镜头 50MP/8K/60–240fps/Cam 9 60fps 零崩溃、零 SMMU 故障共存！

## 4. 硬件物理墙与边界定界
- **8K RAW14 DAG（`M31`, `7680×4320`）**：即便精确对齐 Bank4 LUT、DAG 标量并修正 `opClkHz = 1,714,285,714 Hz`（C-PHY `7.999999998 Gbps / 3500 Msps`，内核 `dmesg` 证实 `SOF → 18.394 ms → EOF`），高通 `CSID[2] IPP_0` 仍测得 `Actual[h:0 w:0]`。首要硬件假设：需要豪威未随 ROM 下发的专用 8K-DAG SRAM 微码。标准 8K RAW10 @ `30.0 fps` 则 100% 可用。
- **SM8850 单 IPP 200MP 墙**：单 IFE 宽度上限 `14016 px`，200MP 必须走原厂相机双 IFE 条带管线。
- **OV50X DCG16 模拟增益顶**：实机确认 `ISO 797`（`15.9375×`）。

## 5. 最小实机验证闭环
1. 通过 `ksud module install` + `runtime-control.sh force-apply exp-12-60` 干净部署默认档，确认 `ready: true`、`recoveryPending: false`、`mount | grep sm8850` 为空，并记录初始 `PID_BEFORE` 与 `TB_BEFORE`。
2. 在原厂相机内依次轮巡 `0.6x/1x/2x/3.2x/4.3x/8.6x`、实拍 `2亿`（校验 JPEG SOF = `16320×12288`，约 `47.6 MB`）与 `徕卡一瞬`（`4096×3072`，约 `23.1 MB`），确认零卡死零 SMMU 页表故障。
3. 在**同一 `vendor.camera-provider` 进程内**（`PID_FINAL == PID_BEFORE`，`TB_FINAL == TB_BEFORE`）运行无头 `cam2_matrix_probe` 覆盖 `Cam 9 (60/30fps, fmt=32)`、`Cam 0 (60/120fps)`、`Cam 1 (60/120fps/50MP)`、`Cam 2 (60/120fps/50MP/37MP/8K/5.9K)`、`Cam 3 (60/240fps/50MP)`、`Cam 4 (60/120fps/50MP/22MP/37MP/8K)` 与 `Cam 5 (ISZ 60fps)`，全部 `OK_FULL quad=256/256/256/256 err=0`。
4. 核验 `cleanup-logs.sh status` 日志总计 `< 1 MB`（实机复检 `498 KB`，`offlinelog=7.5 KB`、`aftersalelog=7.5 KB`、`preflightCount=0`），核验苹果圆角悬浮窗 `X17-Control.apk` 零滚动零裁切，核验 `runtime-control.sh stock` 完整回滚挂载与 `vendor.camera.aux.packagelist`。
