# OnePlus Pad 3 Pro 两帧伪 DCG 找回与脱敏审计

审计日期为 2026-12-12。目标设备是 OnePlus Pad 3 Pro，机型线索为 PLK110 / OP611FL1 / OPD2513，平台线索为 Qualcomm SM8850，后摄传感器线索为 SmartSens SC1320CS。

## 结论

已经找回原始项目目录 <WORK_ROOT>/simulated-dcg。这是用户在 Codex 中反复提到的 OnePlus Pad 3 Pro Simulated DCG 项目。项目源码里同时出现了 SC1320CS、Virtual Camera ID 9、16-bit RAW、两帧交替曝光、ISO 100/1600、可调 shutter ratio 和 KSU WebUI 控制。

原项目经过 2026-11-16 的清理。清理清单有 4632 项，其中 174 项被标为源码、头文件、脚本、资源或模块配置，4284 项被标为非项目源码，10 项是下载网页，164 项是重复导出源码。原项目当前保留的源码规模为 174 个文件、1,417,631 字节、约 29,476 行。源码文件最早修改时间是 2026-10-19 15:21:00，最晚修改时间是 2026-10-30 18:02:09，项目目录最后修改时间为 2026-11-16 16:57:27。

整理包位于本目录（`05_伪DCG双帧HDR合成源码/`）。其中保留了清理清单的 174 个源码项，重新清除了本机绝对路径，并再次排除了所有禁入二进制扩展。准确文件清单、原始 SHA-256 和脱敏后 SHA-256 见同目录下的 `SOURCE_COPY_MANIFEST.json`。随包验收脚本 `verify_host_suite.sh` 的 SHA-256 和字节数列在清单的 `supplemental_files` 中。

## 找回证据

Codex 历史索引给出了直接证据。

| 证据 | 结果 |
|---|---|
| <USER_HOME>/.codex/state_5.sqlite 的 threads 表 | 找到 142 条 cwd 为 <WORK_ROOT>/simulated-dcg 的线程记录 |
| 线程 `<REDACTED_SESSION_ID_1>` | 用户消息明确引用 OnePlus_Pad_3_Pro_Simulated_DCG_RAW_HAL_v2.0.zip |
| 线程 `<REDACTED_SESSION_ID_2>` | 用户明确要求融合输出 16-bit RAW |
| 线程 `<REDACTED_SESSION_ID_3>` | 用户要求保留项目完整源码和编译所需头文件 |
| <USER_HOME>/.codex/thread_history_1.sqlite 的 thread_items 表 | 能检索到 <WORK_ROOT>/simulated-dcg 线程的完整操作记录和代码变更痕迹 |
| <WORK_ROOT>/simulated-dcg/hal_shim/dcg_shim.cpp | 明确写出 SC1320CS、虚拟 Camera 9、两帧和 16-bit RAW 融合 |
| <WORK_ROOT>/simulated-dcg/magisk_module/customize.sh | 明确写出 OnePlus Pad 3 Pro、SM8850P、SC1320CS、16-bit Linear RAW_SENSOR |

检索过的 Codex 路径包括下面这些位置。

- <USER_HOME>/.codex/session_index.jsonl
- <USER_HOME>/.codex/history.jsonl
- <USER_HOME>/.codex/external_agent_session_imports.json
- <USER_HOME>/.codex/state_5.sqlite
- <USER_HOME>/.codex/thread_history_1.sqlite
- <USER_HOME>/.codex/sessions/2026/10/19
- <USER_HOME>/.codex/sessions/2026/10/20
- <USER_HOME>/.codex/archived_sessions
- <USER_HOME>/.codex/worktrees
- <USER_HOME>/.codex/memories

同时枚举了本机卷的顶层目录，并核查了命中的目录。

- <PARTITION_BACKUP_ROOT>
- <CODEX_ROOT>
- <CRUCIBLE_LOG_ROOT>
- <WORK_ROOT>/simulated-dcg
- <WORK_ROOT>/simulated-dcg-cleanup-20261116-165511
- <WORK_ROOT>
- <VERIFY_LOG_ROOT>

