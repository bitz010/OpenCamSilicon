> **Language**: [English](HARDWARE_DATABASE_SCHEMA.md) | **简体中文**

# OpenCamSilicon Hardware Database Schema (`v1.0`)

本文档定义 `OpenCamSilicon` 社区硬件数据库（`hardware-database/` 与 `devices/`）的统一目录、JSON Schema、验证等级规范、思维链日志要求与进度清单规范，由 [scripts/validate_hardware_db.py](scripts/validate_hardware_db.py) 在本地和 GitHub Actions CI 中自动强制校验。

---

## 一、目录约定

### 1. 平台级数据库：`hardware-database/<SoC_Vendor>/<SoC>/`
- `<SoC_Vendor>`：`Qualcomm`、`MediaTek`、`Samsung`、`Google`、`HiSilicon`、`Unisoc` 等。
- `<SoC>`：标准芯片代号（如 `SM8550`、`SM8850`、`MT6985`、`MT6991`、`Exynos2400`）。
- 必须包含 `README.md`，记录该 SoC 平台的相机 HAL 架构（如 CamX v6 / MTK HAL3）、通用解锁红线（如 `persist.vendor.camera.maxRAWSizes=55`）、ISP/CSI 已知边界及已验证机型链接。

### 2. 机型级条目：`devices/<Brand>/<Model>/`
- 路径命名使用 ASCII 字母、数字与连字符（例如 `devices/vivo/X90-Pro/`、`devices/OnePlus/Pad-3-Pro/`、`devices/Xiaomi/17-Ultra/`）。
- **必须包含以下 5 个文件**（缺一不可）：
  1. `device.json` — 设备资料、固件版本、测试环境与全镜头传感器/Camera ID 清单
  2. `capabilities.json` — 全镜头 × 全挡位实测成果、RAW/Video 双轨参数、行频与硬件墙记录
  3. `unlock-recipe.md` — 解锁与超频方案（寄存器/模式表/HAL/LKM 思路，禁止上传原厂二进制）
  4. `thought-chain.md` — **强制要求：逆向思维链与排障坑点日志**
  5. `progress.md` — **强制要求：诚实进度日志（必须同时写明「已完成」与「未完成 / 未开始」清单）**

---

## 二、验证状态分级（防未验证数据污染上游）

每台设备及每条模式都必须显式标注 `verificationStatus`，**CI 禁止未经验证的数据直接标为 `live_verified`**：

| 状态值 | 含义 | 允许合并条件 |
|---|---|---|
| `unverified_draft` | 仅初步记录/待验证线索 | 需注明来源与待测项，绝不可标为已确认 |
| `offline_candidate` | 已完成原厂二进制解码/反汇编与理论推演 | 需在 `thought-chain.md` 附二进制偏移/寄存器依据 |
| `live_verified` | 已在实机完成完整开关与逐模式像素级验证 | 必须具备完整 `firmwareVersion`、`testEnvironment`、`verificationEvidence`、`overclockWalls`，且 `achievedFps >= max(retailSpecFps, stockFps)` |

---

## 三、`device.json` 字段规范

```json
{
  "schemaVersion": 1,
  "brand": "OnePlus",
  "model": "Pad 3 Pro",
  "codename": "PLK110 / OP611FL1 / OPD2513",
  "socVendor": "Qualcomm",
  "soc": "SM8850",
  "halStack": "Qualcomm CamX v6 / CHI",
  "firmwareVersion": "ColorOS 16 (Android 16)",
  "verificationStatus": "live_verified",
  "testEnvironment": {
    "androidVersion": "16",
    "kernelVersion": "6.6.x-android16",
    "rootMethod": "KernelSU",
    "probeTool": "cam2_oc_bench (headless camera2ndk via su 1000)"
  },
  "cameras": [
    {
      "cameraId": "0",
      "facing": "back",
      "role": "main",
      "sensorModel": "SC1320CS",
      "chipId": "0xC658",
      "nativeResolution": "4160x3120",
      "csiPhy": "4-lane D-PHY 10-bit",
      "stockMaxFps": 30,
      "retailSpecMaxFps": 30,
      "notes": "Single rear sensor on tablet"
    }
  ]
}
```

**必填校验**：
- `schemaVersion == 1`
- `brand`, `model`, `socVendor`, `soc`, `halStack`, `firmwareVersion` 均为非空非占位字符串
- `verificationStatus` 属于 `{unverified_draft, offline_candidate, live_verified}`
- `testEnvironment` 必须含 `androidVersion`、`rootMethod`、`probeTool`
- `cameras` 为非空数组，每颗镜头含 `cameraId`、`facing` (`back`/`front`/`external`)、`role`、`sensorModel`、`nativeResolution`

---

## 四、`capabilities.json` 字段规范

