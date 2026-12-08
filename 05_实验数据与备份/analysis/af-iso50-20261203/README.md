# X90 Pro，24mm 主摄在 ISO 50 的相位对焦

2026-12-03，MotionCam Pro、4096×3072、ISO 50、1/50 秒。同一机位先点左侧近物，再点后方机箱，再点近物。屏幕坐标分别是 (770,579)、(1320,699)、(770,579)。每次通过模块脚本完整切换后重新设置曝光。开档状态使用 v2.4。

| 顺序 | 近物 | 后方机箱 | 再回近物 |
|---|---|---|---|
| 首次开启 | 未锁焦 f8870 | 未锁焦 f8974 | 未锁焦 f9068 |
| 关闭 | 锁焦 f2427 | 锁焦 f2616 | 锁焦 f2802 |
| 重新开启 | 未锁焦 f6571 | 未锁焦 f6742 | 未锁焦 f6907 |
| 临时配套候选（DT 0x32，RAW14 remap） | 未锁焦 f4706 | 未锁焦 f4877 | 未锁焦 f5050 |

表中“锁焦”和“未锁焦”分别对应 Camera2 的 `FOCUSED_LOCKED` 和 `NOT_FOCUSED_LOCKED`。首轮请求包含点按区域、START 和 ACTIVE_SCAN。关档三次均在开始扫描约 0.97 秒后报告锁焦，首次开档三次约 3 秒后报告未锁焦。相机返回的状态与最终目标的光学清晰度须分别验收。截图记录的是预览。

### MotionCam 屏幕右下角 FOCUS 实际读数

| ISO 50、1/50 秒 | 第一次点近 | 点远 | 第二次点近 |
|---|---:|---:|---:|
| v2.4 开 | [0.73 m](on-near1.png) | [0.73 m](on-far.png) | [0.73 m](on-near2.png) |
| 关 | [0.77 m](off-near1.png) | [0.77 m](off-far.png) | [0.75 m](off-near2.png) |
| v2.4 再开 | [0.74 m](reon-near1.png) | [0.74 m](reon-far.png) | [0.74 m](reon-near2.png) |
| 配套候选 | [0.73 m](paired32-near1.png) | [0.73 m](paired32-far.png) | [0.73 m](paired32-near2.png) |

关档时三张截图的最终值接近，但过程能看到扫焦。点远的 [Camera2 返回值](off-near2.camera.txt) 在 f2594、f2597、f2601 分别为 1.5608988、0.76404476、1.2952809 屈光度，换算约 0.64、1.31、0.77 米，f2616 锁焦。首次开档 [点按日志](on-taps.camera.txt) 的三次扫描 f8780–8870、f8883–8974、f8978–9068 内均无新的 focusDistance 结果变化记录。更早的 f3022–3244 不属于这三次点按。屏幕读数和扫描结果能确认故障复现，仍需独立区分算法输出、镜头驱动指令和实际镜片位移。

开档失败扫描已能读到 `vivo.camera.pdaf.phaseDiff` 和 `confidence`。例如 f11943 的相位差为 16002，f11944 变为 −11999、置信度 24。关档 f2393 的相位差为 77、置信度 49。数值均为厂商原始上报单位，监视器仅输出变化项，统计行数不能当作帧数。数据格式、解包及算法仍需分层验证。

[首次开档点按](on-taps.camera.txt) · [开档相位样本](on-vendor.camera.txt) · [关档点按](off-near2.camera.txt) · [再次开档近](reon-near1.camera.txt) · [远](reon-far.camera.txt) · [再近](reon-near2.camera.txt)

## 配套候选及恢复

保留 v2.4 DCG 主图配置，preview/capture 中传感器 0x3087、PDAF 描述 DT 同步改为 0x32，接收 remap 从 1 改为 3。设备内核在启动后 4199.285079 秒报告 `vc[1] dt 0x32 remap to 3`，4199.320889 秒报告 pad 9 路由到 cam 37；这两条由现场命令读取。MotionCam 仍显示约 29 fps。ISO 50、1/50 秒三点均锁焦失败。配套修改能开流，单靠这项不能修复低 ISO 的 AF。

候选 SHA-256 为 `e3b09e8af71ad283b3160b9c243abb7c52c5cdab8c8895adccbbd603e565c470`。通过临时 bind mount 加载后解除挂载，用完整 off/on 流程重新装载正式 v2.4，安装文件 SHA-256 为 `a13577c535ba238177ebdd1f3989809dbeb9bd1942aff3fabc2b64002dada270`。恢复后核对 MotionCam 显示 24mm、ISO 50、1/50 秒。设备随后报告 SKIN 50.1°C、热状态 2，已退出预览降温。

下一步在同场景对齐 PDO 生产端的 width/height/stride 与 AF Assist 消费端的 bits/isPack/stride/pdOrder。当前默认日志未取得这些配置的实值。原厂相位标签的单位、相位算法内部编码以及各支路的 OBC 单位均未确认。

[候选近](paired32-near1.camera.txt) · [候选远](paired32-far.camera.txt) · [候选再近](paired32-near2.camera.txt) · [正式版马达上报](reon-dac.camera.txt) · [厂商 PDAFTest 数据](reon-extra.camera.txt)

正式版开档结束后从设备读取了 [dpd_init_param.bin 副本](dpd-init-on.bin)。设备端和本地 SHA-256 均为 `b827f9b42b9085e4f48cb04dd6e7ad3e82a94063c49469acb9b17e39030bc422`，共 9560 字节，23 字节非零。其与本次帧对应的字段定义仍待核对；不能根据非零字节的位置推定解包移位量。

关档和再次开档取得的 [关档副本](dpd-init-off.bin) 与 [再次开档副本](dpd-init-reon.bin) 大小和 SHA-256 均与首次相同。三次读取的设备文件修改时间均为 `1796302160`。关档时也没有取得该文件属于当前相机会话的证据。这次比较只能确认重复读到了旧文件，两档实际送入算法的配置仍待测量。
