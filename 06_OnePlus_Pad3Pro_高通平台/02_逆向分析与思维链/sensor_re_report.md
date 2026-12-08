# OnePlus Pad 3 Pro camera sensor reverse engineering

Target PLK110 / SM8850P / canoe / iceland. The tables and offsets below describe the supplied stock build. No live device was used. [Pulled snapshot](../01_固件与传感器快照/pulled)

## Sensor identity

| Camera | sensorName | CMOS | Probe | ID mask | Wire address / 7-bit SID | Probe I²C address/data | Settings writes | MCLK request |
|---|---|---|---|---|---|---|---|---|
| 0, rear | icelandmain | SmartSens SC1320CS | `0x3107 → 0xC658` | `0x0000FFFF` | `0x6C / 0x36` | 16/16-bit (2/2) | 16/8-bit (2/1) | 19.2 MHz |
| 1, front | icelandfront | SmartSens SC820CS | `0x3107 → 0xD154` | `0xFFFFFFFF` | `0x20 / 0x10` | 16/16-bit (2/2) | 16/8-bit (2/1) | 19.2 MHz |

The probe IDs and addresses corroborate the commercial names in the OPD2404 camera driver, UniXNU-caihong `package/PadCamera.cpp`. The names written in the stock blobs are the hardware aliases shown above. Both power-up arrays request 19,200,000 Hz (clock step type 0) and a 1 ms delay. The request is distinct from the clock provider's applied rate.

## CamX container and integrity

All integers are little-endian. Strings are NUL-terminated.

| File offset | Layout | Stock value |
|---|---|---|
| `0x00` | char[28] | `QTI Chromatix Header` |
| `0x1C` | u32 byte length of body | Rear `0xC504`, front `0x951B` |
| `0x20` | u16/u16/u32 version | 6.0.0 |
| `0x28` | char[48] tool string | `Parameter Parser V6.0.6 (2508272233)` |
| `0x58` | char[64] tag | `com.qti.sensormodule.iceland{main,front}` |
| `0x98` | u64 flags | 5 |
| `0xA0` | directory offset and count, both u32 | `0xA8`, 4 |
| `0xA8` | directory, four `<III` records | type, absolute offset, byte length |
| body length | u64 CRC64 | Rear `0xAEB6BA4664DE7AFD`, front `0x8F899ED1DF6E2EA5` |

| Section | Type | Rear offset / size | Front offset / size |
|---|---:|---|---|
| Module headers | 0 | `0xD8 / 0xE0` | `0xD8 / 0x80` |
| Data | 1 | `0x5974 / 0x6B90` | `0x42E8 / 0x5233` |
| Modes | 2 | `0x593C / 0x38` | `0x42B0 / 0x38` |
| Symbols | 3 | `0x1B8 / 0x5784` | `0x158 / 0x4158` |

CRC64 starts at all ones and updates as `(crc >> 8) ^ table[(crc ^ byte) & 255]` over the body followed by the four little-endian bytes of the body length. The table uses a right-shifting recurrence with polynomial `0x42F0E1EBA9EA3693`. XOR the result with all ones. Both checksums reproduce. The CRC is the v6 container's integrity field. The four sections end at that trailer and the traced validation path has no cryptographic signature step.

Core HAL `CreateSensorModuleManagerObj` at `0xA7CB50` calls `LoadBinaryParameters` at `0x575CE0`, which calls `ReadHeader` at `0x576058` and then `ReadSections`. `ReadHeader` calls `ValidateCRC` at `0x57F124`. `ParserCRC64::Validate` subtracts eight at `0x57F170` and compares the stored value at `0x57F1BC`. `GetCRC` starts at `0x57F3A0` and references the table at `0xCD5B28`. The platform HAL has corresponding `ReadHeader` at `0xE7198C`, `ReadSections` at `0xE71E70` and `ParserCRC64::Validate` at `0xE7696C`. Locations are ELF virtual addresses. [Core HAL](../01_固件与传感器快照/pulled/hal/camera.qcom.core.so) · [Platform HAL](../01_固件与传感器快照/pulled/hal/camera.qcom.sm8850.so)

Module directory entries are 32 bytes. `SensorDriverData` (hash `0xA6256B090AD345A1`) is 788 bytes and starts at data-relative `0x0`. Its `slaveInfo` starts at relative `0x14` and the register-side `exposureControlInfo` at `0x98`. The resolution descriptor is referenced at `0x170` and holds an array of 460-byte `ResolutionInformation` records. `CameraModuleData` (hash `0xB79D191EB96D7E63`) is 3846 bytes at data-relative `0x334`. The generated `Load` entry points are at `0x5A04A8` and `0x59054C` in the core. Symbol table entries are `(data-relative offset, byte length, canonical symbol ID)`. Arrays reference symbols by index and count. A record length excludes the four-byte prefix. The register record is 60 bytes including the prefix and refers to a separate u32 array for its values.

## PHY and output clocks

The seven entries use four D-PHY data lanes. Both specify lane assignment `0x3210`, combo mode 0, no C-PHY/D-PHY combo override, and an absent CSI channel field that defaults to SHORT (0). Rear names its actuator, EEPROM, flash and PDAF configuration `icelandmain_actuator`, `icelandmain_eeprom`, `back_pmic_flash` and `icelandmain_pdaf`. Front names `icelandfront_eeprom`. The RAW10 CSI packet data type is `0x2B` and the stream bit width is 10. The HAL's `GetDataRate` (`0xA5E9B8`) multiplies the mode output pixel clock by the stream's bit width, then divides by four. Its optional global rate increase is an integer percentage. Base values are 1,324,800,000 bit/s/lane rear and 660,000,000 bit/s/lane front, equivalent to 662.4 and 330 MHz DDR clocks respectively. These are CamX link requests, and actual serializer rates need measurement. Stock timing clock is the effective VT clock derived from LLP, FLL and fps by `GetLineReadoutTime` (`0xA62234`).

Core `CreateCSIPHYConfig`, `0xA6BA84–0xA6BA90`, multiplies the field named `settleTimeNs` by 200,000,000 and sends it in the lane command as u64. `camera.ko:.text+0x18DD9C` recovers the programmed 16-bit override by dividing by that same constant. Rear is 30 on every mode. Front indices 1–2 are 40. Front index 0 uses automatic settle. On the D-PHY fallback the kernel computes `t_ns = 85 + floor(6,000,000,000 / data_rate_bps)`, then `p = t_ns × phytimer_clk_rate_hz`. Count is zero when `p < 11,000,000,000` and otherwise `uint16(floor(p / 1,000,000,000) − 10)`. At front index 0 and the base rate, `t_ns=94`. The selected timer rate is needed to give its programmed count.

## All sensor modes

| Camera | Index | Output | FPS | LLP | FLL | VT MHz | OP/output MHz | Lane count | Mbit/s/lane | CSI DT / bits | Settle count | Bin | Crop XYXY | PDAF |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|---|---|
| Rear | 0 | 4160×3120 | 30 | 1250 | 3200 | 120 | 529.92 | 4 | 1324.8 | 0x2B / 10 | 30 | 1×1 | 0,0,4223,3135 | key 0 |
| Rear | 1 | 2104×1560 | 30 | 1250 | 3200 | 120 | 529.92 | 4 | 1324.8 | 0x2B / 10 | 30 | 2×2 | 0,0,4223,3135 | — |
| Rear | 2 | 1920×1080 | 30 | 1250 | 3200 | 120 | 529.92 | 4 | 1324.8 | 0x2B / 10 | 30 | 2×2 | 0,480,4223,2655 | — |
| Rear | 3 | 4160×2336 | 30 | 1250 | 3200 | 120 | 529.92 | 4 | 1324.8 | 0x2B / 10 | 30 | 1×1 | 0,392,4223,2743 | key 1 |
| Front | 0 | 3264×2448 | 30 | 1760 | 2500 | 132 | 264 | 4 | 660 | 0x2B / 10 | Auto | 1×1 | 0,0,3271,2463 | — |
| Front | 1 | 1632×1224 | 30 | 1760 | 2500 | 132 | 264 | 4 | 660 | 0x2B / 10 | 40 | 2×2 | 0,0,3271,2463 | — |
| Front | 2 | 3264×1840 | 30 | 1760 | 2500 | 132 | 264 | 4 | 660 | 0x2B / 10 | 40 | 1×1 | 0,304,3271,2159 | — |

