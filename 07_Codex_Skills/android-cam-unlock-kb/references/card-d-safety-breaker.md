# Card D: Live Failure Recovery & 3-Round Circuit Breaker

> **Goal**: Keep the test phone 100% safe and prevent local 35B models from getting stuck in endless debugging loops when a camera crashes, goes black, or hits an unknown/encrypted driver.

---

## 1. Instant 1-Command Safe Rollback (If Camera Crashes or Black-Screens)

Whenever a live test causes black preview, missing Camera2 IDs, or `vendor.camera-provider` crash loop, **STOP patching and roll back immediately**:

```bash
# Disable KSU overlay module / restore prop & restart camera provider
adb shell su -c "touch /data/adb/modules/<module_id>/disable"
adb shell su -c "resetprop --delete persist.vendor.camera.maxRAWSizes"
adb shell su -c "killall -9 android.hardware.camera.provider-service_64 vendor.qti.camera.provider-service_64 2>/dev/null || true"
```

Wait 5 seconds, then verify stock camera IDs return cleanly (`dumpsys media.camera` via `cam_recon.py`, NEVER piped to `head`!).

---

## 2. Grab ONLY the Critical 30 Lines of Crash Evidence

Do NOT dump 50 MB of unfiltered `logcat` into your context! Grab ONLY the camera crash signature:

```bash
adb shell su -c "logcat -d -t 200 | grep -iE 'camx|chi|sensormodule|crc|fatal|sigsegv|mtkcam|imgsensor|camera\.provider' | tail -n 30"
```

### Quick Symptom → Root Cause Map
| Logcat Signature | Root Cause | Immediate Fix |
|---|---|---|
| `CRC mismatch` / `Failed to load sensormodule` | `.bin` patched without recomputing CRC32 (v3) or CRC64 (v5/v6) | Recompute CRC using `qti_v6_inspect.py` / `ocs_atlas.py`; verify exact file size |
| Lens works in preview, crashes on switching mode | Shared `symbolID` modified in-place on CamX v6 | Revert in-place edit; clone/append dedicated payload per mode |
| Camera2 still hides 50MP/200MP after `maxRAWSizes=55` | Provider not restarted, or OEM HAL hardcodes whitelist in `camera.qcom.core.so` | Verify `getprop persist.vendor.camera.maxRAWSizes` == `55` after restart; record A/B/A failure in `04-experiments.json` before considering HAL patch |
| Green/magenta striping or dropped frames at high FPS | Hit real MIPI CSI-2 bandwidth or PGA GBW hardware wall | Back off FPS 5–10% until pixel-pure, record exact ceiling in `overclockWalls` |

---

## 3. Mandatory 3-Round Circuit Breaker (ZERO Infinite Loops!)

Track attempts on any single failure or unknown binary format:
- **Round 1**: Inspect the 30-line `logcat` / `audit_gate.py` `FAIL:` output; fix ONE variable only and re-test.
- **Round 2**: Cross-check `<KB_ROOT>/hardware-database/BABY_QUICK_INDEX.md` and `references/platform-and-pitfalls.md`; fix ONE variable and re-test.
- **Round 3**: Final targeted hypothesis test.
- **STOP after Round 3 fails!** Roll back the phone to clean stock state, write `<WS>/HANDOFF.md` containing:
  1. Device SoC, firmware build, sensor chip IDs, and exact failing stage (`baseline` / `inventory` / `capabilities` / `package` / `live-verified`);
  2. Exact 30-line `logcat` or `audit_gate.py` error lines;
  3. All 3 hypotheses tested and ruled out.
  Then **STOP cleanly** and hand `<WS>/HANDOFF.md` to the user / senior model (never loop for hours!).
