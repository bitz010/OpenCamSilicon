# CMM-AL00 · 离线证据核查记录

## 1. 现象与基线（Phenomenon & Baseline）

原始清单的统计对象是平台名，而非镜头数量。`platform_device.json` 与 `iwc_platform_device.json` 有 14 个唯一模组；`C806CXWEX1` 只出现在表侧。以 `CMM_AL00_VA…VF` 为板图集合，处理器字段为 Kirin 9050。AL10 / AL10P 的 Pro 字样不转用。常规和产线两域分别按模组、原序号建立索引，名称只用来展示。

## 2. 锚点与推理（Anchors & Deduction）

可复查的证据链为 `settings.json:basicInfo` → `ConvertResolutionInfo2CisInfo@0xca73ec` → `cis_info+0x1c` → `cis_fill_set_aec_array_settings@0x80b9f0` → 描述表与 CCI 请求。主摄的 AP 曝光类型另写 `+0x114`。TCG 的三个增益组和单组积分地址可从表与共享探针对读，不能换算成三个物理转换节点。普通应用的模式映射与设备列表另由框架和服务约束。

## 3. 排除路径与踩坑记录（Ruled-Out Paths & Pitfalls）

- 同名 M01 有多条，XSL M17A 在两域标注帧率不同。ToF 的 settingIndex 在各分组内重置，因此矩阵用绝对序号。按名字去重会丢设置；把 TP 绑定到 MSJ 的同序号也会错位。
- 静态表中的某个短曝光地址不是逐帧执行证据。kind 10 是对照探针，不是补写给 kind 9 的第二组 CIT。PDAF 不计作第三曝光或 META。
- `NO_USE` 与白名单是不同层级。ANCO 过滤 ID 6 不代表所有调用方最后只剩 0 和 1。C806MUF 有库和设置，但六份目标板图均不支持把它归为已激活模组。

## 4. 硬件墙与驱动边界（Hardware Walls & Driver Limits）

`HcgLcgCombine_Loficbypass` 是注释，场景阈值走算法路径；尚无传感器开关的物理证据。`CalcIsoAdgainTable` 依赖单机 OTP、状态 P 和光圈，HAL 声明的下限不定义 1×。长焦 HEX 的注释 FPS 与 tLine 有可算偏差，两列均保留；ToF 传输尺寸不能当照片尺寸。表内倍率和码是约束及通用回放，不是器件保证值。

## 5. 最小验证闭环（Minimal Verification Loop）

离线复核：先核验源文件指纹及静态写序，再对照每行的路由键、描述表地址和缓冲区。分别切换中文、英文与表域，抽查之外再遍历所有弹窗；以相邻重叠条带核对长图接缝，独立进程复算 RGB 摘要。结果见 [验收清单](verification.json)。实机阶段另以同一帧的模组身份、应用元数据、曝光请求、总线回读和原始像素作为一组记录；缺项时保持离线结论，不升级状态。

## 6. Stage 2C / 2D 复核索引

- [报告](CMM-AL00_传感器模式与增益分析报告.md) 第 7–10 节：两份 HAP 的 ABC、权限与 TokenID、相机服务、ANCO 117 个键 / 71 组 / 282 对转换。第 11–13 节：AP 与 HISP 选模、场景阈值、AIRAW、红枫光谱、光圈与五个 EROFS 文件头。263 例是 ARM64 函数回放，不是相机实拍。
- 长图只归并同一模组连续、除角色和序号外设置相同且写序相同的成像项。长焦 TP 以名字、角色及出现顺序匹配，不能用 idx 硬对齐；M07B 之后偏移一行。31 对成像行各 304 写，但顺序比对均有差异，mirror/flip 由 1/0 变为 0/1；init 为 19,624 对 19,619 写，PQ 均为 0 写。TP 不借用 MSJ 的 HAL 声明。
- ToF 仅按传输时序聚合，不宣称写序相同。CXW 与 EX1 的 AW 组有 10 档写序不同。MUF 是平台候选，不能用它的 1280×3381 替换 CXW 的 640×3367。见验收清单的 `posterAudit` 源行映射。
