# Qualcomm CamX / CHI Reverse-Engineering & Patching Playbook

## 1. CamX v3 and v6 Chromatix Containers (`*.sensormodule.*.bin`)

Read the version tuple at `0x20` before interpreting the section directory. The bundled `scripts/qti_v6_inspect.py` detects both families, verifies their checksums, and recomputes the matching checksum with `--write-fixed-crc <new_path>` after a full sensor decode. JSON reports the algorithm and result in `header.checksum`.

### CamX v6.x · Hashed Directory and CRC64

- **Header (`0x00 .. 0xA7`)**:
  - `0x00..0x1B`: ASCII magic `"QTI Chromatix Header"`
  - `0x1C` (`uint32_le`): `declaredBodySize` = `fileSize - 8`
  - `0x20` (`uint16, uint16, uint32`): version `(6, 0, 0)`
  - `0x98` (`uint64, uint32, uint32`): `(flags, sectionDirectoryOffset, sectionCount=4)`
- **Section Directory**: 4 entries × 12 bytes (`<III`: `kind, fileOffset, size`):
  - `0`: `modules` (32-byte entries `<Q6I`: `nameHash, versionWord, typeWord, modeIndex, dataRelativeOffset, size, globalID`)
  - `1`: `data` (serialized objects & symbol payloads)
  - `2`: `modes`
  - `3`: `symbols` (12-byte entries `<III`: `dataRelativeOffset, size, canonicalID`)
- **Key Module Name Hashes**:
  - `0xA6256B090AD345A1`: `SensorDriverData` (788-byte layout with 460-byte modes, or 892-byte layout with 484-byte modes)
  - `0xBEB556AC345F3C84`: `CameraModuleData`
  - `0xB79D191EB96D7E63`: `EEPROMDriverData`
  - `0xB8BA2D73E09014CF`: `PDConfig`
- **Trailing CRC64 (`fileOffset = declaredBodySize`, 8 bytes `uint64_le`)**:
  - Reflected CRC-64 with polynomial **`0x42F0E1EBA9EA3693`**, init `0xFFFFFFFFFFFFFFFF`, final XOR `0xFFFFFFFFFFFFFFFF`.
  - **CRITICAL**: CamX `ParserCRC64::GetCRC` feeds `body + struct.pack("<I", len(body))` (the body bytes followed by its 4-byte little-endian length)! Forgetting the trailing 4-byte length causes CamX to reject the `.bin` silently at boot.

### CamX v3.x · Named Directory and CRC32

- This layout is found on SM8450, SM8550 and SM8650 firmware. The Xiaomi 13 Ultra (SM8550) IMX989 module verifies v3.5.0, and the Redmi K70 Pro (SM8650) reports v3.6.0. Identify each module by its header.
- The `0xA8`-byte header declares `fileSize - 4` at `0x1C`. The section directory has 12-byte `<III` entries and typically contains three sections. Kind 0 holds 60-byte named symbols (`<I32s6I`, entry ID, name, version, type, mode, data-relative offset, size, canonical ID). Kind 1 holds the payloads.
- The 4-byte little-endian trailer is IEEE CRC32 over the body bytes alone. The decoder follows named references from `sensorDriverData` through `resolutionInfo` to `resolutionData` and derives the mode stride from the payload size and count. It scans each mode for `streamConfiguration` and 40-byte `regSetting` records. Register value sharing is audited by canonical ID (file offset when the ID is absent) across init and mode tables.
- A mode that fails the timing sanity checks is reported as a partial decode. Use the live capture below to check layouts with shifted fields.

### Live Kernel I2C / CCI Register Capture Fallback (Container-Agnostic)

