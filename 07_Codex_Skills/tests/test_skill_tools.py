#!/usr/bin/env python3
"""Comprehensive v7.2 synthetic regression tests parametrized across BOTH standalone & KB skills."""

from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
import zlib


SKILLS_ROOT = Path(__file__).resolve().parent.parent
SKILL_DIRS = [
    SKILLS_ROOT / "android-cam-unlock-standalone",
    SKILLS_ROOT / "android-cam-unlock-kb",
]
STANDALONE_SCRIPTS = SKILL_DIRS[0] / "scripts"
sys.path.insert(0, str(STANDALONE_SCRIPTS))

import cam_recon  # noqa: E402
import elf_arm64_inspect  # noqa: E402
import qti_v6_inspect  # noqa: E402


SYNTH_DUMPSYS = """
== Camera HAL device device@1.1/vendor_qti/0 (v1.3) static information: ==
      android.lens.facing (50005): byte[1]
        [BACK ]
      android.scaler.availableStreamConfigurations (d000a): int32[16]
        [32 4000 3000 OUTPUT ]
        [37 4000 3000 OUTPUT ]
        [35 3840 2160 OUTPUT ]
        [35 1920 1080 OUTPUT ]
      android.control.availableHighSpeedVideoConfigurations (10023): int32[5]
        [1920 1080 120 240 4 ]
      android.control.aeAvailableTargetFpsRanges (10001): int32[4]
        [15 30 ]
        [30 60 ]

== Camera HAL device device@1.1/vendor_qti/1 (v1.3) static information: ==
      android.lens.facing (50005): byte[1]
        [FRONT ]
      android.scaler.availableStreamConfigurations (d000a): int32[12]
        [32 3264 2448 OUTPUT ]
        [35 3840 2160 OUTPUT ]
        [35 1920 1080 OUTPUT ]
      android.control.aeAvailableTargetFpsRanges (10001): int32[4]
        [15 30 ]
        [30 30 ]

== Camera HAL device device@1.1/vendor_qti/2 (v1.3) static information: ==
      android.lens.facing (50005): byte[1]
        [BACK ]
      android.scaler.availableStreamConfigurations (d000a): int32[12]
        [32 4000 3000 OUTPUT ]
        [35 3840 2160 OUTPUT ]
        [35 1920 1080 OUTPUT ]
      android.control.availableHighSpeedVideoConfigurations (10023): int32[5]
        [1920 1080 120 240 4 ]
      android.control.aeAvailableTargetFpsRanges (10001): int32[4]
        [15 30 ]
        [30 60 ]
"""


