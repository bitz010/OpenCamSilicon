# Samsung `S5KHPE` (200MP Periscope Telephoto)

> Deployed on **Xiaomi 17 Ultra** (`nezha`, Camera ID `4`, `semco_s5khpe_tele_i`, `16320×12288` active array, 3-trio C-PHY).

## Key Verified Hardware Findings
- **Dual-IFE 200MP Invariant on Qualcomm SM8850**: Single-IFE/IPP hardware width ceiling is `14016 px` (`< 16320`). Stock CamX relies on `16320 > 14016` to trigger 2-stripe dual-IFE processing in Stock Camera (`10 fps` native 200MP). Patching `camera.qcom.sm8850.so` to fake `16384` breaks Stock Camera 200MP (cropped/corrupted output) while third-party `OpMode 0x0` still overflows CSID. Always keep stock `camera.qcom.sm8850.so` untouched.
- **Full CamX v6 & Register Audit**: [lens_1_s5khpe_200mp_tele.report.md](lens_1_s5khpe_200mp_tele.report.md)
