# Card 0: Autonomous OTA Lookup, Partition Stream-Fetch & Camera Unpack

Use this card when the user gives you a **device name or codename** (e.g. `"Xiaomi 12S Ultra"` / `thor`) instead of an already-unpacked firmware folder.

---

## 1. Which Partitions Hold Camera Sensor Tables? (NEVER Download Full 6–8 GB OTA!)

Always stream-extract **ONLY** the camera-relevant partitions from `payload.bin` via HTTP Range (`ocs_ota.py fetch`):

| SoC Platform | Mandatory Partitions | What Lives Inside |
|---|---|---|
| **Qualcomm Snapdragon** (`qcom`, default — Xiaomi / Redmi / OnePlus / OPPO / vivo / Samsung) | **`vendor` + `odm`** | `com.qti.sensormodule.*.bin`, `com.qti.sensor.*.so`, `camera.qcom*.so`, `com.qti.chi.override.so`, `aispsensormodesettings.json` |
| **MediaTek Dimensity** (`mtk` — vivo / Redmi / OPPO / realme) | **`vendor` + `odm` + `vendor_dlkm`** | Kernel `imgsensor*.ko` (`vendor_dlkm`), `libmtkcam_metastore.so` & `libcam.halsensor*.so` (`vendor` / `odm`) |
| **Huawei / HarmonyOS** (`huawei`) | **`vendor` + `odm` + `product`** | AP/HISP camera libraries, sensor `.bin` / XML / ANCO configs |

> **NEVER waste time or disk space downloading `system`, `system_ext`, `my_bigball`, or the entire 6–8 GB `.zip`!**

---

## 2. Exact 3-Command Autonomous Pipeline (`ocs_ota.py`)

Create an outside-repo workspace (e.g. `G:\Xiaomi_<Model>_<codename>\`), then run these 3 deterministic commands in order:

### Step 0.1 — Look up Official OTA Recovery ZIP URL (`lookup`)
*(Skip if the user already gave you a direct OTA URL.)*

```bash
<PYTHON> <SKILL_DIR>/scripts/ocs_ota.py lookup --codename <codename> --region cn
# Or search by model name if unsure of codename:
<PYTHON> <SKILL_DIR>/scripts/ocs_ota.py lookup --query "12S Ultra" --region cn
```

Read `BEST_URL=...` from stdout.

### Step 0.2 — Extract ONLY Camera Partitions (`fetch` — Remote URL OR Already-Downloaded Local `.zip`)

- **From remote OTA URL (HTTP Range streaming — saves 80% bandwidth)**:
```bash
<PYTHON> <SKILL_DIR>/scripts/ocs_ota.py fetch \
  --url "<BEST_URL>" \
  --platform qcom \
  --out "<WORK_ROOT>/partitions"
```
- **From an already-downloaded local OTA `.zip` (NEVER extract `system.img` or all 35 partitions!)**:
```bash
<PYTHON> <SKILL_DIR>/scripts/ocs_ota.py fetch \
  --zip "<LOCAL_OTA.zip>" \
  --platform qcom \
  --out "<WORK_ROOT>/partitions"
```
*(Use `--platform mtk` for MediaTek devices to include `vendor_dlkm`.)*

### Step 0.3 — Auto-Unpack EROFS / EXT4 Camera Blobs (`unpack`)

```bash
<PYTHON> <SKILL_DIR>/scripts/ocs_ota.py unpack \
  --partitions "<WORK_ROOT>/partitions" \
  --out "<WORK_ROOT>/extracted"
```

This automatically uses fast read-only EROFS loop-mount (falling back to `fsck.erofs`) or EXT4 `debugfs` (zero root needed) to extract ALL real camera binaries (`com.qti.sensormodule.*.bin`, `com.qti.sensor.*.so`, `camera.qcom*.so`, MTK `imgsensor*.ko`) plus secondary OEM hint configs (`aispsensormodesettings.json`, vivo `sensormode-selector/*.json`, `camera_config*.xml`) into `<WORK_ROOT>/extracted/`.

> **Anti-Decoy Reminder**: Never stop at `extracted/config/*.json`! Always proceed to `ocs_atlas.py scan "<WORK_ROOT>/extracted"` to decode every `.sensormodule.*.bin`!

---

## 3. Hand Off Directly to Card 1 (`ocs_atlas.py scan`)

As soon as `unpack` prints `=== OCS_OTA UNPACK COMPLETE ===` with non-zero `module_bins`:
1. Return to **Card 1 (`SKILL.md`)** and run `ocs_atlas.py scan "<WORK_ROOT>/extracted" --out "<WORK_ROOT>/atlas_work/scan.json"`.
2. Continue straight through **Card 2** (or **Card 3** if a new container version is encountered) until `VERDICT=PASS` and `ocs_render.py` finishes!