def run_gate(skill_dir: Path, args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-B", str(skill_dir / "scripts" / "audit_gate.py"), *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )


def make_full_multilens_workspace(
    ws: Path,
    *,
    live_mode: bool = False,
    include_core_so: bool = False,
    bad_guard_sh: bool = False,
    bad_noexec: bool = False,
    bad_autoboot: bool = False,
) -> Path:
    (ws / "recon").mkdir(parents=True, exist_ok=True)
    (ws / "dist").mkdir(parents=True, exist_ok=True)
    dump = ws / "recon" / "dumpsys_media_camera.txt"
    dump.write_text(SYNTH_DUMPSYS, encoding="utf-8", newline="\n")
    dec = ws / "recon" / "sensor_decoded.json"
    dec.write_text('{"sensorId": "0x1234", "crc64": {"valid": true}, "resolutionData": []}\n', encoding="utf-8", newline="\n")
    dis = ws / "recon" / "sensor_disasm.txt"
    dis.write_text("# Symbol CalculateExposure @ 0x5BA4\n  0x005BA4: ldr w8, [x0]\n  0x005BA8: ret\n", encoding="utf-8", newline="\n")
    cod = ws / "recon" / "codec_chain.txt"
    cod.write_text("/vendor/etc/media_codecs.xml -> c2.qti.hevc.encoder video/hevc 4K120 1080p240\n", encoding="utf-8", newline="\n")
    wall_ev = ws / "recon" / "wall_evidence.json"
    wall_ev.write_text('{"wall": "observed at +1 step"}\n', encoding="utf-8", newline="\n")
    live_ev = ws / "recon" / "live_cycle.txt"
    live_ev.write_text("on -> status -> off -> status -> on OK; map_files SHA verified\n", encoding="utf-8", newline="\n")
    cap_ev = ws / "recon" / "mode_captures.txt"
    cap_ev.write_text(
        "main_50mp=30.0fps main_isz14=56.0fps main_4k60=60.0fps main_1080p=240.0fps "
        "front_full=40.0fps front_4k=30.0fps tele_full=40.0fps tele_4k=60.0fps tele_1080p=120.0fps "
        "frames=120 drops=0 PIXEL_INTEGRITY=PASS\n",
        encoding="utf-8", newline="\n",
    )

    parsed = cam_recon.summarize_dumpsys(SYNTH_DUMPSYS)
    baseline = {
        "schemaVersion": 7, "serial": "SYNTH_FLAGSHIP", "platform": "qualcomm",
        "rootCheck": "uid=0(root) gid=0(root)", "inventoryCount": 25,
        "unexpectedProviderRestart": False, "maxRAWSizesState": "UNSET",
        "dumpsysFile": str(dump), "dumpsysSha256": sha256(dump.read_bytes()).hexdigest(),
        "cameraSummary": parsed,
    }
    (ws / "01-baseline.json").write_text(json.dumps(baseline, indent=2), encoding="utf-8")

    cam_ids = [c["id"] for c in parsed["cameras"]]
    c_main, c_front, c_tele = cam_ids[0], cam_ids[1], cam_ids[2]
    inv = {
        "lenses": {
            cid: {
                "sensorName": f"synth_lens_{i}", "chipId": f"0x100{i}",
                "decodedBinaryProof": "recon/sensor_decoded.json",
                "callbackDisasmProof": "recon/sensor_disasm.txt",
            }
            for i, cid in enumerate(cam_ids)
        },
        "codecAudit": {"entryXmls": ["/vendor/etc/media_codecs.xml"], "evidencePath": "recon/codec_chain.txt"},
    }
    (ws / "02-inventory.json").write_text(json.dumps(inv, indent=2), encoding="utf-8")

    st = "unlocked_live_verified" if live_mode else "candidate_offline_ready"

    def summary_rows():
        return {
            k: {
                "stock": "stock baseline", "hardware_ceiling": "verified ceiling",
                "status": st, "evidence_path": "recon/sensor_decoded.json",
                "reason_or_next_probe": "verified against synthetic flagship fixture",
            }
            for k in ("raw_formats", "multi_aspect_raw", "full_res_isz_dcg",
                      "analog_digital_gain", "long_exposure_fll", "fps_blanking_oc", "video_codecs")
        }

    caps = {
        "lenses": {
            c_main: {
                "facing": "back",
                **summary_rows(),
                "modes": [
                    {
                        "modeId": "main_50mp_raw", "tier": "full_res", "path": "raw", "readoutGroup": "full_1x1",
                        "width": 8160, "height": 6120, "fll": 6133, "llp": 2000,
                        "retailSpecFps": 30, "stockFps": 24.0, "achievedFps": 30.0,
                        "status": st, "evidencePath": "recon/sensor_decoded.json",
                    },
                    {
                        "modeId": "main_isz14_raw", "tier": "isz", "path": "raw", "readoutGroup": "full_1x1",
                        "width": 5824, "height": 3276, "fll": 3285, "llp": 2000,
                        "retailSpecFps": 30, "stockFps": 30.0, "achievedFps": 56.0,
                        "status": st, "evidencePath": "recon/sensor_decoded.json",
                    },
                    {
                        "modeId": "main_4k60_video", "tier": "4k", "path": "video", "readoutGroup": "bin_2x2",
                        "width": 3840, "height": 2160, "fll": 2300, "llp": 2000,
                        "retailSpecFps": 60, "stockFps": 60.0, "achievedFps": 60.0,
                        "status": st, "evidencePath": "recon/sensor_decoded.json",
                    },
                    {
                        "modeId": "main_1080p240_hfr", "tier": "1080p_hfr", "path": "video", "readoutGroup": "hfr_bin",
                        "width": 1920, "height": 1080, "fll": 1150, "llp": 1200,
                        "retailSpecFps": 240, "stockFps": 240.0, "achievedFps": 240.0,
                        "status": st, "evidencePath": "recon/sensor_decoded.json",
                    },
                ],
            },
            c_front: {
                "facing": "front",
                **summary_rows(),
                "modes": [
                    {
                        "modeId": "front_full_raw", "tier": "full_res", "path": "raw", "readoutGroup": "full_1x1",
                        "width": 3264, "height": 2448, "fll": 2520, "llp": 1760,
                        "retailSpecFps": 30, "stockFps": 30.0, "achievedFps": 40.0,
                        "status": st, "evidencePath": "recon/sensor_decoded.json",
                    },
                    {
                        "modeId": "front_4k30_video", "tier": "4k", "path": "video", "readoutGroup": "video_4k",
                        "width": 3840, "height": 2160, "fll": 2250, "llp": 1760,
                        "retailSpecFps": 30, "stockFps": 30.0, "achievedFps": 30.0,
                        "status": st, "evidencePath": "recon/sensor_decoded.json",
                    },
                ],
            },
            c_tele: {
                "facing": "back",
                **summary_rows(),
                "modes": [
                    {
                        "modeId": "tele_full_raw", "tier": "full_res", "path": "raw", "readoutGroup": "full_1x1",
                        "width": 4000, "height": 3000, "fll": 3100, "llp": 1500,
                        "retailSpecFps": 30, "stockFps": 30.0, "achievedFps": 40.0,
                        "status": st, "evidencePath": "recon/sensor_decoded.json",
                    },
                    {
                        "modeId": "tele_4k60_video", "tier": "4k", "path": "video", "readoutGroup": "bin_2x2",
                        "width": 3840, "height": 2160, "fll": 2250, "llp": 1500,
                        "retailSpecFps": 60, "stockFps": 60.0, "achievedFps": 60.0,
                        "status": st, "evidencePath": "recon/sensor_decoded.json",
                    },
                    {
                        "modeId": "tele_1080p120_hfr", "tier": "1080p_hfr", "path": "video", "readoutGroup": "hfr_bin",
                        "width": 1920, "height": 1080, "fll": 1150, "llp": 1500,
                        "retailSpecFps": 120, "stockFps": 120.0, "achievedFps": 120.0,
                        "status": st, "evidencePath": "recon/sensor_decoded.json",
                    },
                ],
            },
        }
    }
    (ws / "03-capabilities.json").write_text(json.dumps(caps, indent=2), encoding="utf-8")

    (ws / "CAPABILITY_GAP_AND_DELIVERY.md").write_text("# Delivery\n" + ("verified evidence line\n" * 20), encoding="utf-8")
    (ws / "THOUGHT_CHAIN_AND_PITFALLS.md").write_text("# Thought Chain\n" + ("analysis line\n" * 20), encoding="utf-8")

    zpath = ws / "dist" / "synth_mod.zip"
    tmpfs_opt = "mode=0755,noexec,seclabel" if bad_noexec else "mode=0755,exec,seclabel"
    service_sh = (
        "#!/system/bin/sh\n( sleep 2; sh /data/adb/modules/m/ctrl.sh on ) &\n"
        if bad_autoboot
        else "#!/system/bin/sh\n[ -f /data/adb/modules/m/.boot_verified_optin ] || exit 0\n( sh /data/adb/modules/m/ctrl.sh on ) &\n"
    )
    ctrl_sh = (
        "#!/system/bin/sh\n"
        "stop vendor.camera-provider\n"
        f"nsenter -t 1 -m -- mount -t tmpfs -o {tmpfs_opt} tmpfs /dev/m_stage\n"
        "CTX=$(stat -c %C /odm/etc/a) && chcon \"$CTX\" /dev/m_stage/a\n"
        "nsenter -t 1 -m -- mount --bind /dev/m_stage/a /odm/etc/a\n"
        "resetprop -n persist.vendor.camera.maxRAWSizes 55\n"
        "resetprop --delete persist.vendor.camera.maxRAWSizes\n"
        "nsenter -t 1 -m -- umount /odm/etc/a\n"
        "{ flock -n 9 || exit 1; echo ok; } 9>/data/local/tmp/m.lock\n"
    )
    customize_sh = (
        "#!/system/bin/sh\n"
        "EXP=a94533c4ebf7cf213c432520719e0437d1a93b65ff4e102aad63c3118cd077fc\n"
        "GOT=$(sha256sum /odm/etc/a | awk '{print $1}')\n"
        "[ \"$GOT\" = \"$EXP\" ] || abort \"stock mismatch\"\n"
    )
    guard_sh = "#!/system/bin/sh\nchcon --reference=/odm/etc/a /dev/m_stage/a\n" if bad_guard_sh else "#!/system/bin/sh\nexit 0\n"

    members: dict[str, str | bytes] = {
        "module.prop": "id=synth\nversion=7.0\n",
        "customize.sh": customize_sh,
        "service.sh": service_sh,
        "ctrl.sh": ctrl_sh,
        "guard.sh": guard_sh,
    }
    if include_core_so:
        members["payload/camera.qcom.core.so"] = b"\x7fELF" + b"\x00" * 64
    with zipfile.ZipFile(zpath, "w") as zf:
        for mname, mdata in members.items():
            zf.writestr(mname, mdata)

    zsha = sha256(zpath.read_bytes()).hexdigest()
    sum_lines = [f"{zsha}  synth_mod.zip\n"]
    for mname, mdata in sorted(members.items()):
        raw_b = mdata.encode("utf-8") if isinstance(mdata, str) else mdata
        sum_lines.append(f"{sha256(raw_b).hexdigest()}  zip:{mname}\n")
    (ws / "dist" / "SHA256SUMS").write_text("".join(sum_lines), encoding="utf-8", newline="\n")

    if live_mode:
        exps = {
            "overclockWalls": {
                cid: {
                    "lastCleanPoint": "42.0fps clean",
                    "lastCleanFps": 42.0,
                    "firstHardwareWall": "44.0fps PGA GBW cliff",
                    "productionTarget": "40.0fps safe",
                    "productionFps": 40.0,
                    "wallEvidencePath": "recon/wall_evidence.json",
                }
                for cid in cam_ids
            }
        }
        (ws / "04-experiments.json").write_text(json.dumps(exps, indent=2), encoding="utf-8")
        mode_caps = []
        for cid, ldata in caps["lenses"].items():
            for m in ldata["modes"]:
                mode_caps.append({
                    "cameraId": cid, "modeId": m["modeId"],
                    "measuredFps": m["achievedFps"], "evidencePath": "recon/mode_captures.txt",
                })
        exp_sha = sha256((ws / "04-experiments.json").read_bytes()).hexdigest()
        caps_sha = sha256((ws / "03-capabilities.json").read_bytes()).hexdigest()
        (ws / "06-verification.json").write_text(json.dumps({
            "artifactSha256": zsha,
            "capabilitiesSha256": caps_sha,
            "experimentsSha256": exp_sha,
            "onPassed": True, "offRestoredStock": True,
            "reEnablePassed": True, "mapFilesShaVerified": True,
            "evidencePath": "recon/live_cycle.txt",
            "modeCaptures": mode_caps,
        }, indent=2), encoding="utf-8")
    return zpath


def make_qti_v3_sensormodule(minor: int, *, bad_timing: bool = False) -> bytes:
    symbols = bytearray()
    data = bytearray()

    def symbol(eid: int, name: str, payload: bytes, *, alias: tuple[int, int] | None = None) -> int:
        offset, gid = alias if alias is not None else (len(data), eid)
        if alias is None:
            data.extend(payload)
        symbols.extend(struct.pack("<I32s6I", eid, name.encode("ascii"), 0, 0, 0, offset, len(payload), gid))
        return offset

    word = struct.pack("<I", 0x55)
    shared_offset = symbol(49, "registerData", word)
    symbol(52, "registerData", word, alias=(shared_offset, 49))
    symbol(81, "registerData", word, alias=(shared_offset, 49))
    symbol(82, "delayUs", struct.pack("<I", 7))
    symbol(83, "regSetting", struct.pack("<10I", 0, 0, 0x0100, 1, 81, 2, 1, 0, 0, 0))
    symbol(84, "initSettings", struct.pack("<3I", 0, 1, 83))
    symbol(85, "sensorName", b"synthetic\0")
    symbol(86, "minLineCount", struct.pack("<I", 4))
    symbol(87, "powerSetting", struct.pack("<6I", 1, 0, 0, 0, 24_000_000, 1))

    mode_stride = 304 if minor == 5 else 320
    stream_stride = 60 if minor == 5 else 64
    stream_ref = 0x20 if minor == 5 else 0x24
    modes = bytearray(2 * mode_stride)
    for index, (width, height, fps, llp, fll, op_clk, value_id) in enumerate((
        (4000, 3000, 30.0, 5000, 3200, 480_000_000, 49),
        (1920, 1080, 120.0, 2400, 1200, 360_000_000, 52),
    )):
        stream = bytearray(stream_stride)
        struct.pack_into("<7I", stream, 8, 0x2B, 0, 0, width, height, 10, 0)
        symbol(10 + index, "streamConfiguration", stream)
        symbol(20 + index, "regSetting", struct.pack(
            "<10I", 0, 0, 0x0340 + index, 1, value_id, 2, 1, 0, 1, 82,
        ))
        base = index * mode_stride + stream_ref
        struct.pack_into("<II", modes, base, 1, 10 + index)
        struct.pack_into("<II", modes, base + 0x10, llp, fll)
        struct.pack_into("<5Id", modes, base + 0x20, 100, 20, op_clk, 1, 1, 0.0 if bad_timing else fps)
        struct.pack_into("<I", modes, base + 0x44, 3)
        struct.pack_into("<II", modes, base + 0x50, 29, 1 - index)
        struct.pack_into("<II", modes, index * mode_stride + 0x80, 1, 20 + index)
    symbol(31, "resolutionData", modes)
    symbol(32, "resolutionInfo", struct.pack("<4I", 0, 0, 2, 31))

    driver = bytearray(0x240)
    struct.pack_into("<II", driver, 0x0C, 10, 85)
    struct.pack_into("<6I", driver, 0x2C, 0x20, 2, 1, 0x16, 0x0989, 0xFFFF)
    struct.pack_into("<II", driver, 0x58, 2, 87)
    struct.pack_into("<II", driver, 0x110, 1, 32)
    struct.pack_into("<dd", driver, 0x118, 16.0, 4.0)
    struct.pack_into("<I", driver, 0x130, 12)
    struct.pack_into("<III", driver, 0x13C, 0xFFFF, 1, 86)
    struct.pack_into("<II", driver, 0x1FC, 1, 84)
    symbol(1, "sensorDriverData", driver)

    header = bytearray(0xA8)
    symbol_start = len(header) + 3 * 12
    data_start = symbol_start + len(symbols)
    body_size = data_start + len(data)
    header[:20] = b"QTI Chromatix Header"
    struct.pack_into("<IHHI", header, 0x1C, body_size, 3, minor, 0)
    struct.pack_into("<QII", header, 0x98, 5, len(header), 3)
    directory = struct.pack("<9I", 0, symbol_start, len(symbols), 1, data_start, len(data), 2, body_size, 0)
    body = header + directory + symbols + data
    return body + struct.pack("<I", zlib.crc32(body))


class TestSkillToolsV7(unittest.TestCase):
    def test_both_skills_scripts_byte_identical(self) -> None:
        for fname in ("cam_recon.py", "qti_v6_inspect.py", "elf_arm64_inspect.py", "audit_gate.py"):
            b0 = (SKILL_DIRS[0] / "scripts" / fname).read_bytes()
            b1 = (SKILL_DIRS[1] / "scripts" / fname).read_bytes()
            self.assertEqual(b0, b1, f"{fname} diverged between standalone and kb skills")

    def test_qti_v3_container_decode_crc32_fix_and_shared_symbol_audit(self) -> None:
        for minor in (5, 6):
            with self.subTest(minor=minor), tempfile.TemporaryDirectory() as td:
                source = Path(td) / "synth.bin"
                fixed = Path(td) / "fixed.bin"
                cmd = [sys.executable, "-B", str(STANDALONE_SCRIPTS / "qti_v6_inspect.py"), str(source)]

                def run(*args: str) -> tuple[int, dict]:
                    result = subprocess.run([*cmd, "--json", *args], capture_output=True, text=True, check=False)
                    self.assertTrue(result.stdout, result.stderr)
                    return result.returncode, json.loads(result.stdout)[0]

                stock = make_qti_v3_sensormodule(minor)
                source.write_bytes(stock)
                rc, report = run()
                self.assertEqual(rc, 0, report.get("error") or report.get("SensorDriverData"))
                self.assertEqual(report["header"]["version"], f"3.{minor}.0")
                crc = report["header"]["crc32"]
                self.assertTrue(crc["valid"])
                self.assertEqual(crc["fileOffset"], len(stock) - 4)
                self.assertEqual(report["header"]["checksum"], {"algorithm": "CRC32", **crc})
                driver = report["SensorDriverData"]
                self.assertEqual(driver["slaveInfo"]["sensorName"], "synthetic")
                self.assertEqual(driver["slaveInfo"]["mclkHz"], 24_000_000)
                self.assertEqual(driver["exposureControlInfo"]["minLineCount"], 4)
                modes = driver["resolutionData"]
                self.assertEqual([
                    (m["width"], m["height"], m["frameRate"], m["lineLengthPixelClock"],
                     m["frameLengthLines"], m["outputPixelClockHz"], m["phyType"])
                    for m in modes
                ], [(4000, 3000, 30.0, 5000, 3200, 480_000_000, "C-PHY"),
                    (1920, 1080, 120.0, 2400, 1200, 360_000_000, "D-PHY")])
                writes = [m["resSettings"]["writes"][0] for m in modes]
                self.assertEqual([(w["address"], w["delayMs"]) for w in writes], [(0x0340, 7), (0x0341, 7)])
                self.assertEqual(driver["initSettingsCount"], 1)
                writes += driver["initTables"][0]["writes"]
                self.assertEqual([w["valueSymbolID"] for w in writes], [49, 52, 81])
                self.assertEqual({w["valueFileOffset"] for w in writes}, {writes[0]["valueFileOffset"]})
                self.assertEqual([w["values"] for w in writes], [[0x55]] * 3)
                self.assertEqual([w["canonicalValueID"] for w in writes], [49] * 3)
                self.assertEqual([w["valueSymbolRefCount"] for w in writes], [3] * 3)
                self.assertEqual(driver["sharedValueSymbolCount"], 1)
                self.assertEqual(driver["sharedValueSymbolRefCounts"], {"49": 3})
                diff = subprocess.run([*cmd, "--diff-modes"], capture_output=True, text=True, check=False)
                self.assertEqual(diff.returncode, 0, diff.stdout + diff.stderr)
                self.assertRegex(diff.stdout, r"CRC32 0x[0-9A-F]{8} \(VALID\)")
                self.assertIn("0x0340 | 0x55(sh=3) | -", diff.stdout)

                corrupt = stock[:-1] + bytes([stock[-1] ^ 1])
                source.write_bytes(corrupt)
                rc, report = run()
                self.assertEqual(rc, 1)
                self.assertIn("CRC32 mismatch", report["error"])
                rc, report = run("--allow-bad-crc")
                self.assertEqual(rc, 1)
                self.assertFalse(report["header"]["crc32"]["valid"])
                rc, report = run("--write-fixed-crc", str(source))
                self.assertEqual(rc, 1)
                self.assertIn("never overwrite stock input in place", report["error"])
                rc, report = run("--write-fixed-crc", str(fixed))
                self.assertEqual(rc, 0, report.get("error"))
                self.assertEqual(fixed.read_bytes(), stock)
                self.assertEqual(source.read_bytes(), corrupt)

                fixed.unlink()
                source.write_bytes(make_qti_v3_sensormodule(minor, bad_timing=True))
                rc, report = run()
                self.assertEqual(rc, 1)
                self.assertTrue(report["partialDecode"])
                self.assertIn("cam_i2c_write_log_event", " ".join(report["SensorDriverData"]["warnings"]))
                rc, report = run("--write-fixed-crc", str(fixed))
                self.assertEqual(rc, 1)
                self.assertIn("unsupported/partial decode", report["error"])
                self.assertFalse(fixed.exists())

    def test_qti_unsupported_container_version_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            source = Path(td) / "unknown.bin"
            header = bytearray(0xA8)
            header[:20] = b"QTI Chromatix Header"
            struct.pack_into("<IHHI", header, 0x1C, len(header), 9, 0, 0)
            source.write_bytes(header + b"\0" * 4)
            result = subprocess.run(
                [sys.executable, "-B", str(STANDALONE_SCRIPTS / "qti_v6_inspect.py"), str(source), "--json"],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("Unsupported Chromatix container major version 9.0.0", json.loads(result.stdout)[0]["error"])

    def test_multilens_positive_live_verified_passes_both_skills(self) -> None:
        for sdir in SKILL_DIRS:
            with self.subTest(skill=sdir.name), tempfile.TemporaryDirectory() as td:
                ws = Path(td)
                zp = make_full_multilens_workspace(ws, live_mode=True)
                res = run_gate(sdir, ["--workspace", str(ws), "--through", "live-verified", "--scope", "live-deploy", "--artifact", str(zp)])
                self.assertEqual(res.returncode, 0, msg=res.stdout + res.stderr)
                self.assertIn("pass1=PASS pass2=PASS", res.stdout)
                self.assertTrue((ws / "ADVERSARIAL_PASS_1.json").is_file())
                self.assertTrue((ws / "ADVERSARIAL_PASS_2.json").is_file())

    def test_deleted_secondary_lens_caught_from_raw_dumpsys(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            zp = make_full_multilens_workspace(ws)
            bp = ws / "01-baseline.json"
            b = json.loads(bp.read_text(encoding="utf-8"))
            b["cameraSummary"]["cameras"] = b["cameraSummary"]["cameras"][:2]  # drop tele camera 2!
            bp.write_text(json.dumps(b), encoding="utf-8")
            res = run_gate(SKILL_DIRS[0], ["--workspace", str(ws), "--through", "baseline", "--scope", "offline-readonly"])
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("vendor_qti/2", res.stdout)

    def test_corrupted_lens_value_type_not_silently_skipped(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            zp = make_full_multilens_workspace(ws)
            cp = ws / "03-capabilities.json"
            c = json.loads(cp.read_text(encoding="utf-8"))
            first_key = next(iter(c["lenses"]))
            c["lenses"][first_key] = "skipped"
            cp.write_text(json.dumps(c), encoding="utf-8")
            res = run_gate(SKILL_DIRS[0], ["--workspace", str(ws), "--through", "capabilities", "--scope", "offline-readonly"])
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("must be a JSON object", res.stdout)

    def test_missing_front_4k_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            zp = make_full_multilens_workspace(ws)
            cp = ws / "03-capabilities.json"
            c = json.loads(cp.read_text(encoding="utf-8"))
            front_id = [k for k, v in c["lenses"].items() if v["facing"] == "front"][0]
            c["lenses"][front_id]["modes"] = [m for m in c["lenses"][front_id]["modes"] if m["tier"] != "4k"]
            cp.write_text(json.dumps(c), encoding="utf-8")
            res = run_gate(SKILL_DIRS[0], ["--workspace", str(ws), "--through", "capabilities", "--scope", "offline-readonly"])
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("COVERAGE_GAP: front lens", res.stdout)
            self.assertIn("`4k`", res.stdout)

    def test_missing_telephoto_1080p_hfr_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            zp = make_full_multilens_workspace(ws)
            cp = ws / "03-capabilities.json"
            c = json.loads(cp.read_text(encoding="utf-8"))
            tele_id = [k for k in c["lenses"] if "/2" in k][0]
            c["lenses"][tele_id]["modes"] = [m for m in c["lenses"][tele_id]["modes"] if m["tier"] != "1080p_hfr"]
            cp.write_text(json.dumps(c), encoding="utf-8")
            res = run_gate(SKILL_DIRS[0], ["--workspace", str(ws), "--through", "capabilities", "--scope", "offline-readonly"])
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("1080p_hfr", res.stdout)
            self.assertIn("vendor_qti/2", res.stdout)

    def test_raw_only_dropping_all_video_paths_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            zp = make_full_multilens_workspace(ws)
            cp = ws / "03-capabilities.json"
            c = json.loads(cp.read_text(encoding="utf-8"))
            for ldata in c["lenses"].values():
                for m in ldata["modes"]:
                    m["path"] = "raw"
            cp.write_text(json.dumps(c), encoding="utf-8")
            res = run_gate(SKILL_DIRS[0], ["--workspace", str(ws), "--through", "capabilities", "--scope", "offline-readonly"])
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("DUAL_TRACK_GAP", res.stdout)

    def test_below_retail_spec_4k48_vs_4k60_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            zp = make_full_multilens_workspace(ws, live_mode=True)
            cp = ws / "03-capabilities.json"
            c = json.loads(cp.read_text(encoding="utf-8"))
            tele_id = [k for k in c["lenses"] if "/2" in k][0]
            for m in c["lenses"][tele_id]["modes"]:
                if m["modeId"] == "tele_4k60_video":
                    m["achievedFps"] = 48.0  # retailSpecFps is 60!
            cp.write_text(json.dumps(c), encoding="utf-8")
            res = run_gate(SKILL_DIRS[0], ["--workspace", str(ws), "--through", "capabilities", "--scope", "live-deploy"])
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("BELOW_RETAIL_SPEC", res.stdout)
            self.assertIn("tele_4k60_video", res.stdout)

    def test_line_rate_underutilized_184k_vs_162k_rejected_without_wall_proof(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            zp = make_full_multilens_workspace(ws)
            cp = ws / "03-capabilities.json"
            c = json.loads(cp.read_text(encoding="utf-8"))
            main_id = [k for k in c["lenses"] if "/0" in k][0]
            # main_50mp_raw: 6133 * 30 = 183,990 lines/s; set main_isz14_raw to 3240 * 50 = 162,000 lines/s (12.0% lag!)
            for m in c["lenses"][main_id]["modes"]:
                if m["modeId"] == "main_isz14_raw":
                    m["fll"] = 3240
                    m["achievedFps"] = 50.0
            cp.write_text(json.dumps(c), encoding="utf-8")
            res = run_gate(SKILL_DIRS[0], ["--workspace", str(ws), "--through", "capabilities", "--scope", "offline-readonly"])
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("LINE_RATE_UNDERUTILIZED", res.stdout)
            self.assertIn("main_isz14_raw", res.stdout)

    def test_raw16_container_claiming_dcg16_without_native_proof_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            zp = make_full_multilens_workspace(ws)
            cp = ws / "03-capabilities.json"
            c = json.loads(cp.read_text(encoding="utf-8"))
            main_id = [k for k in c["lenses"] if "/0" in k][0]
            c["lenses"][main_id]["modes"][0]["nativeBitDepth"] = "DCG16"
            c["lenses"][main_id]["modes"][0]["nativeBitDepthEvidence"] = "RAW16 container output"
            cp.write_text(json.dumps(c), encoding="utf-8")
            res = run_gate(SKILL_DIRS[0], ["--workspace", str(ws), "--through", "capabilities", "--scope", "offline-readonly"])
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("nativeBitDepthEvidence", res.stdout)

    def test_stale_verification_after_zip_rebuild_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            zp = make_full_multilens_workspace(ws, live_mode=True)
            vp = ws / "06-verification.json"
            v = json.loads(vp.read_text(encoding="utf-8"))
            v["artifactSha256"] = "0" * 64
            vp.write_text(json.dumps(v), encoding="utf-8")
            res = run_gate(SKILL_DIRS[0], ["--workspace", str(ws), "--through", "live-verified", "--scope", "live-deploy", "--artifact", str(zp)])
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("stale live verification", res.stdout)

    def test_empty_verification_json_and_illegal_scope_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            zp = make_full_multilens_workspace(ws, live_mode=True)
            (ws / "06-verification.json").write_text("{}", encoding="utf-8")
            res = run_gate(SKILL_DIRS[0], ["--workspace", str(ws), "--through", "live-verified", "--scope", "offline-readonly", "--artifact", str(zp)])
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("Illegal combination", res.stdout)
            self.assertIn("onPassed", res.stdout)

    def test_zip_security_and_shell_invariants(self) -> None:
        cases = [
            ("bad_guard_sh", {"bad_guard_sh": True}, "chcon --reference"),
            ("bad_noexec", {"bad_noexec": True}, "tmpfs mount missing explicit `exec`"),
            ("bad_autoboot", {"bad_autoboot": True}, "auto-enables on boot"),
            ("core_so", {"include_core_so": True}, "camera.qcom.core.so"),
        ]
        for label, kw, expect in cases:
            with self.subTest(case=label), tempfile.TemporaryDirectory() as td:
                ws = Path(td)
                zp = make_full_multilens_workspace(ws, **kw)
                res = run_gate(SKILL_DIRS[0], ["--workspace", str(ws), "--through", "package", "--scope", "offline-readonly", "--artifact", str(zp)])
                self.assertNotEqual(res.returncode, 0)
                self.assertIn(expect, res.stdout)

    def test_dumpsys_awk_early_exit_and_incomplete_sha256sums_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            zp = make_full_multilens_workspace(ws)
            with zipfile.ZipFile(zp, "a") as zf:
                zf.writestr("bad.sh", "#!/system/bin/sh\ndumpsys media.camera | awk '/foo/{print; exit}'\n")
            res = run_gate(SKILL_DIRS[0], ["--workspace", str(ws), "--through", "package", "--scope", "offline-readonly", "--artifact", str(zp)])
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("early-exit `awk`", res.stdout)
            self.assertIn("missing zip:<member>", res.stdout)

    def test_cam_recon_parses_hfr_facing_maxres_and_strict_soc(self) -> None:
        parsed = cam_recon.summarize_dumpsys(SYNTH_DUMPSYS)
        self.assertEqual(parsed["cameraCount"], 3)
        self.assertEqual(parsed["cameras"][0]["facing"], "back")
        self.assertEqual(parsed["cameras"][1]["facing"], "front")
        self.assertEqual(parsed["cameras"][0]["highSpeedVideoConfigs"][0]["fpsMax"], 240)
        self.assertIn("1920x1080", parsed["cameras"][0]["yuvSizes"])
        # Product model containing "mt6" must NOT misclassify a Qualcomm SoC!
        self.assertEqual(cam_recon.classify_platform({"ro.board.platform": "canoe", "ro.product.model": "MT6999_FAKE"}), "qualcomm")

    def test_non_aarch64_elf_and_qti_inplace_refusal(self) -> None:
        hdr = bytearray(64)
        hdr[0:4] = b"\x7fELF"
        hdr[4], hdr[5] = 2, 1
        struct.pack_into("<HHI", hdr, 16, 3, 62, 1)
        elf = elf_arm64_inspect.parse_elf64(bytes(hdr))
        with self.assertRaises(ValueError):
            elf_arm64_inspect.disassemble(elf, bytes(hdr), "0x0:4")

        with tempfile.TemporaryDirectory() as td:
            dummy = Path(td) / "dummy.bin"
            dummy.write_bytes(b"not a chromatix file")
            r = subprocess.run(
                [sys.executable, "-B", str(STANDALONE_SCRIPTS / "qti_v6_inspect.py"), str(dummy), "--write-fixed-crc", str(dummy)],
                capture_output=True, text=True,
            )
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("must write to a new path", r.stdout + r.stderr)

    def test_r2_p0_measured_fps_contradiction_and_stale_capabilities_sha(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            zp = make_full_multilens_workspace(ws, live_mode=True)
            vp = ws / "06-verification.json"
            v = json.loads(vp.read_text(encoding="utf-8"))
            for mc in v["modeCaptures"]:
                if mc["modeId"] == "tele_4k60_video":
                    mc["measuredFps"] = 48.0  # contradicts declared 60 & retail 60!
            vp.write_text(json.dumps(v), encoding="utf-8")
            res = run_gate(SKILL_DIRS[0], ["--workspace", str(ws), "--through", "live-verified", "--scope", "live-deploy", "--artifact", str(zp)])
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("MEASURED_VS_DECLARED_MISMATCH", res.stdout)
            self.assertIn("MEASURED_BELOW_RETAIL_SPEC", res.stdout)
            self.assertIn("pass2=FAIL", res.stdout)

            # Fix measuredFps back to 60, then mutate 03-capabilities.json without updating capabilitiesSha256
            for mc in v["modeCaptures"]:
                if mc["modeId"] == "tele_4k60_video":
                    mc["measuredFps"] = 60.0
            vp.write_text(json.dumps(v), encoding="utf-8")
            cp = ws / "03-capabilities.json"
            cp.write_text(cp.read_text(encoding="utf-8") + "\n", encoding="utf-8")
            res2 = run_gate(SKILL_DIRS[0], ["--workspace", str(ws), "--through", "live-verified", "--scope", "live-deploy", "--artifact", str(zp)])
            self.assertNotEqual(res2.returncode, 0)
            self.assertIn("capabilitiesSha256", res2.stdout)

    def test_r2_p0_physical_ids_keeps_zero_and_no_duplicate_camera_keys(self) -> None:
        logical_dump = SYNTH_DUMPSYS + """
== Camera HAL device device@1.1/vendor_qti/5 (v1.3) static information: ==
      android.lens.facing (50005): byte[1]
        [BACK ]
      android.logicalMultiCamera.physicalIds (160000): byte[6]
        [0 2 3 ]
      android.scaler.availableStreamConfigurations (d000a): int32[8]
        [32 4000 3000 OUTPUT ]
        [35 3840 2160 OUTPUT ]
"""
        parsed = cam_recon.summarize_dumpsys(logical_dump)
        c5 = [c for c in parsed["cameras"] if c["shortId"] == "5"][0]
        self.assertEqual(c5["physicalIds"], ["0", "2", "3"])

        # NUL-delimited ASCII bytes should also decode cleanly including "0" (ASCII 48)
        nul_dump = """
== Camera HAL device device@1.1/vendor_qti/5 (v1.3) static information: ==
      android.lens.facing (50005): byte[1]
        [BACK ]
      android.logicalMultiCamera.physicalIds (160000): byte[6]
        [48 0 50 0 51 0 ]
"""
        parsed_nul = cam_recon.summarize_dumpsys(nul_dump)
        self.assertEqual(parsed_nul["cameras"][0]["physicalIds"], ["0", "2", "3"])

        # Ensure audit_gate does NOT duplicate "0" alongside existing HAL ID "device@1.1/vendor_qti/0"
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            make_full_multilens_workspace(ws)
            dump = ws / "recon" / "dumpsys_media_camera.txt"
            dump.write_text(logical_dump, encoding="utf-8", newline="\n")
            bp = ws / "01-baseline.json"
            b = json.loads(bp.read_text(encoding="utf-8"))
            b["dumpsysSha256"] = sha256(dump.read_bytes()).hexdigest()
            b["cameraSummary"] = parsed
            bp.write_text(json.dumps(b, indent=2), encoding="utf-8")
            res = run_gate(SKILL_DIRS[0], ["--workspace", str(ws), "--through", "capabilities", "--scope", "offline-readonly"])
            self.assertNotEqual(res.returncode, 0)
            # Only physical "3" and logical ".../5" are missing — NEVER bare "0" or "2" which already exist as HAL IDs!
            self.assertNotIn("'0'", res.stdout)
            self.assertNotIn("'2'", res.stdout)
            self.assertIn("'3'", res.stdout)

    def test_r2_p0_facing_conflict_and_na_modes_not_counting_for_dual_track(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            make_full_multilens_workspace(ws)
            cp = ws / "03-capabilities.json"
            c = json.loads(cp.read_text(encoding="utf-8"))
            front_id = [k for k, v in c["lenses"].items() if v["facing"] == "front"][0]
            c["lenses"][front_id]["facing"] = "back"  # contradicts raw dumpsys FRONT!
            cp.write_text(json.dumps(c), encoding="utf-8")
            res = run_gate(SKILL_DIRS[0], ["--workspace", str(ws), "--through", "capabilities", "--scope", "offline-readonly"])
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("FACING_CONFLICT", res.stdout)

            # Fix facing back to front, mark all video modes as not_applicable -> DUAL_TRACK_GAP must still fire!
            c["lenses"][front_id]["facing"] = "front"
            for ldata in c["lenses"].values():
                for m in ldata["modes"]:
                    if m["path"] == "video":
                        m["status"] = "not_applicable"
            cp.write_text(json.dumps(c), encoding="utf-8")
            res2 = run_gate(SKILL_DIRS[0], ["--workspace", str(ws), "--through", "capabilities", "--scope", "offline-readonly"])
            self.assertNotEqual(res2.returncode, 0)
            self.assertIn("DUAL_TRACK_GAP", res2.stdout)

    def test_r2_p0_missing_readout_group_and_null_dcg_evidence_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            make_full_multilens_workspace(ws)
            cp = ws / "03-capabilities.json"
            c = json.loads(cp.read_text(encoding="utf-8"))
            main_id = [k for k in c["lenses"] if "/0" in k][0]
            del c["lenses"][main_id]["modes"][1]["readoutGroup"]
            c["lenses"][main_id]["modes"][0]["nativeBitDepth"] = "DCG16"
            c["lenses"][main_id]["modes"][0]["nativeBitDepthEvidence"] = None
            cp.write_text(json.dumps(c), encoding="utf-8")
            res = run_gate(SKILL_DIRS[0], ["--workspace", str(ws), "--through", "capabilities", "--scope", "offline-readonly"])
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("active mode MUST specify non-empty `readoutGroup`", res.stdout)
            self.assertIn("nativeBitDepthEvidence", res.stdout)

    def test_r2_p0_verified_at_ceiling_requires_wall_and_zero_live_modes_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            zp = make_full_multilens_workspace(ws, live_mode=True)
            cp = ws / "03-capabilities.json"
            c = json.loads(cp.read_text(encoding="utf-8"))
            # Downgrade all summary rows & modes to candidate_offline_ready except one mode marked verified_at_ceiling
            for ldata in c["lenses"].values():
                for k in ("raw_formats", "multi_aspect_raw", "full_res_isz_dcg",
                          "analog_digital_gain", "long_exposure_fll", "fps_blanking_oc", "video_codecs"):
                    ldata[k]["status"] = "candidate_offline_ready"
                for m in ldata["modes"]:
                    m["status"] = "candidate_offline_ready"
            main_id = [k for k in c["lenses"] if "/0" in k][0]
            c["lenses"][main_id]["modes"][0]["status"] = "verified_at_ceiling"
            cp.write_text(json.dumps(c), encoding="utf-8")
            # Remove main_id from overclockWalls and update capabilitiesSha256
            ep = ws / "04-experiments.json"
            e = json.loads(ep.read_text(encoding="utf-8"))
            del e["overclockWalls"][main_id]
            ep.write_text(json.dumps(e), encoding="utf-8")
            # Update capabilitiesSha256 & experimentsSha256
            vp = ws / "06-verification.json"
            v = json.loads(vp.read_text(encoding="utf-8"))
            v["capabilitiesSha256"] = sha256(cp.read_bytes()).hexdigest()
            v["experimentsSha256"] = sha256(ep.read_bytes()).hexdigest()
            vp.write_text(json.dumps(v), encoding="utf-8")
            res = run_gate(SKILL_DIRS[0], ["--workspace", str(ws), "--through", "live-verified", "--scope", "live-deploy", "--artifact", str(zp)])
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("overclockWalls missing entry", res.stdout)
            self.assertIn("requires at least one `unlocked_live_verified` mode", res.stdout)

    def test_r2_p0_artifact_and_sha256sums_workspace_escape_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td_parent:
            ws = Path(td_parent) / "ws"
            zp = make_full_multilens_workspace(ws)
            # 1) External artifact outside workspace must be rejected
            ext_zip = Path(td_parent) / "outside.zip"
            ext_zip.write_bytes(zp.read_bytes())
            res = run_gate(SKILL_DIRS[0], ["--workspace", str(ws), "--through", "package", "--scope", "offline-readonly", "--artifact", str(ext_zip)])
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("MUST reside inside workspace", res.stdout)

            # 2) SHA256SUMS referencing a file outside workspace must be rejected
            ext_f = Path(td_parent) / "leak.bin"
            ext_f.write_bytes(b"outside")
            sfile = ws / "dist" / "SHA256SUMS"
            sfile.write_text(sfile.read_text(encoding="utf-8") + f"{sha256(b'outside').hexdigest()}  ../../leak.bin\n", encoding="utf-8")
            res2 = run_gate(SKILL_DIRS[0], ["--workspace", str(ws), "--through", "package", "--scope", "offline-readonly", "--artifact", str(zp)])
            self.assertNotEqual(res2.returncode, 0)
            self.assertIn("missing or outside workspace", res2.stdout)

    def test_r3_front_4k_1080p_spoof_and_dcg_nonexistent_file_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            make_full_multilens_workspace(ws)
            cp = ws / "03-capabilities.json"
            c = json.loads(cp.read_text(encoding="utf-8"))
            front_id = [k for k, v in c["lenses"].items() if v["facing"] == "front"][0]
            for m in c["lenses"][front_id]["modes"]:
                if m["tier"] == "4k":
                    m["width"], m["height"] = 1920, 1080  # spoofed 1080p as 4k!
            main_id = [k for k in c["lenses"] if "/0" in k][0]
            c["lenses"][main_id]["modes"][0]["nativeBitDepth"] = "DCG16"
            c["lenses"][main_id]["modes"][0]["nativeBitDepthEvidence"] = "recon/nonexistent_dcg_proof.txt"
            cp.write_text(json.dumps(c), encoding="utf-8")
            res = run_gate(SKILL_DIRS[0], ["--workspace", str(ws), "--through", "capabilities", "--scope", "offline-readonly"])
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("TIER_DIMENSION_MISMATCH", res.stdout)
            self.assertIn("nonexistent/outside-workspace file", res.stdout)

    def test_r3_stock_fps_floor_when_retail_null_and_samsung_classifier(self) -> None:
        # Samsung Exynos & MTK-with-samsung-hardware must NEVER classify as Qualcomm via 'sun' inside 'samsung'!
        self.assertEqual(cam_recon.classify_platform({"ro.board.platform": "samsungexynos7420", "ro.hardware": "samsung"}), "unknown")
        self.assertEqual(cam_recon.classify_platform({"ro.board.platform": "mt6985", "ro.hardware": "samsung"}), "mediatek")
        self.assertEqual(cam_recon.classify_platform({"ro.board.platform": "sun"}), "qualcomm")

        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            zp = make_full_multilens_workspace(ws, live_mode=True)
            cp = ws / "03-capabilities.json"
            c = json.loads(cp.read_text(encoding="utf-8"))
            tele_id = [k for k in c["lenses"] if "/2" in k][0]
            for m in c["lenses"][tele_id]["modes"]:
                if m["modeId"] == "tele_4k60_video":
                    m["retailSpecFps"] = None
                    m["achievedFps"] = 48.0  # stockFps is 60.0 -> must FAIL!
            cp.write_text(json.dumps(c), encoding="utf-8")
            res = run_gate(SKILL_DIRS[0], ["--workspace", str(ws), "--through", "capabilities", "--scope", "live-deploy"])
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("BELOW_RETAIL_SPEC", res.stdout)
            self.assertIn("stockFps=60.0", res.stdout)

    def test_r3_truncated_dumpsys_missing_requested_and_customize_no_abort_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            zp = make_full_multilens_workspace(ws)
            # 1) Truncated dumpsys claiming 4 devices when only 3 present + missingRequested non-empty
            dump = ws / "recon" / "dumpsys_media_camera.txt"
            dump.write_text("Number of camera devices: 4\n" + SYNTH_DUMPSYS, encoding="utf-8", newline="\n")
            bp = ws / "01-baseline.json"
            b = json.loads(bp.read_text(encoding="utf-8"))
            b["dumpsysSha256"] = sha256(dump.read_bytes()).hexdigest()
            b["missingRequested"] = ["/vendor/lib64/camera/missing_sensor.bin"]
            bp.write_text(json.dumps(b), encoding="utf-8")
            res = run_gate(SKILL_DIRS[0], ["--workspace", str(ws), "--through", "baseline", "--scope", "offline-readonly"])
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("truncated dumpsys_media_camera.txt", res.stdout)
            self.assertIn("missingRequested is non-empty", res.stdout)

        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            zp = make_full_multilens_workspace(ws)
            # 2) customize.sh that only prints sha256sum without comparison + abort must FAIL!
            with zipfile.ZipFile(zp, "r") as zin:
                items = {n: zin.read(n) for n in zin.namelist()}
            items["customize.sh"] = b"#!/system/bin/sh\nsha256sum /odm/etc/a\n"
            with zipfile.ZipFile(zp, "w") as zout:
                for k, v in items.items():
                    zout.writestr(k, v)
            res2 = run_gate(SKILL_DIRS[0], ["--workspace", str(ws), "--through", "package", "--scope", "offline-readonly", "--artifact", str(zp)])
            self.assertNotEqual(res2.returncode, 0)
            self.assertIn("without an actual hash comparison + mismatch abort/exit guard", res2.stdout)

    def test_r3_verified_at_ceiling_missing_capture_and_stale_experiments_sha_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            zp = make_full_multilens_workspace(ws, live_mode=True)
            cp = ws / "03-capabilities.json"
            c = json.loads(cp.read_text(encoding="utf-8"))
            tele_id = [k for k in c["lenses"] if "/2" in k][0]
            c["lenses"][tele_id]["modes"][0]["status"] = "verified_at_ceiling"
            cp.write_text(json.dumps(c), encoding="utf-8")
            vp = ws / "06-verification.json"
            v = json.loads(vp.read_text(encoding="utf-8"))
            v["capabilitiesSha256"] = sha256(cp.read_bytes()).hexdigest()
            v["experimentsSha256"] = "0" * 64  # stale 04-experiments hash!
            v["modeCaptures"] = [mc for mc in v["modeCaptures"] if mc["modeId"] != "tele_full_raw"]
            vp.write_text(json.dumps(v), encoding="utf-8")
            res = run_gate(SKILL_DIRS[0], ["--workspace", str(ws), "--through", "live-verified", "--scope", "live-deploy", "--artifact", str(zp)])
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("experimentsSha256", res.stdout)
            self.assertIn("missing live modeCapture entry", res.stdout)
            self.assertIn("tele_full_raw", res.stdout)

    def test_r4_pulled_artifacts_missing_nested_phys_and_2line_durations(self) -> None:
        # 1. Nested Physical camera static information must NOT overwrite logical camera RAW16!
        #    AND 2-int64-per-line availableMinFrameDurations + NUL-separated alphanumeric physicalIds [65 0 66 0] must parse!
        nested_dump = """
== Camera HAL device device@1.1/vendor_qti/10 (v1.3) static information: ==
      android.lens.facing (50005): byte[1]
        [BACK ]
      android.logicalMultiCamera.physicalIds (160000): byte[4]
        [65 0 66 0 ]
      android.scaler.availableStreamConfigurations (d000a): int32[4]
        [32 4000 3000 OUTPUT ]
      android.scaler.availableMinFrameDurations (d000b): int64[4]
        [32 4000 ]
        [3000 33333333 ]
    Physical camera 2 static information:
      android.scaler.availableStreamConfigurations (d000a): int32[4]
        [32 1920 1080 OUTPUT ]
"""
        parsed = cam_recon.summarize_dumpsys(nested_dump)
        c10 = parsed["cameras"][0]
        self.assertEqual(c10["raw16"], ["4000x3000"])
        self.assertEqual(c10["physicalIds"], ["A", "B"])
        self.assertEqual(c10["minFrameDurationsNs"]["raw16"]["4000x3000"], 33333333)

        # 2. pulledArtifacts.missingRequested must be caught by audit_gate Stage 1!
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            make_full_multilens_workspace(ws)
            bp = ws / "01-baseline.json"
            b = json.loads(bp.read_text(encoding="utf-8"))
            b["pulledArtifacts"] = {"missingRequested": ["/vendor/lib64/camera/missing.bin"], "omittedDueToMaxPull": []}
            bp.write_text(json.dumps(b), encoding="utf-8")
            res = run_gate(SKILL_DIRS[0], ["--workspace", str(ws), "--through", "baseline", "--scope", "offline-readonly"])
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("missingRequested is non-empty", res.stdout)

    def test_r4_missing_customize_short_report_and_non_capture_evidence_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            zp = make_full_multilens_workspace(ws, live_mode=True)
            # Short report (<200B) must fail D10 and pass2 (never 100/100 pass2=PASS!)
            (ws / "CAPABILITY_GAP_AND_DELIVERY.md").write_text("short", encoding="utf-8")
            res = run_gate(SKILL_DIRS[0], ["--workspace", str(ws), "--through", "package", "--scope", "offline-readonly", "--artifact", str(zp)])
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("pass2=FAIL", res.stdout)
            self.assertNotIn("overall=100/100", res.stdout)

            # Lifecycle-only log without FPS/frame measurements must fail modeCaptures!
            (ws / "CAPABILITY_GAP_AND_DELIVERY.md").write_text("# Delivery\n" + ("verified evidence line\n" * 20), encoding="utf-8")
            vp = ws / "06-verification.json"
            v = json.loads(vp.read_text(encoding="utf-8"))
            v["modeCaptures"][0]["evidencePath"] = "recon/live_cycle.txt"
            vp.write_text(json.dumps(v), encoding="utf-8")
            res2 = run_gate(SKILL_DIRS[0], ["--workspace", str(ws), "--through", "live-verified", "--scope", "live-deploy", "--artifact", str(zp)])
            self.assertNotEqual(res2.returncode, 0)
            self.assertIn("lacks numeric frame/FPS capture measurements", res2.stdout)

            # Capture log reporting only 30fps must NOT satisfy a 60fps mode claim!
            wrong_ev = ws / "recon" / "wrong_30fps.txt"
            wrong_ev.write_text("HW_FPS=30.00 frames=120 drops=0\n", encoding="utf-8", newline="\n")
            for mc in v["modeCaptures"]:
                if mc["modeId"] == "main_4k60_video":
                    mc["evidencePath"] = "recon/wrong_30fps.txt"
                else:
                    mc["evidencePath"] = "recon/mode_captures.txt"
            vp.write_text(json.dumps(v), encoding="utf-8")
            res3 = run_gate(SKILL_DIRS[0], ["--workspace", str(ws), "--through", "live-verified", "--scope", "live-deploy", "--artifact", str(zp)])
            self.assertNotEqual(res3.returncode, 0)
            self.assertIn("CAPTURE_EVIDENCE_FPS_MISMATCH", res3.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