The crop figures are inclusive sensor-coordinate rectangles assembled from `0x3200..0x3207`. `0x3208..0x320B` set emitted dimensions, `0x3210..0x3213` encode output offsets, and `0x3215` / `0x3220` distinguish the shipped 1×1 and 2×2 readouts. Neither blob contains a stock RAW12, RAW14, DCG, HDR or high-speed mode. All seven capability arrays contain NORMAL (0) and the HDR exposure type, HDR DCG mode, QCFA HDR and MIPI flag options are empty. The rear has separate PDAF configuration and per-mode PD keys 0 and 1 on indices 0 and 3. Their two PDAF native pattern geometries agree with the mode widths and heights. The remaining rows omit PDModeKey. The front has no PD configuration module in the bin directory. Undocumented silicon modes require additional vendor tables or device measurements.

## Gain and exposure

| AE parameter | Rear SC1320CS | Front SC820CS |
|---|---:|---:|
| Min / max combined gain advertised | 1× / 16× | 1× / 16× |
| Max analog / digital gain advertised | 16× / 1× | 16× / 1× |
| Min / max line count | 2 / 25000 | 2 / 25000 |
| Vertical offset | 5 lines | 4 lines |
| Line period | 10.416667 µs | 13.333333 µs |
| Stock Android exposure range | 20,833–260,416,667 ns | 26,667–333,333,333 ns |
| Stock Android max frame duration | 260,468,750 ns | 333,386,667 ns |
| Stock Android ISO range and max analog ISO | 100–1600, max analog 1600 | 100–1600, max analog 1600 |

The line periods are `1250 / 120 MHz` and `1760 / 132 MHz`. Multiplying by the line-count limits reproduces the exposed Android ranges. Adding the vertical offset reproduces each published maximum frame duration. [Stock Camera2 dump](../01_固件与传感器快照/stock_dumpsys_media_camera.txt)

| Callback / data | Rear .so | Front .so |
|---|---:|---:|
| `GetSensorLibraryAPIs`, ABI 1.0 | `0x6144` | `0x6154` |
| `CalculateExposure` | `0x5BA4–0x5C93` | `0x5BA4–0x5C93` |
| `FillExposureSettings` | `0x5C94–0x6143` | `0x5C94–0x6153` |
| Coarse table, pairs of u32 | `0x1B38` | `0x1B30` |

For finite gain `G`, both callbacks implement `q = trunc(1024 × clamp(G, 1, 16))` and `A = clamp(q, 1024, 16384) / 1024`. Sensor digital Q10 is 1024 and real digital gain is 1. ISP compensation is `G / (A × D)`. `CalculateExposure` takes `x0 = output` and `x1 = input` with f32 gain and u32 line count at input offsets 0 and 4. It copies the line count unchanged. The swaps from Q10 to transmitted gain bytes occur in `FillExposureSettings`. Select the greatest threshold at or below `q` from `(1024,0x00), (2048,0x08), (4096,0x09), (8192,0x0B), (16384,0x0F)`. The front also stores `(32768,0x1F)` but the stock calculator saturates at 16384. Both compute the fine byte via unsigned integer division `(q << 7) / threshold`. Front adds 0.5 after integer division and truncates, leaving the integer quotient unchanged. At a request of 32× the output is 16× analog, 1× digital and 2× ISP. [Rear library](../01_固件与传感器快照/pulled/odm_cam/com.qti.sensor.icelandmain.so) · [Front library](../01_固件与传感器快照/pulled/odm_cam/com.qti.sensor.icelandfront.so)

| Order | Register | Value for integration code `C = 2 × L` and frame length `F` |
|---:|---|---|
| 1 | `0x301F` | `0x00`, module group-hold-on entry |
| 2–4 | `0x326D, 0x320E, 0x320F` | `(F >> 16) & 0x7F, (F >> 8) & 0xFF, F & 0xFF` |
| 5–8 | `0x3E20, 0x3E00, 0x3E01, 0x3E02` | `(C >> 20) & 0xF, (C >> 12) & 0xFF, (C >> 4) & 0xFF, (C & 0xF) << 4` |
| 9 | Rear `0x3E09`, front `0x3E08` | Coarse code |
| 10 | `0x3E07` | Fine value |
| 11 | `0x301F` | `0x00`, module group-hold-off entry |

The fill emits no separate sensor digital write. The FLL, coarse-integration and analog-gain bases come from its supplied register-info structure. Its output row stride is `0x28`. The known stock wrapper writes are both `0x301F=00` and are not evidence of a hardware-atomic update. Use off-stream programming until a true synchronization mechanism has been characterized. The Q10 inverse above reconstructs the driver's real gain and omits the extra hardware quantization of coarse/fine encoding.

## PLL and timing

| Stage | SC1320CS init | SC820CS init |
|---|---|---|
| Staging | `36E9=80 37F9=80` | `36E9=80 37F9=80` |
| Candidate VT PLL group | `36EA=17 36EB=0C 36EC=4B 36ED=18` | `36EA=0B 36EB=0C 36EC=5A 36ED=28` |
| Candidate OP/MIPI PLL group | `37FA=19 37FB=B2 37FC=10 37FD=3A` | `37FA=0B 37FB=71 37FC=10 37FD=28` |
| Final PLL writes | `36E9=25 37F9=24` at end of init | `36E9=22 37F9=24` before `301F=44` |
| Other link/timing writes | `301F=60 4800=24 4819=71 4837=18` | `301F=44` |
| LLP / FLL | `320C/320D=04/E2` and `320E/320F=0C/80` | 1760 / 2500 in the mode metadata. The stock arrays omit explicit `320C..320F` writes. Measure or read back after reset/init. |

The register bytes and ordering are exact. The PLL-bank roles are hypotheses. All modes inherit the same init PLL writes and only rear mode 3 writes LLP/FLL explicitly after init. The stock timing calculation `FLL × LLP × fps` gives 120 MHz and 132 MHz. Relative to the requested 19.2 MHz MCLK these are effective ratios 6.25 and 6.875. The physical PLL follows a multiplier/divider relationship, but these two single operating points do not identify field encodings, divider stages, hardware pclk scaling, legal VCO ranges or the register-to-clock formulas. Public register maps for these specific chips were unavailable in the sources inspected.

For an effective RAW pixel interface rate, `lane_bps = equivalent_pixel_rate × bit_width / lane_count` and DDR clock equals half the lane bit rate. CSI active payload is `width × height × fps × bit_width`, plus packet overhead and any auxiliary traffic. At stock fps, full-frame rear and front active pixels consume 3.89376 and 2.3970816 Gbit/s aggregate.

## Full-capability unlock and overclock plan

1. Force and record all seven existing indices through CHI and observe sensor index, register readback, RAW frames, actual frame timestamps, line time and CSID counters. Public Camera2 stream sizes can be generated by scaling. Rear index 3 provides a native 4160×2336 input. Front index 2 provides 3264×1840. Rear index 2 and front index 1 are the smallest shipped binned starting points.
2. Change one parameter per trial. Keep four-lane RAW10 and the stock PLL configuration for the first sweep. Synchronize the crop/window at `0x3200..0x3213`, FLL at `0x320E/F`, stream metadata, mode-selection policy and AE parameters. Verify actual dimensions and timing with RAW capture. Update the bin CRC after edits. New mode entries also require consistent symbol references, symbol lengths, module lengths and directory offsets.
3. Evaluate the fixed-clock FLL candidates below off-stream, keeping the original LLP. Keep a measured vertical blanking margin and check that the sensor accepts the proposed window. The output height alone cannot establish the sensor's internal readout time.
4. For long exposures, move both FLL and coarse integration, keeping `L ≤ F − verticalOffset`. The calculator forwards L and the register fill encodes 23 bits of frame length and 24 bits of doubled integration. With the extension registers held at zero, the two-byte FLL dominates and gives `L ≤ 65535 − verticalOffset`. This corresponds to 682.604 ms rear and 873.747 ms front. The full 23-bit callback field can encode about 87.38 s and 111.85 s, after margin, as arithmetic bounds only. Verify the sensor honors the extension bits before using them. Stock Camera2 caps are 260.417 / 333.333 ms. Calibrate analog steps against RAW noise and saturation before extending beyond nominal ISO 1600. ISP digital gain raises the reported gain without adding captured signal.
5. After identifying the PLL fields, step the VT and MIPI domains independently. Check the applied MCLK, line period, physical D-PHY rate, CSIPHY vote, CRC/ECC counters, temperature, sustained capture, and stream recovery. A successful frequency vote is insufficient to establish a clean link. The 32× front coarse table entry is an experiment target for gain characterization, not a proven calibrated ISO 3200 mode. Rear conversion stops at 16×. Absolute hardware FPS, clock, exposure and calibrated ISO ceilings remain unmeasured.
6. Add RAW12/RAW14, DCG/HDR or a faster readout only after obtaining matching vendor mode data or demonstrating the corresponding packets and pixel readout on hardware. For rear PDAF, preserve the supplied PD calibration and compare PDAF output/crop mapping before and after a mode change.

