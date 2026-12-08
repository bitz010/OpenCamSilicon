# Qualcomm SM8550 (Snapdragon 8 Gen 2) Camera Platform Notes

- **SoC Vendor**: Qualcomm
- **SoC Codename**: `SM8550` (`kalama`)
- **Camera HAL Stack**: Qualcomm CamX / CHI (`*.sensormodule.*.bin` + `com.qti.sensor.*.so`)

## Known Platform Baseline & Contribution Callout

- Shares Qualcomm CamX `persist.vendor.camera.maxRAWSizes=55` RAW size unlock mechanism (always verify via live single-variable A/B/A test first).
- Verify whether the target ROM uses CamX v6 Chromatix binary format (`QTI Chromatix Header`) before decoding; record exact container version in `thought-chain.md`.

## Verified Devices

- *No devices merged yet — contributions welcome via Pull Request following [CONTRIBUTING.md](../../../CONTRIBUTING.md)!*