<PARTITION_BACKUP_ROOT> 下的字库备份只有分区镜像和 ramdump。<CODEX_ROOT> 没有命中相关项目文件。<CRUCIBLE_LOG_ROOT> 和 <VERIFY_LOG_ROOT> 只有其他任务日志。在 <OPENCAMSILICON_ROOT> 中只读检查了用户指定的 06_OnePlus_Pad3Pro_高通平台 和 devices/OnePlus/Pad-3-Pro。

原项目清理清单明确列出的私有或生成物包括 camx.provider-impl.so、camx.device-impl.so、com.qti.sensor.icelandmain.so、com.qti.sensormodule.icelandmain.bin、多个 provider .so、KSU ZIP、APK、.mcraw 和 RAW 样本。它们都没有进入整理包。当前整理包禁入扩展扫描结果为 0 个。

## 整理包目录

主要源码目录与规模如下。精确清单以 SOURCE_COPY_MANIFEST.json 为准。

| 目录 | 文件数 | 字节数 | 行数 |
|---|---:|---:|---:|
| hal_shim | 4 | 40,173 | 1,047 |
| dcg_v3/native | 18 | 188,732 | 3,608 |
| dcg_v3/module | 15 | 34,707 | 366 |
| dcg_v3/overlay | 6 | 24,957 | 156 |
| dcg_v3/tests | 43 | 206,954 | 2,984 |
| app/src/main/cpp | 6 | 44,338 | 815 |
| audit/2026-10-19 | 17 | 307,413 | 9,118 |
| 其他源码、脚本、头文件和记录 | 65 | 570,357 | 11,382 |
| 合计 | 174 | 1,417,631 | 29,476 |

audit/2026-10-19 里的带 GPL-2.0 标记的 Qualcomm sensor C 源码只作为源码审计参考保留。原厂二进制输入、提取样本和下载网页均未复制。

## 找回的两帧伪 DCG 原理

### 旧版 hal_shim 实验链

入口文件是 hal_shim/dcg_shim.cpp。

1. provider 构造函数加载 donor provider，复制原始 vtable，再替换 getCameraIdList 和 getCameraDeviceInterface。代码把 device@1.1/vendor_qti/9 注入列表，并把 Camera 9 映射到物理 Camera 0。关键位置在 dcg_shim.cpp:19、dcg_shim.cpp:684 和 dcg_shim.cpp:716。
2. Camera 9 的 characteristics 被改写为 16-bit 外观。白电平设为 65535，黑电平设为 4096，并把 4160x3120 的 RAW12 配置改写为 RAW_SENSOR 格式 32。关键位置在 dcg_shim.cpp:168-229。
3. processCaptureRequest 强制 AE OFF。偶数次请求使用短帧，默认 ISO 100 和客户端曝光时间。奇数次请求使用长帧，默认 ISO 1600，曝光时间按 T_long = T_short × R，其中 R 来自 system property 或配置文件。关键位置在 dcg_shim.cpp:553-615。
4. 旧版还尝试直接 patch com.qti.sensor.icelandmain.so 的 CalculateExposure。短帧保持 1x 增益，长帧写入 16x 增益，并把 line count 设为短帧 line count 乘以 ratio，最大截断到 3990。关键位置在 dcg_shim.cpp:299-329 和 dcg_shim.cpp:332-370。
5. result callback 取 4160x3120 buffer 的第一个 fd，用 mmap 直接当作连续 uint16_t RAW16。frame number 奇偶决定短帧或长帧，分别存入 s_bufShort 和 s_bufLong，两者都有后把结果写回当前 buffer。关键位置在 dcg_shim.cpp:421-476。
6. 旧版融合使用 M = 16 × R 把长帧归一化到短帧空间。黑电平是 4096，长帧在 45000 到 60000 之间与短帧线性过渡，超过高阈值直接选短帧。输出裁剪到 0 到 65535。关键位置在 dcg_shim.cpp:384-418。

