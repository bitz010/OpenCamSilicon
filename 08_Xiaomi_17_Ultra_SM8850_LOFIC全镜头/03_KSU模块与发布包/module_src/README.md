# X17U CamUnlock v1.0

适用于 Xiaomi 17 Ultra（`nezha` / SM8850 / HyperOS OS4）的 KernelSU / APatch / Magisk 模块（内部保留 `id=x17_camera9_os4` 以支持无损覆盖升级）。开机默认档位为 `exp-12-60`（14+12 @ 60fps + 全镜头硬件解锁 + 全 ISO HDR / DCG16 底噪匹配纯线性双曲线），可在 WebUI 或配套苹果圆角悬浮窗 App 中切档、切曲线或一键恢复原厂。安装阶段校验归档内容；启用档位前，运行时校验原厂基线和目标计划中的挂载文件。

六个 `exp-{10,12,14}-{30,60}` 档位使用 Vulkan 实验 Provider 和 Mode 5 传感器租约。60 fps 档开放 60 fps 请求并保留手动长曝光。所有 2 亿像素相关补丁已彻底撤除：原厂 `/odm/lib64/hw/camera.qcom.sm8850.so` 保持不动，长焦 `S5KHPE` M00（200MP）保持原厂 `REMOSAIC [4]`，确保原厂相机双 IFE 200MP 拍照 100% 原生无裁切。状态中的 `ready` 表示 Provider 映射及相机枚举已通过，`firstFrameVerified` 独立显示首帧验证状态。

`bundle.sha256` 供安装阶段校验。`upgrade-check.sh` 无参数时可在安装后复核保留文件。如果恢复未完成，`recovery-pending` 会保留。恢复日志列出拒绝处理的路径及二进制、属性和服务检查结果。

本包已在 Xiaomi 17 Ultra (`nezha`) 实机完成 14+12 / 14+10 60fps、HDR / 底噪匹配纯线性 16bit、全镜头高分辨率、原厂相机 200MP 兼容与日志防膨胀验收。