| Seed / candidate | Target | FLL at stock LLP | `0x320E/F` | FLL − output height |
|---|---:|---:|---|---:|
| Rear idx 2, 1920×1080 | 60 fps | 1600 | `06 / 40` | 520 |
| Rear 1280×720 from idx 2 | ≈90 fps | 1067 | `04 / 2B` | 347 |
| Rear 1280×720 from idx 2 | 120 fps | 800 | `03 / 20` | 80 |
| Front idx 1, 1632×1224 | 60 fps | 1250 | `04 / E2` | 26 |
| Front 1280×720 from idx 1 | ≈90 fps | 834 | `03 / 42` | 114 |
| Front 960×540 from idx 1 | 120 fps | 625 | `02 / 71` | 85 |

With four lanes, active pixels alone require 311.04 Mbit/s/lane for rear 1920×1080 at 60 fps, 276.48 Mbit/s/lane for rear 1280×720 at 120 fps, 299.64 Mbit/s/lane for front 1632×1224 at 60 fps and 155.52 Mbit/s/lane for front 960×540 at 120 fps. The stock link requests exceed those averages. Check line bursts and PHY errors before increasing the serializer clock.

The rounded 90 fps candidates yield 89.97 fps rear and 89.93 fps front. The no-overhead upper bound for a specified output is `min(pclk / (LLP × height), aggregate_lane_bps / (width × height × bit_width))`. At stock timing the first term alone gives 30.77 fps rear and 30.64 fps front at full frame. These are worksheet bounds, with actual blanking, packet overhead and sensor readout reducing usable capacity.

## Kernel paths

- CCI selects one of four DT hardware timing profiles (standard, fast, custom, fast-plus). IDs ≥4 fail. `cam_sensor_update_i2c_info` at `0x1A1064` shifts the address right by one. `cam_cci_parse_dt_info` at `0x17AB38` consumes `hw-thigh`, `hw-tlow` and `cci-clk-src`. The fallback 37.5 MHz value is the controller input clock. The board configuration and timing dividers determine the achieved I²C rate.
- `cam_sensor_core_power_up` at `0x1B5DA4` uses the nonzero MCLK power step to override the clock rate request and enable the clock. The rate goes through the SoC provider. The extension routes sensor power through the core and its own helper at `0x20054` calls `clk_round_rate` then `clk_set_rate`.
- `cam_csiphy_parse_dt_info` at `0x189378` selects the platform lane register table and clocks. Lane command parsing at `0x18C028` checks count and assignment and saves settle and rate. `cam_csiphy_get_settle_count` at `0x18DD9C` derives the programmed count. The Oplus C-PHY path at `0x18CE50` selects a bandwidth threshold table row, with its last generic v2.4.0/v2.4.1 threshold at 13.68 Gbps. That threshold belongs to C-PHY register selection. The two stock sensors use D-PHY.
- The sensor paths validate command geometry, lengths and the probed sensor ID. Neither kernel object loads the module bin in the traced paths. CSI CRC, EEPROM/OIS/ToF checks and ELF imported-symbol CRCs concern those respective interfaces. Both captured ELF section tables extend to EOF with no Linux appended module-signature trailer. [camera.ko](../01_固件与传感器快照/pulled/ko/camera.ko) · [camera_extension.ko](../01_固件与传感器快照/pulled/ko/camera_extension.ko)

## Reproduce

~~~powershell
$bins = (Get-ChildItem -LiteralPath '01_固件与传感器快照/pulled/odm_cam' -Filter 'com.qti.sensormodule.*.bin').FullName
$tool = '02_逆向分析与思维链/parse_qti_sensormodule.py'
& 'G:/Python312/python.exe' -B $tool @bins
& 'G:/Python312/python.exe' -B $tool --registers @bins
& 'G:/Python312/python.exe' -B $tool --exposure 32 100 3200 --json @bins
~~~

The parser is read-only and uses Python's standard library. The JSON includes offsets, symbol IDs, decoded registers, gains and raw wire fields. The gain decoder matches SHA-256 and reads each threshold table directly from the sibling ELF, then emulates the disassembled functions. Its schema and ELF callback profiles are proven for the supplied v6 build pair.

## Full register tables

Each line gives the address, value(s), address/data enums, operation, delay, and serialized entry offset. Table order and duplicate writes are preserved.


### Rear SmartSens SC1320CS

~~~text
resSettings[0] | 22 entries | 0x757B
  0x3200 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x757B)
  0x3201 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x75B7)
  0x3202 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x75F3)
  0x3203 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x762F)
  0x3204 0x10 (addr=2 data=1 op=1 delay=0 ms file=0x766B)
  0x3205 0x7F (addr=2 data=1 op=1 delay=0 ms file=0x76A7)
  0x3206 0xC (addr=2 data=1 op=1 delay=0 ms file=0x76E3)
  0x3207 0x3F (addr=2 data=1 op=1 delay=0 ms file=0x771F)
  0x3208 0x10 (addr=2 data=1 op=1 delay=0 ms file=0x775B)
  0x3209 0x40 (addr=2 data=1 op=1 delay=0 ms file=0x7797)
  0x320A 0xC (addr=2 data=1 op=1 delay=0 ms file=0x77D3)
  0x320B 0x30 (addr=2 data=1 op=1 delay=0 ms file=0x780F)
  0x3210 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x784B)
  0x3211 0x20 (addr=2 data=1 op=1 delay=0 ms file=0x7887)
  0x3212 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x78C3)
  0x3213 0x8 (addr=2 data=1 op=1 delay=0 ms file=0x78FF)
  0x3215 0x11 (addr=2 data=1 op=1 delay=0 ms file=0x793B)
  0x3220 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x7977)
  0x3221 0x66 (addr=2 data=1 op=1 delay=0 ms file=0x79B3)
  0x5000 0x1E (addr=2 data=1 op=1 delay=0 ms file=0x79EF)
  0x5900 0x1 (addr=2 data=1 op=1 delay=0 ms file=0x7A2B)
  0x5901 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x7A67)

resSettings[1] | 22 entries | 0x7B50
  0x3200 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x7B50)
  0x3201 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x7B8C)
  0x3202 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x7BC8)
  0x3203 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x7C04)
  0x3204 0x10 (addr=2 data=1 op=1 delay=0 ms file=0x7C40)
  0x3205 0x7F (addr=2 data=1 op=1 delay=0 ms file=0x7C7C)
  0x3206 0xC (addr=2 data=1 op=1 delay=0 ms file=0x7CB8)
  0x3207 0x3F (addr=2 data=1 op=1 delay=0 ms file=0x7CF4)
  0x3208 0x8 (addr=2 data=1 op=1 delay=0 ms file=0x7D30)
  0x3209 0x38 (addr=2 data=1 op=1 delay=0 ms file=0x7D6C)
  0x320A 0x6 (addr=2 data=1 op=1 delay=0 ms file=0x7DA8)
  0x320B 0x18 (addr=2 data=1 op=1 delay=0 ms file=0x7DE4)
  0x3210 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x7E20)
  0x3211 0x4 (addr=2 data=1 op=1 delay=0 ms file=0x7E5C)
  0x3212 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x7E98)
  0x3213 0x4 (addr=2 data=1 op=1 delay=0 ms file=0x7ED4)
  0x3215 0x31 (addr=2 data=1 op=1 delay=0 ms file=0x7F10)
  0x3220 0x1 (addr=2 data=1 op=1 delay=0 ms file=0x7F4C)
  0x3221 0x66 (addr=2 data=1 op=1 delay=0 ms file=0x7F88)
  0x5000 0x5E (addr=2 data=1 op=1 delay=0 ms file=0x7FC4)
  0x5900 0x1 (addr=2 data=1 op=1 delay=0 ms file=0x8000)
  0x5901 0x4 (addr=2 data=1 op=1 delay=0 ms file=0x803C)

