# 09　实机完整案例：vivo X90 Pro（MT6985）全镜头、全像素 RAW 与 DCG16 解锁全链路

> [!IMPORTANT]
> **编写与阅读铁律（必须包含 100% 完整思维链）**  
> 换一台手机，所有 `.so` 函数地址、栈偏移与厂商 Sensor Mode 编号都会完全变化（同款硅片核心寄存器虽可作差分参考锚点，但模式编号、PLL/PHY 与外围表绝不能照抄；换不同传感器时寄存器表亦完全不同）。**只贴具体地址或代码、不写“怎么想到、怎么从零一步步推出来”的文档，就是没用的垃圾。**  
> 本章及后续所有增补必须 100% 写明完整思维链：① 观察到的现象与约束 → ② 跨机型不变锚点与搜索路径 → ③ 为什么排除其他分支而选择当前方案 → ④ 最小实机验证闭环。跨机型通用推导框架见 [00　逆向思维链与跨机型通用定位方法论](00_逆向思维链与跨机型排障方法论.md)。

> 本章是本通用手册的**端到端工程复现蓝本**，完整记录一台量产零售机（vivo X90 Pro / `PD2242` / `V2242A` / 天玑 9200 `MT6985` / 四摄 `IMX989 + IMX758 + IMX663 + S5KGD2`）如何在**零分区刷写、零修改原厂系统分区、100% KernelSU OverlayFS + LKM 可逆挂载**前提下，打通第三方 Camera2 应用（以 MotionCam Pro 为验收客户端）的：
> 1. **全部四颗物理镜头原生 RAW**（主摄 12.5MP、超广角 12MP 满像素、2× 长焦 12.5MP、前置 8MP）；
> 2. **三颗四合一传感器的全像素硬件 Remosaic RAW**（主摄 **50MP `8192×6144`**、长焦 **50MP `8192×6144`**、前置 **32MP `6528×4896`**）；
> 3. **主摄独立通道真 14-bit DCG16 RAW**（`4096×3072`、16× 合成、暗部 SNR 实测提升 `+7.81 ~ +8.92 dB`、闭环自动对焦正常、ISO 50–200 物理工作区间显式钳位）；
> 4. **全镜头 ISZ 传感器内变焦 + 8K30 + 全镜头 60/120fps 高帧率 RAW + 片门全开 60/80fps + 4K+ 120fps 纯 VTS 超频 + 超广角 60fps Direct Preview 崩溃根治（`v3.2`，共 17 路满血零卡死 RAW 通道）**：主摄 **2× ISZ（47mm `4096×3072@30`）**、主摄 **1.4× ISZ（34mm 5.7K `5760×3240@30`）**、主摄 **8K30（`7680×4320@30`）**、长焦 **4× ISZ（103mm `4096×3072@30`）**、主摄 **片门全开 4:3 Open-Gate `4096×3072 @ 60/80fps`（ID 22）**、主摄 **4K+ `4096×2304 @ 60/80/100/120fps` 纯 VTS 超频（ID 16）**、主摄 **1080p 120fps（`1920×1080@120`）**、超广角 **1080p 60fps（`libccd.so` 根治 Direct Preview `SIGABRT`）**、前置 **3.2K 60fps**，同时实证证伪非 SMVR `240/480fps` 卡死上限并揭示 P2 `imgsys` 帧排序阻塞机理。
>
> **跨机型阅读方法**：换一台机型（或高通 / 联发科不同平台），文中的具体十六进制偏移与寄存器号都会变，**真正 100% 通用的是每节开头的「我是怎么想到的（定位思维链）」**。建议先读总方法论 [00　逆向思维链与跨机型通用定位方法论](00_逆向思维链与跨机型排障方法论.md)，再对照本章每个模块看“如何用字符串、常量、PLT 符号与分层对照一步步把陌生地址找出来”。

---

## 一、总体架构设计：为何用「独立虚拟单摄 ID」而不是原地覆盖主摄

### 1.1 通用架构原则

在解锁 DCG 或 50MP/32MP 全像素 RAW 时，最常见的失败路径是**直接改写物理主摄（Camera ID 0）的默认模式或默认尺寸**：

- **覆盖默认 `preview/capture` 为 DCG14**：会连带破坏原厂相机、微信/支付宝扫码、视频通话的 AE/AWB/位深预期，且无法在第三方应用内一键对比原生 10-bit 与 14-bit DCG。
- **直接把 ID 0/1/2 的标准 `RAW_SENSOR` 尺寸改成 50MP/32MP**：由于硬件 Remosaic 满像素帧率通常只有 15 fps，直接改写会让原厂 30 fps 12.5MP RAW 视频模式消失，且容易触发系统相机连拍/ZSL 缓冲池超限。

**最佳通用工程范式（虚拟单摄隔离法）**：

1. **物理 ID `0, 1, 2, 3` 保持 100% 原生 30 fps 行为**（仅补齐前置缺失的 RAW 能力与解除第三方包名白名单），确保原厂相机与日常 30 fps RAW 零回归。
2. **利用平台多摄/逻辑设备注册表（MTK 为 `DEFAULT_STEREO_SETTING`，QCOM 为 `camxoverridesettings` / `logicalcamerainfo`），复用未命中的他机占位槽位，新增若干“只绑定 1 颗物理传感器”的虚拟单摄 ID**。
3. **在 HAL 选模策略层（`featurepolicy`）按 `openId` 分流**：不同虚拟 ID 锁定到各自专属的驱动 `sensorMode`（如 `ID 9 → mode 20 CUSTOM16 DCG14`，`ID 11/12/13 → mode 9 CUSTOM5 50MP/32MP`）。
4. **在静态元数据层（`metastore`）按 `openId` 独立声明几何、白电平与 ISO 范围**，并移除 `physicalIds`，使框架与第三方 App 将其识别为干净的独立标准单摄。
5. **所有改动均通过 tmpfs + OverlayFS 只读覆盖 `/vendor/lib64/...`、bind mount 覆盖白名单 JSON、动态 `insmod/rmmod` 载入内核辅助模块**，保证任意异常可通过 `dcg.sh off` 10 秒无痕回退。

### 1.2 本机最终交付形态（`v2.8` 实机验收汇总）

所有数据均来自设备 `10AD1B16F30010T` 的实机 `dumpsys media.camera`、`raw_pipe` 内核/HAL 日志、`dmesg` 马达驱动日志及 MotionCam Pro 实测截屏：

| Camera ID | 角色与通道定位 | 底层物理传感器 | 驱动 `scenario` / 模式 | Camera2 `RAW_SENSOR` | 实测预览帧率 | CFA / 有效位深 / 白电平 | ISO 范围 | 对焦实测结果 |
|---:|---|---|---|---|---|---|---|---|
| **0** | 主摄原生 1× | `IMX989PD2242` | `0/1`（原厂） | `4096×3072` | 30 fps | `RGGB` / 10-bit / `1023` | `50–19200` | 原厂正常 |
| **1** | 前置原生 8MP | `S5KGD2PD2242` | `0/1`（原厂） | `3264×2448` | `29.92 fps` | `GRBG` / 10-bit / `1023` | `50–2020` | 固定焦距（`∞`），色彩正常 |
| **2** | 长焦 2× 原生 | `IMX758PD2242` | `0/1`（原厂） | `4096×3072` | `29.89 fps` | `BGGR` / 10-bit / `1023` | `50–16160` | 点按对焦 `3.6m → 0.72m` 锐利合焦 |
| **3** | 超广角 12MP 满像素 | `IMX663PD2242` | `0/1`（原生 1∶1） | `4032×3024` | `29.87 fps` | `RGGB` / 10-bit / `1023` | `50–4040` | 自动对焦正常（`2.6m`） |
| **9** | 主摄 **DCG16 14-bit** | `IMX989PD2242` | **`20 (custom16)`** | `4096×3072` | `29.99 fps` | `RGGB` / **14-bit** / `15408` | **`50–200`**（钳位） | 双层 AF 根治，点按 `1.3m → 0.55m` 锐利合焦 |
| **11** | 主摄 **50MP 全像素** | `IMX989PD2242` | **`9 (custom5)`** | **`8192×6144`** | `14.88 fps` | `RGGB` / 10-bit / `1023` | `50–6400` | `raw_pipe @0,0-8192x6144`；`ak7316` 扫焦 `243→359→310`，`5.5m → 0.61m` 合焦 |
| **12** | 长焦 **50MP 全像素** | `IMX758PD2242` | **`9 (custom5)`** | **`8192×6144`** | `14.88–15.00 fps` | `BGGR` / 10-bit / `1023` | `50–3200` | `raw_pipe @0,0-8192x6144`；点按 `3.6m → 0.52m` 合焦 |
| **13** | 前置 **32MP 全像素** | `S5KGD2PD2242` | **`9 (custom5)`** | **`6528×4896`** | `14.97 fps` | `GRBG` / 10-bit / `1023` | `50–800` | `raw_pipe @0,0-6528x4896`；固定焦距，色彩正常 |

> 其余原厂设备：`ID 4`（硬件辅助/无 RAW）、`ID 5/6/7/8/10`（原厂人像虚化 / SAT 变焦逻辑多摄）均已剥离 `RAW` 能力，既**完整保留原厂相机的虚化与变焦功能**，又防止第三方应用误选无法流式出 RAW 的逻辑多摄。

---

## 二、模块 1：突破厂商副摄白名单与补齐前置 RAW

### 2.1 通用诊断思路与「我是怎么想到的」

> **跨机型定位思维链（新机从零复现）**：
> 1. **先分清是 HAL 没注册还是框架拦截**：先跑 `dumpsys media.camera`，发现长焦（ID 2）和超广角（ID 3）在 Provider 中**已存在且自带 RAW16** → 瞬间排除内核/HAL，锁定拦截在 `CameraService`；同时看到前置（ID 1）虽然可见，却缺 `RAW(3)` 与格式 `32` → 锁定前置问题在 HAL 元数据生产层。
> 2. **用报错字符串反推框架白名单**：清空 `logcat` 启动 MotionCam Pro，抓到报错原句 `"system only device"` 和 `"vivoWhiteList"` → 在 `libcameraservice.so` 搜这两句字符串的交叉引用（XREF），顺藤摸瓜 3 步就追到 `exposeAuxCamera` 及其读取的明文 JSON 路径 `/product/camera/jsons/StaticProjectConfig.json` → **由此想到用 bind mount 改 JSON，零修改系统 `.so`！**
> 3. **用公开 tag 常量反推前置 RAW 开关**：在 `/vendor/lib64/` 批量搜 `"preCorrection"` / `0x000f000a` / `updateDataRawCapability` → 唯一锁定 `libmtkcam_metastore.so`；看总入口 `updateData` 顺流往下读，发现 `updateDataStreamConfiguration` 里有一句只放行 `openId == 0` 的判断，且下游 `updateDataRawCapability` 会按 `RAW(3)` 决定删留 → 一眼推出“前门放行流 + 中门补 `RAW(3)`”的最小组合。
> 4. **用 App 本地配置反推“副摄加载失败”**：实测发现长焦/广角能枚举却打开失败时，不盲猜 HAL，直接看 MotionCam 的 `lens_profiles/*.json`，发现它默认选了 `cameraId: "10/2"`（SAT 逻辑多摄物理子摄）而非纯物理 `"2"` → 立刻想到在 `metastore` 剥离逻辑多摄的 `RAW` 能力并清理 `*/*` 配置。

第三方 Camera2 应用看不到副摄（超广角 / 长焦 / 虚拟 ID）通常卡在三道关卡中的一道：

1. **Provider 层未注册或标记 `Dummy`**：检查 `dumpsys media.camera` 顶部设备总数。
2. **CameraService 层包名白名单拦截**（本机根因）：`dumpsys media.camera` 能看到所有 ID，但第三方 App 调 `getCameraCharacteristics(id)` 时收到 `CAMERA_ERROR (3): system only device`。
3. **Metastore 层未公布 `RAW` 能力或 `RAW_SENSOR` 流**（本机前置 ID 1 根因）：App 能枚举到 ID，但过滤掉了不含 `REQUEST_AVAILABLE_CAPABILITIES_RAW (3)` 或格式 `0x20 (RAW_SENSOR)` 的设备。

### 2.2 本机精确实现

#### (1) 放行副摄与虚拟摄像头白名单（无需改 `libcameraservice.so`）

- 逆向 `/system/lib64/libcameraservice.so` 确认：`addListenerHelper (0x1cd190)`、`getCameraCharacteristics (0x1ba4a0)` 与 `connectDeviceImpl (0x1d1e20)` 统一调用 `shouldRejectSystemCameraConnection (0x1e2190)` → `exposeAuxCamera (0x1ce760)`。
- `exposeAuxCamera` 先检查 `/product/camera/jsons/StaticAppNameConfig.json` 的 `vivoWhiteAppList`，再调用 `libVivoJsonResourceManager_jni.so::isAuxCameraPackageListPkg (0x15d50)` 检查 `/product/camera/jsons/StaticProjectConfig.json` 的 `auxCameraPackageList[0]`（区分大小写子串匹配）。
- 原厂 `auxCameraPackageList` 仅包含 `["com.android.nfc"]`。通过 KSU bind mount 覆盖为：
  ```json
  "auxCameraPackageList": ["com.android.nfc|com.motioncam.pro|com.motioncam.ultra"]
  ```
- 重启 `cameraserver` 后，MotionCam Pro 对 `ID 2, 3, 9, 11, 12, 13` 的 `exposeAuxCamera` 全部返回 `1`，直接放行且零修改系统二进制。

#### (2) 补齐前置（ID 1）与前置高像素（ID 13）的 RAW16 能力

- 原厂前置 `S5KGD2` 在 `libmtkcam_metastore.so` 中**既没有 `RAW (3)` capability，也没有在 `availableStreamConfigurations` 中生成 `RAW_SENSOR (0x20)` 元组**。
- 定位到两处关键点：
  1. `MetadataProvider::updateDataStreamConfiguration`（VA `0x135270`）内 `0x13561c–0x135624`：
     ```asm
     13561c: ldr  w8, [x20, #0x10]     // w8 = mOpenId
     135620: cbnz w8, 0x135698         // 原厂仅允许 openId == 0 自动追加 RAW16 流！
     135624: mov  w8, #0x20            // 格式 32 (RAW_SENSOR)
     ```
     在 `0x135620` 跳入 code cave `stub_stream_raw16`，改为放行 `openId ∈ {0, 1, 11, 12, 13}`：
     ```asm
     stub_stream_raw16:
         cmp  w8, #1
         b.ls ret_stream_add           // 0, 1 放行
         cmp  w8, #11
         b.eq ret_stream_add
         cmp  w8, #12
         b.eq ret_stream_add
         cmp  w8, #13
         b.eq ret_stream_add
         b    ret_stream_skip          // 0x135698
     ```
  2. `MetadataProvider::updateData`（VA `0x1341c0`）在 `0x134304` 调用 `updateDataRawCapability (0x194c60@plt)`。该函数会先检查 `0x000c000c`（`android.request.availableCapabilities`）是否含 `uint8_t(3)`（`RAW`）：**若缺少 `3`，它会主动删除刚刚加入的 RAW16 流**！
     因此在 `0x134304` 处 hook `bl stub_pre_rawcap`：
     - 对 `openId ∈ {1, 11, 12, 13}`：调用 `add_raw_cap` 幂等追加 `uint8_t(3)` 到 `0x000c000c`；
     - 对 `openId ∈ {5, 6, 7, 8, 10}`：调用 `strip_raw_cap` 删除 `0x000c000c` 中的 `3`，使 MTK 自己的 `updateDataRawCapability` 自动剥离这些破损逻辑多摄的 RAW16 流。

> **注意一个 MotionCam Pro 特性**：即便逻辑多摄 `5/6/7/8/10` 自身没有 `RAW`，MotionCam Pro 仍会遍历它们的 `physicalCameraIds` 生成类似 `10/2`、`10/3` 的“逻辑/物理子摄”配置文件，这类路径在 MTK 平台上无法稳定流式出 RAW（此前出现“能发现长焦广角但加载失败”的根本原因就是默认选中了 `10/2` 和 `10/3`）。直接删除 `/data/data/com.motioncam.pro/files/settings/lens_profiles/*/*.json` 中 `cameraId` 包含 `/` 的配置，保留纯物理 ID（`0, 1, 2, 3, 9, 11, 12, 13`）即可彻底干净。

---

## 三、模块 2：独立虚拟单摄注册与静态元数据裸名直通

### 3.1 通用注册机制与「我是怎么想到的」（含无 Crash 假死破案思维链）

> **跨机型定位思维链（怎么想到虚拟单摄 + 怎么 3 分钟破案“无日志假死”）**：
> 1. **怎么想到“凭空造出独立单摄 ID”**：直接改 ID 0 会毁掉原厂 30fps 与系统相机，于是反问“原厂是怎么在 4 颗物理传感器上变出 ID 5–10 的？”→ 拿 `dumpsys` 里的 `tricam`/`bokehtuw` 搜 vendor `.so` → 找到 `libcameracustom.so` 中的 JSON 配置表 `DEFAULT_STEREO_SETTING`，发现里面有 14 个他机废槽位 → 想到只要**等长替换（空格填充保 `.rodata` 偏移不变）**并只填 1 颗传感器，就能无痛造出全新独立 Camera ID！
> 2. **改完后 `camerahalserver` 启动假死、无 crash、无 tombstone，怎么破案**：
>    - **时间轴差分**：拿失败进程与正常进程的 `logcat` 对齐，发现失败进程停在 `mtkcam-module: loading (MODULE_GROUP_ID:3)`，连 `0.4s` 后的 `CamCalHelper` 都没走到 → 立刻排除 `metastore`/`featurepolicy`，100% 锁死在 `MODULE_GROUP_ID:3`！
>    - **内核态状态判型**：抢拍 `ps -A` 看到进程状态为 `__arm64_sys_nanosleep`（不是退出、不是死循环跑满 CPU）→ 立刻意识到命中了**无限 `usleep` 断言循环**！
>    - **PLT 锚点直击**：搜 `MODULE_GROUP_ID` 找到 `libmtkcam_modulefactory_utils.so → libmtkcam.logicalmodule.so` → 扫 `.plt` 找到 `usleep@plt` → 反汇编所有 `usleep@plt` 调用点，一眼抓出 `constructStaticMetadata` 查找符号失败后的 `while(1) usleep(500000)`（MTK `MY_LOGA`）！
>    - **导出符号对照与极简解法**：用 `llvm-nm -D` 查出 `IMX758` 无 `_tricam`、`S5KGD2` 只有裸名 → 顺着 `addLogicalDevice` 拼 `"_"` 的指令想到用 `raw*` 前缀触发裸名直通，并**提前多反汇编 5 行**发现 `0x4fb84` 依赖 `x0 = sp+0x30`，一次补全零崩溃！

