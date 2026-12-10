# OmniVision HDR combine and PWL register audit

**OV50X’s 1,697-record initialization does write `0x5Bxx`, `0x5Cxx`, and `0x5Exx`. It does not load the OX03C10/OX08B40 knee-point tables.** All five OV50X init writes on page `5E` lie above the automotive knee-data endpoint `5E84`. Across all 43 OV50X modes, only `5E82` and `5E83` intersect the automotive curve writes. Those two addresses occur in seven RAW10-primary modes, outside the M5/M16/M27/M41 RAW14+RAW10 family. Neither init nor any mode explicitly writes page `5F`, the automotive PWL formatter `431F`, or the three OX03C10 combine-control bases `5B80`, `5C00`, and `5C80`. [OV50X init](../ov50x/ov50x_17u_full.json#L3042) · [OV50X mode writes](../ov50x/ov50x_17u_full.json#L56255) · OX03C10 PWL tables (`corpus/sony/raw/ov_auto/drobotics_x5_libcam_sensor/ovx3cstd/inc/ovx3cstd_setting.h:2719`) · OX08B40 PWL tables (`corpus/sony/raw/ov_auto/drobotics_x5_libcam_sensor/ovx8bstd/inc/ovx8bstd_setting.h:3750`). ([scribd.com](https://www.scribd.com/document/1041964420/OX03C10-Product-Specification-a-CSP-Version-2-01-Omnivision))

**The 43 descriptors establish RAW10 and RAW14 image delivery configurations. They establish neither a RAW12 LOFIC stream nor a single-stream RAW16 three-way merge.** The most discriminating comparison is M5 against M40. Their 202 ordered sensor records are identical, including the 929-value payload. M5 declares full-size RAW14 **and** RAW10 images. M40 declares one full-size RAW10 image. A decoder that predicts the delivered image DT from `5002`, `4808`, `480E`, or `4813` alone fails this control. A hidden internal three-way combination remains unresolved. [M5 descriptors](../ov50x/ov50x_17u_full.json#L20380) · [M40 descriptors](../ov50x/ov50x_17u_full.json#L108085) · Prior binary comparison (`corpus/sony/astra_ov_audit.md:151`)

## 1. Audit coverage

I parsed the sensor-addressed C/H records, decoded the legacy OVX8B packed command format, expanded the three known-size sensor lens-correction bursts, and included resolvable runtime register writes. The comparator counts are **source inventories** across variants, including declared legacy, diagnostic, and alternative tables. A count does not mean one camera configuration executes every write. Serializer/deserializer registers, delays, gain-LUT *values*, and commented-out commands were excluded. In particular, the OVX8B packed writer constructs the address from bytes 2 and 3 and sends byte 5 as **one data byte**. OVX8B command decoder (`corpus/sony/raw/ov_auto/drobotics_x5_libcam_sensor/ovx8b/ovx8b_utility.c:343`) · Burst writer (`corpus/sony/raw/ov_auto/drobotics_x5_libcam_sensor/ovx8b/ovx8b_utility.c:462`) · Diagnostic writes (`corpus/sony/raw/ov_auto/drobotics_x5_libcam_sensor/ovx3cstd/ovx3cstd_utility.c:3292`)

| OV50X input | Ordered records | Distinct explicit addresses | `FFFF` payload records |
|---|---:|---:|---:|
| `initAndAuxTables["80208"]` | 1,697 | 1,552 | 2 |
| All 43 `modes[].regs` | 15,116 | 1,117 | 28 |
| Union | 16,813 | 2,522 | 30 |

Every mode’s parsed record count matched its `regCount`. All 30 `FFFF` records contain 929 values. I retained them for ordered comparisons and excluded their contents from the explicit-address intersection. The JSON does not establish a destination register for each payload value. All absence findings below have that boundary. [Init start](../ov50x/ov50x_17u_full.json#L110) · [First init payload](../ov50x/ov50x_17u_full.json#L8572) · [Second init payload](../ov50x/ov50x_17u_full.json#L9517) · [Modes start](../ov50x/ov50x_17u_full.json#L10458) · [Last mode](../ov50x/ov50x_17u_full.json#L112056)

| Comparator | Distinct comparator addresses counted | Shared with OV50X init | Shared with OV50X modes | Shared with OV50X union |
|---|---:|---:|---:|---:|
| OX03C10, legacy + std | 1,466 | 54 | 77 | **129** |
| OX08B40, legacy + std | 1,888 | 56 | 86 | **140** |
| OS08C10 | 646 | 44 | 75 | **117** |

For the line references below, `3H/3U` mean `corpus/sony/raw/ov_auto/drobotics_x5_libcam_sensor/ovx3cstd/inc/ovx3cstd_setting.h` and `corpus/sony/raw/ov_auto/drobotics_x5_libcam_sensor/ovx3cstd/ovx3cstd_utility.c`. `8H/8U` mean `corpus/sony/raw/ov_auto/drobotics_x5_libcam_sensor/ovx8bstd/inc/ovx8bstd_setting.h` and `corpus/sony/raw/ov_auto/drobotics_x5_libcam_sensor/ovx8bstd/ovx8bstd_utility.c`. `Common` means ovx3cstd/inc/ov_common_setting.h (`corpus/sony/raw/ov_auto/drobotics_x5_libcam_sensor/ovx3cstd/inc/ov_common_setting.h`). `J` means [ov50x_17u_full.json](../ov50x/ov50x_17u_full.json). Addresses and register bytes are hexadecimal. Line numbers, counts, and gain multipliers are decimal.

## 2. OX03C10 and OX08B40 exposure, timing, gain, and AWB

Both automotive drivers expose **three integration-time words and four gain paths**. HCG and LCG share the long-photodiode integration. SPD and VS have their own integration words. The AE array order is HCG, SPD, LCG, VS for gains. The AWB bank order by increasing address is HCG, LCG, SPD, VS. Confusing those two orders swaps SPD and LCG. Common lines 197–263 (`corpus/sony/raw/ov_auto/drobotics_x5_libcam_sensor/ovx3cstd/inc/ov_common_setting.h:197`) · OX08B40 definitions, lines 18–55 (`corpus/sony/raw/ov_auto/drobotics_x5_libcam_sensor/ovx8bstd/inc/ovx8bstd_setting.h:18`)

| Path | Integration, two bytes MSB first | Analogue gain, two bytes | Digital gain, three bytes | AWB words, in B / Gb / Gr / R order |
|---|---|---|---|---|
| HCG, LPD | `3501–3502` | `3508–3509` | `350A–350C` | `5280/5282/5284/5286` |
| LCG, LPD | Shares `3501–3502` | `3588–3589` | `358A–358C` | `5480/5482/5484/5486` |
| SPD | `3541–3542` | `3548–3549` | `354A–354C` | `5680/5682/5684/5686` |
| VS | `35C1–35C2` | `35C8–35C9` | `35CA–35CC` | `5880/5882/5884/5886` |

The driver writes the high and low exposure bytes explicitly. On OX03C10 the LCG gain calculation divides its target exposure by `hcg.line`. AWB defaults are `04 00` per color. The runtime AWB code uses SPD-specific color gains for the SPD bank and reuses LPD gains for VS. **Four independently addressed AWB banks do not imply four independently calculated white balances.** `Common` 16–49, 197–263. `3U` 2039–2055, 2137–2146, 2317–2323. `8U` 2316–2332, 2402–2411.

| Timing quantity | Address / width | Driver evidence |
|---|---|---|
| `HTS_DCG` | `380C–380D`, 16-bit | `Common` 28–31. `8H` 29–33 |
| `HTS_S` | `384C–384D`, 16-bit | Same definitions |
| `HTS_VS` | `388C–388D`, 16-bit | Same definitions |
| Separately named `HTS` | `386E–386F`, 16-bit access | `Common` 28. `3U` 1489 |
| `VTS` | `380E–380F`, 16-bit | `Common` 27. `8H` 29 |
| Effective line timing | Driver computes `HMAX = HTS_DCG + HTS_S + HTS_VS` | `3U` 653–668. `8U` 1138–1144 |

A literal OX08B40 timing patch writes `043D`, `020F`, `020A` to the three HTS words and `04F1` to VTS. This is direct evidence that `384C` and `388C` are independently programmed timing quantities on this sensor. ovx8b_setting.h lines 4353–4362 (`corpus/sony/raw/ov_auto/drobotics_x5_libcam_sensor/ovx8b/inc/ovx8b_setting.h:4353`)

### Gain encoding and actual callback clamps

Analogue gain encodes as `floor(gain × 16) << 4`. Unity is `01 00`, with a requested-gain step of `1/16×`. Digital gain uses `D = floor(gain × 1024)` and emits `D>>10`, the low byte of `D>>2`, and `(D&3)<<6`. Unity is `01 00 00`. The analogue encoder’s extra OR repeats bits already set by the shift. `3U` 2169–2186, 2210–2231. `8U` 2430–2451, 2471–2497.

| Sensor | HCG AG / DG minimum | LCG AG / DG minimum | SPD AG / DG minimum | VS AG / DG minimum | Maximum AG / DG |
|---|---|---|---|---|---|
| OX03C10 | `1 / 1` | `1 / 1` | **`4.25 / 1`** | `1 / 1` | `15.5 / 15.999` |
| OX08B40 | **`1 / 1.015625`** | `1.3125 / 1.015625` | `1 / 1` | `1.3125 / 1.015625` | `15.5 / 15.999` |

These are software clamps in multiplier units. In particular, OX08B40 defines a general digital minimum of `1`, but uses `LCG_VS_DGAIN_MIN` for **HCG** in both branches. OX03C10 uses module-dependent DCG line minima `10`, `16`, or `1`, SPD minimum `1`, VS code `0–32`, and a `VTS−12` budget. OX08B40 uses DCG/SPD minimum `2`, limits SPD against the HCG line count, applies VS code `0–35`, and budgets `VTS−13`. Both headers describe VS code zero as a physical half row. `3H` 25–37. `3U` 651, 677–681, 2306–2353. `8H` 89–99. `8U` 1136, 2755–2771, 2781–2831.

## 3. Automotive combine, knee LUT, and output formatting

OX03C10 aligns the captures, applies channel gains and combines the signals before PWL compression. Its documented HDR3 path combines long HCG, long LCG and very short LCG into a 20-bit linear value. HDR4 includes SPD and supports a 24-bit linear result. The manufacturer lists HDR3 PWL outputs of 12/14/16 bits and HDR4 PWL outputs of 12/14/16/20 bits. OX08B40’s product brief independently places HDR combine before PWL and lists uncompanded 24-bit and 12/14/16/20-bit PWL output. ([e2echina.ti.com](https://e2echina.ti.com/cfs-file/__key/communityserver-discussions-components-files/135/OX03C10_2D00_Preliminary_2D00_Specification_2D00_a_2D00_CSP_5F00_Version_2D00_1_2D00_1_5F00_WT.pdf?utm_source=openai#page=78))

### Registers that distinguish combine, companding, and transport

| Register | OX03C10 silicon meaning | Literal source evidence and OX08B40 comparison |
|---|---|---|
| `5000` | Bit 0 enables ISP processing. Other bits include latch controls. | OX03C10 HDR4 `8F` at `3H` 690, 1893. OX08B40 HDR3/HDR4 `87` at `8H` 1124, 2249. ([scribd.com](https://www.scribd.com/document/1041964420/OX03C10-Product-Specification-a-CSP-Version-2-01-Omnivision)) |
| `5001` | Bit 5 enables digital-gain operation, bit 4 includes SPD in combine, bit 2 selects split mode, bit 1 bypasses combine. | OX03C10 HDR4 `75` at `3H` 691, 1894. OX08B40 HDR3 `65`, HDR4 `75`, dual ROI `74` at `8H` 1125, 2250, 3430. The HDR3→HDR4 delta is exactly bit 4. Its OX08B40 interpretation as SPD inclusion is **[inferred]** from the same-sensor mode contrast and OX03C10 definition. ([scribd.com](https://www.scribd.com/document/1041964420/OX03C10-Product-Specification-a-CSP-Version-2-01-Omnivision)) |
| `5002` | Bits 7/6 enable PWL1/PWL0, bit 5 enables retiming, bits 4:0 enable statistics engines. | OX03C10 `7F` at `3H` 692, 1895. OX08B40 HDR3 and HDR4 both `7F`, dual ROI `FF` at `8H` 1126, 2251, 3431. On OX03C10, **bit 3 is statistics block 3**. ([scribd.com](https://www.scribd.com/document/1041964420/OX03C10-Product-Specification-a-CSP-Version-2-01-Omnivision)) |
| `5003` | Bit 5 enables combine, bit 3 its sync buffer, bit 2 lens correction, bit 1 HDR sync buffering. | OX03C10 `7A` at `3H` 1896, 2057. OX08B40 HDR3 `6A`, HDR4 `3A` at `8H` 1127, 2252. OX08B40 separately annotates bit 2 as LENC in ovx8b_setting.h line 4381 (`corpus/sony/raw/ov_auto/drobotics_x5_libcam_sensor/ovx8b/inc/ovx8b_setting.h:4381`). ([scribd.com](https://www.scribd.com/document/1041964420/OX03C10-Product-Specification-a-CSP-Version-2-01-Omnivision)) |
| `5B80`, `5C00`, `5C80` | Bases of three combine blocks. At `5B80`, bits 7:6 select L/M/S/VS output, bits 4:3 select the combine method, bits 1:0 select working mode. | OX03C10 HDR4 writes `08/08/00` at `3H` 2058–2060. OX08B40 HDR3 writes `C0/C0/C0` at `8H` 603, 667, 726. HDR4 writes `C8/C8/C0` at 1719, 1783, 1843. ([scribd.com](https://www.scribd.com/document/1041964420/OX03C10-Product-Specification-a-CSP-Version-2-01-Omnivision)) |
| `5B8E` | Inside the first combine block. The local OX03C10 comment explicitly identifies combine ISP control. | OX03C10 `60` at `3H` 2068 and legacy line 5276 (`corpus/sony/raw/ov_auto/drobotics_x5_libcam_sensor/ovx3c/inc/ovx3c_setting.h:5276`). OX08B40 `40` in HDR3, HDR4 and dual ROI at `8H` 606, 1722, 2896. This constant alone cannot distinguish those OX08B40 configurations. |
| `431F` | Bits 7:6 select 24-bit packing. Bit 5 enables PWL0 and bits 4:3 select its output precision. Bit 2 enables PWL1 and bits 1:0 select its precision. | OX03C10 `20` at `3H` 605, 1808. OX08B40 `20/20/24` for HDR3/HDR4/dual ROI at `8H` 527, 1615, 2789. The dual-ROI change accompanies `5002:7F→FF`. ([scribd.com](https://www.scribd.com/document/1041964420/OX03C10-Product-Specification-a-CSP-Version-2-01-Omnivision)) |

For OX03C10, first-output precision codes `00/01/10/11` select **12/14/16/20 bits**. Holding other fields at zero and enabling PWL0 yields formatter values `20/28/30/38`, respectively. **Only `20` is demonstrated by the cited OX03C10 HDR4 C tables.** The other three values are derived field encodings, not complete tested modes. The linear array in the OX03C10 std header is empty. The legacy OX08B40 linear and two-exposure arrays are empty too. Clearing a compression gate alone does not establish an operational uncompanded capture configuration. `3H` 3714–3715. ovx8b_setting.h lines 2111–2118 (`corpus/sony/raw/ov_auto/drobotics_x5_libcam_sensor/ovx8b/inc/ovx8b_setting.h:2111`). ([scribd.com](https://www.scribd.com/document/1041964420/OX03C10-Product-Specification-a-CSP-Version-2-01-Omnivision))

### Exact PWL table layout and profile differences

OX03C10 uses up to 33 knees. For entry `i = 0…32`, bank 0 stores the X-step exponent at `5E01+i`, bits 4:0, and the 20-bit Y increment in the three bytes starting at `5E22+3i`, high nibble first. The last increment occupies `5E82–5E84`. Bank 1 has the corresponding `5F` layout. `5E2F` is the middle byte of Y increment 4. A change there adjusts a curve coefficient. The local `OV_PWL0_1_2F` name alone would not reveal this. `Common` 57. `3H` 2721–2829, 2944–3076, 3078–3210. ([scribd.com](https://www.scribd.com/document/1041964420/OX03C10-Product-Specification-a-CSP-Version-2-01-Omnivision))

| Sensor / actual overlay | Writes on `5E` / `5F` | `5E01 / 5E21 / 5E2F / 5E84` | Exact C/H table lines |
|---|---:|---|---|
| OX03C10 Sunny 24-bit | `109 / 109` | `09 / 16 / 01 / 40` | `3H` 2719–2940. Legacy `ovx3c_setting.h` 5929–6150 |
| OX03C10 Sunny standard | `133 / 133` | `08 / 12 / 00 / 40` | `3H` 2942–3211. Legacy 6153–6422 |
| OX03C10 OF standard | `133 / 109` | `08 / 12 / 01 / 20` | `3H` 3213–3457. Legacy 6424–6668 |
| OX08B40 legacy 20-bit | `133 / 109` | `08 / 12 / 01 / 20` | ovx8b_setting.h lines 5475–5718 (`corpus/sony/raw/ov_auto/drobotics_x5_libcam_sensor/ovx8b/inc/ovx8b_setting.h:5475`) |
| OX08B40 std 20-bit | `109 / 109` | `08 / 12 / 00 / 40` | `8H` 3750–3969 |
| OX08B40 legacy / std 24-bit | `133 / 0` | `09 / 16 / 01 / 40` | Legacy `ovx8b_setting.h` 5720–5854. `8H` 3971–4105 |

The two OX08B40 **20-bit** profiles genuinely differ. The **24-bit overlay** omits bank 1, but the preceding HDR4 base table already writes it, including `5F01=08` and `5F84=FF`. Sparse overlays preserve preceding register state. OX03C10 std chooses Sunny 24-bit or OF standard. The legacy OX03C10 utility also has a Sunny standard branch. Both std utilities describe **12-bit Bayer output** while selecting a 20- or 24-bit PWL-domain configuration. Their `PWL_24BIT` flag therefore does not establish 24-bit CSI transport. `3U` 729–733, 1046–1056. `8U` 971–1006, 1193–1199. `8H` 1984–2200. Legacy OX03C10 dispatch (`corpus/sony/raw/ov_auto/drobotics_x5_libcam_sensor/ovx3c/ovx3c_utility.c:2405`) · Legacy OX08B40 dispatch (`corpus/sony/raw/ov_auto/drobotics_x5_libcam_sensor/ovx8b/ovx8b_utility.c:1630`)

### CSI transport evidence

| Source | Verified transport evidence |
|---|---|
| OX03C10 HDR4 24-MHz table | `3012=41`, `4800=04`, `480A=22`, `4813=E4`, `4814=2A`, `4837=28`, `484B=47`, `484F=00`, `4887=51`. Table comment identifies PWL12. The OX03C10 spec defines `4813` as four two-bit VC selectors and `4814[5:0]` as a manual DT field with a separate select bit. Reading `4814=2A` alone gives the wrong conclusion about the delivered image. `3H` 1512, 1561, 1848–1855. ([scribd.com](https://www.scribd.com/document/1041964420/OX03C10-Product-Specification-a-CSP-Version-2-01-Omnivision)) |
| OX08B40 HDR4 | `3012=41`, `4800=04`, `4808=07`, `480A=22`, `4813=E4`, `4814=2A`, `4837=07` followed later by `4837=0E`. Dual ROI changes `4813` to `C9`. `8H` 1377, 1658–1668, 2513, 2833–2836. |
| Receiver-side RAW12 confirmation | Explicit serializer/deserializer routes map VC0 image DT `2C`. These are separate I²C targets. They establish the configured transport route without assigning a sensor DT meaning to a SerDes address. OX03C10 route lines 493–494 (`corpus/sony/raw/ov_auto/drobotics_x5_libcam_sensor/ovx3c/inc/ovx3c_setting.h:493`) · OX08B40 route line 1659 (`corpus/sony/raw/ov_auto/drobotics_x5_libcam_sensor/ovx8b/inc/ovx8b_setting.h:1659`) |

Both manufacturers’ sensor briefs and the OX03C10 field definitions support wider outputs. The supplied automotive drivers establish a working PWL12 configuration. A complete local RAW14/16/20 sensor-and-receiver setup, including packet capture or verified packing, remains unverified. ([ovt.com](https://www.ovt.com/products/ox03c10/?utm_source=openai))

## 4. Security and global-shutter comparators

| Sensor | Chip ID evidence | Exposure and gain evidence | ISP and transport evidence |
|---|---|---|---|
| **OS08A20** | `300A/B/C = 53/08/41`. Utility compares each byte. Header lines 14–16 (`corpus/sony/raw/ov_auto/drobotics_x5_libcam_sensor/os08a20/inc/os08a20_setting.h:14`) · Utility lines 74–91 (`corpus/sony/raw/ov_auto/drobotics_x5_libcam_sensor/os08a20/os08a20_utility.c:74`) | DOL2 explicitly labels long gain `3508:3509=0080`, long exposure `3501:3502=0462`, short gain `350C:350D=0080`, short exposure `3511:3512=0010`. Overlay includes `3400=00`, `3025=02`, `3425/3428=00`, `3406=08`, `3408=01`, `3661=07`, `381C=08`, `3833=01`, `4813=98`, `486E=07`. Header lines 436–459 (`corpus/sony/raw/ov_auto/drobotics_x5_libcam_sensor/os08a20/inc/os08a20_setting.h:436`) | `4809=2B` is explicitly commented RAW10. The RAW12 branch writes `4809=2C` and `3660=D3`. Baseline `4813=90` is commented VC0. ISP `5000/01/04/05=89/42/40/00`. DOL2 additionally clears `3660[0]` and sets `3821[5]`. Header lines 191–213 (`corpus/sony/raw/ov_auto/drobotics_x5_libcam_sensor/os08a20/inc/os08a20_setting.h:191`) · Utility lines 161–202 (`corpus/sony/raw/ov_auto/drobotics_x5_libcam_sensor/os08a20/os08a20_utility.c:161`) |
| **OS08C10** | Local header defines `300A/B/C`. The D-Robotics bring-up example checks `300A=53`. **A verified full three-byte expected value is missing from the requested C/H.** Header lines 14–16 (`corpus/sony/raw/ov_auto/drobotics_x5_libcam_sensor/os08c10/inc/os08c10_setting.h:14`). ([developer.d-robotics.cc](https://developer.d-robotics.cc/x5_sdk_doc_v2.0.0/en/multimedia_development/isp_tuning_guide/OmniVision_sensor_bringup.html?utm_source=openai)) | `USE_DAG_HDR=1` selects the 1620-Mbps two-lane RAW12 table, whose header comment says DAG HDR despite `linear` in the symbol. The callback copies `3500–02` to `3540–42`. It limits the AG LUT index to 0–32, writes its masked word to `3548–49`, and writes that encoded word shifted left three bits to `3508–09`. The separate DOL2 array has the OS08A20-style long/short addresses. The selected DAG init path loads the 1620 table. Dispatch lines 31, 76–90 (`corpus/sony/raw/ov_auto/drobotics_x5_libcam_sensor/os08c10/os08c10_utility.c:76`) · Gain lines 282–319 (`corpus/sony/raw/ov_auto/drobotics_x5_libcam_sensor/os08c10/os08c10_utility.c:282`) · Exposure lines 344–374 (`corpus/sony/raw/ov_auto/drobotics_x5_libcam_sensor/os08c10/os08c10_utility.c:344`) · DOL2 table (`corpus/sony/raw/ov_auto/drobotics_x5_libcam_sensor/os08c10/inc/os08c10_setting.h:1323`) | Selected DAG table writes `480E=04`, `481B=40`, `481F=30`, `4823=40`, `4837=09`, `4850=42`, `4880/81=00/00`, `4884=09`, `488B=10`, then `4800=04`, `4815=40`, `4816=12`. ISP includes `5000=DF`, `5002=00`, `5003=40`, `5004=00`, `5005=40`, `5006=00`, `5074=D3`. Its source inventory gives zero writes on pages `5B–5F`. DAG table (`corpus/sony/raw/ov_auto/drobotics_x5_libcam_sensor/os08c10/inc/os08c10_setting.h:1557`) · MIPI and ISP lines 1795–1859 (`corpus/sony/raw/ov_auto/drobotics_x5_libcam_sensor/os08c10/inc/os08c10_setting.h:1795`) |
| **OX05B1S** | WavesVision defines a 24-bit read at `300A`, expected `580542`, and checks it in probe. ox05b1s.h lines 19–20 (`corpus/sony/raw/ov_auto/wavesvision_ox05b1s/ox05b1s.h:19`) · Probe lines 1342–1347 (`corpus/sony/raw/ov_auto/wavesvision_ox05b1s/ox05b1s.c:1342`) | WavesVision declares exposure `3500`/24-bit, AG `3508`/16-bit, DG `350A`/24-bit. D-Robotics runtime updates the low two exposure bytes `3501–02`, and its init also seeds `3541–42=0008`. Its `DOL2_M` stream-start case contains commented-out operations. That second exposure seed is insufficient evidence of a working four-channel combine or PWL mode. WavesVision definitions (`corpus/sony/raw/ov_auto/wavesvision_ox05b1s/ox05b1s.h:26`) · D-Robotics init lines 126–140 (`corpus/sony/raw/ov_auto/drobotics_x5_libcam_sensor/ox05b1s/inc/ox05b1s_setting.h:126`) · DOL2 case lines 321–330 (`corpus/sony/raw/ov_auto/drobotics_x5_libcam_sensor/ox05b1s/ox05b1s_utility.c:321`) | `5000=6E`, `5001=00`, `500A=00`, `5080–83=00`. WavesVision defines `5000[0…6]` as pre-ISP, WB gain, OTP, DPC, RAW bin, window, ISP. It sets `3010[7:4]` to the lane count, accepting 2 or 4, and advertises 10-bit Bayer media-bus formats. D-Robotics four-lane init writes `4837=10`, later `1A`. ISP bits (`corpus/sony/raw/ov_auto/wavesvision_ox05b1s/ox05b1s.h:64`) · Lane writer (`corpus/sony/raw/ov_auto/wavesvision_ox05b1s/ox05b1s.c:291`) · Formats (`corpus/sony/raw/ov_auto/wavesvision_ox05b1s/ox05b1s.c:536`) · WavesVision common table (`corpus/sony/raw/ov_auto/wavesvision_ox05b1s/ox05b1s_regs_common.h:970`) · D-Robotics MIPI writes (`corpus/sony/raw/ov_auto/drobotics_x5_libcam_sensor/ox05b1s/inc/ox05b1s_setting.h:3260`) · Final clock-period write (`corpus/sony/raw/ov_auto/drobotics_x5_libcam_sensor/ox05b1s/inc/ox05b1s_setting.h:3388`) |

**[inferred] OS08C10 supplies a concrete precedent for equal integration times and different gain words on an HDR path.** It weakens any inference that OV50X’s three equal exposure seeds necessarily represent three staggered shutter times. OV50X seeds `3500–02`, `3540–42`, and `3580–82` to `00 00 80` in every mode. The prior callback audit also found that M5 uses a common line count and calculates separate gains. The mobile banks’ physical identities still require independent evidence. [OV50X seed records](../ov50x/ov50x_17u_full.json#L11466) · Prior callback audit (`corpus/sony/astra_ov_audit.md:84`)

## 5. OV50X page-by-page intersection

`I/M` counts distinct OV50X addresses in init and in the union of all modes. Each comparator cell gives **comparator addresses / shared with init / shared with modes**. An address present in both OV50X sets counts in both columns. A zero in a shared column means an empty exact-address intersection. The underlying evidence spans `J` 110–10456 and 10458–114036, the automotive arrays cited above, the common AE/AWB tables, and the OS08C10 linear, DOL2 and DAG tables. [OV50X raw tables](../ov50x/ov50x_17u_full.json#L110) · OS08C10 table inventory (`corpus/sony/raw/ov_auto/drobotics_x5_libcam_sensor/os08c10/inc/os08c10_setting.h:28`)

| Page | OV50X I/M | OX03C10 | OX08B40 | OS08C10 |
|---|---:|---:|---:|---:|
| `32` | 4/4 | 9/0/2 | 9/0/2 | 2/0/0 |
| `35` | 22/26 | 31/2/13 | 31/2/13 | 21/4/15 |
| `38` | 4/54 | 51/1/28 | 47/1/26 | 47/2/34 |
| `3B` | 0/23 | 30/0/9 | 30/0/8 | 0/0/0 |
| `3E` | 11/1 | 0/0/0 | 0/0/0 | 0/0/0 |
| `3F` | 0/11 | 0/0/0 | 0/0/0 | 0/0/0 |
| `48` | 13/5 | 8/2/1 | 11/3/2 | 15/3/2 |
| `50` | 2/11 | 33/1/5 | 29/1/5 | 13/1/4 |
| `51` | 18/0 | 0/0/0 | 0/0/0 | 0/0/0 |
| `52` | 90/10 | 29/8/0 | 32/10/1 | 12/8/1 |
| `53` | 5/13 | 0/0/0 | 0/0/0 | 7/0/0 |
| `54` | 18/0 | 27/3/0 | 34/4/0 | 2/0/0 |
| `55` | 90/9 | 1/0/0 | 0/0/0 | 0/0/0 |
| `56` | 5/13 | 29/1/0 | 34/2/2 | 0/0/0 |
| `57` | 18/0 | 1/0/0 | 0/0/0 | 21/0/0 |
| `58` | 90/9 | 29/8/0 | 34/10/0 | 29/4/0 |
| `59` | 5/13 | 1/1/0 | 0/0/0 | 0/0/0 |
| `5A` | 0/0 | 0/0/0 | 195/0/0 | 0/0/0 |
| `5B` | 5/12 | 155/2/0 | 125/2/0 | 0/0/0 |
| `5C` | 5/0 | 186/5/0 | 119/4/0 | 0/0/0 |
| `5D` | 1/0 | 53/1/0 | 43/1/0 | 0/0/0 |
| `5E` | 5/12 | 133/0/2 | 133/0/2 | 0/0/0 |
| `5F` | 0/0 | 133/0/0 | 109/0/0 | 0/0/0 |
| `62` | 4/2 | 0/0/0 | 256/4/2 | 0/0/0 |
| `63` | 0/3 | 0/0/0 | 128/0/0 | 0/0/0 |

### The actual OV50X writes on the disputed ISP pages

| Page | Every OV50X init address/value | OV50X mode addresses | Exact automotive overlap |
|---|---|---|---|
| `50` | `5004=01`, `5015=05` | `5000–03`, `5016–17`, `5074`, `50AE–B1` | Both automotive sensors share `5000–04` and `5074` across the union. `5002` is **mode-written**. `J` 1337, 1342, 12241–12256, 20183, 22186. |
| `5B` | `5B13/14/15=FE/FE/FE`, `5B41=00`, `5B60=7A` | `5B02–03`, `05–06`, `08–09`, `21–22`, `24–25`, `27–28` | Only `5B41` and `5B60`. Both lie below the documented first OX03C10 combine base. `J` 3042–3062, 56195 onward. ([scribd.com](https://www.scribd.com/document/1041964420/OX03C10-Product-Specification-a-CSP-Version-2-01-Omnivision)) |
| `5C` | `5C95=5C`, `5C97/98/99=04/04/04`, `5CC0=10` | None | All five intersect OX03C10. OX08B40 shares the first four. These are genuine overlaps inside the OX03C10 third combine block. OX03C10 writes `80/60/40/80/20` at these five addresses. `J` 3067–3087. `3H` 2159, 2161–2163, 2310. ([scribd.com](https://www.scribd.com/document/1041964420/OX03C10-Product-Specification-a-CSP-Version-2-01-Omnivision)) |
| `5D` | `5D4B=42` | None | Both share `5D4B`. OV50X’s runtime AWB range `5D60–67` is absent from init and all mode arrays. `J` 3092. `3H` 2667. Prior AWB callback (`corpus/sony/astra_ov_audit.md:187`) |
| `5E` | `5E93/94/95=FE/FE/FE`, `5EC1=00`, `5EE0=7A` | `5E82–83`, `85–86`, `88–89`, `A1–A2`, `A4–A5`, `A7–A8` | Only `5E82–83` intersect the programmed automotive knee data. `5E85` does fall inside the OX03C10 *block address range*, one byte past the last knee datum. Neither automotive overlay writes it. `J` 3097–3117, 56255–56270. `3H` 3344–3346. `8H` 4102–4104. ([scribd.com](https://www.scribd.com/document/1041964420/OX03C10-Product-Specification-a-CSP-Version-2-01-Omnivision)) |
| `5F` | None | None | No explicit OV50X writes anywhere on this page. Both automotive families program it. `J` 110–10456, 10458–114036. `3H` 3078–3210. `8H` 3860–3968. |

OV50X repeats a more specific pattern: **every init address/value on `5B` recurs at address `+0380` on `5E`**, and the twelve mode offsets on those pages have the same displacement. For example, M23 writes `07/0A` at both `5B02–03` and `5E82–83`. **[inferred]** These observations favor two related OV50X parameter blocks over an identification of `5E82–83` as the tail of an automotive PWL upload. The repeated pattern does not identify the blocks’ physical function. [Init pair](../ov50x/ov50x_17u_full.json#L3042) · [M23 first pair](../ov50x/ov50x_17u_full.json#L56195) · [M23 second pair](../ov50x/ov50x_17u_full.json#L56255)

### Interpretation of the individual OV50X registers

| OV50X register | Direct OV50X evidence | Cross-chip conclusion |
|---|---|---|
| `5002` | `40` in 32 modes. `75` in M4/7/15/18/26/29. `7D` in M5/16/27/40/41. `75→7D` sets bit 3. `J` 12251, 20183, 22186. | **[inferred]** Candidate mode-dependent ISP control. OX03C10 identifies this bit as statistics enable. All three OV50X values already have bit 6 set. Its observed transitions supply no positive identification of an OV50X PWL-enable or LOFIC-enable bit. ([scribd.com](https://www.scribd.com/document/1041964420/OX03C10-Product-Specification-a-CSP-Version-2-01-Omnivision)) |
| `4808` | `54` in the 32-mode group and `43` in the other eleven. `J` 12041, 19973. | OX03C10 documents wake-up delay. OX08B40 HDR4 writes `07` at `8H` 1659. **[inferred]** A timing/transport association is plausible. A RAW14 DT selector is unverified. ([scribd.com](https://www.scribd.com/document/1041964420/OX03C10-Product-Specification-a-CSP-Version-2-01-Omnivision)) |
| `480E` | `01` in M8/9/10/19/20/21. `02` in M5/16/27/40/41. `00` elsewhere. `J` 12046, 21981, 26995. | OX03C10 documents second-image/DT functions at bits 2/3 and reserves bits 1:0. OS08C10 DAG writes `04` at header line 1795. **[inferred]** OV50X’s changing low bits deserve a transport probe. The automotive bit assignments cannot explain `00/01/02`. ([scribd.com](https://www.scribd.com/document/1041964420/OX03C10-Product-Specification-a-CSP-Version-2-01-Omnivision)) |
| `4813` | `10/50`, with the same grouping as `4808=54/43`. `J` 12051, 19983. | OX03C10 documents four VC selectors and writes `E4`. OX08B40 dual ROI writes `C9`. OS08A20 comments `90` as VC0 and writes `98` in DOL2. **[inferred]** VC routing is a credible probe hypothesis. M5/M40 prevent a unique stream-layout decode. `3H` 1850. `8H` 2835. `os08a20_setting.h` 193, 457. ([scribd.com](https://www.scribd.com/document/1041964420/OX03C10-Product-Specification-a-CSP-Version-2-01-Omnivision)) |
| `3E81` | `10` in M4/5/15/16/26/27/40/41, `12` in M7/18/29, `00` elsewhere. `J` 11891, 19823, 25802. | No comparator writes on page `3E`. Its association with the OV50X mode family is direct. A physical combine-stage identity is unresolved. |
| `3F1F` | `20` in M5/6/16/17/27/28/40/41, `00` elsewhere. `J` 11901, 21836. | No comparator writes on page `3F`. Its `20` group includes RAW10+RAW10 modes as well as RAW14+RAW10. **[inferred]** It cannot identify 14-bit output by itself. Stream families (`corpus/sony/astra_ov_audit.md:95`) |
| `5D60–67` | No static-table writes. The prior OV50X ELF audit traces `FillAutoWhiteBalanceSettings` to four high-byte-first B/G/G/R words scaled by 1024. Callback evidence (`corpus/sony/astra_ov_audit.md:187`) | OX03C10 uses `5D60–61` for an LFM SPD difference-threshold coefficient and writes `03 40` there. Its per-channel AWB words live on `52/54/56/58`. **This is a concrete example of different register functions at the same numerical address.** `3H` 2664–2665. `Common` 197–233. ([scribd.com](https://www.scribd.com/document/1041964420/OX03C10-Product-Specification-a-CSP-Version-2-01-Omnivision)) |
| `62E0 / 6380` | `02/01` in the 32-mode group, `03/03` in the other eleven. `J` 12291, 12301, 20223, 20233. | OX08B40’s optional SN120 correction writes 192-byte tables at `5A20`, `6200`, `62C0`. The last covers **`62C0–637F`**, including `62E0` as D65 lens-correction data. `6380` is the very next byte, outside the burst. **[inferred]** This collision supplies no evidence that either OV50X address controls HDR merge. Bases (`corpus/sony/raw/ov_auto/drobotics_x5_libcam_sensor/ovx8b/inc/ovx8b_setting.h:75`) · D65 byte at `62E0` (`corpus/sony/raw/ov_auto/drobotics_x5_libcam_sensor/ovx8b/inc/ovx8b_setting.h:4443`) · Burst dispatch (`corpus/sony/raw/ov_auto/drobotics_x5_libcam_sensor/ovx8b/ovx8b_utility.c:1595`) |

## 6. Verdict and live-hardware probes

| Proposition | Verdict |
|---|---|
| OV50X explicitly uploads the known automotive PWL curve in stock init or the 43 mode arrays | **Ruled out for the explicit address records.** No `5E01–5E21` exponent sequence, no full `5E22–5E84` increment series, no `5F` bank, and no `431F` formatter write. `J` 110–10456, 10458–114036. `3H` 2719–3457. `8H` 3750–4105. |
| OV50X retains the complete automotive combine/PWL register architecture | **Unsupported.** Five real OX03C10 combine-range collisions on `5C` merit attention, but the three block bases and the programmed curve are absent. The `5D60` function demonstrably differs. A relocated, fixed-function, reset-default, or indirectly configured pipeline remains possible. [OV50X init](../ov50x/ov50x_17u_full.json#L3067) · OV50X AWB callback (`corpus/sony/astra_ov_audit.md:187`). ([scribd.com](https://www.scribd.com/document/1041964420/OX03C10-Product-Specification-a-CSP-Version-2-01-Omnivision)) |
| Stock Xiaomi declares a 12-bit LOFIC image or a single RAW16 three-way image | **Ruled out among these 43 image descriptors.** Image DTs are `2B` and `2D`, with declared image widths of 10 and 14 bits. M5/M16/M27/M41 declare a full-size RAW14 image plus a full-size RAW10 image. A `decFmt` value of 16 in the host descriptor does not change those per-stream fields. [M5 descriptor](../ov50x/ov50x_17u_full.json#L20380) · All-mode descriptor audit (`corpus/sony/astra_ov_audit.md:90`) |
| OV50X internally combines DCG+LOFIC into one of those streams, or samples LOFIC internally at 12 bits | **Unresolved.** Three programmed AE banks, a common M5 line count, separate gain calculations, and OTP CG/LOFIC ratios support multiple signal paths. They do not measure internal ADC precision or identify the contributors to each output image. AE evidence (`corpus/sony/astra_ov_audit.md:84`) · OTP ratio derivation (`corpus/sony/astra_ov_audit.md:200`) |

| Priority | Live probe | Discriminating observation |
|---:|---|---|
| 1 | Capture CSI packet headers and payload lengths for **M4, M5, M6 and M40**. Record VC, DT, word count, line count and frame association before ISP processing. | M5/M40 control for identical sensor tables. This resolves whether their differing host descriptors correspond to different wire output, receiver selection, or runtime sensor programming. [M4](../ov50x/ov50x_17u_full.json#L18387) · [M5](../ov50x/ov50x_17u_full.json#L20380) · [M40](../ov50x/ov50x_17u_full.json#L108085) |
| 2 | Trace sensor-bus transactions from reset through first stable frame, including `3288`, both init `FFFF` payloads, mode payloads where present, and AE/AWB callbacks. | Identifies the bus transactions represented by the opaque records and any configuration missing from the static arrays. M26/M27 provide a comparison without the mode payload prefix. [Init payload](../ov50x/ov50x_17u_full.json#L8572) · Prior ordered comparison (`corpus/sony/astra_ov_audit.md:149`) |
| 3 | On a calibrated light ramp, hold integration fixed and perturb one supported gain bank at a time through the existing control path. Measure both images’ black level, slope, noise and saturation. | A response confined to one DT identifies a separately routed contribution. A reproducible slope or saturation change in the same delivered image across multiple bank perturbations would support an internal combination. [Gain seeds](../ov50x/ov50x_17u_full.json#L11466) · Callback evidence (`corpus/sony/astra_ov_audit.md:84`) |
| 4 | Compare `5002`, `480E`, `4813`, `3E81`, `3F1F`, `62E0` and `6380` against the captured VC/DT and measured response. Compare the repeated `5B`/`5E` coefficients in M23 and M31 separately. | Distinguishes packet routing, statistics changes, and pixel-transfer changes. A measured and repeatable knee in raw code versus illumination would support companding. A register correlation or a 16-bit host buffer alone cannot establish it. [OV50X M5 writes](../ov50x/ov50x_17u_full.json#L21981) · [Repeated coefficients](../ov50x/ov50x_17u_full.json#L56195) |

The audit was read-only. The outstanding evidence gaps are a full OS08C10 chip-ID comparison, independently documented OX08B40 bitfields for every combine control, the destinations of the OV50X opaque payloads, and a sensor-side packet and radiometric capture.