resSettings[2] | 22 entries | 0x8105
  0x3200 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x8105)
  0x3201 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x8141)
  0x3202 0x1 (addr=2 data=1 op=1 delay=0 ms file=0x817D)
  0x3203 0xE0 (addr=2 data=1 op=1 delay=0 ms file=0x81B9)
  0x3204 0x10 (addr=2 data=1 op=1 delay=0 ms file=0x81F5)
  0x3205 0x7F (addr=2 data=1 op=1 delay=0 ms file=0x8231)
  0x3206 0xA (addr=2 data=1 op=1 delay=0 ms file=0x826D)
  0x3207 0x5F (addr=2 data=1 op=1 delay=0 ms file=0x82A9)
  0x3208 0x7 (addr=2 data=1 op=1 delay=0 ms file=0x82E5)
  0x3209 0x80 (addr=2 data=1 op=1 delay=0 ms file=0x8321)
  0x320A 0x4 (addr=2 data=1 op=1 delay=0 ms file=0x835D)
  0x320B 0x38 (addr=2 data=1 op=1 delay=0 ms file=0x8399)
  0x3210 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x83D5)
  0x3211 0x60 (addr=2 data=1 op=1 delay=0 ms file=0x8411)
  0x3212 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x844D)
  0x3213 0x4 (addr=2 data=1 op=1 delay=0 ms file=0x8489)
  0x3215 0x31 (addr=2 data=1 op=1 delay=0 ms file=0x84C5)
  0x3220 0x1 (addr=2 data=1 op=1 delay=0 ms file=0x8501)
  0x3221 0x66 (addr=2 data=1 op=1 delay=0 ms file=0x853D)
  0x5000 0x5E (addr=2 data=1 op=1 delay=0 ms file=0x8579)
  0x5900 0x1 (addr=2 data=1 op=1 delay=0 ms file=0x85B5)
  0x5901 0x4 (addr=2 data=1 op=1 delay=0 ms file=0x85F1)

resSettings[3] | 26 entries | 0x86BA
  0x3200 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x86BA)
  0x3201 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x86F6)
  0x3202 0x1 (addr=2 data=1 op=1 delay=0 ms file=0x8732)
  0x3203 0x88 (addr=2 data=1 op=1 delay=0 ms file=0x876E)
  0x3204 0x10 (addr=2 data=1 op=1 delay=0 ms file=0x87AA)
  0x3205 0x7F (addr=2 data=1 op=1 delay=0 ms file=0x87E6)
  0x3206 0xA (addr=2 data=1 op=1 delay=0 ms file=0x8822)
  0x3207 0xB7 (addr=2 data=1 op=1 delay=0 ms file=0x885E)
  0x3208 0x10 (addr=2 data=1 op=1 delay=0 ms file=0x889A)
  0x3209 0x40 (addr=2 data=1 op=1 delay=0 ms file=0x88D6)
  0x320A 0x9 (addr=2 data=1 op=1 delay=0 ms file=0x8912)
  0x320B 0x20 (addr=2 data=1 op=1 delay=0 ms file=0x894E)
  0x320C 0x4 (addr=2 data=1 op=1 delay=0 ms file=0x898A)
  0x320D 0xE2 (addr=2 data=1 op=1 delay=0 ms file=0x89C6)
  0x320E 0xC (addr=2 data=1 op=1 delay=0 ms file=0x8A02)
  0x320F 0x80 (addr=2 data=1 op=1 delay=0 ms file=0x8A3E)
  0x3210 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x8A7A)
  0x3211 0x20 (addr=2 data=1 op=1 delay=0 ms file=0x8AB6)
  0x3212 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x8AF2)
  0x3213 0x8 (addr=2 data=1 op=1 delay=0 ms file=0x8B2E)
  0x3215 0x11 (addr=2 data=1 op=1 delay=0 ms file=0x8B6A)
  0x3220 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x8BA6)
  0x3221 0x66 (addr=2 data=1 op=1 delay=0 ms file=0x8BE2)
  0x5000 0x1E (addr=2 data=1 op=1 delay=0 ms file=0x8C1E)
  0x5900 0x1 (addr=2 data=1 op=1 delay=0 ms file=0x8C5A)
  0x5901 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x8C96)

streamOnSettings | 1 entries | 0x8D03
  0x0100 0x1 (addr=2 data=1 op=1 delay=0 ms file=0x8D03)

streamOffSettings | 1 entries | 0x8D43
  0x0100 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x8D43)

groupHoldOnSettings | 1 entries | 0x8D7F
  0x301F 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x8D7F)

groupHoldOffSettings | 1 entries | 0x8DBB
  0x301F 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x8DBB)

testPatternSettings[0] | 2 entries | 0xB5C3
  0x3337 0x0 (addr=2 data=1 op=1 delay=0 ms file=0xB5C3)
  0x391F 0x41 (addr=2 data=1 op=1 delay=0 ms file=0xB5FF)

testPatternSettings[1] | 5 entries | 0xB63B
  0x3337 0x30 (addr=2 data=1 op=1 delay=0 ms file=0xB63B)
  0x391F 0x40 (addr=2 data=1 op=1 delay=0 ms file=0xB677)
  0x3E06 0x0 (addr=2 data=1 op=1 delay=0 ms file=0xB6B3)
  0x3E07 0x80 (addr=2 data=1 op=1 delay=0 ms file=0xB6EF)
  0x3E09 0x0 (addr=2 data=1 op=1 delay=0 ms file=0xB72B)