在 MTK 平台，`libcameracustom.so` 的 `.rodata` 中存有一段完整的 JSON 字符串 `DEFAULT_STEREO_SETTING`（本机偏移 `0xbe07`，总长 `20903` 字节），包含 20 个 `Sensor Combinations` 条目。`libmtkcam.logicalmodule.so` 中的 `HalLogicalDeviceList` 启动时解析该 JSON，凡是 `Sensors` 数组中所有传感器均匹配当前机器已探测到的物理驱动名，就会注册为一个新的逻辑摄像头 ID（排在物理传感器之后）。

本机 20 个条目中，`[0], [6], [8..19]` 均为其他机型（`IMX800TD2204` / `IMX800PD2241` / `IMX766` 等）的未命中条目。我们可以**原地等长替换**（用尾部空格填充至与原条目字节数完全一致，确保 `.rodata` 中后续所有常量偏移零移动）：

| JSON 槽位 | 原条目（PD2242 状态） | 替换后配置 | 注册结果 |
|---:|---|---|---|
| `[5]` | `bokehtuw`（IMX758+IMX663） | `Name: "tricam"`, `Sensors: ["IMX989PD2242_MIPI_RAW"]`, `ZSD/Rec: [20]` | **ID 9**（主摄 DCG16） |
| `[8]` | `bokehmoon`（他机未命中） | `Name: "raw50m"`, `Sensors: ["IMX989PD2242_MIPI_RAW"]`, `ZSD/Rec: [9]` | **ID 11**（主摄 50MP） |
| `[9]` | `bokehmoon`（他机未命中） | `Name: "raw50t"`, `Sensors: ["IMX758PD2242_MIPI_RAW"]`, `ZSD/Rec: [9]` | **ID 12**（长焦 50MP） |
| `[10]` | `bayerbayer`（他机未命中） | `Name: "raw32f"`, `Sensors: ["S5KGD2PD2242_MIPI_RAW"]`, `ZSD/Rec: [9]` | **ID 13**（前置 32MP） |

#### 踩坑复盘：为什么初版给 ID 12/13 填 `Name: "tricam"` 会导致相机服务无日志、无 Tombstone 彻底假死？

- **现象**：`camerahalserver` 启动到 `mtkcam-module: loading (MODULE_GROUP_ID:3 ...)` 后永远停止输出，`ps -A` 显示进程处于 `__arm64_sys_nanosleep` 休眠，`logcat -b crash`、`/data/tombstones/` 和 `dmesg` 全部无任何崩溃记录，30 秒后触发 `dcg.sh` 安全回滚。
- **反汇编定位**：
  1. `MODULE_GROUP_ID:3` 对应 `libmtkcam_modulefactory_utils.so` → `IHalLogicalDeviceList::get()`（`libmtkcam.logicalmodule.so`）。
  2. `HalLogicalDeviceList::addLogicalDevice`（`0x4f790`）在 `0x4fb50–0x4fb80` **无条件将逻辑设备名拼在物理传感器名后**：
     `CamDeviceInfo->Name = sensorName + "_" + logicalDeviceName`。
  3. 随后 `LogicalDeviceMetadataHelper::constructStaticMetadata`（`0x3a0d0`）按拼出的名字查找 4 个静态元数据构造符号（`constructCustStaticMetadata_{COMMON_SENSOR,PLATFORM_LENS,PLATFORM_MODULE,PLATFORM_MOD_OVERWRITE}_SENSOR_DRVNAME_<Name>`）。
  4. `IMX989` 有 `*_tricam` 符号，但 **`IMX758` 没有 `*_tricam`、`S5KGD2` 甚至没有任何带后缀的符号（只有裸名 `S5KGD2PD2242_MIPI_RAW`）**！
  5. 当符号查找返回非零（`0x3a2cc: cbz w25, 0x3a364` 未命中）时，MTK 的 `MY_LOGA` 断言宏在 release 构建中不会 `abort()`，而是**进入死循环 `0x3a354: usleep(500000); b 0x3a354`**——这就是“无 crash、无 tombstone、永远卡在 `nanosleep`”的全部真相！

### 3.2 根治方案：`libmtkcam.logicalmodule.so` `raw*` 裸名直通补丁

既然所有物理传感器都自带最完整、最准确的 4 个裸名元数据符号（含准确的 DNG `colorTransform`、`forwardMatrix`、焦距、光圈、前后置方向、`FULL` 硬件级别），最优解不是去拼凑 `_bokehtuw` 之类残缺的虚化符号，而是让 `raw*` 虚拟单摄**直接沿用物理传感器的裸名**。

- **Hook 点**：`libmtkcam.logicalmodule.so` `addLogicalDevice` 中 `0x4fb5c: add x1, x1, #0xc3c`（指向 `.rodata` `0x1dc3c` 的 `"_\0"` 字符串）。
- **Code Cave（`0x17f010`，扩展 `RX PT_LOAD` `0x145010 → 0x145090`）**：
  ```asm
      ldrb w9, [x20]            // LogicalSensorStruct::Name (libc++ std::string SSO 字节)
      tbnz w9, #0, norm_name    // 非短字符串则走原逻辑
      ldrb w9, [x20, #1]
      cmp  w9, #0x72            // 'r'
      b.ne norm_name
      ldrb w9, [x20, #2]
      cmp  w9, #0x61            // 'a'
      b.ne norm_name
      ldrb w9, [x20, #3]
      cmp  w9, #0x77            // 'w'
      b.ne norm_name
      add  x1, x1, #0xc3d       // 0x1dc3d = "" (紧跟 '_' 后的 NUL 字节！)
      bl   fn_str_add           // 0x501a0: operator+(sensorName, "") -> [sp+0x30]
      add  x0, sp, #0x30        // 关键！0x4fb84 期望 x0 为 append() 返回值 this (= sp+0x30)
      b    ret_skip_append      // 0x4fb84：跳过 append(logicalName)
  norm_name:
      add  x1, x1, #0xc3c       // 原指令：x1 = "_"
      b    ret_norm             // 0x4fb60
  ```
- **效果**：`raw50m` → `IMX989PD2242_MIPI_RAW`、`raw50t` → `IMX758PD2242_MIPI_RAW`、`raw32f` → `S5KGD2PD2242_MIPI_RAW`，一次启动成功注册 14 个设备，且 ID 11/12/13 全部自动获得 `HARDWARE_LEVEL_FULL (1)` 与精确的物理焦距、前后置方向和色彩矩阵。

---

## 四、模块 3：全像素硬件 Remosaic RAW（50MP 主摄 / 50MP 长焦 / 32MP 前置）

> **跨机型定位思维链（新机怎么找全像素档、改流表与拦截选模）**：
> 1. **先盘驱动静态表，绝不凭帧率瞎猜**：直接解析内核 `imgsensor.ko`（通过 BTF / 重定位表顺 `entry → ops → init_ctx → static_ctx → mode_struct[]`），同时看 `winsize`（是否 1∶1）、`fps`、`CSI DT`、`output_format` → 一眼分清 `mode 9 (HW_BAYER)` 与 `mode 13 (未重排 4CELL)`，避免掉进 4-cell 马赛克坑。
> 2. **找“四两拨千斤”的元数据杠杆点，绝不手写流表**：反汇编 `MetadataProvider::updateData` 发现下游 `updateDataRawCapability` 会读 `preCorrectionActiveArraySize (0x000f000a)` 自动覆盖三张流配置表的 RAW16 尺寸 → 于是只需在它之前改好 3 个阵列 tag；且动手前**先反汇编原厂对这 3 个 tag 的实际读写模板**，才抓出 `0x000f000a` 是 `4×int32_t` 而非 `MRect` 的致命差异！
> 3. **用工程调试属性秒找选模函数**：全目录搜厂商强制选模属性（如 MTK 搜 `force_sensormode`，高通搜 `overrideForceSensorMode`）→ 1 秒定位 `evaluateSensorSetting`，顺着读到选模结果寄存器与 `mOpenId` 偏移，按 `openId` 分流即可零侵入接管。

### 4.1 传感器模式选择：为什么选 `mode 9 (custom5)` 而不是 `mode 13 (custom9)`

盘点内核驱动 `imgsensor.ko` 中 4 颗传感器的静态模式表（详见 [all-lens-sensor-inventory.md](../../analysis-20261117/all-lens-sensor-inventory.md)）：

| 传感器 | `mode 9 (custom5)` | `mode 13 (custom9)` | 选择结论 |
|---|---|---|---|
| `IMX989`（主摄） | `8192×6144 @ 15 fps`，`RAW_4CELL_HW_BAYER_R`（片上硬件重排标准 RGGB） | `8192×6144 @ 30 fps`，`RAW_4CELL_R`（未重排 4-cell，非标准 Bayer） | **必须选 `mode 9`**（否则直接输出给第三方 DNG 会有严重 2×2 格子色块，且 `SensorInfoHelper::getRemosaicScenarios` 默认跳过 type 4） |
| `IMX758`（长焦） | `8192×6144 @ 15 fps`，`RAW_4CELL_HW_BAYER_B`（片上硬件重排标准 BGGR） | `8192×6144 @ 15 fps`，`RAW_4CELL_B`（未重排） | **必须选 `mode 9`** |
| `S5KGD2`（前置） | `6528×4896 @ 15 fps`，`RAW_4CELL_HW_BAYER_Gr`（片上硬件重排标准 GRBG） | 无 | **唯一满像素档 `mode 9`** |
| `IMX663`（超广角） | 原生 `mode 0/1` 即为 `4032×3024 @ 30 fps`，`RAW_R`（物理 1∶1 满阵列） | — | 无需新建高像素 ID |

### 4.2 `libmtkcam_metastore.so`：阵列元数据三标签的精确类型差异（关键避坑）

很多开发者尝试修改 `pixelArraySize` / `activeArraySize` / `preCorrectionActiveArraySize` 时会引发 HAL 崩溃或尺寸不生效，根本原因是**这三个 Android 公开标签在 MTK `IMetadata` 内部使用三种完全不同的底层存储类型**！经反汇编 `libcam.halsensor.so (0x5d3e8–0x5d768)` 与 `libmtkcam_metastore.so (0x1355e0–0x135614, 0x140514–0x140558)` 确认：

| Tag 十六进制 | Camera2 名称 | MTK 内部类型 | `libmtkcam_metastore.so` PLT 入口 | 写入布局 |
|---|---|---|---|---|
| `0x000f0006` | `android.sensor.info.pixelArraySize` | **`MSize`（1 项，8 B）** | `push_back<MSize>` (`0x194840`) | `{int32 w, int32 h}` |
| `0x000f0000` | `android.sensor.info.activeArraySize` | **`MRect`（1 项，16 B）** | `push_back<MRect>` (`0x195510`) | `{int32 0, int32 0, int32 w, int32 h}` |
| `0x000f000a` | `android.sensor.info.preCorrectionActiveArraySize` | **`int32_t[4]`（4 项！）** | `push_back<int32_t>` (`0x194770`) × 4 次 | 依次 push `0, 0, w, h`（`updateDataRawCapability` 在 `0x140548/0x140558` 用 `itemAt<int32_t>(2)` 和 `(3)` 读取！） |

**联动技巧**：在 `stub_pre_rawcap`（紧邻 `updateDataRawCapability` 之前）中调用统一辅助函数 `patch_array_wh(IMetadata*, w, h)`：
- `openId ∈ {11, 12}`：写入 `8192×6144`；
- `openId == 13`：先 `add_raw_cap`，再写入 `6528×4896`。
紧接着 MTK 原厂的 `updateDataRawCapability` 执行时，读取到 `0x000f000a` 的最新尺寸，**自动把 `availableStreamConfigurations (0x000d000a)`、`availableMinFrameDurations (0x000d000b)`、`availableStallDurations (0x000d000c)` 中的 `RAW_SENSOR` 元组全部同步归一化为 `8192×6144` / `6528×4896`**，完全无需手写流表数组！

同时在 `stub_clean_id9`（`0x134360`）对 `openId ∈ {9, 11, 12, 13}` 移除 `0x001a0000` 和 `0x001a0001`（`physicalIds`），避免框架把单摄虚拟 ID 当作逻辑多摄处理。

### 4.3 `libmtkcam_hal_core_featurepolicy.so`：按 `openId` 强制选模

- **Hook 点**：`evaluateSensorSetting (0xdee80)` 中调用完 `VivoSensorModeControl::decideSensorScenario` 后的 `0xdff40: mov w27, w0`。
- **Code Cave（`0x10b840`，扩展 `RX PT_LOAD` `0xcd840 → 0xcd8c0`）**：
  ```asm
      ldr  x8, [sp, #0xd0]      // PipelineStaticInfo*
      cbz  x8, fp_default
      ldr  w8, [x8, #0x8]       // mOpenId
      cmp  w8, #9
      b.eq fp_dcg9              // ID 9  -> mode 20 (CUSTOM16 DCG14)
      cmp  w8, #11
      b.eq fp_fullres           // ID 11 -> mode 9  (CUSTOM5 Main 50MP)
      cmp  w8, #12
      b.eq fp_fullres           // ID 12 -> mode 9  (CUSTOM5 Tele 50MP)
      cmp  w8, #13
      b.eq fp_fullres           // ID 13 -> mode 9  (CUSTOM5 Front 32MP)
  fp_default:
      mov  w27, w0
      b    fp_ret               // 0xdff44
  fp_dcg9:
      mov  w27, #20
      b    fp_ret
  fp_fullres:
      mov  w27, #9              // featurepolicy 0xe0f48 查表: mode 9 -> eMode 10 -> driver scenario 9
      b    fp_ret
  ```
- **实机验证**：MotionCam Pro 打开 ID 11/12/13 时，`raw_pipe` 直接输出 `crop @0,0-8192x6144`（ID 11/12）和 `crop @0,0-6528x4896`（ID 13），持续稳定在 14.88–15.00 fps，无掉帧、无马赛克、色彩矩阵准确。

> **工程工具链最佳实践（全机型通用）**：给预编译 `.so` 写多段 AArch64 code cave 时，切忌手工计算 `b`/`bl` 相对偏移。应使用 NDK `clang --target=aarch64-linux-gnu -c` + `ld.lld -Ttext <cave_va> --oformat=binary --defsym=<sym>=<va>` 做**符号化链接**，并用 `llvm-nm` 自动读取标签地址回填所有跳板指令，配合 `extend_rx_phdr` 将可执行 `PT_LOAD` 的 `p_filesz/p_memsz` 扩展到末尾零填充区（绝不跨越下一个 4KB 对齐的 `RW PT_LOAD`）。

---

## 五、模块 4：独立 ID 9 的真 14-bit DCG16 链路与双层 AF 根治

### 5.1 内核侧隔离（`lkm/x90_dcg_helper.c`）

- 早期 `v2.1–v2.6` 直接改写主摄 `preview/capture`（mode 0/1）并挂载 24mm profile，会导致 ID 0 原生 10-bit 消失。
- `v2.7+` 改为**完全不动 `preview/capture`，复用并改造原厂已有 `4096×3072` 场景定义的空闲 `mode 20 (custom16)` 槽位，注入 184 组 DCG16 寄存器与 `frame_desc`**（保留 vivo 原厂 PLL `0x0305..0x030f` 与 C-PHY 时序 `0x084f..0x0859`）：
  - 位深与行长：`0x0112/13 = 0x0e/0x0e`（RAW14）、`0x0342/43 = 0xa5/0xa0`（42400）、`0x0340/41 = 0x0c/0x94`（3220）。
  - 读出与 DCG 核心：`0x321c=0x02`、`0x320b=0x01`、`0x3805=0x00`、`0x3890..0x38c1 = 003c/0038/006c/0070/0000/0000/0118/000a`、`0x3170/71/72 = 0x01/0x00/0x10`（使能 + 16× 合成比）。
  - 伴随校准组：`0x7533=0x01, 0xb804/05=0x0093, 0xb83c/3d=0x009d, 0xb874/75=0x00a7, 0x7533=0x00`。
  - PDAF 14-bit 对齐：`0x3087 = 0x32` + `PHASE PIX`（`0x3104=01, 3131..33=00/1c/80, 31bf=01, b598..99=00/00`），同步把 `mode 20` 的 `frame_desc` `vc[0]` 改为 `dt=0x2d (RAW14)`、`vc[1]` 改为 `dt=0x32, valid_bit=10, remap=0x03 (RAW14)`。
  - 增益映射（`gain_pre_handler`）：仅对 `mode 20` 生效，将输入增益 `[1024..4096]`（对应 ISO 50–200）线性乘 16 映射至 `[16384..65536]`（`0x3c00..0x3f00`，16×–64×），防止 HCG 欠驱导致 LCG 触 `1×` 下限产生高亮断层。

### 5.2 HAL 14-bit RAW + DNG 黑白电平 + ISO 上限钳位

