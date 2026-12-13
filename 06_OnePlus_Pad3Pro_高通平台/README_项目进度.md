# OnePlus Pad 3 Pro · 项目进度

<a name="pad3pro-v11-release"></a>

## v1.1 发布与双摄高帧率 RAW16 验收

模块标识为 `version=v1.1`、`versionCode=110`。ZIP SHA-256 为 `282b07a7c0dcc728665cdd8520c65d8d3fadc0573a0a4a878bffb1a0c1db418a`。`rebuild_pad3pro_v10.py --self-test` 已通过全量 36 项回归，四个核心 payload 与 v1.0 逐字节一致。升级后的 `padcam.sh` 在启用时保存先前值并设置 `persist.vendor.camera.maxRAWSizes=55`，在关闭或启用失败时恢复属性。 v1.1 ZIP · SHA-256 清单 · [构建器](03_KSU模块与发布包/rebuild_pad3pro_v10.py) · 热切换脚本

| 镜头 | RAW16 尺寸 | `availableMinFrameDurations` | 帧数 | `HW_FPS` | `DT` | 丢帧 / 采集失败 | 像素抽样 |
|---|---:|---:|---:|---:|---:|---:|---|
| 后摄 | 4160×2336 | 17,857,142 ns | 50 | 56.000000 | 17.857135–17.857187 ms | 0 / 0 | 桌面全黑暗底 `mean=64.46, std=6.22`，统计正常 |
| 前摄 | 3264×1840 | 17,187,500 ns | 50 | 58.181818 | 17.187500 ms（零抖动） | 0 / 0 | 室内光 `mean=105.60, std=21.89`，`PIXEL_INTEGRITY=PASS` |

原厂 `com.oplus.camera` 热共存测试正常启动，`PID 20835`，无崩溃。`padcam.sh off` 在先前未设值时通过 `/data/adb/ksu/bin/resetprop --delete persist.vendor.camera.maxRAWSizes` 删除属性，有先前值时恢复该值。回到原厂基线后，Camera2 恢复单 RAW 尺寸。

