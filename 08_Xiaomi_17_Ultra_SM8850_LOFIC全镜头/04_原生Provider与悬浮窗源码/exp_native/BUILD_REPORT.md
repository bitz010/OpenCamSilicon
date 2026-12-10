# Sol-1 离线构建报告 · 2026-12-09

## 产物与校验

| 相对工作区的产物路径 | SHA-256 | CamX CRC64 |
|---|---|---|
| `staging/modes/semco-wide-i/wide_i_m31_8k_dag_24fps.bin` | `13e485c09fa593de2062e71afc0ef95d55c3ba86bb95b63906c50844c3c804c8` | `8BEAAC65291BB6F8` |
| `staging/modes/semco-wide-i/wide_i_m31_8k_dag_30fps.bin` | `ee83c6db9db43e5e028a02a76e0828abe7b9dfbbdbe117ceea8ee18e472dde0d` | `AF73EA1FC42E4624` |
| `staging/exp/provider_exp.so` | `0a649386c73c8abed8942d376e186c011fbd12e9cc0c772bd3e90b5b54a5f6a8` | — |
| `staging/exp/linear16_multi.spv` | `39bba4d2de5e9db91ea8819d3fba3977fb044508cb8cb39d83050140971e2c30` | — |
| `staging/exp/parameters_14_10.bin` | `9fd94212de96bd778df7c0a6277b6e0517db1059cfa60062f8852357cb56e5bb` | — |
| `staging/exp/parameters_14_12.bin` | `f8ff9e6da5a8f7b4f839619ebe00280054456d6e87489cd9be2d2a1823c65d17` | — |
| `staging/exp/parameters_14_14.bin` | `b9efa6e252ec943722b4049414fb406949c182147fa8dbdea5cfbaa771fb6b6c` | — |

## 构建和主机验收

- `build_m31.py` 对同一个原厂镜像分别构建两档。按 M31 有序写表验证 929 个槽位并替换其中 369 个差异。24 fps 的描述 FLL 和实写 VTS 为 3282 / 3287，30 fps 为 2626 / 2630。两档写盘后均重新通过 `CamXv6Binary(..., strict_crc=True)`，尾 CRC64 与整文件 SHA-256 均与指定值一致。
- Provider 使用 NDK `29.0.14206865` 的 Windows Clang 21，沿用 `build-independent.py` 的 Android 35、C++17、`-O2 -ffp-contract=off`、静态 libc++、16 KiB 段对齐及链接选项。ELF 检查确认 AArch64、`libmicamera_aidl_provider.so` SONAME 和动态导出的 `CreateProvider` 入口。编译退出码为 0，保留了既有 C-linkage 入口返回 `std::shared_ptr<void>` 的 Clang 警告。
- `linear16_multi.spv` 由 WSL Ubuntu 24.04 的 `glslangValidator -V --target-env vulkan1.3 -S comp` 构建，并通过同目标的 `spirv-val`。主机 Vulkan 使用 lavapipe 1.3 fixture，生产 Provider 保留既有 Vulkan 1.4 要求。
- `test_exp.cpp` 对三个 v84 ELF 的离线映射运行真实租约实现，验证完整 PHDR、R/RX 摘要、篡改拒绝、已有激活拒绝、两个持有者的释放顺序、默认浮点字和 Q8 限幅。对三个融合档位验证全部码值和打包 lane、`make_linear16_push` 的位宽和码阶、输出黑电平 1024、高位宽黑电平上限，以及紧排和带 padding 的 CPU/Vulkan RAW16 逐像素一致。测试的实际 padding 跨越位宽推断阈值，并验证了截短末行会被拒绝。
- `build_parameters.py` 保留 112 B 的 14+10 原件。RAW12 和 RAW14 的黑电平分别乘 4 和 16，scale 分别除以 4 和 16。四相各 1024 个 RAW10 码值与相应的 `DN×4`、`DN×16` 在 FP32 辐射度上误差为零。高位宽新增的顶端码仍参与实际满量程与 RAW16 码阶计算。

## Provider 行为

- v84 双增益租约使用 `+0xC040` 的原子激活标志及 `+0xC048` 的原子浮点字对。Acquire 写入 `0x3f80000041800000`，Update 把 DCG 限幅至 `[1,16]`，LOFIC 限幅至 `[1,4]`，末个持有者释放时清除标志。
- `parameters.bin` 的副流 stride 为 5120、6144、7168 时，分别配置 RAW10/37、RAW12/38、RAW14/324。位宽通过 128 B push constant 显式传递。实际锁帧步长用于 Vulkan 索引与输入缓冲按需扩容，复制到末行有效载荷结束。`linear16.spv` 兼容回退适用于 14+10，另外两档要求 `linear16_multi.spv`。
- 默认帧率档为 30。读取内容为 `60` 的 `exp-fps` 时，最小帧时长为 16,666,667 ns，AE 范围增加 `[30,60]`、`[60,60]`，会话及请求翻译允许 60 fps。
- `fuse` 用单调时钟和线程 CPU 时钟采样，通过同目录临时文件加 rename 原子发布 `telemetry/performance.applied`。包含 `performance-test.sh status` 校验的 boot ID 和 PID，以及五项耗时和 `performance.provider_build=v85-exp-linear16-multi`。耗时覆盖融合函数，记录发生在测量结束后。RAW16 输出使用当前独立 Provider 的 CPU 拷贝路径。

验收范围为主机构建与主机测试。CamX 装载重定位 symbol 表、设备上的高位宽双流协商、持续 60 fps 和遥测目录的 SELinux 写权限均待实机验证。所有写入均在指定的三个目录中，手机未连接或更改。