| 补丁库 | 改动位置 | 作用 |
|---|---|---|
| `libcam.halsensor.so` | `0x02886c`, `0x04a9c1..0x04abb9` | 开放 `RAW14` jump table 与 `getType`，使 HAL 识别 14-bit 传感器输出 |
| `libcam.hal3a.v3.dng.so` | `0x9e10` → cave `0xed70` | 当 `bitDepth == 14`（`w9 == 14`）时强制 DNG 黑电平为 `[64, 64, 64, 64]`、`div = 1`，不影响 10-bit 相机 |
| `libmtkcam_hal_core_utils.so` & `libmtkcam_hal_android_device.so` | `0x335f0/0x3361c` & `0x21988/0x219b4` | `extractDNGFormatInfo` 中 14-bit 白电平从 `16382/16383` 改为实测满阱 `15407/15408` |
| `libmtkcam_metastore.so` | `stub_v1/stub_v2` (`0x133df4`/`0x134dac`) + `stub_clean_id9` (`0x134360`) | 仅对 `openId == 9` 写入 `whiteLevel = 15408`（`0x000f0007`），并将 `sensitivityRange (0x000f0001)` 钳位至 `[50, 200]`、`maxAnalogSensitivity (0x000e000d)` 钳位至 `200`，与 `16×–64×` 物理 DCG 区间 1∶1 对齐 |

### 5.3 独立高 mode 号下 AF 彻底失效的双层根因与根治（跨机型必查！）

> **跨机型定位思维链（“修完一层马达还不动”时怎么剥洋葱找到第二层？）**：
> 1. **软硬件分层**：先看内核 `dmesg` / `mraw-0` 确认 PDAF 硬件流已正常入内存 → 排除传感器/CSI 问题，锁定用户态 3A。
> 2. **比对正常档与异常档的算法调用次数**：对比 `mode 0` 与 `mode 20`，发现核心函数 `vivo_pdlib_process` 命中数从 100+ 掉到 **0** → 反汇编上游 `AfAssistFlowCus::Config`，抓出硬编码只放行 `mode 0/2` 的位掩码 `tst w26, #0xfffffffd`。
> 3. **第一层修完 `vivo_pdlib_process` 涨到 134 次但马达仍锁死 → 顺数据流追下游**：既然相位已算出却不推马达，一定是 `afmgr` 把 `sensorMode` 传给调校库时出错 → 顺着 `AfCPU::setCustomAFParam` 追到 `tuning_*_vivohaf.so::get_hybrid_tuning(mode)`，检查指针表长度发现只有 20 项（`0..19`），`mode 20` 越界读到了 `.fini_array` 全零区 → 立刻想到“不必改调校库，直接在调用前将同几何的 `20 → 0` 重映射”！

当把 DCG16 从 `mode 0` 独立迁移到 `mode 20 (custom16)` 后，尽管内核 `mraw-0` 正常收到 PDAF 数据，但实测 **AF 完全失灵，马达死锁在近焦限位 `pos=966 (0.09m)`**。逐层追踪最终查出**两个独立叠加的 HAL 拦截点**（任缺其一都无法对焦）：

1. **第一层：`libcam.hal3a.afassitmgr.so` — `AfAssistFlowCus::Config` 按 mode 掩码关闭 PDAF**
   - 在 `0x1ea20` 处原指令为：
     ```asm
     1ea20: tst  w26, #0xfffffffd    // 仅当 sensorMode == 0 或 2 时置 ZF=1！
     1ea24: cset w8, eq              // useVaipd = (mode == 0 || mode == 2)
     ```
   - `mode 20`（以及高像素 `mode 9`）在此处被直接判为 `useVaipd = 0`，`vivo_pdlib_process` 调用次数从正常 100+ 骤降为 `0`。
   - **修复**（cave `0x236c0`，扩展 `RX PT_LOAD` `0x1a6c0 → 0x1a700`）：放行 `mode 20` 与 `mode 9`：
     ```asm
         tst  w26, #0xfffffffd
         b.eq enable_vaipd
         cmp  w26, #20
         b.eq enable_vaipd
         cmp  w26, #9
     enable_vaipd:
         cset w8, eq
         b    0x1ea28
     ```
2. **第二层：`libcam.afmgr.so` — 厂商 AF 调校库 `get_hybrid_tuning()` 数组越界读全零！**
   - 放行第一层后，`vivo_pdlib_process` 恢复到 134 次命中，但马达仍然锁死在 `pos=966`！
   - 逆向 `/vendor/lib64/tuning_IMX989PD2242_MIPI_RAW_thirdpartyapp_vivohaf.so` 发现：`get_hybrid_tuning(sensorMode)` 的静态指针表**只有 20 项（合法下标 `0..19`）**。
   - 当 `sensorMode == 20` 传入时，下标 `20` 恰好越界读到紧随其后的 `.fini_array`（偏移 `0x1020`，全零结构体），把 `near_end`、`far_end` 及全部搜索步长清零，导致 AF 算法以为行程范围为空！
   - **修复**（`libcam.afmgr.so` `AfCPU::setCustomAFParam` `0x25f1c` → cave `0x28220`，扩展 `RX PT_LOAD` `0x1b220 → 0x1b260`）：在调用 `vivo_af_set_param` 之前，若栈上参数 `[sp + #0x114]` 为 `20`，就地重映射为 `0`（复用 `mode 0` 的 4096×3072 调校表）：
     ```asm
         ldr  w8, [sp, #0x114]
         cmp  w8, #20
         b.ne not_m20
         str  wzr, [sp, #0x114]
     not_m20:
         add  x0, sp, #0x240        // 原指令
         b    0x25f20
     ```
   - **验收**：实机点击取景框远/近目标，`ak7316cam0pd2242_set_ctrl` 连续步进 6 次以上，对焦距离 `1.3m → 1.0m → 0.55m` 准确收敛，画面锐利。

> **通用迁移启示**：在任意厂商手机上使用高编号 `customN` 模式时，务必同时检查两处：**① PDAF/3A 助焦模块的 mode 白名单掩码**；**② 厂商私有 AF/3A 调校库中以 `sensorMode` 为下标的静态表长度上限**（极易越界读 0 或直接 SIGSEGV）。

---

## 五（续）、模块 6（v3.0 / v3.1）：全镜头 ISZ + 8K30 + 60/120fps 高帧率 RAW 全解锁（16 路满血通道）

> **我是怎么想到的（跨机型定位思维链 — 换一台新机如何把 ISZ、8K30 和高帧率 RAW 全部挖出来）**：
> 1. **从驱动 66 档模式表盲挖全部“沉睡硬件档”**：在 `all-lens-sensor-inventory.json` 中按几何与帧率筛查全部 4 颗传感器的 `mode_struct`：
>    - 发现 4 个真硬件 Remosaic 1:1 高解析/ISZ 档且**全部自带 `0x30` PDAF 副流**：`IMX989 mode 12`（2× ISZ `crop0=(2048,1536,4096,3072)`）、`IMX989 mode 17`（8K30 `7680×4320@30fps`，读出仅 `23.09ms`）、`IMX989 mode 11`（1.4× ISZ 5.7K `5760×3240@30fps`）、`IMX758 mode 12`（4× ISZ `crop0=(2048,1536,4096,3072)`）；
>    - 发现 6 个高速读出档：`IMX989 mode 7`（`4096×2304@60fps`，读出 `6.71ms`）、`mode 3`（`1920×1080@120.1fps`，读出 `2.50ms`）、`mode 4`（`1920×1080@240.2fps`）、`mode 8`（`1280×720@480.9fps`）、`IMX663 mode 6`（超广角 `1920×1080@60fps`）、`S5KGD2 mode 10`（前置 `3264×1836@60fps`）。
> 2. **为什么绝不能动 `[0..10]` 槽位？**：`libcameracustom.so` 的 `Sensor Combinations` 数组共有 20 项，其中 `[11..16]` 是其他机型（`PD2241/TD2204/IMX766`）的 306–1080 字节死槽，且排在 `[10]`（ID 13）之后。只在 `[11..16]` 写入新虚拟单摄（大槽位内可用逗号放 2–3 个 JSON 对象），既保证 `ID 0..13` 编号纹丝不动，又无需扩展任何 ELF 段。
> 3. **为什么只切 `sensorMode` 仍然锁死 30fps？—— 顺藤摸瓜找到三道 FPS 门禁与流过滤时机**：
>    - 反汇编 `featurepolicy` `0xe0f48` 确认 `evaluateSensorSetting` 已有 `mode 0..29` 完整跳转表（`0x35684`），会自动从 `IHalSensorList` 取回 `60/120/240/480fps` 的硬件 `SensorSetting`；
>    - 真正锁死 30fps 的是 `metastore` 静态元数据里的三项：`aeAvailableTargetFpsRanges`（实查 `dumpsys` 确认为 **`0x00010014`**，不是靠记忆猜的 `0x0001000c`！）、`availableMinFrameDurations (0x000d000b)`（写死 `33333333 ns`）和 `availableStallDurations (0x000d000c)`（`RAW16` 写死 `33333333 ns`）；
>    - 同时反汇编 `updateDataStreamConfiguration` (`0x1486f8`) 证实它会自动丢弃一切 `> activeArraySize` 的 YUV/JPEG 流，因此把 `patch_array_wh` 前移到 `updateData` 第一条调用 `0x1341d4` 之前，使 `1920×1080` / `4096×2304` / `3264×1836` 等“小于默认阵列”的高速通道自动获得 100% 合法的流配置表；
>    - 对 ISZ 通道按裁切比等比缩小 `SENSOR_INFO_PHYSICAL_SIZE (0x000f0005)`（2×/4× 乘 `0.50`，1.4× 乘 `0.70`），让 MotionCam Pro 与 DNG EXIF 自动识别为 **`47mm (2X)`、`34mm (1.4X)`、`103mm (4.3X)`** 独立焦段。
> 4. **表驱动紧凑汇编 + `afassitmgr` 位掩码一键全放行**：
>    - `featurepolicy` 改为 2 字节/项路由表（总长仅 86 字节）；`metastore` 改为 10 字节/项 `(openId, w, h, max_fps, phys_pct)` 查表 + 共用 `zero_entry_for` / `meta_upd_dtor` 子程序（1984 字节稳妥落入 `0x900` 代码洞）；`afassitmgr` 改为单掩码 `0x121fdd`（涵盖 `{0,2,3,4,6,7,8,9,10,11,12,17,20}`）一次性放行全部新 mode PDAF。
> 5. **用 `Frames produced` 硬件时间戳增量戳破“假 240/480fps”并收口为 `v3.1`**：
>    - `v3.0` 初测时，240fps（`mode 4`）与 480fps（`mode 8`）的 `android.sensor.frameDuration` 虽显示 `4.17ms`/`2.08ms` 且出了 1–4 张清晰图像，但实测 `Stream[0] Frames produced` 2 秒内仅增 `4→5` / `1→1`，HUD 掉 `0.00 FPS`，日志每 2 秒报 `Failed to create pipeline session, no buffers found`（证实非 SMVR 普通单帧 RAW16 管线在 MTK `P1Node` 物理天花板为 **120 fps**）。
>    - 遂在 **`v3.1` (`dcg16_50mp-v3.1.zip`)** 中果断移除会卡死的 240/480fps 通道，保证交付的 **16/16 个 RAW 通道全部 100% 实测满血零卡死**！

### 5.7 模块 7（`v3.2`）：超广角 60fps Direct Preview 崩溃根治 + 片门全开 4:3 60/80fps + 4K+ `+20 fps` 纯 VTS 超频与帧排序阻塞排查

> **我是怎么想到的（跨机型定位思维链 — 为什么不盲猜而能 3 步闭环全部三个难题）**：
> 1. **超广角 60fps（ID 20）在 Direct Preview 下必崩的破案思维链（详参见 [00 · 思维链 9](00_逆向思维链与跨机型排障方法论.md)）**：
>    - **现象与复现差异**：之前用非 Direct Preview 测试 ID 20 能稳跑 `59.84 fps`，但用户实机反馈“超广角 60 帧加载失败”。立刻检查 MotionCam 开关差异，锁定 `permanentDirectPreview: true`（打开 `Stream[0]=1920×1080 RAW16` + `Stream[1]=640×480 NV21`）后稳定触发 `camerahalserver` `SIGABRT`！
>    - **抓崩溃断言原文反推数学根因**：`logcat` 直接给出文件与行号 `raw_pipe_composer_branch.c:1574 (config_drzs4n)` 与 `:1620 (config_rzh1n2t)` 的 `assert(size_ge(&crop->s, dst))`。对比输入日志发现：**`HwTransHelper(sensor 3)` 把 `1920×1080` 按物理阵列 `4032×3024` 缩放一半（`2016/4032=0.5`）得到 `crop=@480,270-960x540` 与 `yuvo1=960×540`，接着 `libccd.so::config_ccm_r1_branch` 又把 `crop` 乘了一遍 `yuvo1/TG = 0.5` 缩成 `480×270`**——小于下游硬件输出 `drzs4no3 (576×336)` 和 `rzh1n2to1 (640×360)`，触发不可放大的硬断言！
>    - **为什么选在 `libccd.so` 两个断言入口前做最小钳位**：不改上游 `HwTransHelper`（影响全镜头坐标映射），只在 `config_drzs4n (0x351dc)` 与 `config_rzh1n2t (0x3552c)` 即将触发必死断言（`crop->s < dst`）的分支里，将调用者栈上的局部 `crop` 复位为 `{0, 0, src->w, src->h}` 并继续走原版 `size_ge` 校验（cave `0x81140`，`104 B`，扩 `RX PT_LOAD` `0x5d140 → 0x5d200`）。对正常镜头零触碰，且同步把 `libccd.so` 纳入 `dcg.sh` `LIBRARIES` OverlayFS。
> 2. **片门全开 4:3 `4096×3072 @ 60/80fps`（ID 22）与 4K+ `+20 fps` 纯 VTS 超频的定位思维链（详参见 [00 · 思维链 10](00_逆向思维链与跨机型排障方法论.md) 与 [06 · §六](06_高速视频与曝光时序.md)）**：
>    - **算物理读出余量（不碰 PLL 就能超频！）**：看 `IMX989` 静态表算 `t_readout = height × line_length_pck / pclk`：
>      - `mode 0`（4:3 `4096×3072`，`pclk=4095M, ll=13632`）：读出仅 `10.23 ms`（理论物理极限 **`97.8 fps`**），原厂只是用大 VTS 竖直消隐把它压在 `30 fps`！
>      - `mode 7`（16:9 `4096×2304`，`pclk=3835M, ll=11168, mipi=2139.4M`）：读出仅 `6.71 ms`（理论物理极限 **`149.0 fps`**），原厂同样仅用 VTS 把它压在 `60 fps`！
>    - **选安全空槽复用，绝不污染原厂 `ID 0`**：跳过 `mode 19 (custom15)`（`hdr_mode=11` 是双曝光 DOL-HDR），挑选单曝光空闲的 **`mode 18 (custom14)`**，在 `x90_dcg_helper.c` 内核模块加载时动态拷贝 `mode 0` 350 字寄存器表，只改 `0x0340/41`（VTS）、`0x0202/03`（粗曝光）与 `mode_struct[18]`；同时给 `mode 7` 纯改 VTS 阶梯步进 `+20 fps`（`60 → 80 → 100 → 120 → 140`）。
>    - **抓出内核缓存隐藏陷阱 `adaptor_ctx->mode[i]`**：只改 `subdrv_mode_struct[]` 后发现 V4L2/ISP 仍然报旧帧率——逆向 `imgsensor_probe` 查出内核开机时已把各档 `fll/max_framerate` 拷贝缓存进了 `adaptor_ctx->mode[i]`（偏移 `ctx + 0xfd8 + i * 0x60`，`+0x08 fll`、`+0x1c max_framerate`）！在 `imgsensor_open` / `imgsensor_enum_frame_interval` / `pad_*` 上挂 kprobe 调用 `sync_adaptor_modes(ctx)` 实时同步（`rmmod` 全字节还原），瞬间打通硬件 `80/100/120 fps`！
> 3. **验证用户“帧排序堵住 + 缓存垃圾”假设（为什么传感器 120fps 但 App 只剩 19~49fps？）**：
>    - 同一时刻同时对比三层时钟：**硬件 VSYNC（`dmesg`）= `119.3–120.0 fps`**、**ISP7s P1（`raw_num=2, tg_pxlmode=2, clk=416–688MHz`）= `119.06 fps`（0 CSI/ISP 错）**、**App `Stream[0]`** 却在 `permanentDirectPreview=false`（`Stream[1] = 1080p SurfaceTexture`）下跌至 **`19.03 fps`**！
>    - 搜 `dmesg` 立刻抓出罪魁祸首：`imgsys_cmdq_sendtask_plat7s: [ERROR] cmdq_pkt_flush_async fail(-12)` —— P2 `MCNR/3DNR` 在 `1080p@120fps` 上把 `imgsys` cmdq 队列打爆，Camera2 框架严格保序机制阻塞回传（`sof_cnt` 持续堆积 `req id -1` 哑帧），把原本 120fps 的 RAW16 流一起拖死！
>    - 同时读热控与频点证实：`soc_max=60.8°C` 时 `cpu7` 从 `3.05 GHz` 被锁到 `1.40 GHz` 只能跑 `49.39 fps`；**清理旧缓存 + 冷却至 `50°C` + 关闭 P2 `3DNR/HWMM`（`vendor.debug.camera.3dnr.enable=0`, `vendor.debug.mcnr.force.hwmm=0`）后，`imgsys` 零报错，4K+ `Stream[0]` 实测帧率直接翻倍飙升至 `92.11 fps`（HUD `83.58 FPS`）**！

#### `+20 fps` 阶梯实机超频全量数据表（`IMX989` 纯 VTS 零改 PLL，全档截屏 + `dmesg` + `dumpsys` 三重验证）

