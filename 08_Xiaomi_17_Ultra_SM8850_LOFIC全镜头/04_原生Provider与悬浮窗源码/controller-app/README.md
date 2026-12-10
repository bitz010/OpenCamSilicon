# X17-Control 苹果圆角悬浮窗 App 源码

配套 `com.x17uleica.control` 悬浮窗与本地 Socket 桥接控制器源码（不含私有签名密钥）。

- **苹果比例连续圆角**：展开 `198×224dp`（`26dp` 圆角 + `1dp` 描边 + `setClipToOutline(true)`），折叠 `104×32dp` 胶囊（`16dp` 圆角）。
- **固定零滚动无裁切**：禁滚动条、`overflow: hidden`，HDR / 纯线性、曝光模式、DCG / LOFIC 滑块一屏完整呈现。
- **保留全部 34 个 Xposed Hook 类**：`build_apk.py` 仅替换 `com.x17uleica.control.*` 并通过 `d8` 重建单 DEX。