1. With the target sensor streaming, select a register range via `/sys/kernel/debug/camera/cci/cci<N>/<sensor>/range` and read `registers_func`. For OmniVision, read `0x3808–0x380F` (width, height, HTS, VTS), `0x3500–0x3502` (exposure), and `0x300A–0x300B` (chip ID). For Sony, read `0x0340–0x0343` (FLL, LLP).
2. When the lens has no CCI node, enable the ftrace event `camera/cam_i2c_write_log_event` before mode startup. Capture through streaming and use the ordered `reg_addr` / `reg_data` records to reconstruct the actual I2C writes. Restore the event's prior enable state after capture.
3. Compare `VTS × HTS × measured fps` with the expected timing clock in the sensor's register units. For native recording or slow motion, capture while recording and check the timing words against a known mode. On Redmi K70 Pro, the advertised 960 fps recording kept the 240 fps sensor timing and interpolated 4×. The front OV16A1Q timing was recovered through the tracepoint. [Redmi K70 Pro community findings, PR #1 by liufan-eats-code](https://github.com/bitz010/OpenCamSilicon/pull/1)

### Baby-Proof 4-Step Recovery for Any Unknown CamX `.bin` Version (v2 / v3.6 / v5 / Future v7+)

**NEVER give up just because `qti_v6_inspect.py` reports an unsupported version or shifted layout!** Qualcomm `.sensormodule.*.bin` files are **NOT encrypted and NOT RSA/ECDSA signed** — the trailing 4 or 8 bytes are plain CRC checksums, and the exact parser + CRC routine lives in plaintext ARM64 inside the target phone's own camera `.so` libraries:

1. **Inspect the first `0xC0` bytes (`struct.unpack_from`)**: Check `0x1C` (`declaredBodySize`), `trailer = fileSize - declaredBodySize` (`4` B = CRC32, `8` B = CRC64), `0x20` (`<HHI` version tuple), `0x28` (`Parameter Parser Vx.y.z`), and `0x98` (`<QII` `flags, dir_off, sec_cnt`). Peek at `sec[0]`: plaintext `"sensorDriverData"` means a self-describing v3-style 60-byte named symbol table; hashed 32-byte modules + 4 sections means a v6-style layout.
2. **Recover the exact CRC formula via quick test or `.so` disassembly (zero brute force)**:
   - Try IEEE `zlib.crc32(body) & 0xFFFFFFFF` (4-byte trailer) or reflected CRC64 `poly 0x42F0E1EBA9EA3693` over `body + uint32_le(len(body))` (8-byte trailer).
   - If neither matches, pull the phone's `camera.qcom.core.so` / `libcamxexternalformatutils.so` and run `scripts/elf_arm64_inspect.py --symbols "CRC|ParameterParser|LoadBinary"` + `--strings "QTI Chromatix Header|ValidateCRC"` + `--disasm <addr>` to read the exact CRC polynomial, init, and byte range straight out of ARM64 code!
3. **Lock struct offsets without guessing**: On v3-style named tables, compute `mode_stride = payload_len // mode_count` and follow symbol names (`resolutionInfo` → `resolutionData` → `streamConfiguration` / `regSetting`). On hashed or shifted layouts, locate known anchors from `dumpsys media.camera` (`width`, `height`, `float64(30.0) = 0x403e000000000000`, `chipId`) and cross-check against the disassembled `LoadBinaryParameters` / `ReadSections` offsets in `.so`.
4. **Use the zero-unpack live fallback & property/INI wins in parallel**: Even before decoding a brand-new container version, recover exact live `VTS/HTS/width/height` via CCI debugfs + `camera/cam_i2c_write_log_event`, and test container-independent wins (`persist.vendor.camera.maxRAWSizes=55`, `CameraHWConfiguration.config` `[StaticFPSRange]`, and OEM `camxoverridesettings.txt` flags).

## 2. Key Fields in the 788-byte v6 `SensorDriverData` Layout

- **Exposure / Gain metadata inside `SensorDriverData`**:
  - `0x178` (`float64_le`): `maxAnalogGain`
  - `0x180` (`float64_le`): `maxDigitalGain`
  - `0x190` (`uint32_le`): `verticalOffset`
  - `0x19C` (`uint32_le`): `maxLineCount` (raise when extending max FLL/exposure!)