| 通道 & 模式 | 目标帧率 & VTS (`0x0340`) | 硬件 VSYNC (`dmesg`) | ISP7s P1 出帧 | `Stream[0]` RAW16 实测 | 对焦与画面 | 瓶颈/结论 |
|---|---:|---:|---:|---:|---|---|
| **ID 22** Open-Gate `4096×3072` (`mode 18`) | **60 fps** (`fl=5008`) | **`60.00 fps`** | **`59.98 fps`** | **`59.82–59.85 fps`**（HUD `59.75`） | `PASSIVE_FOCUSED` 锐利 | **100% 满帧锁定（日用推荐）** |
| **ID 22** Open-Gate `4096×3072` (`mode 18`) | **80 fps** (`fl=3756`) | **`80.04 fps`** | **`79.92 fps`** | **`73.64–75.63 fps`**（凉机/关3DNR） | `PASSIVE_FOCUSED` 锐利 | 传感器/ISP 满速 80fps，受内存带宽/P2 轻限 |
| **ID 16** 4K+ `4096×2304` (`mode 7`) | **60 fps** (`fl=5720`) | `60.00 fps` | `59.98 fps` | **`59.87 fps`**（HUD `60.03`） | `PASSIVE_FOCUSED` 锐利 | **100% 满帧锁定** |
| **ID 16** 4K+ `4096×2304` (`mode 7`) | **80 fps** (`fl=4292`) | **`80.01 fps`** | **`79.96 fps`** | **`78.91–80.01 fps`**（HUD **`80.01`**） | `PASSIVE_FOCUSED` 锐利 | **100% 满帧锁定（高帧日用甜点）** |
| **ID 16** 4K+ `4096×2304` (`mode 7`) | **100 fps** (`fl=3436`) | `92–100 fps` | `92.50 fps` | **`87.74 fps`**（凉机） | `PASSIVE_FOCUSED` 锐利 | 稳定高吞吐，无 CSI/ISP 错误 |
| **ID 16** 4K+ `4096×2304` (`mode 7`) | **120 fps** (`fl=2864`) | **`119.3–120.0 fps`** | **`119.06 fps`** | **`92.11 fps`**（凉机+关3DNR，HUD `83.58`）；热控 60.8°C 时 `49.39`；非 Direct Preview 时 `19.03` | `PASSIVE_FOCUSED`，`1/121s` 清晰 | **硬件 120fps 0 错跑通**；受热控降频与 P2 `imgsys` 队列上限限制 |
| **ID 16** 4K+ `4096×2304` (`mode 7`) | **140 fps** (`fl=2452`) | 被上限截断 | — | — | — | **`dmesg` 实证非 SMVR MTK AE HAL 在 `set_max_framerate_by_scenario` 硬封顶 `1200` (`120.0 fps`)** |

### 5.8 `v3.2` 全机 17 路满血 RAW 通道最终实测验收矩阵（`com.motioncam.pro`）

| Camera ID | 镜头与模式 | 底层传感器 & Mode | `RAW_SENSOR` 输出 | MotionCam 等效焦段 | 实测帧率（`Frames produced` 硬件时间戳 / HUD） | AF / 对焦验证 | 状态 |
|---:|---|---|---|---|---|---|---|
| **ID 0** | 主摄标准 12.5MP | `IMX989` mode 0 | `4096×3072` 10-bit | `24mm 1X` | `30.0 fps` | 正常 PDAF | **PASS** |
| **ID 1** | 前置标准 8MP | `S5KGD2` mode 0 | `3264×2448` 10-bit | `26mm Front` | `29.92 fps` | 定焦 | **PASS** |
| **ID 2** | 2× 长焦标准 12.5MP | `IMX758` mode 0 | `4096×3072` 10-bit | `51mm 2.1X` | `29.89 fps` | 正常 PDAF | **PASS** |
| **ID 3** | 超广角满像素 12MP | `IMX663` mode 0 | `4032×3024` 10-bit | `17mm 0.7X` | `29.87 fps` | 正常 PDAF | **PASS** |
| **ID 9** | 主摄真 14-bit DCG16 | `IMX989` mode 20 | `4096×3072` 14-bit | `24mm 1X` | `30.0 fps`（ISO 50–200） | 双层修复 PDAF | **PASS** |
| **ID 11** | 主摄 50MP 硬件重排 | `IMX989` mode 9 | `8192×6144` 10-bit | `24mm 1X` | `14.88 fps` | 正常合焦 | **PASS** |
| **ID 12** | 长焦 50MP 硬件重排 | `IMX758` mode 9 | `8192×6144` 10-bit | `51mm 2.1X` | `14.95 fps` | 正常合焦 | **PASS** |
| **ID 13** | 前置 32MP 硬件重排 | `S5KGD2` mode 9 | `6528×4896` 10-bit | `26mm Front` | `14.97 fps` | 定焦 | **PASS** |
| **ID 14** | **主摄 2× ISZ** | `IMX989` mode 12 | `4096×3072` 1:1 裁切 | **`47mm 2X`** | **`30.00 FPS`**（实景截图锐利） | **`PASSIVE_FOCUSED` (`0.91m`)** | **PASS** |
| **ID 15** | **主摄 8K 30fps** | `IMX989` mode 17 | **`7680×4320`** 1:1 | `24mm 1X` | **`29.89 FPS`**（33MP 实时流） | **`PASSIVE_FOCUSED` (`0.92m`)** | **PASS** |
| **ID 16** | **主摄 4K+ 60/80/100/120fps（超频）** | `IMX989` mode 7 (OC) | **`4096×2304`** 16:9 | `24mm 1X` | **60fps=`59.87` / 80fps=`80.01`（锁满） / 100fps=`87.74` / 120fps=HW `119.3`・App `92.11`** | **`PASSIVE_FOCUSED`** | **PASS** |
| **ID 17** | **主摄 1080p 120fps** | `IMX989` mode 3 | **`1920×1080`** 4×4bin | `24mm 1X` | **`117.47 fps` / HUD `119.88 FPS`**（243帧/2.069s） | **`PASSIVE_FOCUSED` (`1.1m`)** | **PASS** |
| **ID 18** | **长焦 4× ISZ** | `IMX758` mode 12 | `4096×3072` 1:1 裁切 | **`103mm 4.3X`** | **`29.89 FPS`**（实景 4.3× 锐利） | **`PASSIVE_FOCUSED` (`0.68m`)** | **PASS** |
| **ID 19** | **主摄 1.4× ISZ 5.7K** | `IMX989` mode 11 | **`5760×3240`** 1:1 裁切 | **`34mm 1.4X`** | **`29.94 fps` / HUD `29.95 FPS`**（61帧/2.038s） | **`PASSIVE_FOCUSED` (`0.88m`)** | **PASS** |
| **ID 20** | **超广角 1080p 60fps** | `IMX663` mode 6 | **`1920×1080`** 2×2bin | `17mm 0.7X` | **`59.84 fps`**（Direct Preview 下 `libccd.so` 根治崩溃） | **`PASSIVE_FOCUSED` (`3.04m`)** | **PASS** |
| **ID 21** | **前置 3.2K 60fps** | `S5KGD2` mode 10 | **`3264×1836`** 16:9 | `26mm Front` | **`59.90 fps`**（124帧/2.070s） | 定焦 | **PASS** |
| **ID 22** | **主摄片门全开 4:3 60/80fps** | `IMX989` mode 18 (OG) | **`4096×3072`** 4:3 | `24mm 1X` | **60fps=`59.85 fps`（锁满） / 80fps=HW `80.04`・App `75.63`** | **`PASSIVE_FOCUSED`** | **PASS** |

### 5.9 模块 8（`v3.3`）：全镜头视频流（YUV / `P010` 10-bit）全解锁与天玑 9200 编码器核查

> **我是怎么想到的（跨机型定位思维链 — RAW 通了之后，怎么一步不漏打通第三方专业视频流 App）**：
> 1. **白名单加完却依然 `expose Aux 0` 的竞态定位**：给 `StaticProjectConfig.json` 加上 `lv.mcprotector.mcpro24fps` 后只重启 `cameraserver` 依然返回 `expose Aux 0`；直接 `kill -9 cameraserver` 抓启动日志，看到 `VivoJsonResourceManager: service is null / GetJsonConfigInfoSize 0` 与 `vivocameraserver` 才是解析 `/product/camera/jsons/` 的服务端 → **立刻发现 `dcg.sh` 先启 `cameraserver` 后启 `vivocameraserver` 的竞态**，改为先启 `vivocameraserver` + `sleep 1` 再启 `cameraserver`，瞬间 `expose Aux 1`。
> 2. **为什么 `mcpro24fps` 只扫 `0..6` 且隐藏了 `ID 9/11/15/16/17/20/21/22`？**：不靠瞎猜，用 `dexdump` 定位引用 `cameras_last_update` 与 `LENS_INFO_AVAILABLE_APERTURES` 的方法 `c6.n7.Yc`，10 秒锁定两道 App 规则：① 对 `vivo` SDK≥33 硬编码候选池 `0..6`（需写 `settings.xml` 的 `cameras`）；② 镜头列表按 `(35mm 等效焦距, 光圈, 朝向)` 三元组去重 → **想到用零光学副作用的 `LENS_INFO_AVAILABLE_APERTURES (0x00090000)` 差异化标识各虚拟通道**（如 8K=`f/1.80`、4K+OC=`f/1.12`、Open-Gate=`f/1.68`），零改 APK 即让全部 17 颗镜头原生显示！
> 3. **逐项比对 Camera2 视频流四张元数据表，一次补齐所有盲区**：解析 `dumpsys media.camera` 立刻抓出四处 RAW 模式不会暴露、但视频 App 必撞墙的缺口：
>    - **缺高解析视频尺寸**：`ID 15 (8K30)` 与 `ID 19 (5.7K)` 虽有 `RAW32` 全尺寸，但 `PRIV(34)/YUV(35)/P010(54)` 最高仅到 `4096×3072` → 同步向 `0x000d000a`（`int32[4]`）、`0x000d000b`（`int64[4]`）、`0x000d000c`（`int64[4]`）注入 `7680×4320`、`5760×3240`、`4096×2160`（三表缺一不可，否则 `StreamConfigurationMap` 校验失败）；
>    - **漏掉 10-bit `P010 (54)` 高帧率时长**：`v3.2` 只把 `32/34/35` 的 `minFrameDuration` 下调，漏了 `54 (YCBCR_P010)` → 补上 `cmp x0, #54` 即解锁 10-bit HLG/Log 高帧率；
>    - **原厂 20fps 锁**：`ID 2/9/18` 的 `4096×3072` 与 `4096×2304` 被压在 `50000000 ns (20fps)` → 统一钳位到 `<= 33333333 ns (30fps)`；
>    - **电影帧率缺口**：在 `0x00010014` 增补 `[25, 25]` 及高帧 `[48, 48], [50, 50]`。
> 4. **先算编码器硬件吞吐再查 OEM 限流**：对照联发科天玑 9200 (`MT6985`) 官方规格（8K30 / 4K60 HEVC）与实机 `dumpsys media.player` / `/vendor/etc/media_codecs_c2.xml`：`c2.mtk.hevc.encoder` 已给全 `Main10/High 6.1`、`YUVP010`、`max=7680×4320`、`blocks-per-second=3,888,000`（正好等于 `7680×4320@30` = `3840×2160@120` = `4096×3072@79`），仅 XML 码率封顶 `100 Mbps`、`performance-point-3840x2160=60`。

#### `v3.3` `mcpro24fps` 视频流（`GraphicBufferSource`）实机验收矩阵

| Camera ID | `mcpro24fps` 镜头标签 | 实测视频流分辨率 & 帧率 | `GraphicBufferSource` 实测帧率 | 说明 |
|---:|---|---|---:|---|
| **ID 15** | `15. 23mm, f/1.8 (后置)` | **8K `7680×4320 @ 30fps`**（HEVC） | **`31.78 fps`** | 真 8K30 视频流，画面锐利 |
| **ID 19** | `19. 32mm, f/1.75 (后置)` | **5.7K `5760×3240 @ 30fps`**（1.4× ISZ） | **`29.95 fps`** | 1.4× 传感器内变焦 5.7K30 |
| **ID 22** | `22. 23mm, f/1.68 (后置)` | **片门全开 `4096×3072 @ 60fps`** | **`60.54 fps`** | 真 4:3 Open-Gate 60fps 视频 |
| **ID 16** | `16. 23mm, f/1.12 (后置)` | **4K+ `4096×2304 @ 60fps`** | **`60.25 fps`** | 4K+ 60fps 稳态锁满（4K `>60fps` 仅限 RAW16） |
| **ID 14** | `14. 45mm, f/1.75 (后置)` | **2× ISZ `4096×3072 @ 30fps`** | **`30.16 fps`** | 主摄无损 2× Open-Gate 视频 |
| **ID 18** | `18. 99mm, f/1.6 (后置)` | **4× ISZ `4096×3072 @ 30fps`** | **`27.95 fps`** | 长焦无损 4× Open-Gate 视频（解除 20fps 锁） |
| **ID 2** | `2. 49mm, f/1.6 (后置)` | **2× 长焦 `4096×3072 @ 30fps`** | **`29.21 fps`** | 长焦解除 20fps 锁，支持 24/25/30fps Open-Gate |
| **ID 17** | `17. 23mm, f/1.2 (后置)` | **主摄 `1920×1080 @ 120fps`** | **`121.30 fps`** | 1080p 120fps 满血高速视频 |
| **ID 20** | `20. 16mm, f/2.06 (后置)` | **超广角 `1920×1080 @ 60fps`** | **`56.97 fps`** | 超广角 60fps 视频（含 `libccd.so` 保护） |
| **ID 21** | `21. 25mm, f/2.6 (前置)` | **前置 `3264×1836 @ 60fps`** | **`58.57 fps`** | 前置 3.2K 60fps 高帧视频 |
| **ID 9** | `9. 23mm, f/1.74 (后置)` | **DCG16 14-bit `4096×3072 @ 30fps`**（`280Mbps`） | **`30 fps`（`v3.4` 已彻底修复）** | `v3.4` 补丁 `libcam.halisp.imp.v4l2.so` 修复 `OBC_R1/T1` 16× 黑电平错配后，YUV 全色调/自然白平衡/正常 AE 完全恢复！ |

### 5.10 模块 9（`v3.4`）：编码器 `300 Mbps` 解锁 + `ID 9` DCG16 ISP7s `OBC_R1/T1` 14-bit 根治与高光紫斑闭环

> **我是怎么想到的（跨机型定位思维链 — 详参见 [00 · 思维链 12](00_逆向思维链与跨机型排障方法论.md)）**：
> 1. **编码器 100 Mbps 软顶突破**：拉取 `/vendor/lib64/libcodec2_mtk_venc.so` 反查 `0x19a00..0x19b68` 确认 MTK 内部 HEVC Level 表最高已支持 `240 Mbps`（Level 6.2 Main Tier）且无 `100 Mbps` 代码死锁；通过 `dcg.sh` / `motioncam.sh` bind mount 放宽后的 `/vendor/etc/media_codecs_c2.xml`（`c2.mtk.hevc.encoder: 1-300000000` + `performance-point-3840x2160=120`，`c2.mtk.avc.encoder: 1-200000000`）并按序重启 `android-hardware-media-c2-hal-1-2` 与 `media`。实机 `mcpro24fps` 在 **ID 22 片门全开 `4096×3072 @ 60fps`** 下拉到 `280 Mbps` 实录 2.304 秒（`83,018,334 B`），解析 `moov/mvhd` 测得真实平均码率 **`288.25 Mbps`**，`C2MtkVenc` 零报错。
> 2. **用一帧实机 14-bit DNG + 纯数学心算破案 `mcpro24fps` 死黑荧光绿 & AWB 算崩**：
>    - 实机抓取 ID 9 含高亮 LED 的 14-bit DNG（`25.4 MB`），测出白窗帘真实 Bayer 原始值 `(R=704, G=1296, B=640)`（`OB=64`，真实 `AsShotNeutral = (0.5195, 1.0, 0.4675)`），但 MTK 3A 写进 DNG 的 `AsShotNeutral` 却是 `(0.9275, 1.0, 0.3954)`（缺一半红增益），同时 `mcpro24fps` 白窗帘显示为纯荧光绿 `(R=0, G>0, B=0)`、暗部全死黑；
>    - 立刻意识到：**能把 `(704, 1296, 640)` 变成 `(0, +272, 0)` 的唯一操作就是统一减去 `1024`（RAW10 `6.25%` 满量程 OB）而非 `64`（RAW14 `0.39%` 满量程 OB）**！
>    - 反汇编 `/vendor/lib64/mt6985/libcam.halisp.imp.v4l2.so` 精准证实：`HwBlockOBC<cam_obc_r1>::storeToLocal (0x170df0)` 将 14-bit 数据库 `-1024 >> 2 = -256` 写入 12-bit `OBC_R1` 硬件寄存器（`apply 0x1713ec` 固定 `OBC_BIT_DEPTH = 12`），多扣整整 **16 倍**黑电平，且位于 `AAO` 之前把 AWB 和 AE 统计一并毒崩！
> 3. **一石五鸟的 `writeCtrl` 精确补丁（148 B / 37 条指令，零影响其他模式）**：
>    - 通过反汇编 `HalIspImpC2 (0x2d0550)` 与 `TuningControlFlowC2 (0x305d58)` 核实 `[HwBlock + 0x30]` 为 `m_sensor_idx`（主摄 IMX989 = **`0`**，切忌误写成 `sensor_dev=1`！），`[ctrl->base + 0xf4]` 为 `eSensorMode`（DCG16 = **`20`**）；
>    - 在 `HwBlockOBC<cam_obc_r1>::writeCtrl (0x17213c)` 与 `HwBlockOBC<img_obc_t1>::writeCtrl (0x191f7c)` 挂 `bl` 跳入 `PT_LOAD[2]` 尾部代码洞 `0x319340`（扩 `RX PT_LOAD` `0x26a340 → 0x26a3e4`），仅当 `m_sensor_idx == 0 && eSensorMode == 20` 时，按幂等守卫（`< -64` 才缩放）将 4 个 22-bit 有符号偏移及动态浮点偏移 `[this+0x84..0x90]` 精确除以 16（`-256 → -16`），紧接着由原版 `writeCtrl` 自动同步给 **`OBC_R1/T1`、`BPC_R1`、`RNR_R1/T1`、`OBCSYNC` 与 `AAO/AWB/AE/LTM/HLR`**！
> 4. **实机闭环验收**：
>    - **`mcpro24fps` ID 9 (`4096×3072@30, 280Mbps`)**：画面瞬间恢复饱满全色调与锐利暗部细节，AE 回归正常 `ISO 815, 1/33s`，`android.colorCorrection.gains` 从破损的 `R=1.08×` 恢复至 **`[2.352, 1.000, 1.000, 1.601]`**；
>    - **MotionCam Pro ID 9（14-bit DNG + `RAW_VIDEO`）**：实拍 DNG `AsShotNeutral` 从 `(0.9275, 1.0, 0.3954)` 精准回归 **`(0.4472, 1.0, 0.5511)`**（`R=2.236×, B=1.815×`），开启 `Highlight Reconstruction + ACES` 后强高光紫斑彻底消除；
>    - **`dcg.sh off → on` 完整回环通过**：`off` 恢复原厂 `1-100000000` 码率与 0 残留挂载，`on` 恢复 `STATE=on`、23 设备、`1-300000000` 码率与 16/16 `SHA256SUMS OK`。