旧版只改 RAW buffer，没有 YUV 合成器，也没有 DNG writer。它是原地 RAW16 试验实现。

### dcg_v3 虚拟 Camera HAL 链

v3 的入口是 dcg_v3/native/provider.cpp 和 dcg_v3/native/capture.inc。

1. provider 仍然以 Camera 0 为 donor，但只给虚拟 Camera 9 安装改动。provider.cpp:99-126 注入 Camera 9，provider.cpp:43-72 复制并修改虚拟相机 characteristics，物理 Camera 0 的 metadata 路径不改。
2. 虚拟相机只公布 RAW16 路径。代码从 stream configurations、min frame durations 和 stall durations 中移除格式 37 和 38，并把黑电平改成全零、白电平改成 65535。provider.cpp:55-71 是核心位置。v3 没有把 YUV 输出接入两帧融合。
3. 请求进入 processHook 后先检查 input buffer、物理相机设置、flush 和 session barrier。只有手动曝光、单个 RAW 输出、配置 enabled 且实际时序可验证时才进入双曝光。AE 开启时走单曝光 bypass。关键逻辑在 capture.inc:332-405。
4. 双曝光不是依靠独立奇偶计数器。v3 先提交短帧，等待其完成和 fence，再复用受控 buffer 提交长帧。它读取两次返回的实际 ISO、曝光时间、frame duration、shutter timestamp 和黑白电平，验证通过后才融合。关键逻辑在 capture.inc:409-482。文件头也明确写出没有 sensor function patch 和独立 parity counter。
5. 进程内用 HandleLease、release fence、session barrier、async queue 和 flush recovery 管理 buffer 生命周期。这样解决了两帧期间 buffer 不能提前归还、回调早于 request 返回、flush 和 close 交错的问题。对应代码在 handle_lease.h、session_barrier.h、async.inc 和 capture.inc。
6. GPU 融合入口是 gpu.cpp:269-355，Vulkan compute shader 是 gpu.comp。GPU 失败或超时后会把 engine 标记为 poisoned，要求 provider 重启，避免继续使用状态不明的 GPU 资源。

## 曝光比例、线性域和融合公式

配置默认值在 dcg_v3/module/config.default。

~~~text
enabled=0
ratio=4
iso_low=0
iso_high=1600
exposure_mode=ratio
exposure_high_ns=20833333
~~~

core.h:6-31 给出了实际曝光倍率。

~~~text
M = (ISO_high / ISO_low) × (T_high / T_low)
~~~

对每个 Bayer CFA 位置分别处理。B_L 和 B_H 分别取低帧和高帧在当前 CFA 位置的黑电平，W_L 对应 p.white，W_H 对应 p.highWhite.x。高帧减黑后除以 M，映射到低帧的线性空间。

dcg_v3/native/gpu.comp:11-15 的逐像素公式如下。

~~~text
l = max(0, low - B_L)
h = max(0, high - B_H) / M
start = B_H + 0.85 × (W_H - B_H)
end   = B_H + 0.97 × (W_H - B_H)
t = clamp((high - start) / (end - start), 0, 1)
t = t × t × (3 - 2 × t)

if abs(l - h) > max(8, 0.12 × max(l, h)):
    out_linear = l
else:
    out_linear = mix(h, l, t)

out_raw16 = uint(clamp(out_linear / (W_L - B_L) × 65535, 0, 65535) + 0.5)
~~~

末端先钳位到 0–65535，再加 0.5 并转为 uint，对非负值执行四舍五入。

这个实现是线性域的逐 CFA 像素融合。它没有光流、块匹配、几何配准或 rolling-shutter motion compensation。两帧之间的运动通过低帧回退阈值粗略抑制。它没有建立经过实机标定的噪声方差模型，core.h 直接注明这是 conservative linear reference。

## HAL 拦截与输出架构

~~~text
CameraService / Camera2
        |
        v
