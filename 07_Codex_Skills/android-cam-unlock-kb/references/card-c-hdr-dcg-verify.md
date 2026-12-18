# Card C: Hardware DCG / LOFIC Unlock & Pixel-Purity Verification (Stage 4–6)

> **Goal**: Distinguish REAL hardware DCG14/16 & LOFIC from fake 14-bit / DOL-HDR, verify true pixel purity on live Camera2 RAW16/YUV captures, pass the 2-pass adversarial `audit_gate.py --through live-verified`, and sync PR-ready docs back to `<KB_ROOT>`.

---

## Step 1 — Pre-Unlock Hardware HDR / DCG / LOFIC Verification (Zero Hallucination!)

Before attempting any DCG or LOFIC unlock on a live phone, verify against `<KB_ROOT>/hardware-database/BABY_QUICK_INDEX.md`:
1. **OmniVision (`OVX9000` / `OVX9100` / `OVX9500` / `OV50X`)**:
   - True on-chip `DCG14` requires single-stream `DT=0x2D` + `0x3823=0x06` + `0x5002=0x41/71/75` + `0x6A03=0x41` + `.so` `dcg combine` branch.
   - Plain `1×RAW14` (`0x3823=0x04, 0x5002=0x00`) is linear high-bit readout, NOT DCG.
   - `2×RAW10` (`0x3823=0x06, 0x5002=0x00`) is Split-DXG (combine OFF); `0x3823=0x84/C4` is Stagger2/3 DOL.
2. **Sony (`IMX989` / `IMX966` vs `IMX800` / `IMX866`)**:
   - **TRAP**: On `IMX989/966`, `0x3170/71/72=01/00/10` + `0x321C=02` is DCG16 (with `0x3172 = dcg_ratio`).
   - On `IMX800/866`, `0x3170/71=01/00` (2-exp) or `01/01` (3-exp) with **NO `0x3172`**, halved FLL, and separate CIT shutters (`0x0202`/`0x0224`/`0x3162`) is **DOL-HDR, NOT DCG**!
3. **Samsung (`S5KJN5` / `S5KHPE` / `S5KGN8`)**:
   - True composed RAW12 iDCG/DSG requires `0x0112=0x0C0C` + `0x021E`/`0x0262`/`0x0722` + `.so` DSG/iDCG proof. Do NOT trust `Cap_21` (`S5K3K1 M00` is plain 10-bit linear!).
4. **SmartSens (`STX9500U`) & Hardware LOFIC**:
   - Hardware LOFIC requires mode enum + independent LOFIC gain/floor register + single exposure (no separate short shutter). Never confuse `DCG+VS` (`0xBF89`) with hardware LOFIC.

---

## Step 2 — Live Pixel-Purity & Real DCG Proof (`cam2_oc_bench`)

Compile and push `<KB_ROOT>/04_内核驱动源码/oc_work/cam2_oc_bench.cpp` (NDK C++17: `-O2 -std=c++17 -lcamera2ndk -lmediandk -landroid -static-libstdc++`), run via `su 1000` (bypasses screen-lock USB prompts), and check:
1. **Live toggle round-trip**: `on -> status -> off -> status -> on`, wait for ALL Camera2 IDs to re-register after `vendor.camera-provider` restart, verify `/proc/<pid>/map_files` SHA-256 matches your deployed overlay.
2. **Real 14-bit / DCG16 Pixel Purity Proof (Reject Fake Left-Shifted 10-bit!)**:
   - **Fake 14-bit (`RAW10 << 4`)**: every pixel code is divisible by `16` (`step = 16`, max `16368`).
   - **True native RAW14 / DCG14/16**: minimum non-zero code step `== 1`, clean black level (e.g. `64`), monotonic ceiling change when changing DCG ratio (e.g. `16×` vs `4×`), clean shadow SNR lift with zero banding/bad lines.
3. **Per-Mode Live FPS & Frame Drops**: Record real `measuredFps`, `frameDrops`, dark floor, std, Bayer ratios, and real `overclockWalls` for every unlocked mode (both RAW and Video tracks).

---

## Step 3 — Mandatory 2-Pass Adversarial Live Gate & KB Sync (Stage 5–6)

1. Write `<WS>/06-verification.json` bound to exact `artifactSha256`, `capabilitiesSha256`, and `experimentsSha256`.
2. Pass the 2-pass adversarial gate (`ADVERSARIAL_PASS_1.json` + `ADVERSARIAL_PASS_2.json` both `PASS`):
   ```bash
   <PYTHON> <SKILL_DIR>/scripts/audit_gate.py --workspace <WS> --through live-verified --scope live-deploy --artifact <WS>/dist/<module>.zip
   ```
3. Sync PR-ready device bundle to `<KB_ROOT>/devices/<Brand>/<Model>/` (`device.json`, `capabilities.json`, `unlock-recipe.md`, `thought-chain.md`, `progress.md`) — **ZERO OEM `.bin`/`.so`/`.raw`/`.mcraw` binaries, ZERO personal paths!**
4. Run `<PYTHON> <KB_ROOT>/scripts/validate_hardware_db.py` (must exit `0`!).
