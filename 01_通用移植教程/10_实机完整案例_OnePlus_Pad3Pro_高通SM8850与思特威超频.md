# 10　OnePlus Pad 3 Pro · 高通 SM8850P 与思特威双摄超频

> [!IMPORTANT]
> 本例按「现象与约束 → 定位锚点 → 方案取舍 → 最小实机验证」组织。地址、模式编号和时钟系数对应本机固件。v1.1 通过可逆属性 `persist.vendor.camera.maxRAWSizes=55` 新增双摄 16:9 高帧率 RAW16。v1.0 最终发布包的 7/7 生产模式均达到采集目标并通过像素自动判定，掉帧标记和抓帧失败均为零。 [v1.1 双摄实测](#pad3pro-v11-raw16) · [v1.0 实机成绩单](#pad3pro-v10-live)

| 识别项 | 已核对的数据 |
|---|---|
| 平台 | OnePlus Pad 3 Pro，`PLK110` / `OP611FL1` / `OPD2513`，Qualcomm SM8850P，`canoe` |
| 后摄 Camera2 ID 0 | SmartSens SC1320CS，`icelandmain`，`0x3107 → 0xC658`，7-bit I²C SID `0x36` |
| 前摄 Camera2 ID 1 | SmartSens SC820CS，`icelandfront`，`0x3107 → 0xD154`，7-bit I²C SID `0x10` |
| 原厂接收链 | 两摄均为四 lane D-PHY，lane assignment `0x3210`，CSI RAW10 `DT=0x2B`，原厂七个模式均为 30 fps |

[原厂逆向报告](../06_OnePlus_Pad3Pro_高通平台/02_逆向分析与思维链/sensor_re_report.md) · [原厂采集快照](../06_OnePlus_Pad3Pro_高通平台/01_固件与传感器快照/recon_summary.txt) · [v1.0 构建器及安装身份守卫](../06_OnePlus_Pad3Pro_高通平台/03_KSU模块与发布包/rebuild_pad3pro_v10.py)

## 一、从原厂快照定位到量产路径

1. **先对齐设备、传感器和 Camera2 枚举。** 从 Camera2 的 ID 和朝向出发，在 `/odm/lib64/camera` 按 `icelandmain/front` 对齐容器与回调库，再用 probe 地址、芯片 ID 和模式几何固定后续对照组。传感器模式与应用流尺寸分别记录，例如后摄 `m3` 原生 `4160×2336`，v1.0 验收请求的是 `3840×2160` YUV。 [原厂逆向报告](../06_OnePlus_Pad3Pro_高通平台/02_逆向分析与思维链/sensor_re_report.md)
2. **沿装载器确定哪些字段必须联动。** 从 `QTI Chromatix Header` 回溯 `CreateSensorModuleManagerObj → LoadBinaryParameters → ReadHeader / ValidateCRC → ReadSections`。v6 文件包含 Module headers、Data、Modes 和 Symbols 四节。数组引用符号 ID 与计数，改寄存器写表需同步引用、目录及长度。CRC64 覆盖 body 后再接 4 字节小端 body 长度，初值和末尾异或值均为全 1，右移表项多项式为 `0x42F0E1EBA9EA3693`。先复算原厂后摄 `0xAEB6BA4664DE7AFD`、前摄 `0x8F899ED1DF6E2EA5`，再重封改表。 [容器和 CRC64](../06_OnePlus_Pad3Pro_高通平台/02_逆向分析与思维链/sensor_re_report.md) · [构建器](../06_OnePlus_Pad3Pro_高通平台/03_KSU模块与发布包/rebuild_pad3pro_v10.py)
3. **同步发端、接收端和 Camera2。** 通过 `LLP × FLL × fps` 反算有效 VT，按 `outputPixelClock × 10 ÷ 4` 对齐 D-PHY 速率请求。构建器同步写入 PLL、模式帧长和帧率、接收端输出时钟与 settle 字段，然后在 `CameraHWConfiguration.config` 的 `[StaticFPSRange]` 保留原有范围并加入固定请求档。对比 `CAM_START_PHYDEV`、实际尺寸、硬件帧时间戳和像素抽样。 [PHY 与时序](../06_OnePlus_Pad3Pro_高通平台/02_逆向分析与思维链/sensor_re_report.md) · [Wave 2](../06_OnePlus_Pad3Pro_高通平台/04_实机压测与超频数据/wave2_pll_sweep.txt)
4. **从联合扫频回到单变量对照。** Wave 2 在有帧时就出现异常 RAW 分布，随后才出现零帧。Wave 3A 用交叉配置区分 VT 与 OP，3B／3C 压行、帧消隐，3D 加回原厂黑场并复测后摄 OP，3E 固定前摄安全 FLL、测试后摄 4K60 裁剪及长曝。每一步同时看 `END_REASON`、`HW_FPS`、实际尺寸与 RAW 的 `mean/std/max`。 [波次证据与边界](#pad3pro-silicon)
5. **回调和寄存器一起验。** `GetSensorLibraryAPIs` 暴露 `CalculateExposure` 与 `FillExposureSettings`。前者处理 Q10 增益和积分行数，后者写 FLL、双倍积分码及粗细模拟增益。后摄在原厂回调上加入 `0x1F` 的 32× 档，前摄发布包保留原厂回调。增益剩余量从 ISP 补偿路径核对。用实际曝光结果和相邻帧时间戳检验延帧。 [回调反汇编](../06_OnePlus_Pad3Pro_高通平台/02_逆向分析与思维链/sensor_re_report.md) · [v1.0 增益向量](../06_OnePlus_Pad3Pro_高通平台/03_KSU模块与发布包/rebuild_pad3pro_v10.py)
6. **只部署热切换所需载荷。** 生产包替换两份 `.bin`、后摄回调 `.so` 和一份配置。先核对原厂哈希和载荷哈希，在 PID 1 挂载命名空间准备可执行 tmpfs 并 bind mount。停止并重新启动 provider 后，检查实际映射的库哈希。以重复开、关的 PID 和挂载数验证幂等与回退。 [发布架构与命令](../06_OnePlus_Pad3Pro_高通平台/README_项目进度.md) · [安装和切换实机日志](../06_OnePlus_Pad3Pro_高通平台/04_实机压测与超频数据/v10_live_verify_report.txt)

<a name="pad3pro-platform-matrix"></a>

## 二、高通 CamX/CHI 与联发科 MTK HAL3 实机对照

| 维度 | OnePlus Pad 3 Pro · SM8850P | vivo X90 Pro · MT6985 |
|---|---|---|
| 传感器表与控制入口 | 用户态 `/odm/lib64/camera/com.qti.sensormodule.iceland*.bin`，v6 符号引用到 `SensorDriverData`、模式与 I²C 写表 | 内核传感器子驱动 `subdrv_mode_struct[]`、寄存器写表及 `adaptor_ctx` 的派生缓存 |
| 完整性边界 | CamX 用户态校验容器 CRC64。原厂 `camera.ko` / `camera_extension.ko` 样本末尾无 appended module signature，内核路径校验命令和探针 ID | X90 动态 LKM 证据涉及 `vermagic`、内核导入符号 CRC 及加载验收，HAL ELF 修改另有基线和段边界守卫 |
| 配置与选模 | `CameraHWConfiguration.config` 是明文 INI，`[StaticFPSRange]` 配合容器模式描述符，CHI 库有 `FindBestSensorMode` | 私有 HAL3 的 AArch64 补丁和 code cave 改 feature policy、选模与流路由，结合 metastore 静态宣告 |
| 多尺寸 RAW 宣告 | CamX 按 sensor mode 动态生成流表，`persist.vendor.camera.maxRAWSizes=55` 放开帧率 ≤60 fps 的 RAW 尺寸 | 扫描 122 个 HAL `.so`，`maxRAWSizes` 0 命中。`libmtkcam_metastore.so` 的 `0xd000a` / `0xd000b` 是静态表 |
| 内核改动范围 | v1.0 四件载荷均在用户态，沿用原厂 camera 内核模块 | `x90_dcg_helper_v4` 动态改表并同步 HAL 读取的时序、CSI 及切模缓存 |
| 接收端 settle | 原厂部分模式用显式计数，v1.0 七档写零进入 D-PHY 自动计算。波次日志直接记录速率与 settle count | X90 按对应模式检查 SENINF 的 PHY 参数与缓存，按 C-PHY／D-PHY 及 `VC/DT` 分别验证 |
| 曝光与增益 | 模组 `.so` 回调分配增益并生成 I²C 写表，底层接收命令由 camera 栈执行 | AE/ISP HAL 与内核子驱动分层，X90 例中 `AeMgr` 模拟封顶后由线性 `isp_gain` 接力 |
| 进程可见性 | `nsenter -t 1 -m` 在 init 挂载命名空间切换 bind mount，失败时按脚本回退。用 provider 的 `map_files` 验证 Bionic 实际加载对象 | X90 已独立验证 MotionCam 进程挂载命名空间可见配置副本，同时核对 HAL 重启及 LKM 卸载后的恢复 |

[高通容器、PHY 与回调](../06_OnePlus_Pad3Pro_高通平台/02_逆向分析与思维链/sensor_re_report.md) · [高通 v1.0 挂载与映射](../06_OnePlus_Pad3Pro_高通平台/04_实机压测与超频数据/v10_live_verify_report.txt) · [MT6985 完整案例](09_实机完整案例_vivo_X90_Pro_全镜头高像素与DCG16.md) · [MT6985 v4.0 发布验收](../02_X90_Pro_项目文档与参考资料/README_项目进度.md#v40-release)

<a name="pad3pro-silicon"></a>

## 三、双摄时钟、像素与曝光边界

以下线性关系适用于固定分频和已扫的配置。寄存器符号表示其数值，MIPI 栏为由档位设定与 CamX 请求交叉核对的每 lane 速率。

| 传感器 | 有效 VT | D-PHY 请求 | 原厂 VT / OP | v1.0 VT / OP |
|---|---|---|---|---|
| SC1320CS | `0x37FA × 4.8 MHz` | `0x36EA × 57.6 Mbps/lane` | `25 / 23`，120 MHz / 1324.8 Mbps/lane | `35 / 32`，168 MHz / 1843.2 Mbps/lane |
| SC820CS | `0x37FA × 12.0 MHz` | `0x36EA × 60.0 Mbps/lane` | `11 / 11`，132 MHz / 660 Mbps/lane | `16 / 22`，192 MHz / 1320 Mbps/lane |

[原厂 PLL 寄存器](../06_OnePlus_Pad3Pro_高通平台/02_逆向分析与思维链/sensor_re_report.md) · [联合扫频](../06_OnePlus_Pad3Pro_高通平台/04_实机压测与超频数据/wave2_pll_sweep.txt) · [交叉扫频](../06_OnePlus_Pad3Pro_高通平台/04_实机压测与超频数据/wave3a_decouple.txt)

| 波次与变量 | 后摄实测 | 前摄实测 |
|---|---|---|
| Wave 2 联合扫频 | `VT/OP=35/32` 全幅 RAW `41.999998 fps`，中帧 `std=3.395864`。升至 `40/36` 仍有 `48.000000 fps`，中帧 `std=44.172116, max=1023`。 `45/40`、`50/44` 全幅零帧超时 | `15/16` 全幅中帧 `std=3.701930`。 `18/20` 升为 `20.232900`，`20/22` 升为 `41.394737`，`22/25` 设备错误、零帧 |
| Wave 3A VT 交叉对照 | `35/36` 的 RAW 末帧 `std=3.391211`，`36/34` 末帧 `std=5.471270`。固定 `OP=35`，`VT 37→38` 的中帧 `std 7.129995→15.805882` | 同 `OP=22`，`VT=16` 中帧 `mean=63.605347, std=3.794657`，`VT=17` 为 `69.993286 / 13.778294`，仍有 `46.363634 fps` |
| Wave 3A／3C／3D OP 对照 | `VT=35, OP=32→34` 的全幅末帧 `max 83→575`，后者较黑位约高 512 DN。 `40/37` 的全幅降至 `34.942138 fps` 且 `max=1023`，`35/38` 全幅设备错误、零帧 | `16/22` 的全幅中、末帧 `max=84/82`。`OP=23` 时全幅与 3.2K 出现 `LAYOUT_ERROR`，小流仍到 `87.272727 fps`。`15/24` 的全幅设备错误、零帧 |
| Wave 3B／3C 消隐对照 | `LLP=1250` 的全幅中帧 `mean=63.921631, std=3.377200`。缩至 `1160` 后变为 `80.417603 / 10.105356`，`1100` 时零帧。3C 后摄 `m2` 缩行并改 FLL 的高档超时 | `OP=22` 时缩短全幅与 binning 行长的三组 3C 配置均未完成三个前摄档位 |
| Wave 3D／3E 最终探针 | 原厂全幅暗场中帧 `mean=64.031311, std=3.179725`。3D `35/32` 为 `64.099243 / 3.385623`。3E 的原生 4K60 裁剪零帧超时，1080p 达到 `120.000000 fps` | 原厂全幅暗场中帧 `64.683411 / 3.533417`。3E 安全 FLL 配置的全幅 `43.636364 fps`，中帧 `63.670837 / 3.869529` |

[Wave 2](../06_OnePlus_Pad3Pro_高通平台/04_实机压测与超频数据/wave2_pll_sweep.txt) · [Wave 3A](../06_OnePlus_Pad3Pro_高通平台/04_实机压测与超频数据/wave3a_decouple.txt) · [Wave 3B](../06_OnePlus_Pad3Pro_高通平台/04_实机压测与超频数据/wave3b_blanking.txt) · [Wave 3C](../06_OnePlus_Pad3Pro_高通平台/04_实机压测与超频数据/wave3c_clean_limits.txt) · [Wave 3D](../06_OnePlus_Pad3Pro_高通平台/04_实机压测与超频数据/wave3d_verify.txt) · [Wave 3E](../06_OnePlus_Pad3Pro_高通平台/04_实机压测与超频数据/wave3e_final_probes.txt)

1. **像素先于帧率告警。** 后摄 `VT=35` 与前摄 `VT=16` 的暗场统计接近原厂基线。后摄 `VT=36` 组合已见噪声和离群值，前摄固定 OP 的 `VT=16→17` 对照直接看到黑位漂移。后摄 `OP=34` 的 `max=575` 符合 512 DN 级跳变的形态。短时抽样及单次自动判定只代表对应样本。 [Wave 3A](../06_OnePlus_Pad3Pro_高通平台/04_实机压测与超频数据/wave3a_decouple.txt) · [Wave 3D](../06_OnePlus_Pad3Pro_高通平台/04_实机压测与超频数据/wave3d_verify.txt)
2. **把行周期作为独立量。** 后摄生产点 `1250 ÷ 168 MHz ≈ 7.44 µs`，缩短到 `1160 ÷ 168 MHz ≈ 6.90 µs` 已见黑位偏移。这把约 `7.4 µs` 确立为本例后摄的量产工作点。行周期缩短与读出建立余量下降相符，现有点位给出的是实测夹逼。 [Wave 3B](../06_OnePlus_Pad3Pro_高通平台/04_实机压测与超频数据/wave3b_blanking.txt) · [构建器](../06_OnePlus_Pad3Pro_高通平台/03_KSU模块与发布包/rebuild_pad3pro_v10.py)
3. **逐档验证 PGA 增益与读出速度的组合。** 后摄 v1.0 将 32× 映射为粗码 `0x1F`，最终版 ISO 3200 阶梯的中、末帧 `std=6.469450/6.061275`，自动标签均为 `OK`。前摄 `192 MHz` 保留原厂 16× 模拟回调，ISO 1600 末帧 `std=3.810940`，ISO 3200 末帧 `std=3.832784`。前摄配置给出 4× 数字余量，原厂回调的片上数字增益为 1×，其余由 ISP 补偿。 [Wave 3E 后摄粗码对照](../06_OnePlus_Pad3Pro_高通平台/04_实机压测与超频数据/wave3e_final_probes.txt) · [v1.0 ISO 阶梯](../06_OnePlus_Pad3Pro_高通平台/04_实机压测与超频数据/v10_live_verify_report.txt) · [原厂回调](../06_OnePlus_Pad3Pro_高通平台/02_逆向分析与思维链/sensor_re_report.md)
4. **把 FLL 计数宽度与曝光上限分开。** 后摄用 `0x326D[6:0]` 和 `0x320E/F` 写 23-bit FLL。v1.0 以 `maxLineCount=4032000` 配置 30 s 上限，`4.000 s` 达到目标且像素通过。Wave 3E 的 `10.000 s` 收到 1 帧、抽样 `OK`，其两帧试验以 `TIMEOUT` 结束。前摄量产配置以 `32700` 锁定积分行数，低于 15-bit 计数上界 `32767`。前摄 `240.000 ms` 达到采集目标并通过像素判定。 [原厂 FLL 回调格式](../06_OnePlus_Pad3Pro_高通平台/02_逆向分析与思维链/sensor_re_report.md) · [Wave 3E 长曝](../06_OnePlus_Pad3Pro_高通平台/04_实机压测与超频数据/wave3e_final_probes.txt) · [v1.0 实机报告](../06_OnePlus_Pad3Pro_高通平台/04_实机压测与超频数据/v10_live_verify_report.txt)

<a name="pad3pro-pitfalls"></a>

## 四、部署与实机排障清单

| # | 排障项 | 已落盘的处置或验证入口 |
|---|---|---|
| 1 | 检查 `/mnt` 挂载的 `noexec` 与 SELinux 上下文 | v1.0 在 init 命名空间挂 `exec,seclabel` tmpfs，贴目标类型后 bind，实机按 Bionic 映射哈希验收 |
| 2 | `dlopen` 后卸载遇到 `EBUSY` 时，先排除仍在运行的 provider 和错误的挂载命名空间 | v1.0 先停 provider，再撤挂载，完成后重启。实机 `off` 为 `mounts=0/4`，有 `ZERO_MOUNTS_CLEAN` |
| 3 | mksh 的 `exec 9>`、`O_CLOEXEC` 与外部 `flock` 的 `EBADF` | 诊断时以子进程能否访问 fd 为准。最终脚本用 `{ …; } 9>"$LOCKFILE"` 给命令组绑定 fd 9，在组内执行 `flock -n 9` |
| 4 | 大块内容经外部 `/system/bin/printf` 单参数传递时检查 `MAX_ARG_STRLEN` 与 `E2BIG` | 波次脚本从主机用 Python `tarfile` 归档并推送，发布脚本按文件拷贝。复现使用文件通道，并避免把二进制编码后塞进单个参数 |
| 5 | 前摄 `m0` 的 44 fps 请求与全幅 FLL | Wave 3D 的 44 请求报设备错误、零帧。Wave 3E 用 `43` 请求、`FLL=2500` 验证全幅 RAW，v1.0 同样保留 `3264×2448` |
| 6 | `m1/m2→m0` 时寄存器跨模式残留 | v1.0 三个前摄模式均显式回写 FLL 字节。构建回归按 `1→0→2→0` 核对，实机两次回切各采 30 帧，全幅 RAW 自动像素通过 |
| 7 | 后摄粗增益表扩展撞 `.eh_frame_hdr` | 原表后沿 `0x1B60` 即 unwind 节起点。发布器把 48 B 表置于 `0x24B0`，只读 `PT_LOAD` 的 `p_filesz/p_memsz` 从 `0x24B0` 同步至 `0x24E0`，逐项检查页边界、空白和段重叠 |
| 8 | `media.settings.xml`、`/odm/etc/camera/media_profiles.xml` 与真正消费配置的进程 | 先定位消费路径。v1.0 改 `CameraHWConfiguration.config` 与传感器容器，验收用 Camera2 真实流，原厂 XML 文件的存在只证明有该文件 |
| 9 | `FindBestSensorMode` 的帧率匹配分支 | 原厂 CHI ELF 的 `0x4D8D54–0x4D8D60` 对帧率差执行 `fabd → fcmp → cset mi`，比较常数在 `0x4D8BD0`，该分支要求绝对差 `<0.5 fps`。前摄 `m0` 描述符与请求均为 `43 fps`，实采为 `43.636364 fps`。三列分别核对。[原厂 CHI 快照](../06_OnePlus_Pad3Pro_高通平台/01_固件与传感器快照/pulled/hal/com.qti.chi.override.so) |
| 10 | Windows `tarfile` 工作目录与沙箱 ACL | 波次脚本在 `G:\pad3pro_tmp` 打包。排查时分别检查暂存目录和发布目录的读权限，最终以磁盘 ZIP、逐文件清单及实机安装哈希确认交付版本 |

[生产构建器与热切换脚本源](../06_OnePlus_Pad3Pro_高通平台/03_KSU模块与发布包/rebuild_pad3pro_v10.py) · [Wave 3D 脚本](../06_OnePlus_Pad3Pro_高通平台/04_实机压测与超频数据/run_wave3d_verify.ps1) · [Wave 3E 脚本](../06_OnePlus_Pad3Pro_高通平台/04_实机压测与超频数据/run_wave3e_final_probes.ps1) · [v1.0 安装日志](../06_OnePlus_Pad3Pro_高通平台/04_实机压测与超频数据/v10_live_verify_report.txt)

<a name="pad3pro-v10-live"></a>

## 五、v1.0 生产包实机成绩单

2026 年 12 月 8 日最终 [pad3pro_cam_oc-v1.0.zip](../06_OnePlus_Pad3Pro_高通平台/03_KSU模块与发布包/release_v10/pad3pro_cam_oc-v1.0.zip) 的磁盘文件、发布清单与实机安装记录均为 SHA-256 `1d9479ee6863554ff33283293f8df99f1ec25f3debc0842b778cefc869248c38`。前一版同名 ZIP 的 SHA-256 为 `7e670a46a8c077641c0f36e512b2d0ffe879e4ca7f98d340b7247341fe792e07`。

| 镜头 / 模式 | v1.0 FLL | 实测流 | 请求 fps | `HW_FPS` | 帧数 | `PIXEL_INTEGRITY` |
|---|---:|---|---:|---:|---:|---|
| 后摄 `m0` | 3200 | RAW 4160×3120 | 42 | 41.999999 | 60 | PASS |
| 后摄 `m3` | 2400 | YUV 3840×2160 | 56 | 56.000001 | 60 | PASS |
| 后摄 `m1` | 1600 | YUV 1600×1200 | 84 | 84.000002 | 60 | PASS |
| 后摄 `m2` | 1120 | YUV 1920×1080 | 120 | 120.000000 | 100 | PASS |
| 前摄 `m0` | 2500 | RAW 3264×2448 | 43 | 43.636364 | 60 | PASS |
| 前摄 `m2` | 1875 | YUV 3264×1836 | 58 | 58.181818 | 60 | PASS |
| 前摄 `m1` | 1250 | YUV 1440×1080 | 87 | 87.272727 | 80 | PASS |

- 七档 `END_REASON=TARGET_REACHED`、`DROPS_GT150PCT=0`、`CAPTURE_FAILURES=0`。后摄 `m0` 中帧 `mean=64.289124, std=6.088647`，末帧 `max=208`。后摄 `m1` 中、末帧的 `max` 均为 `4`。
- 前摄 `m1→m0` 与 `m2→m0` 分别采 30 帧，均为 `43.636364 fps`、零掉帧标记、`PIXEL_INTEGRITY=PASS`。
- 双摄 ISO 请求阶梯 `100/800/1600/3200/6400` 均返回对应 ISO。后摄 ISO 6400 中帧 `max=94`，两摄 ISO 100 的中、末帧均标记 `NOISE_OR_PATTERN`。
- 后摄 4 s 开档实测 `RESULT_EXP_MS=4000.000000`、`DT_MS_MIN=4000.037187`。前摄 240 ms 返回 `RESULT_EXP_MS=240.000000`、`DT_MS_MIN=246.354166`，两项自动像素均通过。
- 实机 `ksud` 安装返回 `0`。首开 `mounts=4/4`，重复 `on` 保持 provider PID `21546`。首关 `mounts=0/4`，重复 `off` 保持 PID `26190`，随后再开恢复 `4/4`。原相机启动 Intent 和进程 PID 有记录，采集当时的 `Active Camera Clients` 为空。

[v1.0 实机报告 §0–7](../06_OnePlus_Pad3Pro_高通平台/04_实机压测与超频数据/v10_live_verify_report.txt) · [验收脚本](../06_OnePlus_Pad3Pro_高通平台/04_实机压测与超频数据/run_v10_live_verify.ps1)

<a name="pad3pro-v11-raw16"></a>

## 六、v1.1 双摄 16:9 RAW16 与跨平台流表实证

> [!IMPORTANT]
> **高通全机型强制规范**：`persist.vendor.camera.maxRAWSizes=55` 已纳入高通 CamX 平台模块**默认必带标准**（随 `on/off/uninstall` 备份与 `resetprop --delete` 可逆切换），所有后续高通机型均须默认附带。

v1.1 发布包的模块标识为 `version=v1.1`、`versionCode=110`，ZIP SHA-256 为 `282b07a7c0dcc728665cdd8520c65d8d3fadc0573a0a4a878bffb1a0c1db418a`。发布前 `rebuild_pad3pro_v10.py --self-test` 的 36 项回归全部通过。四个核心 payload 与 v1.0 逐字节一致，`padcam.sh` 随热开关保存、设置并恢复 `persist.vendor.camera.maxRAWSizes`，并在启用失败时回滚。 [v1.1 ZIP](../06_OnePlus_Pad3Pro_高通平台/03_KSU模块与发布包/release_v11/pad3pro_cam_oc-v1.1.zip) · [SHA-256 清单](../06_OnePlus_Pad3Pro_高通平台/03_KSU模块与发布包/release_v11/SHA256SUMS) · [构建器](../06_OnePlus_Pad3Pro_高通平台/03_KSU模块与发布包/rebuild_pad3pro_v10.py)

实机原厂每摄只公布一个最大画幅 RAW 尺寸，超频后的 16:9 sensor mode 在 v1.0 已经可供 YUV 使用。沿 Camera2 的 `availableStreamConfigurations` 回溯到 `camera.qcom.core.so!InitializeScalerStaticCaps@0x51BFAC`，`ldr w8, [x9, #0x914]` 读取 RAW 尺寸上限，默认值为 `1`。设为 `55` 后沿用原厂 `camera.qcom.core.so`，将全部 ≤60 fps 的 sensor mode RAW 流加入 `availableStreamConfigurations`，包括 RAW16（FMT 32）、RAW10（FMT 37）和 RAW_PRIVATE（FMT 36）。同函数 `0x51C044–0x51C04C` 的 `cmp w8, #60` 与 `b.gt Skip HFR mode` 仍过滤 >60 fps 的 2×2 Bin 模式，后摄 84 / 120 fps 和前摄 87 fps 仅供高速视频流。 [原厂 HAL 快照](../06_OnePlus_Pad3Pro_高通平台/01_固件与传感器快照/pulled/hal/camera.qcom.core.so)

在 vivo X90 Pro / MT6985 的全部 122 个 MTK HAL `.so` 中扫描 `maxRAWSizes`，结果为 **0 命中**。该属性是高通 CamX 专属，对该天玑 HAL 无效。MTK HAL3 的 `0xd000a`（流配置）与 `0xd000b`（帧间隔）由 `libmtkcam_metastore.so` 的编译期静态表提供。库内唯一相关属性 `vendor.debug.camera.enablelogicalraw` 仅控制多摄逻辑相机的 RAW 透传。为单摄新增多比例或全像素 RAW16，需直接修补 `libmtkcam_metastore.so` 并联动 sensor 表。 [跨机型定位方法](00_逆向思维链与跨机型排障方法论.md#raw-size-metadata-path) · [MT6985 实机案例](09_实机完整案例_vivo_X90_Pro_全镜头高像素与DCG16.md)

| 镜头 | RAW16 尺寸 | `availableMinFrameDurations` | 帧数 | `HW_FPS` | `DT` | 丢帧 / 采集失败 | 像素抽样 |
|---|---:|---:|---:|---:|---:|---:|---|
| 后摄 | 4160×2336 | 17,857,142 ns | 50 | 56.000000 | 17.857135–17.857187 ms | 0 / 0 | 桌面全黑暗底 `mean=64.46, std=6.22`，统计正常 |
| 前摄 | 3264×1840 | 17,187,500 ns | 50 | 58.181818 | 17.187500 ms（零抖动） | 0 / 0 | 室内光 `mean=105.60, std=21.89`，`PIXEL_INTEGRITY=PASS` |

原厂 `com.oplus.camera` 热共存测试正常启动，`PID 20835`，无崩溃。`padcam.sh off` 在先前未设值时通过 `/data/adb/ksu/bin/resetprop --delete persist.vendor.camera.maxRAWSizes` 删除属性，有先前值时恢复该值。回到原厂基线后，Camera2 恢复单 RAW 尺寸。 [v1.1 热切换脚本](../06_OnePlus_Pad3Pro_高通平台/03_KSU模块与发布包/release_v11/staged_module/padcam.sh) · [项目发布记录](../06_OnePlus_Pad3Pro_高通平台/README_项目进度.md#pad3pro-v11-release)

## 七、复现与热切换

安装经哈希校验的 v1.1 ZIP 后重启。在设备的 Android shell 中执行所需操作。验收时先确认 `status` 显示 `state=on mounts=4/4 boot=enabled maxRAWSizes=55`，再按上表的尺寸枚举并采集 Camera2 RAW16。 [v1.1 ZIP](../06_OnePlus_Pad3Pro_高通平台/03_KSU模块与发布包/release_v11/pad3pro_cam_oc-v1.1.zip)

```sh
su -c 'sh /data/adb/modules/pad3pro_cam_oc/padcam.sh on'
su -c 'sh /data/adb/modules/pad3pro_cam_oc/padcam.sh status'
su -c 'sh /data/adb/modules/pad3pro_cam_oc/padcam.sh off'
```

整套复现见 [项目进度与复现命令](../06_OnePlus_Pad3Pro_高通平台/README_项目进度.md#pad3pro-reproduce)。

---

[案例索引](案例索引.md) · [跨机型定位方法论](00_逆向思维链与跨机型排障方法论.md#pad3pro-camx-v6) · [高速读出与曝光时序](06_高速视频与曝光时序.md#pad3pro-timing)