CameraProvider donor
        |
        +-- 注入 device@1.1/vendor_qti/9
        |
        +-- Camera 9 -> donor Camera 0
                         |
                         v
                 v3 CameraDeviceSession hook
                         |
                         +-- 短曝光 RAW capture
                         +-- fence / lease / metadata validation
                         +-- 长曝光 RAW capture
                         +-- Vulkan linear-domain fusion
                         +-- write fused RAW16 to framework buffer
                         +-- return metadata and shutter timestamp
~~~

旧版链路在 provider、device vtable、session vtable 和 callback ops 上直接写函数指针。v3 在 provider 和 device vtable 上做 donor wrapping，在 Camera 9 session 上安装 camera3 request hook，并保留原始 callback 和 close 路径。

输出格式结论如下。

- RAW16。旧版和 v3 都以 RAW_SENSOR / format 32 为主输出，旧版固定 4160x3120，v3 按实际配置的 RAW stream 处理。
- DNG。项目中没有 DNG writer，也没有可交付的 DNG 输出链。
- YUV。旧版没有 YUV 合成路径，v3 的 characteristics 过滤和 capture 条件都围绕单个 RAW 输出，不能把它描述成 YUV 双帧融合。
- RAW10。原始传感器可以提供 RAW10，但虚拟 Camera 9 的 v3 characteristics 把格式 37 和 38 从公布列表移除，输出契约指向融合后的 RAW16。

## 实机状态与已知限制

本次恢复目录里没有可用的原厂 .so、.bin、APK、RAW、DNG 或 MCRAW。v3 的测试是 host synthetic transport 和静态构建入口，不能从这些测试推出 OnePlus Pad 3 Pro 实机 Camera 9 已经成功出图。

能确认的状态如下。

- Codex 历史记录确认过用户要求 16-bit RAW、第二增益快门比例、KSU WebUI 和 OnePlus Pad 3 Pro 目标。
- 源码具备 Camera 9 注入、两阶段采集、实际 metadata 校验、fence/lease 生命周期管理、Vulkan 融合和控制面。
- staging 副本的 C++ host 回归 7/7 通过。
- staging 副本的 WSL control_test.py 14/14 通过。
- staging 副本的 WSL probe_tools_test.py 2/2 通过。
- 当前目录没有实机采集日志可以证明 SC1320CS 的真实两帧曝光、实际帧间延迟、运动场景伪影、RAW buffer stride、厂商 buffer handle 结构或 Camera 9 热启动。
- 旧版仍有固定 donor 路径、固定 vtable 偏移和固定 CaptureRequest stride。它还使用全局奇偶计数器，遇到丢帧、重排、多 session 或多 camera 会错配。
- 旧版 result callback 假设第一个 fd 就是连续 RAW16，并没有按 stream stride、plane layout、format tag 和 fence 状态做完整验证。
- v3 使用顺序双采集，帧同步依赖同一 session 的受控 request 和实际 shutter metadata，不是 sensor 级 simultaneous dual exposure。
- v3 的融合输出只覆盖 RAW16。Preview、YUV、JPEG 和 DNG 没有对应的双帧输出实现。
- v3 的 GPU path 在真实 Android Vulkan、厂商 buffer 映射、Camera 9 注册和 SC1320CS sensor timing 上仍需要设备验收。

## 融入 OpenCamSilicon 的建议

建议把这套内容作为 OnePlus Pad 3 Pro 的独立可选能力，目录可以采用下面的结构。

~~~text
06_OnePlus_Pad3Pro_高通平台/
  05_伪DCG双帧HDR合成源码/
    hal_shim/
    dcg_v3/
    audit/
devices/OnePlus/Pad-3-Pro/
  unlock-recipe.md / thought-chain.md / progress.md
~~~

不要把旧版 hal_shim 直接当生产实现。生产候选应以 dcg_v3/native/provider.cpp、capture.inc、gpu.cpp、gpu.comp、timing.h、core.h、handle_lease.h 和 session_barrier.h 为基础，再按 OpenCamSilicon 的当前 Camera 9 ABI 与 device metadata 重新绑定。