---

### 5.11 模块 10（`v3.5`）：攻破 MTK SMVR 4K 120fps 管线双闸 + `4096×2304 @ 120fps` 零丢帧实录（`dcg16_50mp-v3.5.zip`）

> **跨机型通用思维链（我是怎么想到的 — 详细方法论见 [00 · 思维链 13](00_逆向思维链与跨机型排障方法论.md)）**：
> 1. **先算 SoC VENC 物理硬件账**：核查 `/sys/devices/platform/17020000.venc/of_node/` 与 `libcodec2_mtk_venc.so::getHEVCLevel (0x707f0)`——天玑 9200 硬件 VENC 具备 `688 MHz (opp-4)` 挡位与 HEVC **Level 6.1 (`24838`)**（上限 `2.139G samples/s`），`4096×2304@120` 仅 `1.132G samples/s`，且实测 `mcpro24fps` 开 120fps 时 `C2MtkVencExt` 已直接打印 `HFVR feature on from framerate: 120.000000`，证明瓶颈不在编码器而在 Camera HAL 的 `P2GMgr::init`！
> 2. **A/B 对比“能跑的 `ID 17 (1080p@120)`”与“秒崩的 `ID 16 (4K@120)`”日志抓出暗锁 1**：对比两条 `PipelineModelSessionBuilder_SMVR` 日志，唯一异常差异为 `StreamingFeatureSetting.batch[0]` 在 1080p 下为 `4`，在 4K 下退化为 `1`（尽管 `P1Configuration.batchNum=4`）。反汇编 `libmtkcam_hal_core_featurepolicy.so::FeatureSettingPolicy::updateBatchSize (0x8ab10)` 与 `libmtkcam_pipelinepolicy-smvr.so::ConfigStreamInfoPolicy_SMVR (0x9690)` 证实：二者都查静态元数据 **`0x00010023` (`android.control.availableHighSpeedVideoConfigurations`)** 匹配 `(videoImageSize.w, videoImageSize.h)` 以决定 `batchSize`；原厂仅登记了 `1920×1080` 与 `1280×720`。
> 3. **追进 `P2GMgr::init → initConfig → NSCam::MCNR::validate` 抓出暗锁 2**：补齐 `0x00010023` 与 `0x800f0001` 后 `batch[0]` 立刻变为 `4`，但 `P2GMgr init FAIL!` 仍复现。反汇编 `libmtkcam.featurepipe.p2g.so::P2GMgr::initConfig (0xf2c88)` 调用的 `libfeature.mcnr.so::NSCam::MCNR::validate (0x2080)`，在 `0x2310..0x2374` 直接锁定 4K SMVR 硬断言：`if (isSMVR && p1f0.w >= 3840) check(p1me.w == 576)`（`0x232c: cmp w8, #0xeff; 0x2334: mov w8, #0x240`），而 P1 SMVR 实际分配的 `drzs4no3` ME 流为 **`288×176`**，导致 1080p 绕过检查通过、4K 必挂！
> 4. **三点最小外科手术补丁**：
>    - **`libmtkcam_metastore.so`（新增第二代码洞 `0x199000`）**：因原洞 `0x1956e0` 已占 `2322 / 2336 B`，将 `phdr[9] PT_NOTE` 转为 `PT_LOAD (R E, offset/vaddr=0x199000, size=0x1000)` 注入 `ext_patch_high_fps`（`328 B`），对 `max_fps >= 120 && w >= 3840`（`ID 16`）向 `0x00010023` 追加 `[w, h, 30, 120, 4]` & `[w, h, 120, 120, 4]`，向 `0x800f0001` 追加 `[w, h, 120, 4]`（覆盖 `3840×2160`、`4096×2160`、`4096×2304`）；
>    - **`libfeature.mcnr.so`（仅 4 字节！）**：将 `0x232c` 由 `713bfd1f`（`cmp w8, #0xeff`）改为 `14000004`（`b 0x233c`），令 4K 120fps 沿用与 1080p 120fps 相同的路径绕过 `p1me.w == 576` 断言（同时保留 480fps `192` 检查），并将 `libfeature.mcnr.so` 纳入 `dcg.sh` `LIBRARIES`（`/vendor/lib64/libfeature.mcnr.so` 为指向 `mt6985/libfeature.mcnr.so` 的软链，OverlayFS 自动双向生效）；
>    - **`media_codecs_c2.xml`**：将 `c2.mtk.hevc.encoder` 的 `blocks-per-second` 由 `80-3888000` 放宽至 **`80-4608000`**（覆盖 `4096×2304@120 = 4,423,680`）。
> 5. **实机 `mcpro24fps` 实录 `.mov` `moov/mdhd/stsz/stts` 原子精准验算（零丢帧、1 µs 抖动！）**：
>    - **`3840×2160 @ 120fps` HEVC (`275 Mbps` 目标)**：实录 `4.2044s`，`503` 帧 → **`119.64 fps`**，`>10ms` 丢帧间隙 = **`0`**，全片帧间隔 `p50=8375 µs, p95=p99=max=8376 µs`，真实平均码率 **`251.88 Mbps`**；
>    - **`4096×2304 @ 120fps` 4K+ 满宽 HEVC (`275 Mbps` 目标)**：实录 `4.1458s`，`496` 帧 → **`119.64 fps`**（精确锁死 IMX989 mode 7 硬件 VTS 周期 `8.3755 ms`），`>10ms` 丢帧间隙 = **`0`**，UI 丢帧计数 = **`0`**，全片 496 帧间隔全部落在 **`8375–8376 µs`（抖动 ≤ 1 微秒！）**，真实平均码率 **`272.41 Mbps`**，`C2MtkVenc` 与内核 `dmesg` 零报错！
>    - **`dcg.sh off → on` 完整回环通过**：`dcg16_50mp-v3.5.zip`（`3,414,825 B`），17/17 `SHA256SUMS OK`，`STATE=on`，23 设备与 `blocks-per-second="80-4608000"` 全数就位。

---

### 5.12 模块 11（`v3.6`）：视频流按焦段自动切换 Sensor Mode（8 焦段零冗余）+ `ID 9` DCG16 自动曝光 AE 严格 ISO 50–200 双锁（`dcg16_50mp-v3.6.zip`）

> **跨机型通用思维链（我是怎么想到的 — 详细方法论见 [00 · 思维链 14](00_逆向思维链与跨机型排障方法论.md)）**：
> 1. **架构分层（RAW 与视频各归其位）**：MotionCam Pro RAW16 继续保留全部 **17 路**独立虚拟 RAW ID（`0, 1, 2, 3, 9, 11..22`）100% 零改动；而 `mcpro24fps` 等视频 App 按焦段收敛为 **8 颗干净镜头**（`0|1|2|3|9|14|18|19`：`17mm 0.6× UW`、`24mm 1× 主摄全能`、`24mm 1× DCG16 独立`、`34mm 1.4× ISZ`、`47mm 2× ISZ`、`50mm 2× 光学长焦`、`103mm 4× 长焦 ISZ`、`前置`），彻底消除同焦段重复视频 ID。
> 2. **静态视频能力合并（`libmtkcam_metastore.so` 洞 2 `0x199000`，`1284 / 4096 B`）**：
>    - 在 `ext_post_done` 仅为 `ID 0 / 3 / 1` 的视频格式（`PRIV=34 / YUV=35 / P010=54`）注入合并后的高规分辨率、高帧率时长与 SMVR `0x00010023 / 0x800f0001` 条目（`ID 0` 注入 `7680×4320@30`、`4096×3072@60`、`4096×2160/4096×2304/3840×2160@120 batch=4`、`1920×1080@120`；`ID 3` 注入 `1920×1080@60`；`ID 1` 注入 `3264×1836@60`），**绝不修改 `ID 0 / 3 / 1` 的 `RAW_SENSOR(32)` 尺寸与 `pixelArraySize`**，保障原厂拍照与 MotionCam RAW16 零变动。
> 3. **动态视频自动切模（`libmtkcam_hal_core_featurepolicy.so` `0xdff40` → cave `0x10b840`，`512 B`）**：
>    - 实测踩坑证实：`mcpro24fps` 在 SMVR 120fps 下 `sessionParams` 为空，在普通 60fps 下 `sessionParams` 带 `0x00010005 = 30`，不能靠 `sessMaxFps > 30` 触发切模；经反汇编 `updateStreamConfiguration_Streaming (0x88390/0x88cf8)` 证实 `[pParsedAppConfiguration + 0x70]` 即为 `pParsedSMVRBatchInfo`（非空即 SMVR）。
>    - 保留全部静态虚拟 ID（`9, 11..22`）路由不变；对 `openId ∈ {0, 1, 3}` 设三道硬护栏——① `vAppImage_Output_RAW16` 非空直接放行、② `videoW==0 || videoH==0` 直接放行、③ `sessMaxFps > 120`（240/480fps 原厂慢动作）直接放行——其余视频流按 `(openId, videoW, videoH, hasSMVR)` 自动切模：
>      - **`ID 0`（24mm 主摄）**：`w >= 7680` → `mode 17 (8K30)`；`4096×3072` → `mode 18 (Open-Gate 4:3 24..60fps)`；`w >= 3840 && h <= 2304` → `mode 7 (4K/DCI/4K+ 24..120fps)`；`w <= 1920 && h >= 1080` 时 `hasSMVR || sessMaxFps >= 90` → `mode 3 (1080p120)`，否则 `mode 7`（4K 超采 1080p 24..60fps）；
>      - **`ID 3`（17mm 超广角）**：`w <= 1920 && h <= 1116` → `mode 6 (1080p 24..60fps)`，否则原厂 `4K/4:3 30fps`；
>      - **`ID 1`（前置 32MP）**：`w <= 3264 && h <= 1836` → `mode 10 (3.2K/1080p 24..60fps)`，否则原厂 `4:3 30fps`。
>    - 排障教训：调用 `IMetadata::entryFor` 释放临时 `IEntry` 时务必用 `llvm-objdump -d --section=.plt` 精确核对 `IEntry::~IEntry()@plt`（本机为 `0x109710`，误用 `0x1096f0` `IEntry::push_back` 会立即触发 `camerahalserver` SIGSEGV）。
> 4. **双锁根治 `ID 9` DCG16 自动曝光 AE 飙 ISO（`libcam.hal3a.v3.ae.v4l2.so` cave `0x9b270`，`212 B`，扩 `RX PT_LOAD` `0x79270 → 0x79350`）**：
>    - 暗室实测发现仅钳位静态元数据 `[50, 200]` 和 `checkAEPline` 仍会让 Auto AE 越过 P-line 最暗锚点外推至 **`ISO 7577`**，引发满屏青绿数字噪点。
>    - 经反汇编 `AeMgr::setSensorMode (0x425c8)` 确认 `m_eSensorMode` 位于 `[this + 0xae0]`，`m_i4SensorIdx` 位于 `[this + 0x14]`；经 `AeMgr::proModeModifyAEoutput (0x8d724)` 与 `getTableLog (0x350ac)` 确认 `ae_algo_main_out_exp` 的 10 项曝光表（`+0x08`, 步长 `0x50`）字段：`afe_gain (+0x14, 1024=1×)`、`isp_gain (+0x18, 4096=1×)`、`iso (+0x20)`。
>    - 植入**前后双锁**（仅当 `sensorIdx == 0 && sensorMode == 20` 触发）：① **Hook 1 (`checkAEPline @ 0x55a88`)** 钳位 `ae_pline_anchor_tbl` 全部 30 项 `iso_ratio_max/min <= 4000 (4.0×)`，引导 AE 优先拉满快门再升 ISO；② **Hook 2 (`UpdateSensorISPParams @ 0x67348`, 替 `bl getAEState@plt`)** 在写入传感器与 `updateAEInfo2ISP` 前遍历 10 项曝光表强制硬钳 **`afe_gain <= 4096`、`isp_gain <= 4096 (1.0×)`、`iso <= 200`**。将 `libcam.hal3a.v3.ae.v4l2.so` 纳入 `dcg.sh` `LIBRARIES`（18 项 `SHA256SUMS`）。
> 5. **实机全量验收（`v3.6`）**：
>    - **`ID 9` DCG16 Auto AE（暗室实拍 `A↓M`）**：由补丁前 `ISO 7577` 满屏青绿噪点彻底锁定为 **`ISO 200, 1/30`**，14-bit 画面纯净无噪点；手动模式 `ISO 50–200` 同步生效；
>    - **`ID 0` 主摄单镜头四模式自动切模**：`4096×2304 @ 120fps` 实录 `.mov` **`336 帧 / 2.81s = 119.42 fps`、0 丢帧、帧间隔 `8.398–8.399 ms`（1 µs 抖动）、`275.5 Mbps`**；`4096×3072 @ 60fps` 自动切 `mode 18 (sen_fps=80, 中位间隔 16.658 ms)`；`7680×4320 @ 30fps` 自动切 `mode 17 (sen_size=33177600)`；`1920×1080 @ 120fps` 自动切 `mode 3 (sen_fps=120, batch=4)`；
>    - **`ID 3` 超广角 & `ID 1` 前置自动切模**：`ID 3` `1080p60 → sen_fps=60 (mode 6)` / `4K30 → sen_fps=30`；`ID 1` `3264×1836@60 → sen_fps=60 (mode 10)` / `3264×2448@30 → sen_fps=30`；
>    - **MotionCam Pro RAW16 回归**：`ID 0` BWC 为 `sen_fps=30, sen_size=12582912, video=0`（100% 原厂 `mode 0`），17 路 RAW 零回归；
>    - **`dcg.sh off → on` 回环通过**：`dcg16_50mp-v3.6.zip`（`3,644,076 B`，SHA-256 `20f72fec20423230d0048c1368dc43ea4342654dcf1194596815a27182fbe629`），18/18 `SHA256SUMS OK`，`STATE=on`。

---

### 5.13 模块 12（`v3.7`）：ID 9 DCG16 视频暗部根治（OBC/DBS/RNR + AFE→ISP 增益接力）+ 23 路全开与 vivo 原相机零改动热共存（`dcg16_50mp-v3.7.zip`）