initSettings | 165 entries | 0x8E1B
  0x0103 0x1 (addr=2 data=1 op=1 delay=0 ms file=0x8E1B)
  0x0100 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x8E57)
  0x36E9 0x80 (addr=2 data=1 op=1 delay=0 ms file=0x8E93)
  0x37F9 0x80 (addr=2 data=1 op=1 delay=0 ms file=0x8ECF)
  0x36EA 0x17 (addr=2 data=1 op=1 delay=0 ms file=0x8F0B)
  0x36EB 0xC (addr=2 data=1 op=1 delay=0 ms file=0x8F47)
  0x36EC 0x4B (addr=2 data=1 op=1 delay=0 ms file=0x8F83)
  0x36ED 0x18 (addr=2 data=1 op=1 delay=0 ms file=0x8FBF)
  0x37FA 0x19 (addr=2 data=1 op=1 delay=0 ms file=0x8FFB)
  0x37FB 0xB2 (addr=2 data=1 op=1 delay=0 ms file=0x9037)
  0x37FC 0x10 (addr=2 data=1 op=1 delay=0 ms file=0x9073)
  0x37FD 0x3A (addr=2 data=1 op=1 delay=0 ms file=0x90AF)
  0x301F 0x60 (addr=2 data=1 op=1 delay=0 ms file=0x90EB)
  0x320C 0x4 (addr=2 data=1 op=1 delay=0 ms file=0x9127)
  0x320D 0xE2 (addr=2 data=1 op=1 delay=0 ms file=0x9163)
  0x320E 0xC (addr=2 data=1 op=1 delay=0 ms file=0x919F)
  0x320F 0x80 (addr=2 data=1 op=1 delay=0 ms file=0x91DB)
  0x3279 0x10 (addr=2 data=1 op=1 delay=0 ms file=0x9217)
  0x3301 0x7 (addr=2 data=1 op=1 delay=0 ms file=0x9253)
  0x3302 0x18 (addr=2 data=1 op=1 delay=0 ms file=0x928F)
  0x3304 0x38 (addr=2 data=1 op=1 delay=0 ms file=0x92CB)
  0x3306 0x58 (addr=2 data=1 op=1 delay=0 ms file=0x9307)
  0x3308 0xC (addr=2 data=1 op=1 delay=0 ms file=0x9343)
  0x3309 0x80 (addr=2 data=1 op=1 delay=0 ms file=0x937F)
  0x330B 0xB8 (addr=2 data=1 op=1 delay=0 ms file=0x93BB)
  0x330D 0x10 (addr=2 data=1 op=1 delay=0 ms file=0x93F7)
  0x330E 0x2B (addr=2 data=1 op=1 delay=0 ms file=0x9433)
  0x3314 0x15 (addr=2 data=1 op=1 delay=0 ms file=0x946F)
  0x331C 0x4 (addr=2 data=1 op=1 delay=0 ms file=0x94AB)
  0x331E 0x29 (addr=2 data=1 op=1 delay=0 ms file=0x94E7)
  0x331F 0x71 (addr=2 data=1 op=1 delay=0 ms file=0x9523)
  0x3320 0x8 (addr=2 data=1 op=1 delay=0 ms file=0x955F)
  0x3323 0x4 (addr=2 data=1 op=1 delay=0 ms file=0x959B)
  0x3333 0x10 (addr=2 data=1 op=1 delay=0 ms file=0x95D7)
  0x3334 0x40 (addr=2 data=1 op=1 delay=0 ms file=0x9613)
  0x334A 0x82 (addr=2 data=1 op=1 delay=0 ms file=0x964F)
  0x3351 0x6 (addr=2 data=1 op=1 delay=0 ms file=0x968B)
  0x335D 0x60 (addr=2 data=1 op=1 delay=0 ms file=0x96C7)
  0x3364 0x56 (addr=2 data=1 op=1 delay=0 ms file=0x9703)
  0x337F 0x13 (addr=2 data=1 op=1 delay=0 ms file=0x973F)
  0x3390 0x9 (addr=2 data=1 op=1 delay=0 ms file=0x977B)
  0x3391 0xF (addr=2 data=1 op=1 delay=0 ms file=0x97B7)
  0x3392 0x1F (addr=2 data=1 op=1 delay=0 ms file=0x97F3)
  0x3393 0x10 (addr=2 data=1 op=1 delay=0 ms file=0x982F)
  0x3394 0x1C (addr=2 data=1 op=1 delay=0 ms file=0x986B)
  0x3395 0x20 (addr=2 data=1 op=1 delay=0 ms file=0x98A7)
  0x33AC 0xA (addr=2 data=1 op=1 delay=0 ms file=0x98E3)
  0x33AD 0x14 (addr=2 data=1 op=1 delay=0 ms file=0x991F)
  0x33AE 0x14 (addr=2 data=1 op=1 delay=0 ms file=0x995B)
  0x33AF 0x60 (addr=2 data=1 op=1 delay=0 ms file=0x9997)
  0x33B0 0xF (addr=2 data=1 op=1 delay=0 ms file=0x99D3)
  0x33B2 0x50 (addr=2 data=1 op=1 delay=0 ms file=0x9A0F)
  0x33B3 0x28 (addr=2 data=1 op=1 delay=0 ms file=0x9A4B)
  0x349F 0x1E (addr=2 data=1 op=1 delay=0 ms file=0x9A87)
  0x34A6 0x8 (addr=2 data=1 op=1 delay=0 ms file=0x9AC3)
  0x34A7 0x9 (addr=2 data=1 op=1 delay=0 ms file=0x9AFF)
  0x34A8 0x18 (addr=2 data=1 op=1 delay=0 ms file=0x9B3B)
  0x34A9 0x18 (addr=2 data=1 op=1 delay=0 ms file=0x9B77)
  0x34F8 0xF (addr=2 data=1 op=1 delay=0 ms file=0x9BB3)
  0x34F9 0x18 (addr=2 data=1 op=1 delay=0 ms file=0x9BEF)
  0x3630 0xC6 (addr=2 data=1 op=1 delay=0 ms file=0x9C2B)
  0x3637 0x47 (addr=2 data=1 op=1 delay=0 ms file=0x9C67)
  0x363C 0x8D (addr=2 data=1 op=1 delay=0 ms file=0x9CA3)
  0x3650 0x31 (addr=2 data=1 op=1 delay=0 ms file=0x9CDF)
  0x3651 0x9D (addr=2 data=1 op=1 delay=0 ms file=0x9D1B)
  0x3652 0x32 (addr=2 data=1 op=1 delay=0 ms file=0x9D57)
  0x3653 0x23 (addr=2 data=1 op=1 delay=0 ms file=0x9D93)
  0x3654 0x31 (addr=2 data=1 op=1 delay=0 ms file=0x9DCF)
  0x3670 0xC (addr=2 data=1 op=1 delay=0 ms file=0x9E0B)
  0x367B 0x56 (addr=2 data=1 op=1 delay=0 ms file=0x9E47)
  0x367C 0x67 (addr=2 data=1 op=1 delay=0 ms file=0x9E83)
  0x367D 0x67 (addr=2 data=1 op=1 delay=0 ms file=0x9EBF)
  0x367E 0x8 (addr=2 data=1 op=1 delay=0 ms file=0x9EFB)
  0x367F 0xF (addr=2 data=1 op=1 delay=0 ms file=0x9F37)
  0x3690 0x84 (addr=2 data=1 op=1 delay=0 ms file=0x9F73)
  0x3691 0x87 (addr=2 data=1 op=1 delay=0 ms file=0x9FAF)
  0x3692 0x8E (addr=2 data=1 op=1 delay=0 ms file=0x9FEB)
  0x3693 0xB3 (addr=2 data=1 op=1 delay=0 ms file=0xA027)
  0x3694 0x9 (addr=2 data=1 op=1 delay=0 ms file=0xA063)
  0x3695 0xB (addr=2 data=1 op=1 delay=0 ms file=0xA09F)
  0x3696 0xF (addr=2 data=1 op=1 delay=0 ms file=0xA0DB)
  0x3697 0x8B (addr=2 data=1 op=1 delay=0 ms file=0xA117)
  0x3698 0x8D (addr=2 data=1 op=1 delay=0 ms file=0xA153)
  0x3699 0x8D (addr=2 data=1 op=1 delay=0 ms file=0xA18F)
  0x369A 0x8 (addr=2 data=1 op=1 delay=0 ms file=0xA1CB)
  0x369B 0xF (addr=2 data=1 op=1 delay=0 ms file=0xA207)
  0x370F 0x1 (addr=2 data=1 op=1 delay=0 ms file=0xA243)
  0x3724 0x41 (addr=2 data=1 op=1 delay=0 ms file=0xA27F)
  0x3771 0x3 (addr=2 data=1 op=1 delay=0 ms file=0xA2BB)
  0x3772 0x3 (addr=2 data=1 op=1 delay=0 ms file=0xA2F7)
  0x3773 0x63 (addr=2 data=1 op=1 delay=0 ms file=0xA333)
  0x377A 0x8 (addr=2 data=1 op=1 delay=0 ms file=0xA36F)
  0x377B 0xF (addr=2 data=1 op=1 delay=0 ms file=0xA3AB)
  0x3900 0xD (addr=2 data=1 op=1 delay=0 ms file=0xA3E7)
  0x3903 0x20 (addr=2 data=1 op=1 delay=0 ms file=0xA423)
  0x3905 0xC (addr=2 data=1 op=1 delay=0 ms file=0xA45F)
  0x3908 0x40 (addr=2 data=1 op=1 delay=0 ms file=0xA49B)
  0x391A 0x30 (addr=2 data=1 op=1 delay=0 ms file=0xA4D7)
  0x391B 0x21 (addr=2 data=1 op=1 delay=0 ms file=0xA513)
  0x391C 0x13 (addr=2 data=1 op=1 delay=0 ms file=0xA54F)
  0x391D 0x0 (addr=2 data=1 op=1 delay=0 ms file=0xA58B)
  0x391F 0x41 (addr=2 data=1 op=1 delay=0 ms file=0xA5C7)
  0x3926 0xE0 (addr=2 data=1 op=1 delay=0 ms file=0xA603)
  0x393F 0x80 (addr=2 data=1 op=1 delay=0 ms file=0xA63F)
  0x3940 0x0 (addr=2 data=1 op=1 delay=0 ms file=0xA67B)
  0x3941 0x0 (addr=2 data=1 op=1 delay=0 ms file=0xA6B7)
  0x3942 0x0 (addr=2 data=1 op=1 delay=0 ms file=0xA6F3)
  0x3943 0x7C (addr=2 data=1 op=1 delay=0 ms file=0xA72F)
  0x3944 0x79 (addr=2 data=1 op=1 delay=0 ms file=0xA76B)
  0x3945 0x7D (addr=2 data=1 op=1 delay=0 ms file=0xA7A7)
  0x3946 0x7D (addr=2 data=1 op=1 delay=0 ms file=0xA7E3)
  0x39DD 0x0 (addr=2 data=1 op=1 delay=0 ms file=0xA81F)
  0x39DE 0x4 (addr=2 data=1 op=1 delay=0 ms file=0xA85B)
  0x39E7 0x4 (addr=2 data=1 op=1 delay=0 ms file=0xA897)
  0x39E8 0x3 (addr=2 data=1 op=1 delay=0 ms file=0xA8D3)
  0x39E9 0x80 (addr=2 data=1 op=1 delay=0 ms file=0xA90F)
  0x3E00 0x0 (addr=2 data=1 op=1 delay=0 ms file=0xA94B)
  0x3E01 0xF (addr=2 data=1 op=1 delay=0 ms file=0xA987)
  0x3E02 0x90 (addr=2 data=1 op=1 delay=0 ms file=0xA9C3)
  0x3F08 0xA (addr=2 data=1 op=1 delay=0 ms file=0xA9FF)
  0x4401 0x13 (addr=2 data=1 op=1 delay=0 ms file=0xAA3B)
  0x4402 0x3 (addr=2 data=1 op=1 delay=0 ms file=0xAA77)
  0x4403 0xC (addr=2 data=1 op=1 delay=0 ms file=0xAAB3)
  0x4404 0x24 (addr=2 data=1 op=1 delay=0 ms file=0xAAEF)
  0x4405 0x2F (addr=2 data=1 op=1 delay=0 ms file=0xAB2B)
  0x440C 0x3C (addr=2 data=1 op=1 delay=0 ms file=0xAB67)
  0x440D 0x3C (addr=2 data=1 op=1 delay=0 ms file=0xABA3)
  0x440E 0x2D (addr=2 data=1 op=1 delay=0 ms file=0xABDF)
  0x440F 0x4B (addr=2 data=1 op=1 delay=0 ms file=0xAC1B)
  0x4413 0x1 (addr=2 data=1 op=1 delay=0 ms file=0xAC57)
  0x441B 0x18 (addr=2 data=1 op=1 delay=0 ms file=0xAC93)
  0x4509 0x18 (addr=2 data=1 op=1 delay=0 ms file=0xACCF)
  0x450D 0x13 (addr=2 data=1 op=1 delay=0 ms file=0xAD0B)
  0x4800 0x24 (addr=2 data=1 op=1 delay=0 ms file=0xAD47)
  0x4819 0x71 (addr=2 data=1 op=1 delay=0 ms file=0xAD83)
  0x4837 0x18 (addr=2 data=1 op=1 delay=0 ms file=0xADBF)
  0x5000 0x1E (addr=2 data=1 op=1 delay=0 ms file=0xADFB)
  0x5002 0x0 (addr=2 data=1 op=1 delay=0 ms file=0xAE37)
  0x5015 0x41 (addr=2 data=1 op=1 delay=0 ms file=0xAE73)
  0x550E 0x0 (addr=2 data=1 op=1 delay=0 ms file=0xAEAF)
  0x550F 0x7A (addr=2 data=1 op=1 delay=0 ms file=0xAEEB)
  0x5780 0x76 (addr=2 data=1 op=1 delay=0 ms file=0xAF27)
  0x5784 0x8 (addr=2 data=1 op=1 delay=0 ms file=0xAF63)
  0x5787 0xA (addr=2 data=1 op=1 delay=0 ms file=0xAF9F)
  0x5788 0xA (addr=2 data=1 op=1 delay=0 ms file=0xAFDB)
  0x5789 0xA (addr=2 data=1 op=1 delay=0 ms file=0xB017)
  0x578A 0xA (addr=2 data=1 op=1 delay=0 ms file=0xB053)
  0x578B 0xA (addr=2 data=1 op=1 delay=0 ms file=0xB08F)
  0x578C 0xA (addr=2 data=1 op=1 delay=0 ms file=0xB0CB)
  0x578D 0x40 (addr=2 data=1 op=1 delay=0 ms file=0xB107)
  0x5790 0x8 (addr=2 data=1 op=1 delay=0 ms file=0xB143)
  0x5791 0x4 (addr=2 data=1 op=1 delay=0 ms file=0xB17F)
  0x5792 0x4 (addr=2 data=1 op=1 delay=0 ms file=0xB1BB)
  0x5793 0x8 (addr=2 data=1 op=1 delay=0 ms file=0xB1F7)
  0x5794 0x4 (addr=2 data=1 op=1 delay=0 ms file=0xB233)
  0x5795 0x4 (addr=2 data=1 op=1 delay=0 ms file=0xB26F)
  0x5799 0x44 (addr=2 data=1 op=1 delay=0 ms file=0xB2AB)
  0x57A6 0x1C (addr=2 data=1 op=1 delay=0 ms file=0xB2E7)
  0x57AA 0xEB (addr=2 data=1 op=1 delay=0 ms file=0xB323)
  0x57AB 0x7F (addr=2 data=1 op=1 delay=0 ms file=0xB35F)
  0x57AC 0x0 (addr=2 data=1 op=1 delay=0 ms file=0xB39B)
  0x57AD 0x0 (addr=2 data=1 op=1 delay=0 ms file=0xB3D7)
  0x58E0 0xB4 (addr=2 data=1 op=1 delay=0 ms file=0xB413)
  0x36E9 0x25 (addr=2 data=1 op=1 delay=0 ms file=0xB44F)
  0x37F9 0x24 (addr=2 data=1 op=1 delay=0 ms file=0xB48B)