```json
{
  "schemaVersion": 1,
  "verificationStatus": "live_verified",
  "verificationEvidence": {
    "onOffReversibleVerified": true,
    "pixelPurityChecked": true,
    "summary": "480 v1.0 acceptance frames (120 RAW + 360 YUV) + 100 v1.1 16:9 RAW16 frames verified with 0 drops and clean pixel purity"
  },
  "modes": [
    {
      "cameraId": "0",
      "modeId": "rear_m0_full_4x3_raw",
      "tier": "full_res",
      "path": "raw",
      "readoutGroup": "full_1x1",
      "width": 4160,
      "height": 3120,
      "fll": 3200,
      "llp": 1250,
      "nativeBitDepth": "RAW10",
      "dcg": false,
      "isz": false,
      "stockFps": 30.0,
      "retailSpecFps": 30.0,
      "achievedFps": 42.0,
      "verificationStatus": "live_verified",
      "notes": "VT 120->168 MHz + FLL=3200/LLP=1250"
    }
  ],
  "overclockWalls": [
    {
      "cameraId": "0",
      "lastCleanPoint": "42.00 fps @ 4160x3120 (VT=168 MHz)",
      "firstHardwareWall": "Further VT/blanking tightening hits PGA GBW pixel-purity cliff",
      "productionTarget": "42.00 fps"
    }
  ]
}
```

**核心物理与防作弊校验**：
- 任意模式若标为 `live_verified`，则：
  - `achievedFps` 不得低于 `max(retailSpecFps, stockFps)`（允许 0.5 fps 浮点测量误差）；草稿（`unverified_draft`）或离线候选（`offline_candidate`）允许将尚未实测的 `fll`/`llp`/`stockFps`/`achievedFps` 填为 `null`；
  - `mode.cameraId` 与 `overclockWalls[].cameraId` 必须属于 `device.json` 已声明的镜头 ID；
  - `tier == "4k"` 时长边必须 `>= 3840`，`tier == "8k"` 时长边必须 `>= 7000`；
  - 若 `dcg == true` 或 `nativeBitDepth` 声称 `12-bit`/`14-bit`/`16-bit`/`DCG16`/`RAW16`，必须附带包含直方图/ADC/寄存器/LBIT 实证的 `nativeBitDepthEvidence`（严禁仅凭 Android `RAW16` 容器宣称原生高比特）；
  - 顶层 `verificationStatus == "live_verified"` 时，至少包含 1 个 `live_verified` 模式，`verificationEvidence.onOffReversibleVerified` 与 `pixelPurityChecked` 必须为 `true`，且若存在超频提升（`achievedFps > stockFps`）则 `overclockWalls` 必须非空。

---

## 五、`thought-chain.md`（强制逆向思维链与排障日志规范）

每个贡献的机型目录下都**必须**包含非空的 `thought-chain.md`，且必须包含以下 5 个核心章节（CI 自动检查关键词与正文长度）：

1. **`## 1. 现象与基线诊断`（Phenomenon & Baseline）**：原厂 Camera2 / dumpsys / 零售规格与传感器硬件实力的差距在哪里。
2. **`## 2. 逆向锚点与推理过程`（Reverse-Engineering Anchors & Deduction）**：从哪些固件文件、符号、结构体、寄存器或内核回调定位出真正生效的控制链。
3. **`## 3. 排除的路径与踩坑记录`（Ruled-Out Paths & Pitfalls）**：试过哪些行不通的路径、遇到什么坑（如共享 `symbolID`、`FindBestSensorMode` 取整误选、`maxRAWSizes` 属性、C-PHY/D-PHY、SIGPIPE 等）以及如何根治。
4. **`## 4. 硬件物理墙与超频边界`（Hardware Walls & OC Limits）**：实测或推演出的极限点在哪里、撞到了哪类物理墙（PGA GBW / CSI 带宽 / VTS/HTS / 暗底噪声 / 散热）。
5. **`## 5. 最小验证闭环`（Minimal Verification Loop）**：其他人如何复现你的检测、开关回退与像素级验证。

---

## 六、`progress.md`（强制进度日志规范：已完成 + 未完成）

由于相机逆向涵盖 RAW 流、视频流、DCG 比率、LOFIC 14+12 融合、全像素/ISZ、高帧率、超频与多摄等众多分支，每个贡献的机型目录下都**必须**包含非空的 `progress.md`（正文 `>= 200` 字符、至少 `2` 个章节标题、至少 `2` 条结构化列表/表格项、禁止未填完的 `TBD`/`FIXME`/`placeholder` 占位），且必须同时写清以下两大块：

1. **`## 1. 已完成`（Completed）**：实事求是列出当前已经解码、实现或实机验证的能力（明确区分 RAW 流与视频流、离线仿真与真机实测）。
2. **`## 2. 未完成与未开始`（Not Started / Uncompleted）**：诚实列出尚未完成或完全还没开始的功能项（例如 LOFIC 融合管线、50MP/ISZ/8K 解锁、低分高帧、传感器超频、第三方视频流、副摄逆向或待补测项），便于用户准确预期与社区接力。