> **跨机型通用思维链（我是怎么想到的 — 详细方法论见 [00 · 思维链 15 / 16](00_逆向思维链与跨机型排障方法论.md)）**：
> 1. **DCG16 视频流暗部压黑根治与全量程 Auto AE（零 debug 属性）**：
>    - **`libcam.halisp.imp.v4l2.so`**：在 `m_sensor_idx == 0 && eSensorMode == 20` 门控下，除 `OBC_R1/T1` 偏移 `>> 4`（`-256 → -16`）外，通过实机单块消融确认并精准关闭 **`OBC_DBS`**（动态黑电平偏移）与 **`RNR_R1 / RNR_T1`**（按 RAW10 标定的 RAW 域降噪），彻底消除 14-bit 低码值暗部被误裁黑与涂抹断层。
>    - **`libcam.hal3a.v3.ae.v4l2.so`**：将 `v3.6` 的“硬锁 `isp_gain <= 4096`”升级为**模拟封顶 + 线性数字接力**——严格钳位上层 AE 请求域 **`afe_gain <= 4096`（`4.0×`，经内核 `gain_pre_handler` `×16` 精准锁死 IMX989 片上 HCG `≤ 64× / 0x3f00`）**，并将超出的增益倍率无损转移至线性 **`isp_gain`（最高 `131072 = 32×`，Auto AE 平滑覆盖 `ISO 50 – 6000+`）**，暗光视频可用且零青绿彩噪。
>    - **Log 曲线边界**：MTK ISP7s `GgmMgr / TNC_TGGM` 在极陡暗部 Log 曲线下可能触发 `HOMG ≤ 3.5 stops` 斜率溢出；实测 `mcpro24fps` 使用 `Rec.709` 或平滑 `mS-Log3` 均暗部线性通透、直方图左右连续。
> 2. **23 路全开与 vivo 原厂相机（`com.android.camera`）热共存（已测原厂 APK 零改动全通过）**：
>    - **`libcameracustom.so`**：将 `ID 9`（`objs[5]`）从 `"tricam"` 更名为 **`"rawdcg"`**，彻底消除与原厂多摄逻辑名碰撞，实测 `Camera 10 (SAT)` 静态元数据 100% 回归原厂（`zoomRatioRange=[0.6, 40.0]`、`multiCamZoomSteps=[0.6, 1.0, 2.0]`）。
>    - **`libcam.halisp.v4l2.so`（新增入 `dcg.sh` `LIBRARIES`）**：修复 MTK ISP7s `IHalISPAdapter::createInstance` 硬编码 `SENSOR_IDX_MAX = 20` 导致的死锁/失败，对 `sensor_idx >= 20` 安全重映射回对应物理传感器（`20→3, 21→1, 22+→0`）。
>    - **`libmtkcam_metastore.so`**：在 `0x199000` 洞 2 新增钩子（`0x134360 → 0x199520`），为全部 13 路自定义虚拟 ID（`9, 11..22`）写入 `com.vivo.chi.override.CameraType = "RawDummy\0"`，由原厂 `VivoCamera.apk`（`VCameraInfo` 检测含 `"Dummy"`）自动过滤不干扰主流程。
>    - **`libvcf_platform.so`（纳入 `motioncam.sh` bind mount `/vendor/lib64/libvcf_platform.so`，扩 `RX PT_LOAD` 至 `0x1a02f0`）**：植入 **6 处最小外科手术钩子**：
>      1. `getPhysicalIdByCameraType (0x7dba0 → 0x1a0210)`：跳过 `9, 11..22`，确保 `SAT` 拿到原厂 `Master=0, Wide=3, Tele=2`；
>      2. `HwDeviceManager::init (0xa0728 → 0x1a0240)`：仅将 `9, 11..22` 归入 `Cat 3`，保住原厂 `Cat 0 (0..8, 10)` 与 PostProc 槽位；
>      3. `isPublicDevice (0x7d380 → 0x1a0280)`：对 `9, 11..22` 返回 `true`，确保 `"RawDummy"` 绝不向 MotionCam Pro / `mcpro24fps` 隐藏自定义镜头；
>      4. **`PlatformOperation::SetTorchModeInternal (0x9c0c0 → 0x1a02c0)`、`turnOnTorchWithStrengthLevel (0x9ccfc → 0x1a02d0)` 及其 virtual thunk (`0x9cdc8 → 0x1a02e0`)**：为原厂固定数组 `m_torchStatus[15]`（`[this + 0x40..0x7b]`）补上 `cmp camId, #15; b.hs skip` 越界守卫！根治了此前 `camId=15` 踩坏 `m_zoomTag (+0x7c)`、`camId=16` 踩坏 `m_dropCallbacks (+0x80)`、`camId=18` 正好将 `IPlatformOperation::getInstance()` 的 `__cxa_guard (+0x88 = 0x1ade20)` 清零触发二次构造导致 `m_zoomTag` 变为 `1 (TYPE_RATIONAL=0x5)`、`appRatio=0`、`SATController` SIGSEGV 与 `metadata.cpp:469` SIGABRT 的世纪级隐蔽越界 Bug！
> 3. **实机全链路验收（`v3.7`）**：
>    - **vivo 原相机（`STATE=on` 23 路全开）**：`Device 10 (SAT)` `1×`（190 帧）、`0.6×` 超广角（1904 帧）、`2×` 长焦（2015 帧）、`录像`（118 帧）、`Device 1` 前置（123 帧）全部实拍截屏验证通过，且可在 MotionCam Pro ↔ `mcpro24fps` ↔ vivo 原相机间直接无缝切换，无需 `dcg.sh off`，全程零崩溃；
>    - **`mcpro24fps`**：镜头表保持精简 5 路（`0 / 1 / 2 / 3 / 9`），`ID 9` DCG16（`Device 9`, 134 帧, `4096×3072@30, ISO 109`）暗部层次完整无压黑；`ID 0` 正常出帧；
>    - **MotionCam Pro**：`dumpsys media.camera` 复核全部 23 设备与 **17 路 RAW（`0..3, 9, 11..22`）**零缺失，`Device 18 (103mm 4.3× ISZ RAW)` 实测 `504` 帧 `30.01 fps` Direct Preview 稳定出流；
>    - **`dcg.sh off → on` 回环通过**：`off` 干净卸除全部挂载回退至 `11` 路纯原厂，`on` 秒切 `23` 路，**20/20 `SHA256SUMS OK`**，`dcg16_50mp-v3.7.zip`（`4,416,766 B`，SHA-256 `dcf53a262b295745061d0b6c035139e7b4963a0654491f814355d02209f7cd4`）。

---

### 5.14 模块 13（`v3.8`）：ID 9 DCG16 零属性 16-bit LBIT 双模压扩 + `LSC` 旁路根治暗部偏蓝与紫绿同心环 + 全局 Log 硬件 `HLR` 解锁与 MTK `TNC_TGGM_END_VAR` 高光闪烁竞态根治（`dcg16_50mp-v3.8.zip`）

> **跨机型通用思维链（我是怎么想到的 — 详细推导链见 [00 · 思维链 17 / 18](00_逆向思维链与跨机型排障方法论.md)）**：
> 1. **16-bit LBIT 全链路升级（零 debug 属性，`libccd.so` + `libcam.halisp.imp.v4l2.so`）**：
>    - **`libccd.so` (`0x35d58 → cave 0x811b0`)**：放行 `op_bit = 14 / 16` 进入 P1 LBIT 配置分支。
>    - **`cave_opbit (0x3194c0)` & `cave_dgn (0x319540)`**：仅对 `sensor_idx == 0 && mode == 20`（`ID 9 DCG16`）自动将 `ctrl->vhdr_r1_info.op_bit (+0x2f4)` 置为 `16` 并锁死 `DGN_GAIN = 4096 (1.0×)`。
>    - **`cave_obc_rnr (0x319340)`**：在 16-bit LBIT 下统一写整数 `OBC_OFFSET = -256 (0x3fff00)`、**清零分数偏移 `OBC_OFFSET_F ([x8+0x10..0x14])` 与 `m_is_dynamic_obc ([x20+0x7c])`**、同步浮点均值 `-256.0f`，并维持 `OBC_DBS / RNR_R1/T1` 旁路，彻底消除暗部偏蓝/偏青。
>    - **`AAO pregain1 >> 4`（`cave_ltm 0x319580`）**：在 `libccd.so::config_aa_branch` 核实 `mtk_cam_uapi_awb_param`（`meta_cfg + 0x40e0`）中 **`pregain1` 位于 `meta_cfg + 0x414c..0x4154`（`512`）** 而 **`pregain2` 位于 `+0x423c..0x4244`（`512`）串联在后**，仅对 `pregain1` 带 `>=256` 幂等守卫右移 `>> 4`、不动 `pregain2`，实现 `Rec.709`（`0.02 EV`）与 `mS-Log3`（`0.05 EV`）精确自动曝光与中性白平衡。
>    - **`cave_lsc_r1 / cave_lsc_t1 (0x319e10)` 旁路 `ID 9` 镜头阴影矫正**：即使到 16-bit + `k=8.0`，实机扫描线（`ring_0_base_12b` vs `ring_1_lscOFF_12b` 及 `1/7680s` 复测）证明 `LSC` 仍在极暗外圈残留 `R-G=+1.9, B-G=+1.8` 紫边与内圈 `-0.8` 绿环，拉高 `S-Log3` 曲线即显现“紫圈”。在 `HwBlockLSC<cam_lsc_r1/cam_lsc_r1w/img_lsc_t1>::decision`（`0x14220c / 0x144c5c / 0x147664`）仅对 `ID 9` 强制 `disable = 1` 并由 `apply` 通过 `setTopEnable(false)` 旁路，彻底杜绝任何快门/曲线拉升下的径向紫绿同心环。
>    - **P2 → P1 双模 Möbius 压扩（`cave_tnc_tm 0x319d90` + `cave_ltm_dec` + `cave_ltm` + `cave_ggm 0x319780`）**：扩展 RW `.bss` 槽位 `0x33b7d0`，由 `HwBlockTNC::getNvram (0x20af14)` 实时把 P2 `tone_map_mode` 传回 P1，驱动 `LTM_R1`（`C_k(t) = kt/(1+(k-1)t)`）与 `GGM_R1/R2/R3` 逆曲线在 **`Rec.709` 用 `k = 2.0`（零过饱和）**、在 **Log (`CONTRAST_CURVE`) 用 `k = 8.0`（暗部 `+3.0 bit` 精度）**。
> 2. **全局 Log 硬件 `HLR` 解锁 + 根治 MTK `GgmMgr / TNC_TGGM_END_VAR` 高光闪烁竞态**：
>    - **`HwBlockHLR<cam_hlr_r1/r1w/img_hlr_t1>::decision`（`0x134424 / 0x1363e4 / 0x138354`）**：全局解除 `TONEMAP_MODE_CONTRAST_CURVE` 禁用硬件 RGB `HLR` 的限制，并在 `cave_ltm` 对 `ID 9` 写入 `HLR_LINK * 272 / 256` 对齐 `15408/16383 = 94.05%` 满阱天花板。
>    - **`cave_tggm_fix (0x319dc0 → 0x20b18c)`**：通过实拍 `.mov` 解帧与 `TGGMFIX` 逐帧日志证伪全部 DCG/HLR 假说后，抓获 MTK 共享单例 `GgmMgr::m_ggm_end_var (+0x4408)` 跨线程竞态在 `858 ↔ 1018` 跳变导致的 `215 ↔ 255` 高光闪烁 Bug；当 `tone_map_mode == 1` 时原子从 `TNC_TGGM_LUT[255]` 取 `max(R, G, B)` 写入 `TNC_TGGM_END_VAR`，**不截断任何 `<4064` 真实高光且随曲线终点自适应**。
> 3. **实机全链路验收（`v3.8`）**：
>    - **`mcpro24fps` `mS-Log3` 实录 `.mov`**：`ID 9` 高光 `std` 从 `6.00 → 0.039`、`max_f2f` 从 `13.05 → 0.129`；`ID 0` 高光 `std` 从 `3.89 → 0.035`、`max_f2f` 从 `8.37 → 0.108`；`ID 9` 在 `Device 9` 上 `62` 帧零报错；
>    - **三端热共存 & 可逆回环**：`dcg.sh off (11 设备) → on (23 设备)`，20/20 `SHA256SUMS OK`；vivo 原相机（`Device 10`, `53` 帧）、MotionCam Pro（23 设备 / 17 RAW，`Device 18`, `66` 帧）、`mcpro24fps` 全通零回归；打包 **`dcg16_50mp-v3.8.zip`**（`4,418,791 B`，SHA-256 `15cd34b4067ea5c4f79be8f73cd4f6605d522eec489f4964472407f90d70459e`，现归档至 `archive/`）。

---

### 5.15 模块 14（`v3.9`）：全局根治 `GgmMgr` 陡峭 Log 黑屏 + 原厂 `4K60` 劫持崩溃 + `mcpro24fps 4096×2304@120` 自动预览拦截 + 全栈 LKM/SELinux/打包器加固（`dcg16_50mp-v3.9.zip`）

> **跨机型通用思维链（详细推导见 [00 · 思维链 19 / 20 / 21 / 22](00_逆向思维链与跨机型排障方法论.md)）**：
> 1. **双端反汇编破案 `GgmMgr` 陡峭 Log 黑屏**：反编译 `mcpro24fps` DEX（`Lc6/n7;.C7/o2`）证实拉满 `mS-Log3 (toplimit=1000 / 3800%)` 发出的 `float[192]` 完全合法，但首段斜率达 `37.73`；反汇编原厂 `/vendor/lib64/mt6985/libcam.isptuning.v4l2.so` 发现 `GgmMgr::array_to_GMA (0x279f0)` 硬编码 `MAX_SLOPE_TABLE[4] = {32, 16, 8, 2}`，超限即报错返回 `false`，而 `setTonemapCurve_Red/Green/Blue (0x2753c)` 忽略返回值直接把内部缓冲 `this + 0x440c` 刷入硬件 `GGM_LUT`——未切镜头时残留旧曲线看似有画，切到 `ID 0` 再切回 `ID 9` 重建 `GgmMgr` 后全 0 缓冲写进硬件，瞬间永久黑屏。
> 2. **单 `.so` A/B 热切锁死两项高隐蔽回归并守住 ELF/SMVR 边界**：
>    - **原厂相机 `4K 60fps` `SIGABRT` 修复（`payload/libmtkcam_hal_core_featurepolicy.so`，终版 SHA-256 `23b874c4b5dd291c325148ef8141685e3db3af751c42542985ff797b8da8cea0`）**：`v3.6..v3.8` 的 `0x10b9c4..0x10b9d8` 将 `w23 >= 3840 && w24 <= 2304` 无条件强制改写为 `sensorMode = 7 (4096×2304@120)`，导致原厂相机切到 `4K 60fps` 开启物理 `ID 0 (3840×2160@60)` 时被劫持崩溃。我们在洞尾 `0x10ba40..0x10ba5c` 写入 7 条精准守卫指令并**显式扩展 ELF RX `PT_LOAD` (`0xd0/0xd8`) 由 `0xcda40 → 0xcda5c`（排他末尾 `0x3e000 + 0xcda5c = 0x10ba5c < 0x10c000`）**：先判 `cbnz w25, mode7`（保住 `mcpro24fps` `3840×2160` 空 `sessionParams` 的 SMVR 120fps），再将非 SMVR `w23 == 3840 && w26 <= 60` 放回原厂 `w0`（恢复 `scen: 6` `4K60`），同时保留 `>60fps` 与 `4096×2160/2304` 进 `mode 7`。
>    - **`mcpro24fps` `4096×2304@120` 自动预览修复（`payload/libmtkcam_metastore.so`，终版 SHA-256 `0e8b8ccb42f5d16234e950c289410cba5adda352e862fea061b00ec3c001083f`）**：当 `size_on_preview=0 (Auto)` 时，App 在本机上选用 `d000a` 内的 `2240×1260 (16:9)` 预览，导致 AOSP `SurfaceUtils.checkConstrainedHighSpeedSurfaces` 因该尺寸不在 `0x00010023` 表内拒绝建会话。现于空闲区 `0x1995b0` 新建含 `(2240, 1260)` 的解耦尺寸表并仅重指 `0x1993c0`（`0x00010023`），保持 `0x19944c`（`0x800f0001` SMVR 主表）指回 `0x1994f0` 不变。
>    - **全栈确定性打包与运行时/内核加固**：`libcam.halisp.imp.v4l2.so`（`54c43317...`）在 `0x2d8bb0/bd4/bf8` 挂入 `cave_tm_san` 与零栈加固并纳入 `rebuild_v39_tmfix.py` 四库基线守卫 + `os.path.lexists()` 事务校验 + NDK `llvm-objdump` 反汇编与分支仿真 `--self-test`；`x90_dcg_helper1.ko`（`ebb0fd4d...`）锁定 `OG_FPS=80 / OC4K_FPS=120`、LLD 18 构建校验、Clang Cross-DSO CFI `no_sanitize("cfi")`、严格按 `unregister_probes() → wait_rcu() → restore_tables() → restore_adaptors()` 反序卸载 + `__atomic_compare_exchange_n` + `copy_from_kernel_nofault()` 与 `TRY/ENUM` 零副作用；KSU 控制脚本补齐直写文件 `camera_dump`（避免将大输出传给外置 `/system/bin/printf` 触发 `E2BIG`，并将 `normal/public/all` 与 `Device Mappings` 逐项校平）、匿名管道 `run_timed_cmd`（生产者 `timeout -k 2` + `cat` 读端 `timeout -s KILL` 避开 SELinux `device:s0` Binder 拒绝与 `SIG_IGN`），并在停服校验阶段由 `/system/bin/service list` 确认 `media.camera` 已注销。
> 3. **实机与终版全链路验收**：终版 **`dcg16_50mp-v3.9.zip`**（`4,428,712 B`，SHA-256 `48f4caf5f4b35799ad57ef86e73e5133c9f1e9465a3bd54b5a2c4a68d0f295e9`）通过全量 `--self-test`、`gpt-6.2-astra` 只读对抗复审（`APPROVED`）与真机 20/20 `SHA256SUMS OK`、`dcg.sh off (11 相机 / 3 normal) → on (23 相机 / 16 normal)` 回环（`OG4:3(m18 80fps fl=3756) + 4K+OC(m7 120fps fl=2864)`）：
>    - **vivo 原相机 `4K 60fps`**：切入无崩溃，`dmesg` 稳锁 `scen: 6 (600/600 fps, fl: 6032)`，`HAL_PID` 零重启，实录 `.mp4`（`23,620,004 B`, `3840×2160` `avc1`, `121 帧 / 2.016s = 60.02 fps`）；
>    - **`mcpro24fps` `4096×2304@120` + `size_on_preview=0 Auto`**：零报错直出预览并锁 `scen: 7 (1200/1198 fps, fl: 2876)`，实录 `V261206-023544-120fps-auto_exp-tmc_mslog3_0.mov`（`815,013,591 B`, `4096×2304` `hvc1`, **`2605 帧 / 21.818s`、平均吞吐 `119.40 fps`**），`mS-Log3 3800%` 切镜头 `curveRed` 非零无黑屏；
>    - **MotionCam Pro**：冷启即入 `ID 9 (scen=20 dt=0x2d pdaf_dt=0x32)`，17 路 RAW 与 `ID 16` `4K+120fps` 全部畅通。

### 5.16 版本演进速查（`v2.0 → v3.9` 每代引入层与“关档”恢复边界）