additional symbol 1683 | 1 entries | 0xB9BC
  0x0000 0x2825 (addr=2 data=1 op=1 delay=3 ms file=0xB9BC)

additional symbol 1760 | 5 entries | 0xBEE4
  0x0002 0x1 (addr=1 data=1 op=1 delay=0 ms file=0xBEE4)
  0x0002 0x0 (addr=1 data=1 op=1 delay=0 ms file=0xBF20)
  0x0002 0x2 (addr=1 data=1 op=1 delay=0 ms file=0xBF5C)
  0x0006 0x80 (addr=1 data=1 op=1 delay=0 ms file=0xBF98)
  0x0007 0x79 (addr=1 data=1 op=1 delay=0 ms file=0xBFD4)
~~~

### Front SmartSens SC820CS

~~~text
resSettings[0] | 22 entries | 0x5BB8
  0x3200 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x5BB8)
  0x3201 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x5BF4)
  0x3202 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x5C30)
  0x3203 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x5C6C)
  0x3204 0xC (addr=2 data=1 op=1 delay=0 ms file=0x5CA8)
  0x3205 0xC7 (addr=2 data=1 op=1 delay=0 ms file=0x5CE4)
  0x3206 0x9 (addr=2 data=1 op=1 delay=0 ms file=0x5D20)
  0x3207 0x9F (addr=2 data=1 op=1 delay=0 ms file=0x5D5C)
  0x3208 0xC (addr=2 data=1 op=1 delay=0 ms file=0x5D98)
  0x3209 0xC0 (addr=2 data=1 op=1 delay=0 ms file=0x5DD4)
  0x320A 0x9 (addr=2 data=1 op=1 delay=0 ms file=0x5E10)
  0x320B 0x90 (addr=2 data=1 op=1 delay=0 ms file=0x5E4C)
  0x3210 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x5E88)
  0x3211 0x4 (addr=2 data=1 op=1 delay=0 ms file=0x5EC4)
  0x3212 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x5F00)
  0x3213 0x8 (addr=2 data=1 op=1 delay=0 ms file=0x5F3C)
  0x3215 0x11 (addr=2 data=1 op=1 delay=0 ms file=0x5F78)
  0x3220 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x5FB4)
  0x3221 0x66 (addr=2 data=1 op=1 delay=0 ms file=0x5FF0)
  0x5000 0xE (addr=2 data=1 op=1 delay=0 ms file=0x602C)
  0x5900 0x1 (addr=2 data=1 op=1 delay=0 ms file=0x6068)
  0x5901 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x60A4)