- **Per-mode `ResolutionInformation` (460-byte records)**:
  - `0x1C`: `resIndex`
  - `0x28`: counted stream descriptors (89 bytes each: `dataFormat`, `decodeFormat`, `xStart`, `yStart`, `width`, `height`, `bitWidth`, `streamTypeRaw`)
  - `0x40`: `(LLP, FLL)` (`uint32, uint32`)
  - `0x48`: `minHBI`, `0x4C`: `minVBI`
  - `0x50`: `outputPixelClockHz` (`uint32`)
  - `0x54`: `(hBinning, vBinning)`
  - `0x5C`: `frameRate` (`float64_le`)
  - `0x6C`: `csiLaneCount` (`uint32`)
  - `0x88`: `settleTimeNs` (`uint32`; **`0` = D-PHY auto-settle** — strongly preferred when raising OP clock so receiver tracks new MIPI bitrate cleanly!)
  - `0x8C`: `is3Phase` (`1` = C-PHY, `0` = D-PHY)
  - `0x9C`: `resSettings` register table reference (60-byte register records containing I2C `address`, `values`, `addrType`, `dataType`, `delayMs`, `operation`).
- **`FindBestSensorMode` `<0.5fps` & Rounded-FPS Cross-Mode Mis-Selection Rule**:
  - CamX matches requested Camera2 FPS against `ResolutionInformation.frameRate` with a tight `<0.5fps` tolerance (and rejects or cross-selects modes on mismatch!).
  - **CRITICAL TRAP**: Requesting a ceiling-rounded integer FPS for a full-res mode when a faster crop/binned mode also exists can cause CamX `FindBestSensorMode` to pick the smaller sensor mode to feed the larger buffer, resulting in partial-frame truncation! Always use `floor` / exact `<0.5fps`-matched integer FPS ranges and verify `SensorMode:<idx>` in `logcat` matches the intended resolution!
- **CRITICAL CamX v6 Deduplicated Shared-Symbol Trap (NEVER Blindly Overwrite Shared `value_ref` Symbols In-Place!)**:
  - CamX v6 Chromatix `.bin` **deduplicates identical 4-byte register values** across the entire binary! Two completely unrelated registers (e.g., a timing byte in one mode AND a crop/output-size byte in another mode that happen to hold the same scalar value) frequently point to the **EXACT SAME `symbolID`**!
  - Overwriting a shared symbol's 4-byte payload in-place **silently corrupts unrelated crop/width/height/PLL registers in other modes**, causing catastrophic partial-frame truncation!
  - **Mandatory Rule**: Before patching ANY register value in a CamX v6 `.bin`, count all references to `value_ref` across all register tables in the binary. If `refcount > 1`, allocate a fresh unshared symbol (or isolate the write) instead of mutating the shared symbol in-place!

## 3. MANDATORY Qualcomm Rule: Reversible `persist.vendor.camera.maxRAWSizes=55`

- **Mechanism**: Inside `camera.qcom.core.so@InitializeScalerStaticCaps`, Qualcomm CamX normally caps exported `ANDROID_SCALER_AVAILABLE_STREAM_CONFIGURATIONS` RAW entries to only 1–2 stock sizes. Setting `persist.vendor.camera.maxRAWSizes=55` raises that cap so CamX automatically exports **all `<=60fps` sensor modes** (including full-res, 16:9, binned, crop) as `RAW16`, `RAW10`, and `RAW_PRIVATE` directly through standard Camera2 APIs — with zero fragile HAL binary patching!
- **CRITICAL Anti-False-Negative Note (Do NOT Binary-Patch `camera.qcom.core.so` Prematurely!)**:
  - In modern CamX builds, the string `"maxRAWSizes"` often does **NOT** appear in plaintext inside `camera.qcom.core.so` (CamX `SettingsManager` maps camelCase setting names via compiled tables/hashes/settings libraries into the runtime struct field read by `InitializeScalerStaticCaps`).
  - Therefore, **NEVER conclude `persist.vendor.camera.maxRAWSizes` is unsupported just because a string/hash search in `camera.qcom.core.so` returned 0 hits!** Always test `resetprop -n persist.vendor.camera.maxRAWSizes 55` + provider restart live (when live testing is allowed) BEFORE even considering patching `camera.qcom.core.so`. If the property works, do NOT touch `camera.qcom.core.so`!