| 版本里程碑 | 核心演进内容 | 此时新增的挂载/改动层 | `dcg.sh off` 恢复边界 |
|---|---|---|---|
| `v2.0–v2.2` | 单路 RAW14（改写 `mode 0/1`）、`maxCurvePoints=64` 防 `fpipe.g_me SIGABRT`、PDAF 暂回 `0x30` 保主图出帧 | LKM + `libcam.halsensor.so` + `libmtkcam.logicalmodule.so`（不含 JSON / XML） | 卸 LKM 与 2 个 HAL OverlayFS、重启相机服务 |
| `v2.3–v2.6` | `v2.3` 动态挂载 MotionCam 24mm `15408/64` 副本；`v2.4` 补入 `gain16 (0x3c00)` + `B8xx` + 读出时序（`+7.81~8.92 dB`）；`v2.5` 两端齐改 `0x3087=0x32 / vc[1] RAW14 remap` 修 AF；`v2.6` 仍走 24mm profile | 同上 + MotionCam 24mm profile 内存 bind mount | 额外卸载 24mm profile 恢复原厂 1023/64 配置 |
| `v2.7–v2.8` | **架构分水岭**：DCG16 迁入独立 **ID 9 / `mode 20`**（不动 ID 0）；双层 AF 根治；引入 **`StaticProjectConfig.json`** 放行副摄；`v2.8` 新增 50MP/32MP 虚拟 ID 11/12/13 | 扩展至 `metastore / featurepolicy / cameracustom / afassitmgr / afmgr / dng / utils / device` + `StaticProjectConfig.json` | 卸 LKM、全部 HAL OverlayFS 与 JSON bind mount，退回纯原厂 11 路 |
| `v3.0–v3.5` | 全镜头 ISZ/8K/高帧率 RAW、Open-Gate 60/80fps 与 4K+120fps 超频、`libccd.so` 裁切断言修复；`v3.3` 引入 `mcpro24fps` 视频流三表联动；`v3.4` 首修 `OBC_R1/T1` 16× 错配并引入 **`media_codecs_c2.xml`**（300 Mbps）；`v3.5` 破 `libfeature.mcnr.so` 实录 `4096×2304@120fps` | 新增 `libccd.so`、`libcam.halisp.imp.v4l2.so`、`libfeature.mcnr.so`、`media_codecs_c2.xml` | 额外卸载编码器 XML 并重启 C2 HAL 与 `media` 还原 100 Mbps |
| `v3.6–v3.7` | `v3.6` 视频按焦段自动切模 + `AeMgr` 前后双锁；`v3.7` 升级 `afe_gain <= 4096`（片上 HCG `<= 64×`）+ 线性 `isp_gain` 接力、`OBC_DBS/RNR` 旁路、**23 路与 vivo 原相机热共存**（`libvcf_platform.so` `m_torchStatus[15]` 守卫 + `libcam.halisp.v4l2.so` `SENSOR_IDX_MAX`） | 新增 `libcam.hal3a.v3.ae.v4l2.so`、`libcam.halisp.v4l2.so`、`libvcf_platform.so`（20 项载荷） | 全量卸载全部 20 项载荷、JSON、XML 与 LKM，干净还原原厂 11 路 |
| `v3.8–v3.9` | `v3.8` 零属性 16-bit LBIT 双模 Möbius 压扩 + `ID 9 LSC` 旁路 + `AAO pregain1>>4` + 全局 Log `HLR` & `TNC_TGGM_END_VAR` 防闪；`v3.9` `cave_tm_san` 根治 `GgmMgr` 陡峭 Log 黑屏 + **原相机 `4K60` 路由/ELF 段修复** + **`mcpro24fps 4096×2304@120` 自动预览 `2240×1260` 放行** + 全栈 LKM/SELinux/打包器加固 | 零新增文件：确定性重编入 `libcam.halisp.imp.v4l2.so`、`libccd.so`、`featurepolicy`、`metastore`（并验签纳入独立编译的 `x90_dcg_helper1.ko`） | 同上，100% 一键可逆回退纯原厂 |

---

### 5.17 专项实证（2026-12-07）：全四摄（IMX989 / IMX758 / IMX663 / S5KGD2）两级超频、C-PHY/D-PHY 带宽试验与长焦自造 8K 30fps

> **跨机型思维链（详见 [00 · 思维链 23 & 24](00_逆向思维链与跨机型排障方法论.md) 与 [06 · §6.2](06_高速视频与曝光时序.md)）**：  
> 本专项基于独立可逆实验模块 [x90_multi_oc_exp.c](../04_内核驱动源码/oc_work/x90_multi_oc_exp.c) 与原生 NDK API 35 基准工具 [cam2_oc_bench.cpp](../04_内核驱动源码/oc_work/cam2_oc_bench.cpp) 在不改动任何 `v3.9` 生产包与物理分区的前提下完成；卸载模块按源码路径恢复原厂描述符配置，重启 HAL 后校验新 PID 与 `23` 路枚举恢复。度量口径：`HW_FPS`=已交付主图时间戳平均帧率，`1000/DT_P50`=中位节拍，“标记跳帧”=`DROPS_GT150PCT`（超过实测中位间隔 `1.5×` 次数，无硬件 CSI SOF 直接丢帧计数）。

1. **实验架构与四摄 `.data` 锚点**：
   - `IMX989`（C-PHY 3-trio，21 mode）：`m0 = imx989pd2242_preview_setting - 0x11e8`（避开 `v3.9` 已用的 `mode 7/18`，`mode 20` 仅在显式开启 `EXP_ALLOW_DCG_M20=1` 并通过 `368` 字 / RAW14 `0x0e` / `dt=0x2d` 校验后准入）；LKM 采用 `26 MHz` 计算基准（原厂 `static_ctx` 声明 `24 MHz`，初始化表写 `0x0136=0x1a00`），`pclk = 26e6 × 32 × IVT / (R(0301)×R(0303)×R(0305))`（须 `u64` 防 `>4.295 GHz` 溢出，`u32` 描述符钳位 `4290 MHz`），`mipi = floor(26e6 × 48 × OP / (70 × R(030B) × R(030D)))`，同步线性缩放 C-PHY TX `0x084f/0851/0853`；
   - `IMX758`（D-PHY 4-lane，14 mode）：`m0 = imx758pd2242_preview_setting - 0xc00`，`pclk = 2.6 MHz × IVT`，`mipi = floor(104e6 × OP / (10 × R(030B) × 3))`，高速 D-PHY TX 原地覆写 `mode 5` 选定寄存器值（`0x080b=ff, 0x0811=9f, 0x0824=01, 0x0825=0f` 等），联合开关叠加 `m12` 的 `0x3093=0x01, 0x3479=0x00`；
   - `IMX663`（D-PHY 4-lane，20 mode）：`m0 = imx663pd2242_preview_setting - 0x10f0`；
   - `S5KGD2`（Samsung 16-bit I²C，D-PHY 4-lane，11 mode）：`m0 = s5kgd2pd2242_sensortableinfo + 0x188c`，直接寄存器位于页切换 `0x6028=0x4000` 之后。
2. **全四摄实测工作点与失败配置（四摄均进行了 VTS、IVT 和 OP 试验，`RAW+YUV` / `YUV`）**：
   - **IMX989 主摄（C-PHY 3-trio 带宽超频 + `0x0303` 隐藏分频红利 + `-RestartHal` 刷新 HAL 预算）**：
     - **单变量边界（`mode 0 @ 30fps`）**：`IVT` 在 **`330`（`4290M`）与 `331`（计算 `4303M`，描述符钳位 `4290M`）均 `0` 标记跳帧通过（`29.994 fps`, `PASS`）**，**`332 / 333 / 334` 均未完成压测**；**C-PHY 3-trio `OP` 干净通过至 `OP=530`（计算链路速率 `4.593 Gsps/trio = 3,149.7 Mpix/s`, +45.2% 超原厂最高 `m19 2169.1M`, `0` 标记跳帧, `PASS`）**，且 **`OP=520`（计算 `4.507 Gsps/trio = 3,090.3 Mpix/s`）在 `8K 44fps` 下亦 `0` 标记跳帧通过**；而 **`OP=540`（计算 `4.680 Gsps/trio = 3,209.1 Mpix/s`）** 虽 `0` 标记跳帧且自动判定 `PASS`，但出现显著 Bayer 像素统计异常（`bayer_01/11 ≈ 175`、`edge_energy_h=33691.68`）。
     - **8K `7680×4320` RAW+YUV（`ID 15`, `mode 17`, 原厂标称 `30 fps`）**：纯 VTS 达 `33.999 fps (0 标记跳帧)` 与 `36fps` 档（均速 `34.231 fps`, 1 标记跳帧）；上 `IVT=330 + C-PHY OP=425/460/520 + -RestartHal` 达 **`40.000 fps`（`0` 标记跳帧, `DT=24.999–25.000 ms`）** 与 **`43.993 fps`（`0` 标记跳帧, `DT=22.730–22.731 ms`, `PIXEL_INTEGRITY=PASS`）**，`45fps` 失败。
     - **Open-Gate 4:3 `4096×3072`（`ID 0`, `mode 0`, 原厂 `30 fps`；`v3.9 ID 22` 另复用原厂 `4096×2304 m18` 改 OG `80 fps`）**：上 `IVT=330 + OP=425 + -RestartHal` 实测 **`90 fps` 档（`DT=11.108–22.218 ms`, 中位 `90.02 fps`, 均速 `88.517 fps`, 1 标记跳帧, `PASS`）** 与 **`96 fps` 档（`DT=10.422–20.845 ms`, 中位 `95.94 fps`, 均速 `89.854 fps`, 4 标记跳帧, `PASS`）**；**`100 fps` 明确 `TIMEOUT`（`0` 帧）**。
     - **50MP `8192×6144` 硬件重排 RAW+YUV（`ID 11`, `mode 9`, 原厂标称 `15 fps`）**：原厂因 `0x0303=4` 减半 `pclk`；零 VCO 提频改为 **`0x0303: 4→2`（`4095 MHz`）+ `OP=425/460` + `-RestartHal`** 后，实测 **`24 fps` 档（中位 `23.996 fps`, 均速 `19.197 fps`）** 与 **`30 fps` 档（`DT_P50=33.343 ms = 29.991 fps`, 均速 `26.659 fps`, 2 标记跳帧, `1280×960` YUV 预览边缘能量 `78.3/82.4`、主 RAW 中间帧 `1.019/5.596`, `PIXEL_INTEGRITY=PASS`）**（`0x0303=3` 为一次未成功配置）。
     - **2× ISZ `4096×3072`（`ID 14`, `mode 12`, 原厂 `30 fps`）**：`IVT=330 + OP=460 + -RestartHal` 达 **`60 fps`（`DT_P50=16.667 ms = 59.999 fps`, 均速 `56.539 fps`, 3 标记跳帧, `PASS`）**。
     - **DCG16 14-bit 片门全开 4:3 `4096×3072`（`ID 9`, `mode 20`, 原厂 `30 fps`, `LLP=42,400`, `FLL=3,220`, `DT=0x2d`）——核心重磅突破！**
       - **纯 VTS 与行长边界**：`FLL=3,168`（中位 `30.49 fps`）& **`FLL=3,136`（`H+64`, 中位 `30.80 fps` / 均速 `30.027 fps`, 1 标记跳帧）干净通过**，`FLL=3,120 (H+48)` 未完成汇总；**`LLP=41,600` 干净通过（中位 `31.39 fps`）**，而 `40,800` 抽样全零、`40,000` 仅 `0.6226%` 非零（均 `0` 标记跳帧但报 `BLANK_OR_FLAT`），`36,000` 虽 `98.6572%` 非零但现严重像素异常与 `YUV NOISE_OR_PATTERN`（`FAIL`）。
       - **`IVT` 冲至 `6.64 GHz` 实现真 14-bit `50–51 fps`**：在 `0x0303=2` 下，`IVT` 一路纯净冲过 `332 / 335 / 340 / 345 / 360 / 380 / 400 / 430 / 460 (45.84 fps)` / `500 (49.83 fps)` 至 **`IVT=511`（计算 `6,643 MHz, +62.2%`）**，超范围写入 `540/580/615/660` 最小帧间隔均停在 `19.638 ms`（`540/580/660` 中位 `19.638 ms`，`615` 中位 `19.639 ms` / 均速 `36.137 fps` / 18 标记跳帧），其时序平台**与有效 `IVT` 上限 `511` 一致**；前置分频 `0x0305: 4→3` 测得 `IVT=383 (6,639 MHz)` 纯净通过（`19.651 ms / 50.89 fps`）、`IVT=420 (7,280 MHz)` 未完成，确立了与 `m0 (331/332)` 不同的模式相关运行上限；另证实 `0x0303=1` 在 `IVT=160 (4160M)` 纯净但 `168 (4368M)` 即现像素异常（`edge_h=1.07M`）。Wave 7E `-RestartHal` 60 帧实测（中/末帧 `16,384` 抽样 `PASS`）：**`IVT=511 + LLP=41,600 + FLL=3,136 + OP=425` 达 `50.922 fps` 中位 / `49.251 fps` 均速（`DT=19.638–39.277 ms`, 2 标记跳帧）**；**原厂 `LLP=42,400` & `OP=329` 加 `IVT=511 + FLL=3,136` 亦达 `49.960 fps` 中位 / `49.127 fps` 均速（1 标记跳帧）**！
       - **14-bit 逐像素真 DCG16 验真与 RAW14 C-PHY 墙**：Wave 7D 对基线及 `460/500/540/580/615` 抓回 6 帧 25 MB 全分辨率 `.raw`（每帧 `12,582,912` 像素）全像素审计，全部 **`zeros = 0`、`min = 48–56`、5 帧峰值达 `15408 DN`（`oc615` 峰值 `8128 DN`）**，暗部 `64<=DN<=200` 保持 **`92.053%–94.050%`** 非 16 倍数（1-DN HCG）且高光 `>1200` 保持 **`99.6%–100.0%`** 16 倍数（16:1 LCG 合成完好），Wave 7E 卸载后 40 帧实测 `ID 9` 回归 **中位 `29.994 fps` / 均速 `29.244 fps`（1 标记跳帧, `PASS`）**；**14-bit (`DT=0x2d`) C-PHY `OP` 单变量测得 `OP=520`（`4.507 Gsps/trio = 2,207.3 Mpix/s` RAW14 等效）纯净通过、`OP=530` 报 `NOISE_OR_PATTERN`（`edge_h=1.82M`, `FAIL`）、`OP=540` `TIMEOUT`**。
     - **5.7K 1.4× ISZ `5760×3240`（`ID 19`, `mode 11`, 原厂 `30 fps`, 仅开 `760.7M` C-PHY）**：拉回 `IVT=315/330` + `OP=329/365 div1` 达 **`50 fps` 档（中位 `49.985 fps`, 均速 `39.505 fps`, 13 标记跳帧, `PASS`）** 与 **`55 fps` 档（最快单帧间隔 `18.192 ms = 54.969 fps`, 中位 `27.484 fps`, 均速 `26.667 fps`, 4 标记跳帧, `PASS`）**（另测 `ID 17 m3 1080p` 热拉 `180fps` 最快单帧 `5.567 ms / 179.63 fps`, 均速 `48.01 fps`）。
   - **IMX758 长焦（D-PHY 4-lane 双 PLL 超频 + `m9` 联合破墙消融 + 自造 8K 30fps）**：
     - **单变量边界与消融结论**：`m12 @ 45fps`（配置 `OP=288/div1+FAST_DPHY`）测得 **`IVT=510 (1326 MHz, +56.9%)` 通过 / `525` 未完成压测汇总**，**`D-PHY OP=360/div1`（计算 `3120 Mbps/lane`, `dphy_trail=53`）通过 / `385..490` 未完成**；裸切 C-PHY 3-trio 尝试（`0x0111=0x03, 0x0114=0x02, adaptor_ctx +0x1bdc=2 / +0x1b4c=2`）未成功；`m12 LLP` 压至 `7800/8400` 虽按新行频 `0` 标记跳帧但输出全零黑帧（`BLANK_OR_FLAT`, `FAIL`），`6600` 无帧；实验模块对 `m9/m12/m13` 设软件底线 `VBLANK>=136`（原厂 `m9` FLL 为 `H+133`）；**`m9 @ 19fps/IVT=407` 消融对照**：省略 `0x3093/0x3479`（`W6_03`）或关闭 `FAST_DPHY` 且 `OP` 降至 `288`（`W6_04`）均未完成压测汇总，两者联合配置（`W5B_14`）即击穿早期 `1001M` 瓶颈（最低 `OP` 与 `FAST_DPHY` 的各自独立必要性未单独隔离）！
     - **50MP `8192×6144`（`ID 12`, 原厂标称 `15 fps`）**：**`18.002 fps`（`0` 标记跳帧）→ 破墙后 `19.001 fps`（`0` 标记跳帧, `DT=52.629–52.630 ms`, `IVT=407/1058.2M, OP=320/div1`, `PASS`）& `20.003 fps` 中位（`DT=49.992 ms`, 均速 `19.203 fps`, 1 标记跳帧, `IVT=428/1112.8M, OP=345/div1`, `PASS`）**；`21/23fps` 失败，`30fps` 载荷 `3775 Mbps/lane` 超出本次最高实证值 `3120 Mbps/lane`。
     - **自造硬件裁剪 `8K YUV` `7680×4320`（`ID 12`, 原厂无 8K 档）**：居中 4 对齐硬件 ROI（`x=256..7935, y=912..5231`）+ 同步 `winsize`/`frame_desc[0]`/`adaptor_ctx` + 重启 HAL：**`24.004 fps`（均速 `21.095 fps`, 4 标记跳帧, `IVT=370, OP=288/div1`）→ 破墙后冲至 `30.002 fps` 中位（`DT_MIN=33.330 ms, DT_P50=33.331 ms`, 均速 `19.774 fps`, 13 标记跳帧, `IVT=465/1209M, OP=345/div1`, `edge_h=72.9, edge_v=78.1`, `PASS`）**；**`32fps` 明确超时且 `0` 有效帧**。
     - **4× ISZ `4096×3072`（`ID 18`, 原厂标称 `30 fps`）**：**`45 fps`（+50%，`0` 标记跳帧）**（`IVT=490`: `45.004 fps`；`IVT=510`: `45.006 fps`）；`47fps` 档中位 `46.93 fps`（均速 `43.39 fps`, 4 标记跳帧）。
     - **4K `3840×2160`（`ID 2`, `mode 5`, 原厂标称 `30 fps`）**：纯 VTS 中位 `48.02 / 49.74 fps`（均速 `35.86 / 40.76 fps`, `PASS`）。
   - **IMX663 超广角（纯 VTS + `m5 IVT` 大幅可超解锁 `4K 48fps` + `m6 OP` 定界）**：
     - **`1080p`（`ID 20`, `mode 6`, 原厂 `60 fps`）**：纯 VTS **`90.009 fps`（`0` 标记跳帧, `PASS`）** 与 **`120fps` 档（Wave 1 `117.534 fps` 2 标记跳帧；Wave 4 复测达 `119.908 fps`, `0` 标记跳帧, `PASS`）**；单变量 **`OP=160`（计算 `416.0 Mpix/s = 1040 Mbps/lane`, +11.9%）`0` 标记跳帧通过（`60.006 fps`, `PASS`）**，`180/250` 失败；
     - **`4K`（`ID 3`, `mode 5`, 原厂 `30 fps`）**：纯 VTS **`40.004 fps`（`0` 标记跳帧, `PASS`）**；在 `-ForceSensorMode 5` 固定 `30fps` 单变量复测中 **`IVT` 稳过 `284 / 295 / 320 / 360 / 400 / 450` 直至 `500 (1300 MHz, +81.2%)` 全程 `0` 标记跳帧通过**（帧间隔微秒级量化吻合），配合 `IVT=340 (884M)` 解锁 **`4K 48fps`（`DT_MIN=20.832 / DT_P50=20.833 ms = 48.001 fps`, 均速 `47.041 fps`, 1 标记跳帧, `PASS`）**，`55/60fps` 失败。
   - **S5KGD2 前置（纯 VTS `3.2K 90fps` 时序 + 修复 FLL 后 `m9 IVT/OP` 单变量定界）**：
     - **`3.2K 3264×1836`（`ID 21`, `mode 10`, 原厂 `60 fps`）**：纯 VTS **`80.110 / 90.185 fps`**（Wave 1 `0` 标记跳帧；Wave 4 复测 `88.682 fps`, 1 标记跳帧；Wave 6 试探 `94fps` 钳位在 `DT_P50=11.088 ms / 90.19 fps` 节拍、均速 `89.057 fps`, 1 标记跳帧；**注：含原厂基线在内该模式 RAW 检查均报 `NOISE_OR_PATTERN`，故仅作时序结论**）；
     - **`32MP`（`ID 13`, `mode 9`, 原厂 `15 fps`）**：单变量 **`0x0310 OP` 稳过 `266 (691.6M, 0 标记跳帧)` / `295 (767.0M)` 至 `325 (计算 845.0 Mpix/s = 2112.5 Mbps/lane, +39.5%, 均速 14.274 fps, 1 标记跳帧, PASS)`**，**`OP=360/400` 失败**；修复三星分支 `g_new_pclk_hw` 后复测 **`0x0306 IVT (161→165)` 仍失败**。

