# vivo X90 Pro (PD2242 / MT6985) DCG16 + 全镜头高像素 RAW / 视频流问题日志

记录日期：2026-11-28（UTC+8）  
最后更新：2026-12-08（UTC+8）  
适用版本：`dcg16_50mp v4.0`（[x90_dcg_helper_v4.c](../04_内核驱动源码/x90_dcg_helper_v4.c) + [rebuild_v40_oc.py](../03_KSU模块与发布包/rebuild_v40_oc.py) + [dcg16_50mp-v4.0.zip](../03_KSU模块与发布包/dcg16_50mp-v4.0.zip)）

## 当前状态

`v4.0` 已通过 Astra 审计，使用量产 `x90_dcg_helper_v4` 完成全四摄 RAW + 视频的 14 模式实机验收。见 [发布与实测矩阵](README_项目进度.md#v40-release) 及 [问题 9–12](#v40-m20-drift)。

### v3.9 历史验收

2026-12-06 复核设备 `10AD1B16F30010T`：已升级并通过 `gpt-6.2-astra` 只读对抗复审（`APPROVED`）、`--self-test` 全量自测及 `dcg.sh off (11 相机 / 3 normal) → on (23 相机 / 16 normal)` 完整回环验收终版 **`v3.9`**（`4,428,712 B`, SHA-256 `48f4caf5f4b35799ad57ef86e73e5133c9f1e9465a3bd54b5a2c4a68d0f295e9`, `versionCode=39`），`STATE=on`，全部 **20 项载荷 `SHA256SUMS` 校验 `OK`**：
- **RAW 通道（MotionCam Pro）**：全部 **17 个独立 RAW 通道**（ID 0/1/2/3/9/11..22）冷启/运行全数通过；**ID 9 DCG16** 锁定 `scen=20 dt=0x2d pdaf_dt=0x32`，AWB 精准回归 `(0.4472, 1.0, 0.5511)`。
- **视频流通道（`mcpro24fps` `PRIV/YUV/P010` + `300 Mbps` HEVC）**：8 焦段自动切模零冗余，`ID 9` 具备零属性 16-bit LBIT 双模压扩/`LSC` 旁路/全局 `HLR` & 零高光闪烁 & `GgmMgr` 陡峭 Log 防黑屏；`ID 0` 默认自动预览（`size_on_preview=0`）实录 **`4096×2304@120fps` (`815,013,591 B`, `2605 帧 / 21.818s`、平均吞吐 `119.40 fps`)**。
- **原厂相机共存**：在 23 路全开且不改 APK 下，vivo 原厂相机 `SAT 0.6×–40×`、**`4K 60fps`（实录 `3840×2160`, `121 帧 / 2.016s = 60.02 fps`, `scen: 6`）**、拍照、前置全通零崩溃。

| 问题 | 当前结论 | 已验证的处理或下一步 |
|---|---|---|
| **ID 9 DCG16 高光紫斑（RAW）& ISP7s YUV/AWB/AE 14-bit 错配（视频）** | **已彻底闭环（v3.4）**：① 实拍 14-bit DNG 证实四通道干净硬截断在 `15408`（无 Black Sun/提前塌陷），紫斑主因是关闭 `Highlight Reconstruction` + `FM1` 负绿交叉项；② 反汇编 `libcam.halisp.imp.v4l2.so` 查明 `OBC_R1/T1` 仍按 RAW10 扣 `-256`（`6.25%`）而非 RAW14 `-16`（`0.39%`），多扣 16 倍黑电平致白墙变荧光绿、暗部死黑、AWB 丢红、AE 误判欠曝 | `libcam.halisp.imp.v4l2.so` `writeCtrl` 补丁仅对主摄 `mode 20` 精准 `/16` 修正 `OBC_R1/T1` + MotionCam 启用 `HR+ACES`；`mcpro24fps` ID 9 全色调正常（`ISO 815, 1/33s`，`gains=[2.352,1,1,1.601]`），DNG `AsShotNeutral=(0.4472,1,0.5511)`；详见 **问题 5** |
| DCG 开启后 AF 异常（含独立 ID 9 `mode 20` 失焦） | **已根治（v2.5 + v2.7）**：内核 `0x3087=0x32` + `vc[1]` RAW14 remap（v2.5）+ 用户态双层修复：`libcam.hal3a.afassitmgr.so` 放行 `mode 20/9` + `libcam.afmgr.so` 重映射 `20 → 0` 规避 `get_hybrid_tuning` 越界读 `.fini_array` 全零（v2.7） | 实机 `ak7316` 步进 6 次，`1.3m → 0.55m` 锐利合焦；详见问题 1 与 [09 完整案例 §5.3](../01_通用移植教程/09_实机完整案例_vivo_X90_Pro_全镜头高像素与DCG16.md#53-独立高-mode-号下-af-彻底失效的双层根因与根治跨机型必查) |
| ISO 50–800 模拟增益钳位与等效 ISO | **已收口（v2.7）**：保留 `16×` (`0x3c00`) 下限，并在 `libmtkcam_metastore.so` 将 ID 9 的 `sensitivityRange` 显式钳位为 `[50, 200]`、`maxAnalogSensitivity=200`，与 `16×–64×` 物理 DCG 区间 1∶1 对齐 | 已在 `dumpsys` 与 MotionCam Pro 验证 |
| DCG 暗部噪声优势 | **已确认**：同快门 `1/30s (33.23ms)` 对照下，`h2_iso50` (`0x3c00`) 暗场底噪 `0.878 DN`（折合 `0.055 DN_1x`，优于原厂 `ISO 50` `0.557 DN_1x` 约 10×，并持平原厂 `ISO 800` `1.022 DN`）；配对图块 SNR `+7.81 ~ +8.92 dB` | 保留配置 |
| AUTO ISO 虚高 | **已根治（v2.7 + v3.4）**：v2.7 钳位 ID 9 ISO 上限为 `200` 防止推爆；`v3.4` 修复 `OBC_R1` 16× 黑电平过扣后，`AAO` 恢复真实线性亮度，`mcpro24fps` ID 9 自动曝光直接稳定在正常室内 `ISO 815, 1/33s` | 已在双 App 实机验证 |
| 副摄白名单、前置 RAW 缺失、逻辑多摄加载失败 | **已解决（v2.7）**：bind mount 扩展 `StaticProjectConfig.json`；`metastore` 开放 ID 1 前置自动 RAW16 与 `RAW(3)` 能力，并剥离 `{5,6,7,8,10}` 破损逻辑多摄 RAW 能力；清理 MotionCam Pro `*/*` 逻辑子摄配置 | ID 0/1/2/3/9 全部在 MotionCam Pro 30 fps 正常出帧与对焦 |
| 50MP 主摄 / 50MP 长焦 / 32MP 前置全像素 RAW | **已解决（v2.8）**：通过独立单摄虚拟 ID 11/12/13 + `libmtkcam.logicalmodule.so` `raw*` 裸名直通（规避 `MY_LOGA` 无限 `usleep` 死锁）+ `metastore` 三标签按真实类型写全像素尺寸 + `featurepolicy` 路由 `mode 9 (custom5)` 硬件 Remosaic | ID 11 (`8192×6144 @ 14.88fps`, AF `5.5m→0.61m`)、ID 12 (`8192×6144 @ 15.00fps`, AF `3.6m→0.52m`)、ID 13 (`6528×4896 @ 14.97fps`) 全部实机通过 |
| 全镜头 ISZ（1.4×/2×/4×）+ 8K30 + 60/120fps 高帧率 RAW | **已解决（v3.1）**：表驱动 `featurepolicy`/`metastore` + `patch_array_wh` 前移至 `updateDataStreamConfiguration` 之前 + 解锁 `aeAvailableTargetFpsRanges (0x00010014)` / `minFrameDurations (0x000d000b)` / `stallDurations=0` + ISZ 缩放 `physicalSize (0x000f0005)` + `afassitmgr` 位掩码 `0x121fdd` | ID 14 (`47mm 2× ISZ 30fps`)、ID 15 (`8K30`)、ID 16 (`4K+ 59.87fps`)、ID 17 (`1080p 117.5/119.9fps`)、ID 18 (`103mm 4× ISZ`)、ID 19 (`34mm 5.7K 1.4× ISZ`)、ID 20 (`UW 59.84fps`)、ID 21 (`Front 3.2K 59.90fps`) 全部实机通过 |
| 超广角 60fps（ID 20）在 Direct Preview 下加载失败崩溃 | **已根治（v3.2）**：Direct Preview（`Stream[1]=640×480 NV21`）触发 `HwTransHelper` 二次缩放使 `crop=480×270 < drzs4no3 (576×336) / rzh1n2to1 (640×360)`，命中 `libccd.so` `SIGABRT`；补丁 `libccd.so`（`0x351dc/0x3552c` → cave `0x81140`）将非法过小 `crop` 钳位为 `{0,0,src->w,src->h}` 并纳入 `dcg.sh` | Direct Preview 下实测 **`59.84 fps`**、`PASSIVE_FOCUSED (3.04m)`，零崩溃 |
| 片门全开 4:3 60/80fps（ID 22）与 4K+ `+20fps` 纯 VTS 超频（ID 16） | **已实现并实测定界（v3.2）**：LKM 复用 `IMX989 mode 18` 打造 Open-Gate 4:3，纯改 VTS 超频 `mode 7` 并挂 kprobe 实时同步 `adaptor_ctx->mode[i]`；`140fps` 实证被 MTK 非 SMVR AE HAL 硬封顶 `1200 (120.0 fps)` | **ID 22**：60fps 锁满 `59.85 fps`，80fps HW `80.04` / App `75.63`；**ID 16**：60fps `59.87`、80fps 锁满 **`80.01`**、100fps `87.74`、120fps HW **`119.3`** / ISP **`119.06`** / App **`92.11 fps`**（凉机+关3DNR） |
| 4K+ 120fps 下帧率骤降（`19–49 fps`）与帧排序阻塞 | **已查明机理（v3.2）**：① 非 Direct Preview（`1080p SurfaceTexture`）下 P2 `MCNR/3DNR` 触发 `imgsys_cmdq_sendtask_plat7s: fail(-12)`，阻塞 Camera2 保序回传（`sof_cnt` 堆 `req id -1` 哑帧）致 Stream0 跌至 `19.03 fps`；② 热控 `60.8°C` 时 `cpu7` 从 `3.05→1.40 GHz` 压至 `49.39 fps` | 必须保持 `permanentDirectPreview: true`；清理旧缓存 + 冷却 + 关 P2 `3DNR/HWMM` 后 `imgsys` 零报错，Stream0 恢复至 **`92.11 fps`**；日用满帧锁死建议选 **ID 22 60fps** 或 **ID 16 80fps** |
| 非 SMVR 240fps / 480fps RAW16 会话卡死 | **架构物理上限（已证伪，v3.1 已剔除）**：`v3.0` 实测 `mode 4 (1080p@240)` 与 `mode 8 (720p@480)` 在非批处理普通 Camera2 RAW 会话下首 1–4 帧后触发 `P1Node` 2s 超时（`0.00 FPS`，`no buffers found`）；而 `CONSTRAINED_HIGH_SPEED` 批处理会话按 AOSP 规范禁止挂载 `RAW_SENSOR` | 已在 `v3.1` 移除 240/480fps 通道，保证 17/17 暴露通道 100% 稳定可用；真实单帧 RAW 天花板定界为 **120 fps** |
| 全套视频流（8K30 / 5.7K / 片门全开 60fps / 10-bit `P010` / 电影帧率）与 `mcpro24fps` 适配 | **已解决（v3.3）**：`StaticProjectConfig.json` 加入 `lv.mcprotector.mcpro24fps` + `dcg.sh` 修正 `vivocameraserver → cameraserver` 启动序；`metastore` 三表联动同步注入 `PRIV(34)/YUV(35)/P010(54)` 高分尺寸、补全 `P010(54)` 高帧率钳位、解除 `4096×3072/2304` `20fps` 限速、补齐 `25/48/50fps`，并为同焦距虚拟镜头设置唯一信息性光圈绕过 `mcpro24fps` 去重 | `mcpro24fps` 17 颗镜头全显，实机 `GraphicBufferSource` 逐一验通 8K30 (`31.78fps`)、5.7K30 (`29.95fps`)、片门全开 60fps (`60.54fps`)、4K+60 (`60.25fps`)、1080p120 (`121.30fps`)、超广角 60fps (`56.97fps`)、前置 3.2K60 (`58.57fps`) |
| 视频流 `4K > 60fps` 与天玑 9200 硬件编码器能力定界与提速 | **已定界并提速（v3.3 + v3.4）**：`v3.3` 审计确认 `c2.mtk.hevc.encoder` 硬件给满（`7680×4320`、`3,888,000 blocks/s`、10-bit `Main10/High 6.1`），`4K > 60fps` 视频卡在 MTK P2/SMVR 管线；`v3.4` 通过 bind mount 放宽 `media_codecs_c2.xml` 至 **HEVC `300 Mbps`** / **AVC `200 Mbps`** | 实录 ID 22 片门全开 `4096×3072@60fps` HEVC 实测真实平均码率 **`288.25 Mbps`** 零报错；`dcg.sh off` 100% 还原原厂 `100 Mbps` |

---

## 问题 1：DCG 开启后的自动对焦异常（已解决）

- **现象**：开启 DCG16 后难以合焦，`Err: 267:, Caculate brak. done.` 报错频繁出现（33 次），相位与置信度异常。
- **物理根因**：开启 DCG16 时 `0x0112/13=0x0e`（14-bit）、`mraw-0` 配为 `0x1000301c`（RAW14），但原配置仍保持 `0x3087=0x30` 且 `frame_desc` `vc[1]` 保留 `[11]=0x30 (dt), [12]=0, [13]=0x01 (RAW10 remap)`，导致 PDAF 流按 10-bit 与 `mraw-0` 14-bit 错配解包。
- **修复与实机验收（`v2.5`）**：在 [x90_dcg_helper.c](../04_内核驱动源码/x90_dcg_helper.c) 同步修改 `preview`/`capture` 模式表 `0x3087=0x32`，并在 `fdp`/`fdc` 写入 `vc[1] dt=0x32, [12]=10, remap=RAW14(0x03)`（卸载 `restore_all` 恢复 `0x30 / 0 / 0x01`）。实机 `dmesg` 确认 `vc[1] dt 0x32 remap to 3`、`mraw-0 4096/768/0x1000301c`；`Err: 267:` 降为 **`0`**；`AUTO` 模式下 VCM 连续步进并进入 `FOCUSED_LOCKED`，`ISO 50 / 1600 / AUTO` 逐帧 `vivo.camera.pdaf.*` 与原厂一致。
- **补充观察（AE=OFF 手动曝光下的 VCM 行为）**：当 MotionCam 处于手动曝光（`aeMode=OFF`）时，应用下发 `triggerAutoExposure + triggerAutoFocus`，原厂模式与 DCG 模式同样保持当前镜头位置并结束在 `NOT_FOCUSED_LOCKED`；而在点按触发 PDAF 数据本身输出上两者一致。

---

## 问题 2：v2.4 DCG 暗部改善已确认；手动 ISO 50–800 模拟增益被钳位

- **已确认的 ISO 行为与原因**：[x90_dcg_helper.c](../04_内核驱动源码/x90_dcg_helper.c#L114-L132) 的 `gain_pre_handler` 对目标场景 0/1 将低于 `16384`（`16×BASEGAIN`）的模拟增益请求抬到 `16384`，对应 `0x0204/05=0x3c00`。因此 v2.4 的 ISO 50–800 请求在传感器模拟增益入口上都落到同一码值。界面 ISO、ISP 数字增益和 RAW 响应是不同层，不能用界面 ISO 数字代替实际模拟增益。
- **v2.4 DCG 已生效，暗部 SNR 明显提高**：v2.4 样片记录 `0x3170=1`、`0x3172=0x10`、`0x0204/05=0x3c00`，RAW14 码值步长为 1、实测高位饱和码值为 15408；开启状态与 4096×3072 RAW10 基线比较，R/G1/G2/B 的配对图块中位 SNR 分别提高 `+8.74/+7.81/+7.84/+8.92 dB`，信号倍率为 `14.60–15.84×`。用户实拍观察为暗部噪声明显下降。该结论确认 v2.4 输出效果，不再把 DCG 是否生效列为待验证项。[样片码值](../05_实验数据与备份/analysis/v24-iso50-on.codes.json) · [复算报告](../05_实验数据与备份/analysis/noise_case_review/REPORT.md)
- **历史对照按版本区分**：v2.1 三段关→开→关的两组配对结果分别为 off1→on `R/G1/G2/B=+0.76/−0.08/−0.07/+0.57 dB`、off2→on `+1.03/+0.01/约 0/+0.82 dB`；v2.3 固定 16× 模拟增益、只切换 `0x3170` 的实验为 `+0.24/+0.06/+0.05/+0.37 dB`。这些是不同版本和测试设计，不能替代或否定 v2.4 整体配置的 SNR 对照。复算脚本未能从现存数据复现早期记录的 `+10.58/+8.73/+8.78/+10.83 dB`，因此当前统一采用复算报告中的 `+8.74/+7.81/+7.84/+8.92 dB`。
- **后续支路表征范围**：v2.4 DCG 已生效且暗部噪声明显改善，作为项目结论已确认。当前配对 SNR 是实拍输出改善的数值估计。每种状态只留有一段拍摄，因此跨拍摄波动尚无独立重复；LCG/HCG 各自的输入等效读噪和转换增益也未分别标定。这些工作用于量化支路贡献，不重新判断 v2.4 DCG 是否生效或暗部是否改善。
- **当前解决方案与下一步**：v2.4 DCG 配置和黑白电平校准继续保留。待解决的是 ISO 50–800 请求映射到同一 16× 模拟增益的问题，以及 AUTO ISO 推至约 29750 的 AE 行为。下一轮固定光源采集曝光阶梯、逐帧寄存器和数字增益，标定最低可用模拟增益及 Camera2 ISO 映射；取得受控暗帧后再计算各支路的输入等效噪声。此项校准不作为质疑 v2.4 DCG 已开启或暗部改善的理由。

---

## 问题 3：自动曝光（AUTO）ISO 虚高（根因未闭环）

- **现象**：MotionCam 开启自动曝光时，ISO 会被推高到 **`~29672–29750`**（[v24-auto-iso29750.noise.json](../05_实验数据与备份/analysis/v24-auto-iso29750.noise.json)），同时画面预览偏白/过亮且底层噪点放大（中位时域噪声 `10.61–15.71 DN`）。
- **已观测证据**：一段自动曝光样片报告 ISO 约 29672–29750、曝光约 33.23ms，传感器模拟增益码到 `0x3f00`，并出现 ISP 数字增益。[自动样片统计](../05_实验数据与备份/analysis/v24-auto-iso29750.noise.json)
- **版本时间线**：v2.3 的 MotionCam 启动日志在 v2.4 增益钳位加入前已出现 `ISO 29750`，同时记录 `useUserIso=false`。[v2.3 启动日志](../05_实验数据与备份/analysis/dcg-v23-off-tonemap-recheck-20261128.txt) 这说明高 ISO 显示/应用设置早于 v2.4 钳位，但该行不是同帧 `CaptureRequest`、`TotalCaptureResult` 或传感器寄存器记录，不能据此认定当时传感器实际增益，也不能定位 AE 根因。
- **原因状态**：v2.4 手动 ISO 50–800 被钳到 `0x3c00` 是已确认的增益处理行为。AUTO ISO 高值是否由 Camera2 请求、AE 统计、`0x3f00` 模拟增益、ISP 数字增益或多个环节共同造成，仍未由同步记录闭环。现有“AE 未补偿 DCG 的 −4 EV”仅是待测假设。该问题与手动 ISO 钳位相关联，但不能把二者视作同一已确认根因。
- **当前解决方案与下一步**：没有永久修复，手动曝光只是临时规避。保持 v2.4 DCG 和 1/50 秒，在固定照明下依次请求 ISO 50、200、800、1600，再切 AUTO，同步保存每帧 `CaptureRequest`/`TotalCaptureResult`、AE statistics、`set_gain` 钳位前后值、`0x0204/05` 与其他增益寄存器、ISP 数字增益、RAW 码值和时间戳。该序列用于定位 ISO 高值产生在哪一层，再决定是否调整 AE 或增益映射。

---

## 问题 4：9 FPS 帧率下降（已定位，可防范）

- **现象**：测试期间偶发预览帧率从 ~30 fps 骤降至 ~9 fps。
- **已定位原因**：测试时只执行 `rmmod x90_dcg_helper1`，没有重启 MotionCam/Camera HAL；已切回原厂 RAW10 传感器路径，但旧会话仍保留 DCG 的 HAL/时序状态。行长 `42400` 与 `13632` 的比例可解释约 `9.6 fps`，与当时观测约 9 FPS 一致。
- **已验证处理**：通过 `dcg.sh` 完整关闭或开启，让 MotionCam 与相机 Provider/HAL 停止、切换载荷、重新注册 camera ID 0 后再开会话。v2.4 开关、热重启、关档卸载和再次开档均有实机记录。后续测试不得只用 `rmmod` 作为模式切换。

---

## 问题 5：ID 9 DCG16 高光紫斑（RAW）& ISP7s YUV/AWB/AE 14-bit 错配（已彻底闭环 · `v3.4`）

- **状态**：`RESOLVED (v3.4)`（2026-12-04 实机 14-bit DNG 解剖 + 离线 4 路渲染仿真 + `libcam.halisp.imp.v4l2.so` `OBC_R1/T1` 修复 + `mcpro24fps` / MotionCam Pro 双 App 实机验证全部闭环）。
- **现象**：ID 9（主摄 IMX989 DCG16 14-bit，`mode 20 custom16`）在强高光、LED 光源或高反差白色亮区边缘时不时出现明显的洋红/紫色光斑（实机截屏 `mc_id9_af_fixed.png` 中高光区域内可测得局部 RGB 达 `(234, 51, 247)`）。
- **已排除项（纯离线逐字节审计结论）**：
  1. **传感器寄存器表（`lkm/x90_dcg_helper.c` `g_dcg_c16`，184 组）**：全部 DCG 核心（`0x0112/13=0x0e`、`0x0342/43=0xa5a0`、`0x321c=0x02`、`0x320b=0x01`、`0x3805=0x00`、`0x3890..0x38c1`、`0x3170/71/72=01/00/10`）、`dcg_companion`（`0x7533 / 0xb804 / 0xb83c / 0xb874`）及 PDAF（`0x3087=0x32` + `PHASE PIX`）均与 MTK 参考驱动 `imx989_custom17` 逐字节一致；`custom16` 底表不存在 `preview` 尾部重复 `0x38b8/b9` 覆盖问题。
  2. **模拟增益与回绕**：`gain_pre_handler` 严格映射 `[1024..4096] → [16384..65536]`（`0x3c00..0x3f00`），不存在 HCG 低于 `16×` 导致的 LCG 非线性拐点；历史 6 份 DCG16 `.codes.json` 样片（含 ~11% 像素饱和的 `v24-auto-iso29750`）最小值均为 `47..64`，未见 0 回绕或下溢。
  3. **DNG 色彩矩阵与 CFA**：`dumpsys media.camera` 确认 Camera 9 的 `colorTransform1/2`、`forwardMatrix1/2`、`calibrationTransform1/2` 与 `CFA=RGGB` 同 Camera 0 完全一致，未混入副摄矩阵；运行时 `adaptor_vivo_write_wb_gain (0x0b8e..0x0b94)` 亦已证实不缩放 2×2 binned RAW14 码值。
- **离线定位的可能根因（按可能性与贡献度排序）**：
  1. **Rank 1（首要原因）— MotionCam `RAW_VIDEO` 渲染配置关闭高光重建 + `forwardMatrix1` 负绿交叉项**：
     - 现场 MotionCam Pro `settings.json` 中 `captureModeSettings.RAW_VIDEO` 为 `"useHighlightReconstruction": false`、`"tonemappingMode": "OFF"`、`"gain": 10.0`（+3.32 EV 预览增益）。
     - IMX989 绿通道量子效率比红/蓝高 `2.2–2.7×`（Camera 9 实测白平衡增益 `WB_R = 2.672×, WB_G = 1.000×, WB_B = 2.240×`），因此绿通道比 R/B 提前约 **1.3 EV** 撞顶 `15408`。
     - 将 Camera 9 的 `forwardMatrix1` 与 `XYZ → linear sRGB` 复合后得线性通道方程：
       ```text
       sR =  1.746 * R_wb - 0.510 * G_wb - 0.060 * B_wb
       sG = -0.133 * R_wb + 1.336 * G_wb - 0.227 * B_wb
       sB =  0.004 * R_wb - 0.402 * G_wb + 1.120 * B_wb
       ```
     - 在关闭高光重建时，一旦绿通道截断于 `1.00` 而 R/B 继续上升，甚至全部四通道硬钳在 `15408`（`R=G=B=1.00` → `wb=(2.67, 1.00, 2.24)`），`sG` 会被负交叉项压低到 `0.471`（若亮源偏洋红或 G 略低如 `0.65`，`sG` 跌至 `0.003`），而 `sR, sB >> 1`，在过曝白区直接形成刺眼洋红/紫色光斑。
  2. **Rank 2（次要/深层原因 — 影响开启高光重建与 Lightroom/DaVinci 后期 DNG）— `whiteLevel = 15408` 零余量 + Camera 9 `lensShadingMap` 达 `2.33×`**：
     - 全部 6 份 DCG16 样片的四通道硬上限均为 `15408`（`64 + 16 × 959`），且高位 LCG 步进为 `16 DN`。`15408` 是数字硬钳位上限而非模拟满阱线性终点；受模拟 LCG 饱和拐点、像素 PRNU 及 56°C 芯片温漂影响，实际饱和绿像素常停在 **`14700–15392`**，严格低于 `15408`，导致 RAW 解码器的高光截断检测（通常判定 `>= whiteLevel` 或 `0.98–0.99 × whiteLevel`）漏判，从而在灯泡/反光高光处出紫斑。
     - 同时 Camera 9 开启了 `android.shading.mode = HIGH_QUALITY` 并下发真实 `17×13×4` `lensShadingMap`（四角最高 `2.33×`，且 `R_lsc / G_lsc = +2.6%`、`B_lsc / G_lsc = +1.0%`），而 Camera 0 为全 `1.0`；开启暗角校正会在画面边缘进一步拉大未截断 R/B 与已截断 G 的比例。
  3. **Rank 3（低概率残余假说，待单帧原始像素核验）— 极端点光源下的 CMOS "Black Sun"（CDS FD 溢出）或片内 DPC (`0x0b06`)**：
     - 现有存档 `.codes.json` 均未直拍刺眼点光源/太阳；若极端局部过曝导致绿像素在 CDS 期间发生 FD 溢出反向跌落至 `< 14000`，`FM1` 也会瞬间将其渲染为亮白区中的洋红斑。
- **`v3.4` 实机验证与最终闭环**：
  1. **实机 14-bit DNG 像素解剖**：抓取含强 LED 机箱的 25.4 MB DNG 证实四通道均极干净地线性直达 **`15408`** 硬截断（`>15408` 像素为 `0`，无 `14700–15392` 提前塌陷，无 Black Sun / 0 回绕），无需压低 `whiteLevel`；同时发现全帧 `959` 个 `G1=G2=15408` 先撞顶四元组在 `HR=OFF`、正常 0 EV 曝光下经 `FM1` 负绿交叉项产生 `sRGB=[2.429, 0.723, 2.221]`（实证 Rank 1），并同步揪出 MTK 3A 写进 DNG 的 `AsShotNeutral=(0.9275, 1.0, 0.3954)` 严重丢红。
  2. **根治 ISP7s `OBC_R1/T1` 16× 黑电平错配**：反汇编 `/vendor/lib64/mt6985/libcam.halisp.imp.v4l2.so` 证实 `HwBlockOBC<cam_obc_r1>::storeToLocal` 将 14-bit DB `-1024 >> 2 = -256`（`6.25%`）写入 12-bit 硬件，而 RAW14 真实 OB 仅 `64/16384 = 0.39%`（`-16`），整整多扣 16 倍导致暗部死黑、白墙 `(704,1296,640)-1024=(0,272,0)` 荧光绿并毒崩 `AAO` AWB/AE。在 `HwBlockOBC<cam_obc_r1>::writeCtrl (0x17213c)` 与 `img_obc_t1::writeCtrl (0x191f7c)` 挂钩跳入洞 `0x319340`（`148 B`），仅当 `m_sensor_idx==0 && eSensorMode==20` 且 `< -64` 时将整数与浮点偏移精确除以 16（`-256 → -16`）。
  3. **实机双 App 验收**：`mcpro24fps` ID 9 (`4096×3072@30, 280Mbps`) 瞬间恢复自然全色调与正常 AE（`ISO 815, 1/33s`），`colorCorrection.gains=[2.352, 1.000, 1.000, 1.601]`；MotionCam Pro 复拍 14-bit DNG `AsShotNeutral` 精准回归 **`(0.4472, 1.0, 0.5511)`**，开启 `Highlight Reconstruction + ACES` 后高光紫斑彻底消除。

---

## 已解决的历史故障

| 故障 | 查明原因 | 修复 | 验证结果 |
|---|---|---|---|
| MotionCam 启动相机时 HAL `fpipe.g_me` 崩溃 | 厂商 tonemap 元数据允许 101 点，`array_to_GMA` 的栈缓冲区只有 100 点，写第 101 点触发 stack protector | 两份目标 HAL 元数据的 `maxCurvePoints` 由 101 改为 64，经 KSU OverlayFS 临时挂载 | Camera HAL 重启后 MotionCam 预览稳定约 30 fps，无该崩溃；见 README §2.3 |
| DCG 候选配置下主 RAW 不出帧 | 传感器 `0x3087=0x32`，接收侧 PDAF 描述仍期待 `DT=0x30`，cam_mux_37 无有效尺寸 | 将该项恢复为 `0x30`，与 X90 接收描述一致（v2.5 起改为两端同步 `0x32` + RAW14 remap） | 主 RAW DQBUF 恢复；见 README §2.6 / §3.5 |
| DCG 开档 +5 EV 紫雾、默认档暗部发黄 | MotionCam 两种状态都使用了与实际码值不匹配的黑/白电平 | DCG 配置用 `15408/64`，默认 RAW10 配置用 `1023/64` | 同帧更正黑电平后紫/黄底雾显著消失；见 README §2.9 |
| 切换后预览降到约 9 fps | 只卸载 LKM，旧 HAL/相机会话仍运行，接收端和传感器时序状态不一致 | 改用包含服务停止、载荷切换、重新注册和重开 MotionCam 的 `dcg.sh` 流程 | v2.4–v2.8 完整开关/热重启测试通过；见上文问题 4 |
| ID 9 独立 `mode 20` 下 AF 死锁在 `0.09m (pos=966)` | ① `libcam.hal3a.afassitmgr.so (0x1ea20)` 仅放行 `mode 0/2`；② `tuning_IMX989PD2242_MIPI_RAW_thirdpartyapp_vivohaf.so` `get_hybrid_tuning(20)` 越界读 `.fini_array` 全零清零行程 | ① `afassitmgr` cave `0x236c0` 放行 `mode 20/9`；② `libcam.afmgr.so` cave `0x28220` 在 `vivo_af_set_param` 前将 `20 → 0` 重映射 | 实机 `ak7316` 步进 6 次，`1.3m → 0.55m` 锐利合焦（v2.7） |
| 第三方副摄被拒、前置无 RAW、逻辑多摄加载失败 | `StaticProjectConfig.json` 白名单不含 MotionCam；前置 ID 1 缺 RAW16 流和 `RAW(3)` 能力；MotionCam 默认选中逻辑多摄子摄 `10/2, 10/3` | bind mount 扩展 `auxCameraPackageList`；`metastore` 为 ID 1 补 RAW、剥离 `{5,6,7,8,10}` RAW 能力；清理 `*/*` 配置文件 | ID 0/1/2/3/9 全部在 MotionCam Pro 30 fps 实机出帧且对焦正常（v2.7） |
| 新增 ID 12/13 高像素虚拟摄像头后 `camerahalserver` 无 crash 假死 | `IMX758` 与 `S5KGD2` 缺少 `*_tricam` 静态元数据符号，触发 `libmtkcam.logicalmodule.so` `MY_LOGA` 无限 `usleep(500000)` 死循环 | `libmtkcam.logicalmodule.so` `0x4fb5c` → cave `0x17f010` 对 `raw*` 虚拟设备保持裸物理传感器符号名（注意返回 `x0 = sp+0x30`） | 14 个设备一次注册成功；ID 11/12 (50MP) 与 ID 13 (32MP) 全部 15 fps 实机出帧与对焦通过（v2.8） |
| 超广角 60fps（ID 20）在 `permanentDirectPreview: true` 下 `SIGABRT` 加载失败 | `HwTransHelper(sensor 3)` 半比例缩放 + `libccd.so::config_ccm_r1_branch` 按 `yuvo1/TG=0.5` 二次缩放使 `crop=480×270 < drzs4no3 (576×336) / rzh1n2to1 (640×360)`，命中 `raw_pipe_composer_branch.c:1574/1620` 断言 | `libccd.so` (`0x351dc` & `0x3552c` → cave `0x81140`, 104B) 在 `crop->s < dst` 时将局部 `crop` 钳位回 `{0,0,src->w,src->h}` 并继续走原版检查，加入 `dcg.sh` OverlayFS | Direct Preview 下实测 `59.84 fps`、`PASSIVE_FOCUSED (3.04m)`，画面清晰无崩溃（v3.2） |
| 内核改完 `subdrv_mode_struct[]` 与 VTS 后 V4L2/ISP 仍锁旧帧率 | `imgsensor_probe` 启动时把 `fll/max_framerate` 缓存进 `adaptor_ctx->mode[i]`（`ctx+0xfd8+i*0x60`），仅改静态表不会刷新缓存 | LKM 在 `imgsensor_open / enum_frame_interval / pad_*` 挂 kprobe 调用 `sync_adaptor_modes(ctx)` 实时同步 `mode[18]` 与 `mode[7]`，`rmmod` 全量恢复 | Open-Gate 60/80fps 与 4K+ 80/100/120fps 硬件 VSYNC 全部精确命中目标帧率（v3.2） |
| 白名单加入 `mcpro24fps` 后 `cameraserver` 仍报 `expose Aux 0` | `StaticProjectConfig.json` 由 `vivocameraserver` 解析并通过 Binder/DMA-buf 提供给 `cameraserver`；先启 `cameraserver` 触发 `VivoJsonResourceManager: service is null / GetJsonConfigInfoSize 0` | 调整 `dcg.sh` 服务启停顺序：先停 `cameraserver` 再停 `vivocameraserver`，启动时先拉起 `vivocameraserver` 并 `sleep 1` 再启 `cameraserver` | `cameraserver` 稳定打印 `expose Aux 1`，`mcpro24fps` 无阻碍打开全部 23 个相机 ID（v3.3） |
| `mcpro24fps` 隐藏多数虚拟镜头、缺少 8K/5.7K/DCI4K 视频流且 10-bit/4096×3072 被限速 | ① DEX `c6.n7.Yc` 对 vivo SDK≥33 仅扫 `0..6` 且按 `(35mm, aperture, facing)` 去重；② `PRIV/YUV/P010` 未同步注入高分三表、`P010(54)` 漏钳 `minFrameDurations`、原厂表把 `4096×3072/2304` 锁在 `20fps` | `metastore` cave（`2322/2336 B`）给同焦距虚拟镜头写唯一信息性 `0x00090000` 光圈、三表联动同步注入三格式高分尺寸、修复 `P010(54)` 与 `20fps` 限速并补 `25/48/50fps`；`settings.xml` 写入 17 镜头列表 | 零改 APK 在 `mcpro24fps` 暴露全部 17 颗镜头，10 路典型高规视频流实测全部满帧通过（v3.3） |
| HEVC 硬件编码器被 OEM 限速 `100 Mbps` | `libcodec2_mtk_venc.so` 硬件表原生支持至 `240+ Mbps` 无死锁，仅 `/vendor/etc/media_codecs_c2.xml` 将 `bitrate-range` 写死为 `1-100000000` | 模块新增 `media_codecs_c2.xml`（HEVC `300 Mbps` + `performance-point-3840x2160=120`，AVC `200 Mbps`），`dcg.sh` 自动 bind mount 并重启 `android-hardware-media-c2-hal-1-2` 与 `media` | 片门全开 `4096×3072@60fps` HEVC 实录真实平均码率达 **`288.25 Mbps`** 零报错，`dcg.sh off` 完整还原 `100 Mbps`（v3.4） |
| ID 9 DCG16 在 `mcpro24fps` 死黑+荧光绿、MotionCam AWB 丢红偏青与高光紫斑 | ① `libcam.halisp.imp.v4l2.so` `OBC_R1/T1` 仍按 RAW10 扣 `-256`（`6.25%`）而非 RAW14 `-16`（`0.39%`），多扣 16× 压黑暗部、绿染白墙并毒崩 `AAO` AWB/AE；② MotionCam 关闭 `HR` + `FM1` 负绿交叉项致截断高光偏洋红 | `libcam.halisp.imp.v4l2.so` `cam_obc_r1/img_obc_t1::writeCtrl` 挂洞 `0x319340`（`148 B`）仅对主摄 `mode 20` 精准 `/16` 修正整数及浮点偏移，并启用 MotionCam `HR + ACES` | `mcpro24fps` ID 9 全色调正常（`ISO 815, 1/33s`，`gains=[2.352,1,1,1.601]`），DNG `AsShotNeutral=(0.4472,1,0.5511)`，高光紫斑彻底消失（v3.4） |
| `mcpro24fps` 在 ID 16 开 `3840×2160` / `4096×2304 @ 120fps` 瞬间触发 `P2GMgr init FAIL!` `SIGABRT` 且 XML 块率卡在 `3.888M` | ① `ID 16` 静态元数据 `0x00010023` 与 `0x800f0001` 缺失 4K/4K+ 条目，致 `updateBatchSize` 将 `StreamingFeatureSetting.batch[0]` 退化为 `1`；② `libfeature.mcnr.so::validate (0x232c)` 对 `isSMVR && p1f0.w>=3840` 硬断言 `p1me.w==576`，而 P1 实际分配 `drzs4no3=288×176`；③ `media_codecs_c2.xml` `blocks-per-second` 卡在 `3888000`（`4096×2304@120` 需 `4423680`） | ① `libmtkcam_metastore.so` 将 `PT_NOTE` 转为 `0x199000` `PT_LOAD` 第二代码洞追加 `3840×2160/4096×2160/4096×2304 @ 120 (batch=4)`；② `libfeature.mcnr.so` 4 字节补丁（`0x232c: b 0x233c`）跳过 4K SMVR `p1me.w==576` 断言；③ `media_codecs_c2.xml` 放宽 HEVC `blocks-per-second` 至 `4608000` | 实录 `.mov` 解析验证：**`3840×2160@120`** 达 `119.64 fps`（503 帧、0 丢帧、`251.88 Mbps`）；**`4096×2304@120`** 达 **`119.64 fps`**（496 帧、0 丢帧、全片帧间隔 `8.375–8.376 ms` 抖动 ≤ 1 µs、**`272.41 Mbps`**）（v3.5） |
| 视频流同焦段拆出多个冗余 ID；按 `sessionParams` 判高帧率失效；且 ID 9 DCG16 暗室 Auto AE 飙到 `ISO 7577` 出满屏青绿噪点 | ① `mcpro24fps` 在 SMVR 120fps 时 `sessionParams` 为空，普通 60fps 时带默认 `30`，不能靠 `0x00010005 > 30` 触发切模；② `AeMgr` 在暗过 P-line 最暗锚点后会越过 P-line 外推并拉高 `afe_gain` + `isp_gain` 至数千 ISO；③ 误将 `IEntry::~IEntry()@plt (0x109710)` 写成 `0x1096f0 (push_back)` 曾致 `camerahalserver` SIGSEGV | ① `metastore` 洞 2 仅为 `ID 0/3/1` 视频流合并高规能力（零碰 RAW16）；② `featurepolicy` 洞 `0x10b840` 加 RAW16/拍照/`>120fps` 三护栏，按 `(openId, w, h, pParsedSMVRBatchInfo)` 自动切模（核对 `IEntry::~IEntry()=0x109710`），视频整合为 8 焦段 `0\|1\|2\|3\|9\|14\|18\|19`；③ `libcam.hal3a.v3.ae.v4l2.so` 在 `checkAEPline (0x55a88)` + `UpdateSensorISPParams (0x67348)` 植入前后双锁，强制 `sensor 0 mode 20` `afe_gain<=4096, isp_gain<=4096, iso<=200` | `ID 9` 暗室 Auto AE 稳锁 **`ISO 200, 1/30`** 零青绿噪点；`ID 0` 自动切换 8K30 / OG60 / `4096×2304@120`（实录 336 帧 `119.42 fps`、0 丢帧、`275.5 Mbps`） / 1080p120；`ID 3` / `ID 1` 自动 `60fps ↔ 30fps`；MotionCam 17 路 RAW 零回归（v3.6） |
| `ID 9` DCG16 视频流暗部压黑断层、且硬锁 `ISO <= 200` 致暗光偏暗 | ① 14-bit DCG 低码值区比 RAW10 低 16×，原厂按 RAW10 标定的 `OBC_DBS` 与 `RNR_R1/T1` 误将 14-bit 暗部细节裁黑涂抹；② 硬锁 `isp_gain <= 4096` 导致超过 4× 模拟上限后无法提亮；③ 极陡暗部 Log 曲线会在 MTK `GgmMgr/TNC_TGGM` 触发 `HOMG <= 3.5 stops` 斜率溢出 | ① `libcam.halisp.imp.v4l2.so` 在 `sensor 0 mode 20` 保持 `OBC >> 4` 并精准关闭 `OBC_DBS` 与 `RNR_R1/T1`；② `libcam.hal3a.v3.ae.v4l2.so` 改为硬钳 `afe_gain <= 4096 (4×)` 并将超额增益无损转移至线性 `isp_gain`（最高 `131072 = 32×`，Auto AE 覆盖 `ISO 50–6000+`） | 零 debug 属性下 `mcpro24fps` `ID 9`（`Rec.709 / mS-Log3`）暗部层次完整平滑无压黑，暗光 Auto AE 正常提亮且零青绿彩噪（v3.7） |
| 23 路摄像头全开时 vivo 原厂相机（`com.android.camera`）闪退 / 黑屏无帧 | 四层叠加缺陷：① `ID 9` 沿用 `"tricam"` 名称破坏 `Camera 10 (SAT)` 元数据；② MTK ISP7s `IHalISPAdapter::createInstance` 硬编码 `SENSOR_IDX_MAX = 20`；③ 原厂 `VivoCamera.apk` 未跳过新增自定义镜头且 VCF `HwDeviceManager` 挤占 `Cat 0`；④ **`libvcf_platform.so` `PlatformOperation::m_torchStatus[15]`（`+0x40`）无边界检查**：`camId=15` 踩坏 `m_zoomTag (+0x7c)`、`camId=16` 踩坏 `m_dropCallbacks (+0x80)`、`camId=18` 正好清零 `IPlatformOperation::getInstance()` 的 `__cxa_guard (+0x88 = 0x1ade20)` 触发二次构造将 `m_zoomTag` 覆盖成 `1 (TYPE_RATIONAL=0x5)`，导致 `DecisionRule` `appRatio=0` SIGSEGV 与 `metadata.cpp:469` SIGABRT | ① `libcameracustom.so` 将 `ID 9` 更名为 `"rawdcg"`；② `libcam.halisp.v4l2.so` 重映射 `sensor_idx >= 20`；③ `libmtkcam_metastore.so` 为 `9, 11..22` 写 `CameraType="RawDummy"`；④ `libvcf_platform.so` 植入 6 钩子（`getPhysicalIdByCameraType` 跳过、`HwDeviceManager` 归 `Cat 3`、`isPublicDevice` 返回 `true`，及 `SetTorchModeInternal / turnOnTorchWithStrengthLevel` 3 处 `camId < 15` 边界守卫）并纳入 `motioncam.sh` bind mount | 23 路全开且**不改原相机 APK** 下，vivo 原相机 `0.6× / 1× / 2×` 拍照、录像、前置全通零崩溃，与 MotionCam Pro（17 路 RAW）及 `mcpro24fps` 无缝热切换；`dcg.sh off → on` 干净可逆（v3.7） |
| `ID 9` DCG16 视频暗部偏蓝与极暗欠曝/强拉 `S-Log3` 曲线时的紫绿同心环；以及 `mS-Log3` 下全镜头高光 `215 ↔ 255` 剧烈闪烁 | ① 12-bit ISP7s 在 `mS-Log3` 15× 暗部拉伸下量化步长过大，且 16-bit LBIT 若漏清 `OBC_OFFSET_F` 与 `AAO pregain1 (+0x414c..0x4154) >> 4` 会致暗部偏蓝与 `-4 EV` 曝光漂移；② **即使到 16-bit + `k=8.0`，`ID 9 (mode 20)` 开启 `LSC` 仍会在外圈保留 `R-G=+1.9, B-G=+1.8` 紫边与内圈 `-0.8` 绿环**，拉高曲线即显“紫圈”；③ **MTK MT6985 原厂竞态缺陷**：`HwBlockTNC<img_tnc_d1>::getNvram (0x20b18c)` 读共享 `GgmMgr->m_ggm_end_var (+0x4408)` 时在 `858` 与 `1018` 间跳变，而 `TGGM_LUT[255]` 恒为 `857`，致高光逐帧在 `215 ↔ 255` 闪烁 | ① `libccd.so` (`0x35d58 → 0x811b0`) 放行 14/16-bit LBIT；② `libcam.halisp.imp.v4l2.so` 零属性自动开启 `ID 9` 16-bit LBIT（`OBC=-256`、清 `OBC_OFFSET_F/dynamic`、`DGN=4096`、`AAO pregain1>>4`）、**`HwBlockLSC<cam_lsc_r1/r1w/img_lsc_t1>::decision` 旁路 `ID 9` `LSC`**、全局解锁 Log `HLR_R1/R1W/T1` + `ID 9 HLR_LINK * 272/256`，并由 P2 `0x20af14` 经 `.bss (0x33b7d0)` 驱动 P1 `LTM/GGM` 双模 Möbius 压扩（`Rec.709 k=2.0 / Log k=8.0`）；③ **`cave_tggm_fix (0x319dc0)`** 挂钩 `0x20b18c`，在 `tone_map_mode==1` 时原子取 `max(LUT[255].R,G,B)` 写 `TNC_TGGM_END_VAR` | 实机零属性 KSU `v3.8` (`fe243e64` & `fc0de509`) 验收：`ID 9 mS-Log3` 高光 `std` 由 `6.00 → 0.039`、`max_f2f` 由 `13.05 → 0.129`；`ID 0` 高光 `std` 由 `3.89 → 0.035`；`1/7680s` 暗部中性且 `LSC` 旁路根治紫绿环；`Device 9 (62 帧)` / vivo 原相机 (`Device 10` `53` 帧) / MotionCam Pro (23 设备 `Device 18` `66` 帧) 全通（v3.8） |
| `mcpro24fps` 将 `mS-Log3` 曲线拉高（`toplimit >= 560`，含满格 `1000 / 3800%`）后，切到默认镜头再切回 `ID 9`（或冷重启）瞬间彻底黑屏 | ① 反编译 `mcpro24fps` DEX（`Lc6/n7;.C7 / o2`）证实 App 发送的 `float[192]` 曲线 100% 合法，但首段斜率达 `37.73`；② 反汇编原厂 `libcam.isptuning.v4l2.so::GgmMgr::array_to_GMA (0x279f0)` 查明硬编码 `MAX_SLOPE_TABLE[4] = {32, 16, 8, 2}`，超过 `32` 直接打印 `slope is too large` 并 `return false`；③ `setTonemapCurve_Red/Green/Blue (0x2753c)` **不检查返回值**直接把 `this + 0x440c` 写进硬件 `GGM_LUT`：未切镜头时残留旧曲线看似有画，切镜头重建 `GgmMgr` 后全 0 缓冲刷入硬件直接永久黑屏 | 零新增 `.so`：在 `libcam.halisp.imp.v4l2.so` 的 `0x2d8bb0 / 0x2d8bd4 / 0x2d8bf8` 处挂钩 `TM_RED/GREEN/BLUE` + `cave_tm_san`（终版打包 `0x319340..0x319fc4`），校验空指针/点数上限（`<=100`）/NaN/Inf/非单调/隐式尾段并做斜率钳制保护（常规曲线 0% 修改；`mS-Log3 3800%` 保留黑位 `y[0]` 与 `x>=0.0215` 97.85% 原曲线） | 实机终版 `v3.9`（`libcam.halisp.imp.v4l2.so` `54c43317...`、`x90_dcg_helper1.ko` `ebb0fd4d...` `80/120fps`、`dcg16_50mp-v3.9.zip` `48f4caf5...`）已通过离线 `--self-test` 全量自检及真机验收（`curveRed` 非零、零 `slope is too large` 与零黑屏）（v3.9） |
| Android 16 运行时/控制脚本/LKM 宏与原子打包器多项深层边界坑 | ① API 36 将相机数拆为 `normal/public/all`、`mksh` 无内建 `printf`（大数据进 `/system/bin/printf` 易 `E2BIG`）、SELinux 禁写 `device:s0` Binder FD、`SIG_IGN` 兜底隐患；② LKM 旧默认宏 `OG=60/OC4K=60` 回归、Clang Cross-DSO CFI 需 `no_sanitize("cfi")`、探针须先注册后发布且卸载须等 `wait_rcu()`；③ Windows `FlushFileBuffers` / `ENOSPC` / `splitlines()` 拆行与 `validate_journal` `.exists()` 放过悬空 `discard/module.prop` | ① `dcg.sh` 改用直写文件的 `camera_dump`（与 `Device Mappings` 校平）、匿名管道 `run_timed_cmd`（`timeout -k 2` + `cat` `timeout -s KILL`）与 `/system/bin/service list` 交叉验证；② LKM 默认宏锁 `OG=80/OC4K=120`、LLD 18 绑定、严格 `unregister_probes() → wait_rcu() → restore_tables() → restore_adaptors()` + `__atomic_compare_exchange_n` + `copy_from_kernel_nofault()`；③ `rebuild_v39_tmfix.py` 加 4 库基线守卫与 `os.path.lexists()` | `--self-test` 90+ 项覆盖打包与恢复注入测试，`gpt-6.2-astra` `APPROVED`，异常超时与探针卸载竞态由源码审查确认，实机完成 `dcg.sh off (11 相机 / 3 normal) → on (23 相机 / 16 normal)` 常规关开回环及 `OG4:3(m18 80fps fl=3756) + 4K+OC(m7 120fps fl=2864)`、`20/20 SHA256SUMS OK`（v3.9） |
| 开启 `v3.6–v3.9` 后 vivo 原厂相机切到 `4K 60fps` 瞬间 `camerahalserver` `SIGABRT` | 单 `.so` 重启 A/B 热替换证实元凶为 `libmtkcam_hal_core_featurepolicy.so`：`0x10b9c4` 宽泛判定 `w23 >= 3840 && w24 <= 2304` 劫持原厂 `ID 0 (3840×2160@60)` 进 `mode 7`，与原厂 `scen: 6` 冲突致 `SIGABRT`（另发现 RX `PT_LOAD` 止于 `0x10ba40` 与 `mcpro24fps` SMVR `3840×2160` 传空 `w26=0`） | `featurepolicy` (`23b874c4...`) `0x10b9d4 → 0x10ba40..0x10ba5c` 先判 `cbnz w25, mode7`，仅将非 SMVR `w23==3840 && w26<=60` 回退原厂 `w0`，并扩展 PHDR `0xd0/0xd8` 至 `0xcda5c`（排他末尾 `0x10ba5c < 0x10c000`）；详见 **问题 6** | vivo 原相机 `4K 60fps` 无崩溃切入 `scen: 6 (600/600 fps, fl: 6032)`，实录 `3840×2160` `avc1` `121 帧 / 2.016s = 60.02 fps`（`23.62 MB`），`HAL_PID=32189` 零重启（v3.9） |
| `mcpro24fps` 默认自动预览下 `4096×2304@120fps` 启动报错「传感器不可用」 | `HAL SMVR/0` 已配置成功，但 `size_on_preview=0 (Auto)` 在本机上选用 `d000a` 中的 `2240×1260 (16:9)` 预览；AOSP `SurfaceUtils.checkConstrainedHighSpeedSurfaces` 因该尺寸不在 `0x00010023` 表内抛 `IllegalArgumentException` 拦截 | `libmtkcam_metastore.so` (`0e8b8ccb...`) 在 `0x1995b0` 新建含 `(2240, 1260)` 的解耦表并仅重指 `0x1993c0`（`0x00010023`），保持 `0x19944c`（`0x800f0001`）指回 `0x1994f0` 不变；详见 **问题 7** | 保留 `size_on_preview=0` 启动即显 `120fps, 4096x2304, 150Mbps;`、`scen: 7 (1200/1198 fps)`，实录 `815 MB`（`2605 帧 / 21.818s`、平均吞吐 `119.40 fps`）`.mov` 零崩溃（v3.9） |
| 全四摄两级超频、带宽试验与自造裁剪中的六类关键工程陷阱 | ① 热改 `adaptor_ctx->max_fps` 或 `w/h` 会触发 HAL 校验异常，且部分 `30fps` 档不刷新 HAL 声明帧率易无输出；② `force_sensormode -1` 会引发选模故障；③ IMX989 `pclk>4.295 GHz` 触发 `u32` 溢出且 C-PHY `OP=540` 现 `0` 标记跳帧 Bayer 统计异常；④ IMX758 `m9` 设软件底线 `VBLANK>=136` 并联合 `0x3093/0x3479` + `m5` 选定 TX + `OP>=320` 破墙，`m12 LLP` 缩至 `7800/8400` 现 `0` 标记跳帧全零黑帧；⑤ 三星分支 `g_new_pclk_hw` 漏更新会混杂 FLL；⑥ 独立 NDK CLI 实测需注意 Binder 线程池、UID 与 `raw+yuv` | ① 改几何或需刷新预算时设 `EXP_KEEP_HAL_FPS=0` 并重启 HAL（核对新旧 PID）；② `resetprop --delete` 清属性；③ 内核用 `u64` 算 VTS 且必审像素统计；④ 消融对照联合配置 `0x3093/0x3479` + `m5` 选定 TX 值；⑤ 修复三星 `g_new_pclk_hw` 后复测；详见 **问题 8** | 四摄均进行了 VTS、IVT 和 OP 试验，记录了各模式已测工作点及失败配置（IMX989 `8K 43.993fps (0 标记跳帧)` / `OP=530` 纯净；IMX758 `50MP 19.001fps (0 标记跳帧)` / 自造 `8K 30.002fps` 中位；IMX663 `IVT=500` & `4K 48fps` 中位；S5KGD2 `m9 OP=325`），`v3.9` 零改动（2026-12-07） |

---

## 问题 6：vivo 原厂相机 `4K 60fps` 切模瞬间 `camerahalserver` `SIGABRT` 闪退（已彻底闭环 · `v3.9`）

- **状态**：`RESOLVED (v3.9)`（单 `.so` A/B 热替换定界 + `libmtkcam_hal_core_featurepolicy.so` 确定性重编 + ELF RX `PT_LOAD` 边界扩展 + 实机录制 `3840×2160@60fps` `.mp4` 验收通过）。
- **现象**：模块 `STATE=on` 时，vivo 原厂相机（`com.android.camera`）拍照、`SAT 4K30 (ID 10)` 与 `1080p60 (scen: 6)` 全正常，一旦切换 **`4K 60fps`** 即刻触发 `camerahalserver` `Fatal signal 6 (SIGABRT)` 闪退；`dcg.sh off` 退回原厂后 `4K 60fps` 恢复 `scen: 6 (600/600 fps, fl: 6032)`。
- **定位与解决（完整思维链见 [00 · 思维链 21](../01_通用移植教程/00_逆向思维链与跨机型排障方法论.md)）**：
  1. 在 `STATE=on` 下仅临时 `mount --bind` 将 `libmtkcam_hal_core_featurepolicy.so` 回退为 `v3.5` 版并重启相机 HAL 服务使其重新映射，原厂 `4K 60fps` 瞬间恢复 `scen: 6` 零崩溃，锁定回归源自 `v3.6` 起植入的洞 `0x10b840..0x10ba44`。
  2. 原厂 `4K 60fps` 关闭 SAT `ID 10` 后打开物理 `ID 0 (3840×2160, fps=60)`，误落入 `0x10b9c4..0x10b9d8` 的宽泛判定 `w23 >= 3840 && w24 <= 2304` 并被强塞 `sensorMode = 7`（`4K+OC 120fps`）致管线冲突崩溃。
  3. 同步审计排除两项陷阱：① **`mcpro24fps` `3840×2160@120` SMVR 会传空 `sessionParams (w26=0)`**，故洞内 `0x10ba40..0x10ba5c` 必须先 `cbnz w25, mode7` 放行 SMVR，再将非 SMVR `w23 == 3840 && w26 <= 60` 放回原厂 `w0`；② **RX `PT_LOAD`（`0x3e000 + 0xcda40`）恰止于 `0x10ba40`**，同步扩展 PHDR `0xd0/0xd8` 至 `0xcda5c`（排他末尾 `0x3e000 + 0xcda5c = 0x10ba5c < 0x10c000`）。
- **实机验收**：新版 `featurepolicy`（SHA-256 `23b874c4...`）上机后，vivo 原相机切换 **`分辨率4K帧率60 fps`** 稳锁 `scen: 6`，实录 `.mp4`（`23,620,004 B`, `3840×2160`, `121 帧 / 2.016s = 60.02 fps`），`HAL_PID=32189` 零重启。

---

## 问题 7：`mcpro24fps` 在 `4096×2304@120fps`（默认 `Auto` 预览）报错「传感器不可用」（已彻底闭环 · `v3.9`）

- **状态**：`RESOLVED (v3.9)`（`logcat` Framework 拦截定位 + `libmtkcam_metastore.so` 解耦注入 `(2240, 1260)` 至 `0x00010023` + 实机实录 `815 MB` 120fps `.mov` 验收通过）。
- **现象**：同机 `MotionCam Pro` `Device 16` 已能跑 `4096×2304@120`，早期手动 `1080p` 预览的 `mcpro24fps` 亦曾成功；但在用户当前配置（`camera=0, width_0=4096, height_0=2304, nifps_0=120, size_on_preview=0 Auto`）下启动直接报错「相机传感器不可用，请选择正确的选项并点击重启」。
- **定位与解决（完整思维链见 [00 · 思维链 22](../01_通用移植教程/00_逆向思维链与跨机型排障方法论.md)）**：
  1. `logcat` 证明 MTK HAL `SMVR/0` 已成功配置 `0 4096×2304 (AFBC_NV12)` + `0x1 2240×1260 (NV21)`，真正拦截的是 Android `SurfaceUtils.checkConstrainedHighSpeedSurfaces(SurfaceUtils.java:278)`：`Surface size 2240x1260 is not part of the high speed supported size list [1280x720, 3840x2160, 4096x2160, 4096x2304, 1920x1080]`。
  2. `size_on_preview=0` 在本机复现时促使 App 选中了 `d000a` 内的 `2240×1260 (16:9)` 作为预览 Surface，而 AOSP 要求高速会话中**所有 Surface（含预览）**必须列在 `0x00010023`（`metastore @ 0x199274` 对 `d000b <= 4096×2304` 本已压至 `8333333 ns`）。
  3. **`libmtkcam_metastore.so`**（SHA-256 `0e8b8ccb...`）在空闲洞 `0x1995b0` 写入独立表 `[(2240, 1260), (3840, 2160), (4096, 2160), (4096, 2304), (0, 0)]` 并**仅**将 `0x1993c0`（`0x00010023` 循环）重指向 `0x1995b0`，保持 `0x19944c`（`0x800f0001`）指回 `0x1994f0`。
- **实机验收**：保留原 `settings.xml` 冷启直接显示 `120fps, 4096x2304, 150Mbps;`、`scen: 7 (1200/1198 fps, fl: 2876)`，实录 `V261206-023544-120fps-auto_exp-tmc_mslog3_0.mov`（`815,013,591 B`, `4096×2304` `hvc1`, **`2605 帧 / 21.818s`、平均吞吐 `119.40 fps`**）。

---

## 问题 8：全四摄两级超频、C-PHY/D-PHY 带宽试验与自造裁剪中的六类关键工程陷阱（已定位并记录 · `2026-12-07`）

- **状态**：`RESOLVED / CHARACTERIZED (2026-12-07)`（全部结论均由独立可逆实验模块 [x90_multi_oc_exp.c](../04_内核驱动源码/oc_work/x90_multi_oc_exp.c) + 原生 NDK CLI [cam2_oc_bench.cpp](../04_内核驱动源码/oc_work/cam2_oc_bench.cpp) 真机实测闭环；度量口径：`HW_FPS`=已交付主图时间戳平均帧率，`1000/DT_P50`=中位节拍，“标记跳帧”=`DROPS_GT150PCT` 即超过实测中位间隔 `1.5×` 次数，详见 [00 · 思维链 23 & 24](../01_通用移植教程/00_逆向思维链与跨机型排障方法论.md)）。
- **六项核心坑点与对策**：
  1. **MTK HAL 运行期热改几何/帧率校验冲突与刷新流程**：热改 `adaptor_ctx->max_fps` 或 `w/h` 会引发 HAL 异常重启，反之部分 `30fps` 档（如 IMX989 `m0/m9/m17`）在保持 `EXP_KEEP_HAL_FPS=1` 大幅提频时易首帧无输出（推测与 Camsys 预算重配有关；但并非所有高帧率均必须重启 HAL，反例 `W6B_5` `IMX663 4K 48fps` 即在默认 `EXP_KEEP_HAL_FPS=1` 免重启通过）。单变量测 `IVT`/`OP` 固定跑原厂低帧率，而改几何或需刷新预算时设 `EXP_KEEP_HAL_FPS=0`（源码中 `+0x08` 无条件写入、`+0x1c` 随该宏开关、几何/`mipi`/`pclk` 按各自条件同步）+ `killall camerahalserver` 并核对新旧 PID 重建。
  2. **`vendor.debug.cameng.force_sensormode -1` 属性陷阱**：实测将其写为 `-1` 会导致后续选模异常失败，清除方式应为 `resetprop --delete vendor.debug.cameng.force_sensormode`。
  3. **IMX989 `u32 pclk` 整数回绕、有效 `IVT=511` 平台、`0x0303=1` 像素异常与 RAW10/RAW14 C-PHY 边界差异**：LKM 按 `26 MHz` 基准（原厂 `static_ctx` 声明 `24 MHz`）计算，`IVT>=331` 时 `pclk > UINT32_MAX (4.295 GHz)` 独立实验以 `u64` 计算硬件 VTS，并钳位 `u32` 描述符。量产时的成对缩放修复见 [问题 9](#v40-m20-drift)；在 `mode 20`（DCG16 14-bit）上 `0x0303=2` 下时序平台与有效 `IVT=511 (6,643 MHz)` 上限一致（`LLP=41,600, OP=425` 达 `50.922 / 49.251 fps`，原厂 `LLP=42,400, OP=329` 达 `49.960 / 49.127 fps`；`0x0305=3` 证 `6,639M` 通过 / `7,280M` 未完成），而 `0x0303=1` 在 `4,368M` 即现像素异常（`edge_h=1.07M`）；`m20 LLP=40,800` 抽样全零、`40,000` 仅 `0.62%` 非零（均 `BLANK_OR_FLAT`）、`36,000` `98.66%` 非零但 `FAIL`；C-PHY 在 10-bit `m0` 上 `OP=530` 纯净 / `540` Bayer 异常，而在 **14-bit `m20 (DT=0x2d)`** 上 `OP=520` 纯净、`OP=530` 即报 `NOISE_OR_PATTERN`（`edge_h=1.82M`, `FAIL`）、`OP=540` `TIMEOUT`。
  4. **IMX989 `mode 9` 隐藏分频红利**：`ID 11` 原厂 `mode 9` 标称 `15 fps`；零 VCO 提频改为 **`0x0303: 4→2`**（`0x0303=3` 为一次未成功配置）+ `OP=460` + 重启 HAL 达 **`29.991 fps` 中位**（均速 `26.659 fps`, 2 标记跳帧, `1280×960` YUV 预览边缘 `78.3/82.4`、主 RAW 中间帧 `1.019/5.596`）。
  5. **IMX758 `VBLANK>=136` 软件底线、`m9` 消融对照破墙与 `m12 LLP` 全零黑帧**：`m9 @ 19fps/IVT=407` 消融对照中，省略 `0x3093/0x3479`（`W6_03`）或关闭 `FAST_DPHY` 且 `OP` 降至 `288`（`W6_04`）均未完成压测汇总，两者联合配置（`W5B_14`）即破 `1001M`（实现 50MP `19.001fps` `0` 标记跳帧 & `20.003fps` 中位、自造 `8K 30.002fps` 中位 / 均速 `19.774fps` / 13 标记跳帧，`32fps` 明确 `TIMEOUT`）；`m12` 在 `OP=288/div1+FAST_DPHY` 下 `IVT=510` 通过 / `525` 未完成，D-PHY `OP=360/div1`（`3120 Mbps/lane`）通过 / `385` 未完成；`m12 LLP=7800/8400` 虽 `0` 标记跳帧但输出全零黑帧（`BLANK_OR_FLAT`, `FAIL`）；裸切 C-PHY 尝试未成功。
  6. **变量控制失误翻案（IMX663 选模与 S5KGD2 `g_new_pclk_hw`）与 NDK CLI 实践**：① 早期 `IMX663` 中 `W3B_6–8` 曾以约 `30.005 fps` 通过但 `W3C_7–9` 并发提帧报 `LAYOUT_ERROR`/未完成而险被误判，单变量 `-ForceSensorMode 5 @ 30fps` 复测证实现实 `IVT` 在 `284/295/320/360/400/450/500 (1300M, +81.2%)` 7 个离散点均通过并另以 `IVT=340` 解锁 `4K 48fps`；② 修复三星分支 `g_new_pclk_hw` 漏更新后复测确认 `m9 IVT=165` 仍未完成、`OP=325` 通过 / `360` 未完成；③ 本机 NDK CLI 压测采用 `ABinderProcess_startThreadPool()` + `su 1000` + `raw+yuv` 避开挂死与限频。

<a name="v40-m20-drift"></a>

## 问题 9：IMX989 m20 的 u32 pclk 钳位使 30 fps 漂移至 46.46 fps（已解决 · `v4.0`）

- **根因**　`IVT=511` 时真实 `pclk_hw=6,643 MHz`。仅钳位描述符 `pclk` 使 `set_max_framerate_by_scenario` 的比值失真，手动快门产生 `1.55×` 偏差。
- **修复**　经 `imgsensor.ko` 反汇编确认运行时帧率及快门路径未将描述符行长回写 `0x0342/0x0343`，成对减半至 `desc.pclk=3,321,500,000U`、`desc.linelength=21,200U`，硬件仍用 `IVT=511, LLP=42,400, FLL=3,136`。行周期为 `6,382.658437 ns/line`。
- **验收**　`24.0004 / 30.0143 fps` 均 0 丢帧、`PASS`，50 fps 档 `49.960 fps`（`DT_P50=20.016 ms`），RAW+YUV 与 Video YUV 均 `PASS`。手动快门全部 `65,536` 个行计数准确率 `100%`。

<a name="v40-video-route-guards"></a>

## 问题 10：featurepolicy 对 ID 2/3 视频请求的路由条件过宽（已解决 · `v4.0`）

- **修复**　长焦 `ID 2` 仅在非 SMVR 的精确 `7680×4320`、`1–24 fps` 请求选硬件裁剪 `m13`。`ID 2/3` 的 4K48 分支仅匹配非 SMVR 的精确 `3840×2160`、`31–48 fps` 请求，4K30 沿原厂选模路径。长焦 `ID 12` 50MP RAW 使用独立 `m9`。
- **验收**　`ID 2` 长焦 8K `24.0042 fps`。4K48 实测 `ID 2/3` 为 `48.0171 / 48.0011 fps`，4K30 守卫为 `30.0096 / 30.0050 fps`，以上均 0 丢帧、`PASS`。`ID 12` 50MP RAW `19.00 fps`、`PASS`。

<a name="v40-metastore-duration"></a>

## 问题 11：metastore 时长拉长、1 ns 向上取整与伴随 YUV 限速（已解决 · `v4.0`）

- **根因**　早期修补导致 `103` 项最小帧时长被拉长。时长向上舍入 1 ns 会使 HAL 对 24/44/60 fps 的整数除法结果降为 `23/43/59 fps`。`ID 20/21/22` 的 RAW+YUV 会话还被伴随 YUV 流限制为 `60/60/80 fps`。
- **修复**　生成 `0xd000b` 时长时使用整数下取整，并仅在 `existing > target || existing == 0` 时覆盖。复核 `0/4774` 项被拉长。`ID 20/21/22` 改用 `ALL (RAW|VIDEO)`，同时更新 RAW 与伴随取景格式。
- **验收**　修正后实测长焦 8K、主摄 8K、主摄 2× ISZ 依次为 `24.004 / 43.993 / 60.00 fps`，`ID 22/21/20` 依次为 `90.017 / 90.185 / 119.908 fps`。其中前置 RAW `ID 21` 为全黑房间采集，`mean=64.15`。

## 问题 12：adaptor_ctx 派生缓存、无缝切换与三代 LKM 热切换（已解决 · `v4.0`）

- **修复**　补齐 `line_time_in_ns`、`line_time_in_ns_readout`、`fine_intg_line` 与 `csi_param` 全 7 个字的刷新及恢复；14 个改动模式均清理并恢复 `seamless_switch_group/table/len`。`dcg.sh` 和 `hot-install.sh` 识别 `x90_dcg_helper`、`x90_dcg_helper1`、`x90_dcg_helper_v4` 三代内部模块名。
- **验收**　实机 `dcg.sh off → on` 回环中卸载干净，`off` 后 `DRIVERS=none`。原厂 `VivoCamera 13.0.51.35` 热启动 `680 ms`，0 崩溃、0 错误；`ID 0` 4K60 守卫 0 丢帧、`PASS`。


## v3.9 与独立超频实验的硬件及管线边界

- **非 SMVR RAW16**：天花板为 **120 fps**（MTK 3A/AE HAL 硬封顶 `1200`；`4K+ 120fps` 实测硬件/ISP 达 `119.3 / 119.06 fps`，App 凉机+关 3DNR 达 `92.11 fps`；`v3.9` 完整保留全部 **17 路**满血 RAW 通道）。
- **ISP 视频流（`PRIV/YUV/P010` + HEVC `300 Mbps` / `4.6M blocks/s` + 按焦段自动切模 + DCG16 16-bit LBIT 双模压扩/LSC 旁路 + 全局 Log HLR / 高光零闪烁 / 陡峭 Log 曲线防黑屏）**：**`ID 0` 单镜头自动覆盖 `4096×2304@120fps`（含默认 `Auto` `2240×1260` 预览，实录平均吞吐 `119.40 fps`；`v3.5` 同分辨率逐帧间隔曾验实 0 丢帧）**、`3840×2160@120fps`、`8K@30fps`、`片门全开 4096×3072@60fps`、`1080p@120fps`；`ID 3` 自动 `4K30/1080p60`；`ID 1` 自动 `4:3 30fps/3.2K60`；独立 **`ID 9` DCG16 14-bit 视频**（16-bit LBIT + `LSC` 旁路 + 双模压扩 `k=2.0/8.0` + `AAO pregain1>>4` + 全局 `HLR` & `TNC_TGGM_END_VAR` 防闪 & `GgmMgr` 陡峭曲线防黑屏）及 `1.4×/2×/4× ISZ` 全部满帧通过。
- **原厂相机共存**：`v3.9` 在 23 路全开状态下与已测 vivo 原厂相机 APK（`SAT 0.6×–40×` / **`4K 60fps`** / 拍照 / 录像 / 前置）100% 零改动 APK 热共存，与 MotionCam Pro / `mcpro24fps` 无缝互切。
- **全四摄两级超频、带宽试验、DCG16 片门全开 50–51fps 与自造裁剪记录（2026-12-07 独立实验 LKM）**：四摄均进行了 VTS、IVT 和 OP 试验，记录了各模式已测工作点及失败配置：**IMX989** **`ID 9 (m20)` DCG16 14-bit 片门全开有效 `IVT` 平台达 `511 (6,643 MHz)`，Wave 7E 实测 `50.922 fps` 中位 / `49.251 fps` 均速（原厂 `LLP/OP` 加 `FLL=3,136` 亦达 `49.960 / 49.127 fps`），Wave 7D 6 帧全分辨率 14-bit `.raw` 验真真 DCG16（`zeros=0`, 5 帧峰值 `15408 DN`, `hi_mod16=99.6%–100.0%`），`FLL=3136/3120`、`LLP=41600/40800`、RAW14 `OP=520/530/540`**；`m0 IVT` `331/332` / `m0` 10-bit C-PHY `OP=530` 纯净（计算 `3.150 Gpix/s`, +45.2%）、`OP=520` 在 `8K 44fps` 下 `0` 标记跳帧、`OP=540` 现 Bayer 异常 / `8K 43.993fps (0 标记跳帧)` / `OG 90/96fps (中位 95.94fps, 100fps 超时)` / `50MP 硬件重排 29.991fps` 中位 / `2×ISZ 59.999fps` 中位 / `5.7K 50fps` 中位 & `55fps` 档最快 `54.969fps`（中位 `27.484fps`）；**IMX758** `m12 IVT` `510/525` / `m12` D-PHY `OP=360/385`（`3120 Mbps/lane`）/ `m12 LLP=7800/8400` 报全零黑帧 / 联合破墙 `50MP 19.001fps (0 标记跳帧)` & `20.003fps` 中位 / 自造 `8K YUV 30.002fps` 中位（均速 `19.774fps`, 13 标记跳帧, `32fps` 超时无帧）/ `4×ISZ 45fps (0 标记跳帧)` / 裸切 C-PHY 未成功；**IMX663** 纯 VTS `1080p 90/120fps (Wave 4 119.908fps, 0 标记跳帧)` & `4K 40fps`，`m5 IVT` 7 离散点至 `500 (1300M)` 并解锁 `4K 48fps` 中位（`55/60fps` 未完成），`m6 OP` `160/180`；**S5KGD2** 纯 VTS `3.2K 80/90fps` 时序（RAW `NOISE_OR_PATTERN` 未隔离，Wave 4 `88.682fps`、`94fps` 钳位 `11.088ms`），`m9 OP` `325/360`、修复 FLL 后 `m9 IVT=165` 仍未完成。