- **Known Boundary**: Modes with `frameRate > 60fps` are skipped by CamX's `Skip HFR mode` check in `InitializeScalerStaticCaps`.
- **Mandatory Reversible Lifecycle (Distinguish `UNSET` vs `EMPTY` vs `SET`)**:
  - **Enable (`on`)**: If state file does not exist, check `getprop | grep -q '^\[persist\.vendor\.camera\.maxRAWSizes\]'` to distinguish `UNSET` from `EMPTY` (`SET:`) or `SET:<val>` and record it (tagged with boot ID). Then run `resetprop -n persist.vendor.camera.maxRAWSizes 55` **before** restarting `vendor.camera-provider`.
  - **Disable (`off` / `uninstall`)**: Restore `SET:<val>` via `resetprop -n` (including empty string if originally present-but-empty) or delete via `resetprop --delete` when `UNSET`, remove state file, then restart `vendor.camera-provider`.

## 4. `CameraHWConfiguration.config`, Sensor `.so` & Media Codecs

1. **`CameraHWConfiguration.config` (Plaintext INI)**:
   - Controls `[StaticFPSRange]` exported to Camera2 (`CONTROL_AE_AVAILABLE_TARGET_FPS_RANGES`).
   - **CRITICAL**: Always **append** newly unlocked FPS ranges while **keeping all stock variable ranges intact** (e.g. `[12,30]`, `[15,30]`, `[24,30]`, `[30,30]`). Removing stock variable ranges breaks stock camera apps' low-light AE auto-slowdown!
2. **Sensor Callback Library (`com.qti.sensor.*.so`)**:
   - Contains `GetSensorLibraryAPIs`, `CalculateExposure`, `FillExposureSettings`, and coarse/fine gain lookup tables.
   - Even if you raise `maxAnalogGain` in `.sensormodule.*.bin`, `CalculateExposure` in `.so` often hard-clamps `gain` (e.g. `fmin(gain, 16.0f)` or stops at the last table entry).
   - **Safe ELF Patching Rule**: Extend lookup tables or helper trampolines ONLY inside unused zero-padding slack within an existing `PT_LOAD` segment's same 4KB page! **NEVER** overwrite `.eh_frame_hdr`, `.eh_frame`, `.gnu.hash`, or shift section offsets without full ELF relinking. Verify with `readelf -l -S` and live `/proc/<pid>/map_files` SHA-256.
3. **Media Codecs (`media_codecs_*_v2*.xml`)**:
   - Modern Android (Android 14–17 / Qualcomm C2) often ignores `media_profiles.xml` and reads `media_codecs_c2_*.xml` / `media_codecs_performance_*_v2*.xml`.
   - **Important**: `media.hwcodec` / `media.swcodec` parse codec XMLs at startup and immediately close the file descriptors, so XML files will NOT stay visible in `/proc/<pid>/fd` or `/proc/<pid>/maps`! To determine the active XML file, trace `/vendor/etc/media_codecs_c2.xml` (or `media_codecs.xml`) and follow its `<Include href="..."/>` tree matching the device's `ro.boot.product.vendor.sku` / SoC suffix.

## 5. Flagship SM8850 / Dual-IFE / LOFIC-DCG & Custom Provider Invariants

