# Sony `IMX989` (and `IMX989lite` / `IMX966`) Register Reference

> **Sensor Class**: 1-inch 50.3MP Quad-Bayer Mobile Flagship CMOS (`8192×6144`, 1.6 µm native / 3.2 µm 2×2 binned, 3-trio C-PHY).
>
> **Verification Sources**:
> - Motorola MediaTek GPL drivers `imx989_mipi_raw`, `imx989lite_mipi_raw`, and `imx966_mipi_raw` ([`MotorolaMobilityLLC/vendor-mediatek-kernel_modules-mtkcam`](https://github.com/MotorolaMobilityLLC/vendor-mediatek-kernel_modules-mtkcam))
> - Live-hardware Vivo X90 Pro (`MT6985` / Dimensity 9200) DCG16 + ISZ experiments — see [Vivo X90 Pro device profile](../../../devices/vivo/X90-Pro/unlock-recipe.md) and [IMX989 DCG/ISZ Porting Manual](../../../02_X90_Pro_项目文档与参考资料/IMX989_DCG_ISZ_移植手册.md)
> - Cross-generation context: [Sony Common Register Map](../Common-Register-Map/README.md)

---

## 1. Core Control & Exposure/Gain Map (Big-Endian)

| Function | Register(s) | Notes |
|---|---|---|
| Frame counter | `0x0005` | 8-bit rolling frame counter |
| Mode select / Orientation / Group hold | `0x0100`, `0x0101`, `0x0104` | `0x0104=0x01` hold, `0x00` release |
| CSI signaling / Format / Lanes | `0x0111=0x03`, `0x0112/13`, `0x0114=0x02` | 3-trio C-PHY; `0x0A0A`=RAW10, `0x0E0E`=RAW14 |
| Temperature enable / read | `0x0138=0x01`, `0x013A` | Active in `IMX989` / `IMX966` |
| Ordinary CIT / AG / DG (Slot 0) | `0x0202/03`, `0x0204/05`, `0x020E/0F` | AG law: $\text{code} = 16384 - \lfloor 16384 \cdot 1024 / g \rfloor$ (1×–64× global) |
| Stagger Slot 1 (Mid) / Slot 2 (Short) | CIT `0x3162` / `0x0224`; AG `0x3164` / `0x0216`; DG `0x3166` / `0x0218` | 2-exp uses Slots `0, 2`; 3-exp uses Slots `0, 1, 2` |
| LBMF LUT Banks A / B / C (stride `0x30`) | CIT `0x0E10/40/70`; AG `0x0E12/42/72`; DG `0x0E14/44/74`; **FLL `0x0E18/48/78`** | Enabled via `0x0E00`; `0x3248=0x04` written on LBMF seamless switch |
| FLL / LLP / Auto-extend | `0x0340/41`, `0x0342/43`, `0x0350` | `0x0350` bit 0 enables auto-FLL extension |
| Long-exposure `CIT_LSHIFT` | **`0x3150`** (`IMX989`/`989lite`) · **`0x3160`** (`IMX966`) | Note the `0x3150 → 0x3160` shift between `IMX989` and `IMX966`! |
| Seamless / Fast Mode Switch | `0x3010` (`0x02` → `0x00`) | Cleared after frame counter advances |

---

## 2. Composed DCG16 (14-Bit Hardware Merge) — Cross-Verified on Live Silicon

Both Motorola's GPL `imx989` / `imx966` `custom17` mode tables and our live-bus Vivo X90 Pro (`I²C bus 2, addr 0x1A`) kernel helper agree byte-for-byte on the **Composed DCG 14-bit (`DT 0x2D`)** register set:

| Register | Composed DCG16 (`RAW14`) | Composed DCG4 (`RAW14`) | Split DCG (`2× RAW10`) | Function |
|---|---|---|---|---|
| `0x0112 / 0x0113` | `0x0E / 0x0E` | `0x0E / 0x0E` | `0x0A / 0x0A` | CSI-2 output bit-depth format (`14-bit` vs `10-bit`) |
| `0x321C` | `0x02` | `0x02` | `0x00` | Composed DCG output path selector |
| `0x3170` | `0x01` | `0x01` | `0x01` | DCG enable (`0x00` disables on-chip DCG merge) |
| `0x3171` | `0x00` | `0x00` | `0x00` | DCG sub-mode control |
| `0x3172` | **`0x10`** (16×) | **`0x04`** (4×) | `0x04` (4×) | `reg_addr_dcg_ratio` — conversion gain ratio (`16x` vs `4x`) |
| `0x7533` + `0xB804/B83C/B874` | `7533=01`, `B804=0093`, `B83C=009D`, `B874=00A7`, `7533=00` | same bracket | — | Analog DCGHDR companion block (`custom17` header) |

### Controlled Live-Hardware Verification (Vivo X90 Pro, Fixed AG `0x3C00`, RG14 Pipe)
1. **Ratio-Only Test (`0x3172`: `0x10 → 0x04`)**: Observed highlight ceiling dropped from **`15408`** to **`3900`** (with black level `64`): $(15408 - 64) / (3900 - 64) = 15344 / 3836 = \mathbf{4.000}$ exact!
2. **Enable-Only Test (`0x3170`: `0x01 → 0x00`, keeping `0x3172=0x10`)**: Disabling `0x3170` caused every code across 47 captured frames to collapse onto **multiples of 16** (max `16368`, effective 10-bit shifted left 4 bits); enabling `0x3170=0x01` restored **minimum code step 1** (true 14-bit fine shadow gradation up to `15408`)!

---

## 3. On-Chip Remosaic vs Native 4-Cell (`custom10` vs `custom11`)

At identical `4096×3072` center-crop geometry (`0x0900/01/02 = 00/11/0A`, Y start `0x0600`, digital X offset `0x0800`) on both `IMX989` and `IMX966`:
- **`0x3205 = 0x01, 0x3206 = 0x01`** → On-chip Remosaic HW Bayer (`FULL_CENTER_CROP`)
- **`0x3205 = 0x00, 0x3206 = 0x00`** → Native 4-Cell Quad Bayer (`RAW_4CELL_R`, `FULL_RAW_CENTER_CROP`)

---

## 4. Preview Clock & C-PHY Reference (`IMX989` 3567 Msps/trio)

- **VT PLL**: `0x0301=0x08`, `0x0303=0x02`, `0x0305=0x03`, `0x0306/07=0x013E`
- **OP PLL**: `0x030B=0x01`, `0x030D=0x04`, `0x030E/0F=0x02E7`
- **Manual C-PHY timing**: `0x0808=0x02`, `T3_PREPARE 0x084E/4F=0x001F`, `T3_LPX 0x0850/51=0x0019`