resSettings[1] | 22 entries | 0x6185
  0x3200 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x6185)
  0x3201 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x61C1)
  0x3202 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x61FD)
  0x3203 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x6239)
  0x3204 0xC (addr=2 data=1 op=1 delay=0 ms file=0x6275)
  0x3205 0xC7 (addr=2 data=1 op=1 delay=0 ms file=0x62B1)
  0x3206 0x9 (addr=2 data=1 op=1 delay=0 ms file=0x62ED)
  0x3207 0x9F (addr=2 data=1 op=1 delay=0 ms file=0x6329)
  0x3208 0x6 (addr=2 data=1 op=1 delay=0 ms file=0x6365)
  0x3209 0x60 (addr=2 data=1 op=1 delay=0 ms file=0x63A1)
  0x320A 0x4 (addr=2 data=1 op=1 delay=0 ms file=0x63DD)
  0x320B 0xC8 (addr=2 data=1 op=1 delay=0 ms file=0x6419)
  0x3210 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x6455)
  0x3211 0x2 (addr=2 data=1 op=1 delay=0 ms file=0x6491)
  0x3212 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x64CD)
  0x3213 0x4 (addr=2 data=1 op=1 delay=0 ms file=0x6509)
  0x3215 0x31 (addr=2 data=1 op=1 delay=0 ms file=0x6545)
  0x3220 0x1 (addr=2 data=1 op=1 delay=0 ms file=0x6581)
  0x3221 0x66 (addr=2 data=1 op=1 delay=0 ms file=0x65BD)
  0x5000 0x4E (addr=2 data=1 op=1 delay=0 ms file=0x65F9)
  0x5900 0xF1 (addr=2 data=1 op=1 delay=0 ms file=0x6635)
  0x5901 0x4 (addr=2 data=1 op=1 delay=0 ms file=0x6671)

resSettings[2] | 22 entries | 0x673E
  0x3200 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x673E)
  0x3201 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x677A)
  0x3202 0x1 (addr=2 data=1 op=1 delay=0 ms file=0x67B6)
  0x3203 0x30 (addr=2 data=1 op=1 delay=0 ms file=0x67F2)
  0x3204 0xC (addr=2 data=1 op=1 delay=0 ms file=0x682E)
  0x3205 0xC7 (addr=2 data=1 op=1 delay=0 ms file=0x686A)
  0x3206 0x8 (addr=2 data=1 op=1 delay=0 ms file=0x68A6)
  0x3207 0x6F (addr=2 data=1 op=1 delay=0 ms file=0x68E2)
  0x3208 0xC (addr=2 data=1 op=1 delay=0 ms file=0x691E)
  0x3209 0xC0 (addr=2 data=1 op=1 delay=0 ms file=0x695A)
  0x320A 0x7 (addr=2 data=1 op=1 delay=0 ms file=0x6996)
  0x320B 0x30 (addr=2 data=1 op=1 delay=0 ms file=0x69D2)
  0x3210 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x6A0E)
  0x3211 0x4 (addr=2 data=1 op=1 delay=0 ms file=0x6A4A)
  0x3212 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x6A86)
  0x3213 0x8 (addr=2 data=1 op=1 delay=0 ms file=0x6AC2)
  0x3215 0x11 (addr=2 data=1 op=1 delay=0 ms file=0x6AFE)
  0x3220 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x6B3A)
  0x3221 0x66 (addr=2 data=1 op=1 delay=0 ms file=0x6B76)
  0x5000 0xE (addr=2 data=1 op=1 delay=0 ms file=0x6BB2)
  0x5900 0x1 (addr=2 data=1 op=1 delay=0 ms file=0x6BEE)
  0x5901 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x6C2A)

streamOnSettings | 1 entries | 0x6C8F
  0x0100 0x1 (addr=2 data=1 op=0 delay=0 ms file=0x6C8F)

streamOffSettings | 1 entries | 0x6CCB
  0x0100 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x6CCB)

groupHoldOnSettings | 1 entries | 0x6D07
  0x301F 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x6D07)

groupHoldOffSettings | 1 entries | 0x6D43
  0x301F 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x6D43)

testPatternSettings[0] | 2 entries | 0x8D43
  0x3337 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x8D43)
  0x391F 0xC9 (addr=2 data=1 op=1 delay=0 ms file=0x8D7F)

testPatternSettings[1] | 5 entries | 0x8DBF
  0x3337 0x30 (addr=2 data=1 op=1 delay=0 ms file=0x8DBF)
  0x391F 0xC8 (addr=2 data=1 op=1 delay=0 ms file=0x8DFB)
  0x3E08 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x8E37)
  0x3E07 0x80 (addr=2 data=1 op=1 delay=0 ms file=0x8E73)
  0x3E06 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x8EAF)