- **Dual-branch `82200002` skip with `exposeXiaomiFullSizeForQCFA=1`.** In `camera.qcom.core.so`, enabling this setting can skip population on both Front and Rear branches, dropping `org.codeaurora.qcamera3.quadra_cfa.availableStreamConfigurations (82200002)` and the `16320x12288` entries in `xiaomi.scaler.availableStreamConfigurations (81ba0000)`. Stock Camera can silently fall back from 200MP to 50MP. After enabling it, verify both tags and the full-size entries in `dumpsys media.camera`. If retaining the setting, patch both skip branches and recheck the metadata.
- **Dual-IFE width ceiling on SM8850.** A single IFE/IPP is limited to `14016 px`. Stock CamX splits 200MP (`16320x12288`) across two IFE stripes. Keep `camera.qcom.sm8850.so` stock. Spoofing `16384` breaks stock dual-IFE 200MP, and third-party `OpMode 0x0` still overflows CSID.
- **Keep `enableFullsizeQuadRaw=0` for dual-stream RAW.** Setting it to `1` zeros the lower half (`y >= height/2`) in dual-stream RAW14+RAW12 modes such as OV50X LOFIC+DCG.
- **Custom ODM provider and Adreno 840 SPIR-V.** Providers loaded by `/odm/bin/hw/vendor.qti.camera.provider-service_64` must link only against ODM-namespace libraries (`-lnativewindow -lvulkan -lbinder_ndk -llog -ldl`). Exclude `-landroid`. Flat-inline RAW fusion compute shaders and verify zero `OpFunctionCall` and zero `OpBitFieldUExtract` instructions to prevent odd-lane miscompilation.
- **CamX offline log bloat.** Set `enableTxtLogging=0`, `offlineLogNumber=0`, `xiaomiBinLogNumber=0`, and `xiaomiBinConfigLogNumber=0` in `camxoverridesettings.txt` to prevent 20–100+ GB of 50 MB `MiAECDebug_*.log` files under `/data/vendor/camera/offlinelog/`.
- **200MP & 50MP Optical ISZ Zoom Formula (`2× ISZ` vs `4× ISZ`) & HW-RMSC Selection.** Compute `ISZ_Zoom = FullSensorWidth / (OutputWidth × hBinning)` where `FullSensorWidth = max(OutputWidth × hBinning)`:
  - On **200MP 16-in-1 sensors (both 200MP Main and 200MP Tele/Periscope**, e.g. `S5KHP9`/`S5KHPE`/`S5KHP2`/`S5KHP3`/`LYT-901`, `FullW ≈ 16320`): `4080×4` (`bin=4×4`) = **1×**, `4080×2` (`bin=2×2`) = **`2× ISZ`**, and `4080×1` (`bin=1×1`) = **`4× ISZ`**. Always inspect and distinguish **both 2× ISZ and 4× ISZ**!
  - On **50MP Quad-Bayer sensors** (`FullW ≈ 8192`): `4096×2` (`bin=2×2`) = **1×**, `4096×1` (`bin=1×1`) = **`2× ISZ`**.
  - **On-Chip Hardware Remosaic (`HW-RMSC` / 片上硬件重排列) vs Non-RMSC**: 50MP (`2×2` Quad-Bayer) and 200MP (`4×4` Tetra²pixel) sensors physically group same-color pixels rather than standard RGGB Bayer; rearranging them back into RGGB is **Remosaic (RMSC)**. On Qualcomm CamX ISZ modes, **`Cap 33` (without `Cap 29`)** means the sensor's **on-chip hardware remosaic circuit** converts the output to standard RGGB Bayer before MIPI transmission (normal color out-of-box in MotionCam, e.g. Xiaomi 15 Ultra `LYT-900 M03` 2×, `HP9 M38` 2×, `HP9 M39` 4×), whereas **`Cap 29`** means on-chip remosaic is bypassed (raw Quad/Tetra² CFA expecting SoC ISP software remosaic → purple preview/checkerboard in direct-RAW apps). Verify PDAF stream presence (`hasPdafStream`) as well.