融入时应保留三层边界。

1. 设备资料层只记录 PLK110 / SM8850 / SC1320CS、当前 Camera 0 donor 关系和已核实的 RAW stream metadata。
2. 开源源码层只放 provider wrapper、capture adapter、GPU shader、控制脚本、host tests 和审计脚本。任何设备上的原厂 donor .so、sensor .bin 和运行时 KSU ZIP 都留在设备或私有实验环境。
3. 验收层必须分别记录 host pass、Android link pass、Camera 9 enumeration、实际短帧 metadata、实际长帧 metadata、融合 RAW16 写回和热关闭恢复。不能用 host synthetic pass 代替实机出图结论。

### unlock-recipe.md 增量草案

现有 unlock recipe 记录的是 maxRAWSizes、CamX v6 sensor module 和可逆 KSU overlay。新增内容应作为独立的 pseudo DCG 小节，明确它是虚拟 Camera 9 输出链，不是对传感器真 DCG 能力的证明。不要把 donor .so 或 sensor .bin 的复制步骤写入开源仓库。构建参数应改为通过 ANDROID_NDK_HOME 或外部构建机路径传入。

### thought-chain.md 增量草案

新增逆向结论应把旧版 parity shim 和 v3 actual-metadata pairing 分开描述。旧版只能作为历史实验依据。v3 才具备受控两阶段采集、实际曝光倍率验证、fence/lease 生命周期和 GPU 失败隔离。两套实现都没有 sensor 级同步和完整运动配准，必须把这两项列为未知或未完成项。

### progress.md 增量草案

建议新增状态 recovered_source_only。host 测试可以记为已通过，OnePlus Pad 3 Pro 实机双帧 RAW16、Camera 9 热启动、YUV/DNG 输出和运动场景画质应保持未验收状态，直到取得不含私有二进制的脱敏实机日志摘要。

上述三份增量内容已合入 `devices/OnePlus/Pad-3-Pro/` 下的 `unlock-recipe.md`、`thought-chain.md` / `thought-chain.zh-CN.md` 与 `progress.md`。

## 验证记录

本次只对整理包副本执行验证。

~~~text
verify_host_suite.sh
  timing_test                         passed
  metadata_contract_test              passed
  async_capture_test                  passed
  async_timing_test                   passed
  async_vendor_error_test             passed
  session_barrier_test                passed
  session_adapter_test                passed

WSL python3 control_test.py           14/14 OK
WSL python3 probe_tools_test.py        2/2 OK
~~~

Windows 直接执行 control_test.py 时曾得到 14 个 WinError 2，原因是 Windows 环境没有 sh 和 awk。同一测试随后在 Ubuntu-24.04 WSL 中通过。staging 脚本的 CRLF 也已转换为 LF，避免 Android dash 把 set -f 解析成非法选项。

### P0/P2 复验

Python 正则递归检查 180 个文件，覆盖根报告、三份增量草稿及整理包。清单核对覆盖 174 份源码副本和 1 份随包验收脚本。

~~~text
local_path_hits=0
adb_serial_hits=0
forbidden_binary_extensions=0
manifest_sha256_and_size=175/175 (100%)
manifest_unlisted_files=0
shader_formula_checks=4/4
~~~

Python 实跑通过 23 例。control_test 和 probe_tools_test 共 16 例，模式时序审计 6 例，RAW 枚举汇编检查 1 例。模式时序审计读取了 SHA-256 匹配的外部夹具，RAW 枚举汇编检查由随包汇编源码在临时目录生成目标文件。

RAW 枚举完整套件在 setUpClass 报 FileNotFoundError [Errno 2]，退出码 5。其余 5 例依赖 audit/2026-10-19/camx-upstream/camera.qcom.core.so，测试所需文件的 SHA-256 为 0c0d052cff6d3f52bf1567ede66f67c14e91de5d37c028080150a854cdac2f35。当前找到的同名文件哈希与该值不符。