initSettings | 131 entries | 0x6DA3
  0x0103 0x1 (addr=2 data=1 op=1 delay=0 ms file=0x6DA3)
  0x36E9 0x80 (addr=2 data=1 op=1 delay=0 ms file=0x6DDF)
  0x37F9 0x80 (addr=2 data=1 op=1 delay=0 ms file=0x6E1B)
  0x36EA 0xB (addr=2 data=1 op=1 delay=0 ms file=0x6E57)
  0x36EB 0xC (addr=2 data=1 op=1 delay=0 ms file=0x6E93)
  0x36EC 0x5A (addr=2 data=1 op=1 delay=0 ms file=0x6ECF)
  0x36ED 0x28 (addr=2 data=1 op=1 delay=0 ms file=0x6F0B)
  0x37FA 0xB (addr=2 data=1 op=1 delay=0 ms file=0x6F47)
  0x37FB 0x71 (addr=2 data=1 op=1 delay=0 ms file=0x6F83)
  0x37FC 0x10 (addr=2 data=1 op=1 delay=0 ms file=0x6FBF)
  0x37FD 0x28 (addr=2 data=1 op=1 delay=0 ms file=0x6FFB)
  0x36E9 0x22 (addr=2 data=1 op=1 delay=0 ms file=0x7037)
  0x37F9 0x24 (addr=2 data=1 op=1 delay=0 ms file=0x7073)
  0x301F 0x44 (addr=2 data=1 op=1 delay=0 ms file=0x70AF)
  0x3205 0xC7 (addr=2 data=1 op=1 delay=0 ms file=0x70EB)
  0x3211 0x4 (addr=2 data=1 op=1 delay=0 ms file=0x7127)
  0x3221 0x66 (addr=2 data=1 op=1 delay=0 ms file=0x7163)
  0x3215 0x11 (addr=2 data=1 op=1 delay=0 ms file=0x719F)
  0x3220 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x71DB)
  0x3221 0x66 (addr=2 data=1 op=1 delay=0 ms file=0x7217)
  0x3270 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x7253)
  0x3271 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x728F)
  0x3272 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x72CB)
  0x3273 0x3 (addr=2 data=1 op=1 delay=0 ms file=0x7307)
  0x3301 0x8 (addr=2 data=1 op=1 delay=0 ms file=0x7343)
  0x3303 0x10 (addr=2 data=1 op=1 delay=0 ms file=0x737F)
  0x3306 0x84 (addr=2 data=1 op=1 delay=0 ms file=0x73BB)
  0x3307 0x4 (addr=2 data=1 op=1 delay=0 ms file=0x73F7)
  0x3309 0x88 (addr=2 data=1 op=1 delay=0 ms file=0x7433)
  0x330A 0x1 (addr=2 data=1 op=1 delay=0 ms file=0x746F)
  0x330B 0xC (addr=2 data=1 op=1 delay=0 ms file=0x74AB)
  0x330C 0x10 (addr=2 data=1 op=1 delay=0 ms file=0x74E7)
  0x330D 0x18 (addr=2 data=1 op=1 delay=0 ms file=0x7523)
  0x330E 0x30 (addr=2 data=1 op=1 delay=0 ms file=0x755F)
  0x330F 0x4 (addr=2 data=1 op=1 delay=0 ms file=0x759B)
  0x3310 0x2 (addr=2 data=1 op=1 delay=0 ms file=0x75D7)
  0x3314 0x15 (addr=2 data=1 op=1 delay=0 ms file=0x7613)
  0x3317 0x4 (addr=2 data=1 op=1 delay=0 ms file=0x764F)
  0x331F 0x79 (addr=2 data=1 op=1 delay=0 ms file=0x768B)
  0x3326 0xE (addr=2 data=1 op=1 delay=0 ms file=0x76C7)
  0x3327 0xA (addr=2 data=1 op=1 delay=0 ms file=0x7703)
  0x3329 0xB (addr=2 data=1 op=1 delay=0 ms file=0x773F)
  0x3333 0x10 (addr=2 data=1 op=1 delay=0 ms file=0x777B)
  0x3334 0x40 (addr=2 data=1 op=1 delay=0 ms file=0x77B7)
  0x3347 0xF (addr=2 data=1 op=1 delay=0 ms file=0x77F3)
  0x335D 0x60 (addr=2 data=1 op=1 delay=0 ms file=0x782F)
  0x3364 0x56 (addr=2 data=1 op=1 delay=0 ms file=0x786B)
  0x336C 0xCE (addr=2 data=1 op=1 delay=0 ms file=0x78A7)
  0x3390 0x8 (addr=2 data=1 op=1 delay=0 ms file=0x78E3)
  0x3391 0x9 (addr=2 data=1 op=1 delay=0 ms file=0x791F)
  0x3392 0xF (addr=2 data=1 op=1 delay=0 ms file=0x795B)
  0x3393 0x10 (addr=2 data=1 op=1 delay=0 ms file=0x7997)
  0x3394 0x20 (addr=2 data=1 op=1 delay=0 ms file=0x79D3)
  0x3395 0x28 (addr=2 data=1 op=1 delay=0 ms file=0x7A0F)
  0x33AD 0x3C (addr=2 data=1 op=1 delay=0 ms file=0x7A4B)
  0x33AF 0x70 (addr=2 data=1 op=1 delay=0 ms file=0x7A87)
  0x33B2 0x70 (addr=2 data=1 op=1 delay=0 ms file=0x7AC3)
  0x33B3 0x40 (addr=2 data=1 op=1 delay=0 ms file=0x7AFF)
  0x349F 0x1E (addr=2 data=1 op=1 delay=0 ms file=0x7B3B)
  0x34A6 0x9 (addr=2 data=1 op=1 delay=0 ms file=0x7B77)
  0x34A7 0xF (addr=2 data=1 op=1 delay=0 ms file=0x7BB3)
  0x34A8 0x30 (addr=2 data=1 op=1 delay=0 ms file=0x7BEF)
  0x34A9 0x20 (addr=2 data=1 op=1 delay=0 ms file=0x7C2B)
  0x34F8 0x1F (addr=2 data=1 op=1 delay=0 ms file=0x7C67)
  0x34F9 0x8 (addr=2 data=1 op=1 delay=0 ms file=0x7CA3)
  0x3637 0x43 (addr=2 data=1 op=1 delay=0 ms file=0x7CDF)
  0x363C 0x8D (addr=2 data=1 op=1 delay=0 ms file=0x7D1B)
  0x3670 0x4A (addr=2 data=1 op=1 delay=0 ms file=0x7D57)
  0x3674 0xF6 (addr=2 data=1 op=1 delay=0 ms file=0x7D93)
  0x3675 0xDC (addr=2 data=1 op=1 delay=0 ms file=0x7DCF)
  0x3676 0xCC (addr=2 data=1 op=1 delay=0 ms file=0x7E0B)
  0x367C 0x9 (addr=2 data=1 op=1 delay=0 ms file=0x7E47)
  0x367D 0xF (addr=2 data=1 op=1 delay=0 ms file=0x7E83)
  0x3690 0x34 (addr=2 data=1 op=1 delay=0 ms file=0x7EBF)
  0x3691 0x44 (addr=2 data=1 op=1 delay=0 ms file=0x7EFB)
  0x3692 0x55 (addr=2 data=1 op=1 delay=0 ms file=0x7F37)
  0x3698 0x86 (addr=2 data=1 op=1 delay=0 ms file=0x7F73)
  0x3699 0x8D (addr=2 data=1 op=1 delay=0 ms file=0x7FAF)
  0x369A 0x99 (addr=2 data=1 op=1 delay=0 ms file=0x7FEB)
  0x369B 0xAF (addr=2 data=1 op=1 delay=0 ms file=0x8027)
  0x369C 0xF (addr=2 data=1 op=1 delay=0 ms file=0x8063)
  0x369D 0x1F (addr=2 data=1 op=1 delay=0 ms file=0x809F)
  0x36A2 0x9 (addr=2 data=1 op=1 delay=0 ms file=0x80DB)
  0x36A3 0xB (addr=2 data=1 op=1 delay=0 ms file=0x8117)
  0x36A4 0xF (addr=2 data=1 op=1 delay=0 ms file=0x8153)
  0x36B0 0x48 (addr=2 data=1 op=1 delay=0 ms file=0x818F)
  0x36B1 0x38 (addr=2 data=1 op=1 delay=0 ms file=0x81CB)
  0x36B2 0x41 (addr=2 data=1 op=1 delay=0 ms file=0x8207)
  0x370F 0x1 (addr=2 data=1 op=1 delay=0 ms file=0x8243)
  0x3724 0xC1 (addr=2 data=1 op=1 delay=0 ms file=0x827F)
  0x3771 0x7 (addr=2 data=1 op=1 delay=0 ms file=0x82BB)
  0x3772 0x3 (addr=2 data=1 op=1 delay=0 ms file=0x82F7)
  0x3773 0x63 (addr=2 data=1 op=1 delay=0 ms file=0x8333)
  0x377A 0x8 (addr=2 data=1 op=1 delay=0 ms file=0x836F)
  0x377B 0xF (addr=2 data=1 op=1 delay=0 ms file=0x83AB)
  0x3901 0x4 (addr=2 data=1 op=1 delay=0 ms file=0x83E7)
  0x3903 0xA0 (addr=2 data=1 op=1 delay=0 ms file=0x8423)
  0x3905 0x8D (addr=2 data=1 op=1 delay=0 ms file=0x845F)
  0x391D 0x1 (addr=2 data=1 op=1 delay=0 ms file=0x849B)
  0x3926 0x23 (addr=2 data=1 op=1 delay=0 ms file=0x84D7)
  0x393F 0x80 (addr=2 data=1 op=1 delay=0 ms file=0x8513)
  0x3940 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x854F)
  0x3941 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x858B)
  0x3942 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x85C7)
  0x3943 0x63 (addr=2 data=1 op=1 delay=0 ms file=0x8603)
  0x3944 0x5F (addr=2 data=1 op=1 delay=0 ms file=0x863F)
  0x3C04 0x1 (addr=2 data=1 op=1 delay=0 ms file=0x867B)
  0x3E00 0x1 (addr=2 data=1 op=1 delay=0 ms file=0x86B7)
  0x3E01 0x38 (addr=2 data=1 op=1 delay=0 ms file=0x86F3)
  0x3E02 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x872F)
  0x4401 0x13 (addr=2 data=1 op=1 delay=0 ms file=0x876B)
  0x4402 0x3 (addr=2 data=1 op=1 delay=0 ms file=0x87A7)
  0x4403 0xE (addr=2 data=1 op=1 delay=0 ms file=0x87E3)
  0x4404 0x28 (addr=2 data=1 op=1 delay=0 ms file=0x881F)
  0x4405 0x34 (addr=2 data=1 op=1 delay=0 ms file=0x885B)
  0x4407 0xE (addr=2 data=1 op=1 delay=0 ms file=0x8897)
  0x440C 0x42 (addr=2 data=1 op=1 delay=0 ms file=0x88D3)
  0x440D 0x42 (addr=2 data=1 op=1 delay=0 ms file=0x890F)
  0x440E 0x32 (addr=2 data=1 op=1 delay=0 ms file=0x894B)
  0x440F 0x53 (addr=2 data=1 op=1 delay=0 ms file=0x8987)
  0x4412 0x1 (addr=2 data=1 op=1 delay=0 ms file=0x89C3)
  0x4424 0x1 (addr=2 data=1 op=1 delay=0 ms file=0x89FF)
  0x442D 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x8A3B)
  0x442E 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x8A77)
  0x4509 0x28 (addr=2 data=1 op=1 delay=0 ms file=0x8AB3)
  0x450D 0x18 (addr=2 data=1 op=1 delay=0 ms file=0x8AEF)
  0x451D 0xC8 (addr=2 data=1 op=1 delay=0 ms file=0x8B2B)
  0x4526 0x9 (addr=2 data=1 op=1 delay=0 ms file=0x8B67)
  0x5000 0xE (addr=2 data=1 op=1 delay=0 ms file=0x8BA3)
  0x5900 0x1 (addr=2 data=1 op=1 delay=0 ms file=0x8BDF)
  0x5901 0x0 (addr=2 data=1 op=1 delay=0 ms file=0x8C1B)

additional symbol 1323 | 1 entries | 0x90CB
  0x0000 0x71E (addr=2 data=1 op=1 delay=3 ms file=0x90CB)
~~~