<a name="v40-live-silicon"></a>

### 5.18 模块 15（v4.0）：`dcg16_50mp v4.0` 量产实机验收

专项实证 §5.17 和 [06 · 两级超频决策树](06_高速视频与曝光时序.md) 记录了单变量 VTS、IVT、OP 与 PHY 的定界过程。已验证的稳态预设全部纳入 `v4.0` 量产配置。以下覆盖四颗传感器的 14 个改动模式，实测仅载入生产 `x90_dcg_helper_v4`，实验 LKM 载入数为 0。`HW_FPS` 为已交付主图的时间戳平均帧率，`DT_P50` 为帧间隔中位数。

| 传感器 / 模式 | Camera ID / 输出 | 尺寸 | v4.0 实机结果 |
|---|---|---|---|
| IMX989 `m20` | `ID 9` DCG16 14-bit Open Gate，RAW+YUV / Video YUV | `4096×3072` | 50 fps 档 `DT_P50=20.016 ms`（`49.96 fps`），两路 `PASS`；30 fps 档 `HW_FPS=30.0143`，0 丢帧，`PASS`；24 fps 档 `HW_FPS=24.0004`，0 丢帧，`PASS` |
| IMX989 `m18` | `ID 22` RAW / `ID 0` Video Open Gate 4:3 | `4096×3072` | `HW_FPS=90.0175`，两路 0 丢帧，均 `PASS` |
| IMX989 `m7` | `ID 0` Video 4K+ | `4096×2304` | `DT_P50=8.340 ms`（`119.90 fps`），`PASS` |
| IMX989 `m17` | `ID 15` RAW / `ID 0` Video 8K | `7680×4320` | `ID 0`：`HW_FPS=43.9933`，0 丢帧，`PASS`；`ID 15`：`DT_P50=22.731 ms`（`43.99 fps`），`PASS` |
| IMX989 `m9` | `ID 11` 50MP RAW | `8192×6144` | `DT_P50=33.343 ms`（`29.99 fps`），`PASS` |
| IMX989 `m12` | `ID 14` 2× ISZ RAW | `4096×3072` | `DT_P50=16.667 ms`（`60.00 fps`），`PASS` |
| IMX989 `m11` | `ID 19` 5.7K 1.4× ISZ RAW | `5760×3240` | `DT_P50=20.006 ms`（`49.99 fps`），`PASS` |
| IMX758 `m9` | `ID 12` 长焦 50MP RAW | `8192×6144` | `DT_P50=52.630 ms`（`19.00 fps`），`PASS` |
| IMX758 `m13` | `ID 2` 长焦 8K Video，新硬件裁剪模式 | `7680×4320` | `HW_FPS=24.0042`，`DT=41.659–41.660 ms`，0 丢帧，`PASS` |
| IMX758 `m12` | `ID 18` 长焦 4× ISZ RAW | `4096×3072` | `HW_FPS=45.0036`，0 丢帧，`PASS` |
| IMX758 `m5` | `ID 2` 长焦 4K48 Video | `3840×2160` | 48 fps 档 `HW_FPS=48.0171`；4K30 守卫 `HW_FPS=30.0096`。两档均 0 丢帧，`PASS` |
| IMX663 `m6` | `ID 20` RAW / `ID 3` Video 超广角 1080p | `1920×1080` | `HW_FPS=119.9080 / 119.9077`（按 ID 顺序），两路 0 丢帧，均 `PASS` |
| IMX663 `m5` | `ID 3` 超广角 4K48 Video | `3840×2160` | 48 fps 档 `HW_FPS=48.0011`；4K30 守卫 `HW_FPS=30.0050`。两档均 0 丢帧，`PASS` |
| S5KGD2 `m10` | `ID 21` RAW / `ID 1` Video 前置 3.2K | `3264×1836` | `HW_FPS=90.1846`，两路 0 丢帧。`ID 1` `PASS`；`ID 21` 为全黑房间采集，`mean=64.15` |

**原厂回归**（`VivoCamera 13.0.51.35`）：热启动 `680 ms`，0 崩溃、0 错误；`ID 0` 4K60 守卫 0 丢帧、`PASS`；`dcg.sh off → on` 回环中卸载干净，`off` 后 `DRIVERS=none`。

对应 [量产集成思维链](06_高速视频与曝光时序.md#v40-production-integration) 与 [发布物及审计记录](../02_X90_Pro_项目文档与参考资料/README_项目进度.md#v40-release)。

---

## 六、已闭环历史问题记录：ID 9 DCG16 高光紫斑 & ISP7s 14-bit 黑电平错配（`v3.4` 已彻底闭环）

> **状态**：`RESOLVED (v3.4)`（已完成实机 14-bit DNG 像素解剖、4 路离线渲染仿真、`libcam.halisp.imp.v4l2.so` `OBC_R1/T1` 补丁修复与双 App 实机验收，详见上方 **§5.10 模块 9**）。

### 6.1 现象
ID 9（DCG16 14-bit）在强高光、LED 灯源或高反差边缘处偶发明显的洋红/紫色光斑（在 `mc_id9_af_fixed.png` 中实测局部 RGB 达 `(234, 51, 247)`）。

### 6.2 离线全链路审计（分层证伪思维链 — 已排除底层硬件/配置错误）

> **跨机型排查思维链（遇到画质/色斑异常绝不盲改寄存器）**：沿成像链从底向上逐层证伪：① **寄存器表四方 diff**（注入表 vs 原厂表 vs 参考表）排除写错寄存器；② **历史 `.codes.json` 码值极值检查**排除下溢回绕或单通道坏顶；③ **Camera 9 vs Camera 0 的 `dumpsys` 色彩矩阵与 LSC 逐项对照**抓出 `whiteLevel` 零余量与 `2.33×` `lensShadingMap` 差异；④ **把真实 WB + `forwardMatrix1` 代入 `XYZ→sRGB` 手算矩阵乘法**，纯数学复现洋红紫斑，最终按贡献度排成可逐项实测的 Rank 1/2/3 假说栈。

对 `x90_dcg_helper.c`、`build_v27.py`、全部历史 `.codes.json`/`.noise.json` 与实时 `dumpsys media.camera` 进行完整离线核对，已排除：
- **寄存器表错误**：`g_dcg_c16` 全部 184 组 DCG / companion（`0x7533/b804/b83c/b874`）/ PDAF 寄存器与 MTK 参考 `imx989_custom17` 逐字节一致，且无残留的重复 `0x38b8/b9` 覆盖。
- **增益欠驱或下溢回绕**：`gain_pre_handler` 严格保证 `0x3c00..0x3f00`，全部 6 份 DCG16 样片最小值均在 `47..64`，无 0 回绕。
- **DNG 矩阵错配**：Camera 9 的 `colorTransform1/2`、`forwardMatrix1/2`、`calibrationTransform1/2` 与 `CFA=RGGB` 和 Camera 0 逐项一致。

### 6.3 离线定位的三大根因（按贡献度排序）

1. **Rank 1（主因 — 预览/渲染管线关闭高光重建 + `FM1` 负绿交叉项）**：
   - 现场 MotionCam Pro `RAW_VIDEO` 配置为 `"useHighlightReconstruction": false`、`"tonemappingMode": "OFF"`、`"gain": 10.0`（+3.32 EV）。
   - IMX989 绿通道量子效率比红/蓝高约 `2.2–2.7×`（`WB_R ≈ 2.672×, WB_B ≈ 2.240×`），绿通道会比 R/B 提前约 **1.3 EV** 撞顶 `15408`。
   - 将 Camera 9 的 `forwardMatrix1` 与 `XYZ → linear sRGB` 复合得到线性转换式：
     `sG = -0.133 * R_wb + 1.336 * G_wb - 0.227 * B_wb`
   - 当绿通道已截断在 `1.00` 而 R/B 仍在上涨（或全 4 通道均顶在 `15408` 且未启用高光重建时），负交叉项把 `sG` 压低至 `0.471`（当 `G_norm` 略低于 R/B 时甚至压到 `0.003`），而 `sR, sB >> 1`，在亮区直接输出刺眼的纯洋红/紫斑。
2. **Rank 2（次因 — `whiteLevel = 15408` 零余量 + Camera 9 `lensShadingMap` 达 `2.33×`）**：
   - `15408` 是数字硬钳位值，而模拟 LCG 饱和拐点、16-DN LCG 量化步进及 56°C 温漂会使实际饱和绿像素停在 `14700–15392`，严格低于 `15408`，导致即便打开高光重建（或在 Lightroom/DaVinci 解 DNG），高光检测阈值也无法触发。
   - 此外，Camera 9 启用了真实 `17×13×4` `lensShadingMap`（边缘高达 `2.33×` 且 `R/G` 高约 `2.6%`），而 Camera 0 为全 `1.0`，在开启暗角补偿时会进一步放大画面边缘的高光偏紫。
3. **Rank 3（待核残余假说 — 极端点光源下的 CMOS "Black Sun" / FD 溢出）**：
   - 若完成 Rank 1 + Rank 2 调整后极端强光中心仍有紫斑，需采集一帧含紫斑的 `.mcraw` 检查光斑核心原始 `(R, G1, G2, B)` DN 是否出现绿通道反向跌落。

### 6.4 实机验证与最终闭环（`v3.4`）
1. **实机 14-bit DNG 解剖直接证伪 Rank 2/3**：实拍含强 LED 的 25.4 MB DNG 证实四通道饱和均极干净地线性直达 **`15408`** 硬截断（`>15408` 为 `0`，无 `14700–15392` 模拟塌陷，无 Black Sun / 0 回绕），无需压低 `whiteLevel`；同时发现 `959` 个 `G1=G2=15408` 先饱和四元组在 `HR=OFF` 时经 `FM1` 负绿交叉项落到 `sRGB=[2.429, 0.723, 2.221]`（实证 Rank 1），并同步揪出 MTK 3A 因 `OBC_R1` 多扣 16× 黑电平导致的 `AsShotNeutral = (0.9275, 1.0, 0.3954)` AWB 算崩。
2. **双线闭环**：在 `v3.4` 中通过 `libcam.halisp.imp.v4l2.so` `writeCtrl` 补丁修复 `mode 20` 的 `OBC_R1/T1` 偏移（`-256 → -16`），使 `AsShotNeutral` 恢复 `(0.4472, 1.0, 0.5511)`、`mcpro24fps` ID 9 全色调自然出图，并在 MotionCam Pro `RAW_VIDEO` / `ZSL` 启用 `Highlight Reconstruction + ACES`，彻底消除高光紫斑与青绿色偏。

---

## 七、向其他 Android 机型迁移时的通用检查表

| 迁移环节 | 通用动作 | 本案例已踩过的必查坑 |
|---|---|---|
| 1. 副摄访问 | 先查 `dumpsys media.camera` 确认 Provider 已注册，再抓第三方 App `logcat` 找 CameraService 拒绝点 | 优先找厂商 JSON/属性白名单（如 vivo `StaticProjectConfig.json`），尽量不改 `libcameraservice.so` |
| 2. 逻辑多摄清理 | 剥离不可流式出 RAW 的虚化/变焦逻辑多摄 `RAW` 能力，避免 App 误选 | 第三方 App（如 MotionCam）仍会扫描逻辑设备的 `physicalCameraIds` 生成 `10/2` 类配置，需清理或区分 |
| 3. 虚拟单摄注册 | 利用多摄配置表的未使用槽位创建单摄虚拟 ID，避免破坏物理 ID 0/1/2 | **必须核实静态元数据构造符号是否存在**！MTK 缺失符号不会崩溃而是 `usleep(500000)` 无限假死；用裸名直通可 100% 复用物理传感器标定 |
| 4. 全像素 RAW 选模 | 优先选 `HW_BAYER` 片上硬件重排满像素档，避免输出未重排 4-cell 格子 RAW | `pixelArraySize` / `activeArraySize` / `preCorrectionActiveArraySize` 在 HAL 内部可能是 `MSize` / `MRect` / `int32[4]` 三种不同类型，动手前务必反汇编读写点 |
| 5. DCG 位深与 ISO | 用独立虚拟 ID 隔离 DCG，并将 `sensitivityRange` 钳位至真实物理 HCG/LCG 工作区间 | 务必同步校准 14-bit 黑电平（`64`）与白电平（按强光 DNG 实测饱和平台定标——本机直达 `15408` 无需降白点，新传感器若实测存在模拟提前塌陷再留余量） |
| 6. 高编号 mode 对焦 | 每次启用新 `customN` mode 都必须冷开实测远近点按对焦与 VCM 行程 | 必查两层：① PDAF 算法 mode 白名单掩码；② 厂商 AF 调校表长度上限（防越界读零锁死马达） |
| 7. 原厂多摄热共存 | 保持所有虚拟 ID 与原厂相机全分辨率/全帧率同开测试，切勿先入为主猜“反改装检测” | 必查五处：① 虚拟槽位命名避免撞车原厂逻辑多摄（如 `"tricam"`）；② ISP 适配层 `SENSOR_IDX_MAX` 上限；③ 原厂相机过滤标记（如 `CameraType="RawDummy"` + `isPublicDevice=true`）；④ HAL/VCF 中按 `camId` 索引的固定 C 数组越界（如 `m_torchStatus[15]` 踩穿 `__cxa_guard`）；⑤ **视频自动切模边界不能误伤原厂高帧率物理镜头（如 `3840×2160@60fps` 须先判 SMVR 再放回原厂 `scen: 6`）** |
| 8. 高速 SMVR 自动预览 | 用默认“自动预览”开关实测所有高帧率录制流 | Android `checkConstrainedHighSpeedSurfaces` 会拦截不在 `0x00010023` 内的自动预览尺寸（如本机复现实际选中的 `2240×1260` `16:9`），需将其与 `0x800f0001` 解耦写入 `0x00010023`；ELF 代码洞也须同步扩展 `PT_LOAD` `p_filesz/p_memsz` |
| 9. 全镜头两级超频与自造裁剪 | 先解析 `imgsensor.ko` 算静态预算，按 Tier 1 纯 VTS → Tier 2 PLL/ROI 递进，全程单变量隔离 + 消融对照并用独立 NDK CLI 校验时序与像素完整性 | ① 热改 `adaptor_ctx->max_fps` 或 `w/h` 会触发 HAL 运行期校验异常（纯时序可用 kprobe 保 HAL 声明，如 `IMX663 4K 48fps` 在 `EXP_KEEP_HAL_FPS=1` 免重启通过；改几何或需刷新预算时设 `EXP_KEEP_HAL_FPS=0` 按需同步 `adaptor_ctx` 对应字段并重启 HAL、核对新旧 PID）；② 清除 `force_sensormode` 切忌写 `-1`，须用 `resetprop --delete`；③ IMX758 `m9` 设软件底线 `VBLANK>=136`，联合配置 `0x3093=0x01, 0x3479=0x00` + `m5` 选定 TX 值 + `OP>=320` 突破 `1001M`（实测达 `1058.2 / 1112.8 MHz` 全宽与 `1209 MHz` 裁剪 8K）；④ 压缩 `LLP` 或过拉 `OP` 可能 `0` 标记跳帧却出全零黑帧或 Bayer 异常，必查像素统计 |

[返回通用主手册](README.md) · [查看案例索引](案例索引.md) · [查看 X90 Pro 项目进度](../02_X90_Pro_项目文档与参考资料/README_项目进度.md) · [查看 X90 Pro 问题日志](../02_X90_Pro_项目文档与参考资料/问题日志_ISSUES.md)