CamX 的 `InitializeScalerStaticCaps` 动态生成 Camera2 RAW 尺寸。属性设为 55 后沿用原厂 `camera.qcom.core.so`，对全部 ≤60 fps 的 sensor mode 暴露 RAW16、RAW10 和 RAW_PRIVATE。>60 fps 的 2×2 Bin 档仍仅用于高速视频。天玑 MT6985 的 122 个 HAL `.so` 对 `maxRAWSizes` 扫描为 0 命中，多比例和全像素 RAW16 由 `libmtkcam_metastore.so` 的 `0xd000a` / `0xd000b` 静态表与 sensor 表联动交付。 [双平台反汇编与实机对照](../01_通用移植教程/10_实机完整案例_OnePlus_Pad3Pro_高通SM8850与思特威超频.md#pad3pro-v11-raw16) · [跨机型定位方法](../01_通用移植教程/00_逆向思维链与跨机型排障方法论.md#raw-size-metadata-path)

<a name="pad3pro-v10-release"></a>

## v1.0 发布与实机验收

`PLK110` / `OP611FL1` / `OPD2513`，Qualcomm SM8850P `canoe`，后摄 SC1320CS、前摄 SC820CS。2026 年 12 月 8 日最终发布包实机 **7/7 生产模式通过（100%）**，七档均达到目标帧数并通过像素判定，掉帧标记、采集失败均为零。安装、前摄两条回切路径、后摄 4 s 与前摄 240 ms 长曝及热开关也有通过记录。原相机记录到启动 Intent 和进程 PID，当时无活动相机客户端。

[完整实机案例](../01_通用移植教程/10_实机完整案例_OnePlus_Pad3Pro_高通SM8850与思特威超频.md) · [原厂逆向](02_逆向分析与思维链/sensor_re_report.md) · 实机验收报告 §1–7

### 四文件载荷

| 文件 | 生效位置与职责 |
|---|---|
| `CameraHWConfiguration.config` | `/odm/etc/camera/`，为后摄追加 `42/56/84/120`、前摄追加 `43/58/87` 的整数固定 FPS 请求档 |
| `com.qti.sensormodule.icelandmain.bin` | `/odm/lib64/camera/`，后摄 PLL、模式时序与曝光增益上限 |
| `com.qti.sensormodule.icelandfront.bin` | `/odm/lib64/camera/`，前摄 PLL、逐模式 FLL 与 `maxLineCount=32700` |
| `com.qti.sensor.icelandmain.so` | `/odm/lib64/camera/`，为后摄计算并写入最高 32× 模拟增益 |

`customize.sh` 做设备和原厂基线校验，`service.sh` 负责开机启用，`padcam.sh` 负责热切换和状态，`uninstall.sh` 调用回退路径。实机挂载数为 `4/4`，后摄实际映射与载荷库哈希一致。前摄原厂库的实机映射哈希见报告 §2。

[构建器及脚本定义](03_KSU模块与发布包/rebuild_pad3pro_v10.py) · 挂载及 Bionic 映射记录

### SHA-256 清单

发布 ZIP · 发布目录清单 · 实机报告 §0、§2

以下为最终发布目录的完整清单。ZIP 哈希与实机安装记录一致，四个载荷哈希也与设备清单逐项一致。前一版同名 ZIP 的 SHA-256 为 `7e670a46a8c077641c0f36e512b2d0ffe879e4ca7f98d340b7247341fe792e07`。

```text
1d9479ee6863554ff33283293f8df99f1ec25f3debc0842b778cefc869248c38  pad3pro_cam_oc-v1.0.zip
e59c8f9b085741046da453ba6d3d9cbd13acff025892d7b1b349eb93d9f30b24  staged_module/customize.sh
ed356000b4627b35565ff90617e91bef9e32b233e207ba34c1055f1a9b6c14d4  staged_module/module.prop
12529cc5e5210efe9eb5ed752602f72fa2b17afeeeb9684a822da12746785c7f  staged_module/padcam.sh
8896bd6b7a00117e2e6fea76072b05f2cde6f1da777527e6f6cc2c8cd6b89a76  staged_module/payload/CameraHWConfiguration.config
8c658386887ac05669da6a69007e3ded6ff5bf3b1267c4c5e6face7f4f01a886  staged_module/payload/SHA256SUMS
869bff090a27dc129139eb87a5f630e32dbf9ec8628e5084253738e622b28e47  staged_module/payload/com.qti.sensor.icelandmain.so
e75a1a6533830a56435e34ae68bc635dc067c21f2e57fbc379bdec2ab322c372  staged_module/payload/com.qti.sensormodule.icelandfront.bin
5a9acfbad9952f607f2910547de85a1573e6215e9c0e215ef3633498092c0c6b  staged_module/payload/com.qti.sensormodule.icelandmain.bin
d153254395cb0e7b721bf28f19c342b703f09fa08bec1872a769951c5f5efc2f  staged_module/service.sh
c1e621f0eba17f591350551ef1339554a8e8e18ef9be7cbbd4c5b97909db3a4f  staged_module/uninstall.sh
```

### 原厂与 v1.0 实测对比

| 镜头 / 模式 | 原厂模式 fps | v1.0 请求 fps | 实测流 | `HW_FPS` | 帧数 | 自动像素判定 |
|---|---:|---:|---|---:|---:|---|
| 后摄 `m0` | 30 | 42 | RAW 4160×3120 | 41.999999 | 60 | PASS |
| 后摄 `m3` | 30 | 56 | YUV 3840×2160 | 56.000001 | 60 | PASS |
| 后摄 `m1` | 30 | 84 | YUV 1600×1200 | 84.000002 | 60 | PASS |
| 后摄 `m2` | 30 | 120 | YUV 1920×1080 | 120.000000 | 100 | PASS |
| 前摄 `m0` | 30 | 43 | RAW 3264×2448 | 43.636364 | 60 | PASS |
| 前摄 `m2` | 30 | 58 | YUV 3264×1836 | 58.181818 | 60 | PASS |
| 前摄 `m1` | 30 | 87 | YUV 1440×1080 | 87.272727 | 80 | PASS |

| 指标 | 原厂 | v1.0 配置与实采 |
|---|---|---|
| VT / D-PHY 每 lane 请求 | 后摄 120 MHz / 1324.8 Mbps，前摄 132 MHz / 660 Mbps | 后摄 168 MHz / 1843.2 Mbps，前摄 192 MHz / 1320 Mbps |
| ISO | 两摄 100–1600，模拟上限 ISO 1600 | 双摄实采返回 ISO 100、800、1600、3200、6400。后摄模拟 32× 加 2× 数字余量，前摄模拟 16× 加 4× 数字余量，回调的剩余量由 ISP 补偿 |
| 后摄长曝 | Camera2 上限 `260.416667 ms` | 30 s 为构建配置。v1.0 的 `4000.000000 ms` 实测通过。Wave 3E 的 `10000.000000 ms` 仅取到 1 帧，抽样 `OK`，两帧试验超时 |
| 前摄长曝 | Camera2 上限 `333.333333 ms` | `maxLineCount=32700`。实采返回 `240.000000 ms`，达到目标帧数并通过像素判定 |
| 前摄回切 | 原厂逆向见模式表 | `m1→m0`、`m2→m0` 各 30 帧，`43.636364 fps`，两项像素自动通过 |
| 热开关 | 原厂状态对应 `mounts=0/4` | `on→on→off→off→on` 闭环，重复开关保持各自 PID，重开恢复 `mounts=4/4` |

[原厂表和 Camera2 上限](02_逆向分析与思维链/sensor_re_report.md) · v1.0 实机成绩 · Wave 3E 长曝

<a name="pad3pro-2frame-pseudo-dcg"></a>

## 2 帧不同曝光 HAL 融合伪 DCG 参考实现（`recovered_source_only`）

针对后摄 `SC1320CS` 本身不具备硬件双转换增益（DCG）电路的限制，本目录同步归档了早先研发的 **2 帧不同曝光 HAL 融合伪 DCG（Simulated / Pseudo-DCG）开源参考实现**，位于 [05_伪DCG双帧HDR合成源码/](05_伪DCG双帧HDR合成源码/PAD3PRO_2FRAME_PSEUDO_DCG_AUDIT.md)：

- **架构与演进**：早期 `hal_shim/dcg_shim.cpp` 验证了两帧交替曝光思路；新版 `dcg_v3/native/`（`provider.cpp`、`capture.inc`、`gpu.cpp`、`gpu.comp`）改为基于真实每帧 metadata（ISO、曝光时间、时间戳、帧时长）、fence 与 buffer lease 严格配对，在 RAW16 线性域按 `M = (ISO_high / ISO_low) × (T_high / T_low)` 融合并处理饱和权重回落（`B_H + 0.85×(W_H - B_H)` → `B_H + 0.97×(W_H - B_H)`）及鬼影回退。
- **当前状态（诚实边界）**：**`recovered_source_only`（宿主机三组核心测试通过，待实机复验）**。已完成 174 份纯源码脱敏归档（零原厂二进制、零本机路径、零设备序列号），宿主机 C++ 套件 `7/7`、控制脚本测试 `14/14`、探测工具测试 `2/2` 通过（依赖原厂 `camera.qcom.core.so` 外部夹具的 RAW 枚举完整套件未纳入宿主机离线运行）；Android NDK 实机链接、虚拟 Camera 9 实机 RAW16 出图、YUV/JPEG/DNG 输出与运动补偿尚未完成实机验收，不计入 `live_verified`。

<a name="pad3pro-reproduce"></a>

## 复现与热开关速查

日常使用 KernelSU 安装经哈希校验的 v1.1 ZIP，再重启使模块进入活动目录。以下命令在 Android shell 执行。 [v1.1 发布与哈希](#pad3pro-v11-release)

```sh
su -c 'sh /data/adb/modules/pad3pro_cam_oc/padcam.sh on'
su -c 'sh /data/adb/modules/pad3pro_cam_oc/padcam.sh status'
su -c 'sh /data/adb/modules/pad3pro_cam_oc/padcam.sh off'
```

| 命令 | v1.1 状态 |
|---|---|
| `on` | `state=on mounts=4/4 boot=enabled maxRAWSizes=55`，开启多尺寸 RAW 枚举 |
| `off` | `state=stock mounts=0/4 boot=disabled`，删除属性或恢复保存的旧值 |
| `status` | 读取当前挂载数、开机偏好和 `maxRAWSizes` 属性值 |

v1.0 历史验收使用下方 PowerShell 脚本。该脚本会用 v1.0 替换设备上现有的同名模块，并覆盖项目内的 v1.0 实机报告。执行前核对脚本中的 ADB 序列号，确认设备端已有 `/data/local/tmp/cam2_oc_bench` 和 `cam2_oc_bench_sp`。

```powershell
& '.\06_OnePlus_Pad3Pro_高通平台\04_实机压测与超频数据\run_v10_live_verify.ps1'
```

也可在模块启用且工具可用时，单独复现后摄全幅档。

```sh
su 1000 -c '/data/local/tmp/cam2_oc_bench --id 0 --fmt raw --w 4160 --h 3120 --fps 42,42 --ae manual --exp-us 20000 --iso 3200 --frames 60 --warmup 10 --timeout-s 10'
```

v1.0 历史验收脚本 · [回到案例索引](../01_通用移植教程/案例索引.md)
