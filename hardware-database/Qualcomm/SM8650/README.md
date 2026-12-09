# Qualcomm SM8650 — Camera Platform Notes

## Overview
- SoC: Qualcomm SM8650 (Snapdragon 8 Gen 3, family codename `pineapple`).
- Camera stack: Qualcomm CamX / CHI exposed through camera device HAL `device@1.1/vendor_qti`.
- Vendor integration: Xiaomi / Redmi HyperOS camera on top of the Qualcomm CamX provider.

## Sensormodule Container
- On the Redmi K70 Pro (`manet`) reference unit, the `com.qti.sensormodule.<device>_<vendor>_<part>_<role>.bin` payloads use a QTI Chromatix container whose header magic is `QTI Chromatix Header` and whose version tuple reads 3.6.0.
- This container generation is not the CamX v6 layout targeted by the bundled v6 inspector, so FLL/LLP and register tables need a matching v3.6 decoder.

## Known Sensors On This Platform (reference unit)
- OFILM OVX8000 (wide/main, 50MP class, 14-bit binned output)
- OFILM OV50D40 (tele, 50MP class, 10-bit binned output)
- OFILM OV13B10 (ultra, 13MP class, 10-bit output)
- Sunny OV16A1Q (front, 16MP class, 10-bit binned output)

## Contribution Notes
- Draft device entries on this platform state measured Camera2 stream geometry and bit depth, and leave FLL/LLP and overclock results null until a matching container decode or live probe is completed.
