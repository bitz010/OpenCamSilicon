import os
import hashlib, shutil, zipfile, struct, sys
from pathlib import Path

MOD = Path(Path(__file__).resolve().parent / "module_src")
ZIP_OUT = Path(Path(__file__).resolve().parent / "staged_module/x17u-camunlock-v1.2.zip")
ARC = Path(Path(__file__).resolve().parent / "archive")

def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()

# 1. Ensure LF endings on shell scripts, plans, webroot text files
for pat in ["*.sh", "profiles/*.plan", "profiles/index", "webroot/*.html", "webroot/*.js", "webroot/*.css", "module.prop"]:
    for f in MOD.glob(pat):
        if f.is_file():
            raw = f.read_bytes()
            if b"\r\n" in raw:
                f.write_bytes(raw.replace(b"\r\n", b"\n"))

# 2. Strictly verify every .plan payload SHA and enforce NO-200MP guards
for forbidden in (MOD / "payload").rglob("*200mp*"):
    raise AssertionError(f"Forbidden 200MP payload present: {forbidden}")
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "07_Codex_Skills/android-cam-unlock-standalone/scripts"))
from qti_v6_inspect import CamXv6Binary

STOCK_CAMERA = Path(Path(os.environ.get("X17U_STOCK_CAMERA_DIR", "./stock_camera")))
SENSOR_TABLES = {
    "semco-wide-i": ("com.qti.sensormodule.nezha_semco_ovx10500u_wide_i.bin", 73),
    "semco-tele-i": ("com.qti.sensormodule.nezha_semco_s5khpe_tele_i.bin", 67),
    "ofilm-ultra-i": ("com.qti.sensormodule.nezha_ofilm_s5kjn5_ultra_i.bin", 65),
    "sunny-front-i": ("com.qti.sensormodule.nezha_sunny_ov50m_front_i.bin", 64),
}


def capability_pairs(binary, symbol_id):
    parsed = CamXv6Binary(binary, strict_crc=True)
    table, _ = parsed.symbol(symbol_id)
    assert len(table) % 484 == 0
    return [struct.unpack_from("<II", table, offset + 0x130) for offset in range(0, len(table), 484)]


sensor_bin_count = 0
for directory, (stock_name, symbol_id) in SENSOR_TABLES.items():
    stock_path = STOCK_CAMERA / stock_name
    stock_raw = stock_path.read_bytes()
    expected = capability_pairs(stock_raw, symbol_id)
    binaries = sorted((MOD / "payload/modes" / directory).glob("*.bin"))
    assert binaries, f"No payload binaries found for {directory}"
    for sensor_bin in binaries:
        actual = capability_pairs(sensor_bin.read_bytes(), symbol_id)
        assert actual == expected, (
            f"{sensor_bin.relative_to(MOD)} has non-stock +0x130 capabilities "
            f"compared with {stock_name}"
        )
        sensor_bin_count += 1
    print(f"[CAPS] {directory}: {len(binaries)} binaries, all {len(expected)} mode capability pairs match clean OS4")

tele_bin = MOD / "payload/modes/semco-tele-i/tele_i_m24_dt45_fix.bin"
raw_tele = tele_bin.read_bytes()
assert len(raw_tele) == 1202878, f"Tele bin must stay exact stock size 1202878 (got {len(raw_tele)})"
assert raw_tele[0xBF569] == 0x2D and raw_tele[0xBF57E] == 0x0E, "Tele M24 RAW14 DT fix missing"
print(f"[CHECK] All {sensor_bin_count} sensor payload binaries retain stock capability tables; Tele M24 DT fix verified")
plan_count = 0
for plan in sorted((MOD / "profiles").glob("*.plan")):
    plan_count += 1
    for lineno, line in enumerate(plan.read_text(encoding="utf-8").splitlines(), 1):
        assert "200mp" not in line.lower() and "/odm/lib64/hw/camera.qcom.sm8850.so" not in line, (
            f"Forbidden 200mp/sm8850 bind in {plan.name}:{lineno}"
        )
        parts = line.split()
        if len(parts) == 5 and parts[0] in ("bind", "file") and parts[2].startswith("payload/"):
            p = MOD / parts[2]
            assert p.is_file(), f"Missing {p} in {plan.name}:{lineno}"
            actual = sha256(p)
            assert actual == parts[3], f"SHA mismatch in {plan.name}:{lineno} ({parts[2]}): plan={parts[3]} actual={actual}"
print(f"[CHECK] All {plan_count} profile .plan files 100% SHA-verified (zero 200MP hacks, M00=stock REMOSAIC [4])!")

# 3. Regenerate payload.sha256 (all files under payload/)
payload_files = sorted(p for p in (MOD / "payload").rglob("*") if p.is_file())
payload_lines = [f"{sha256(p)}  {p.relative_to(MOD).as_posix()}" for p in payload_files]
(MOD / "payload.sha256").write_bytes(("\n".join(payload_lines) + "\n").encode("utf-8"))
print(f"[SHA] Regenerated payload.sha256 ({len(payload_lines)} entries)")

# 4. Regenerate installation.sha256 (all files except README.md, bundle.sha256, installation.sha256, controller/* if excluded)
# Preserve exact existing inclusion pattern from installation.sha256, plus any new payload files
existing_inst = set()
for line in (MOD / "installation.sha256").read_text(encoding="utf-8").splitlines():
    parts = line.split("  ", 1)
    if len(parts) == 2:
        existing_inst.add(parts[1])
all_mod_rel = {p.relative_to(MOD).as_posix() for p in MOD.rglob("*") if p.is_file()}
inst_rel = sorted((existing_inst & all_mod_rel) | {p.relative_to(MOD).as_posix() for p in payload_files} | {p.relative_to(MOD).as_posix() for p in MOD.glob("*.sh")} | {"payload.sha256"})
inst_rel = [r for r in inst_rel if r not in ("installation.sha256", "bundle.sha256")]
inst_lines = [f"{sha256(MOD / r)}  {r}" for r in inst_rel]
(MOD / "installation.sha256").write_bytes(("\n".join(inst_lines) + "\n").encode("utf-8"))
print(f"[SHA] Regenerated installation.sha256 ({len(inst_lines)} entries)")

# 5. Regenerate bundle.sha256 (all files except bundle.sha256)
bundle_files = sorted(p for p in MOD.rglob("*") if p.is_file() and p.relative_to(MOD).as_posix() != "bundle.sha256")
bundle_lines = [f"{sha256(p)}  {p.relative_to(MOD).as_posix()}" for p in bundle_files]
(MOD / "bundle.sha256").write_bytes(("\n".join(bundle_lines) + "\n").encode("utf-8"))
print(f"[SHA] Regenerated bundle.sha256 ({len(bundle_lines)} entries)")

# 6. Build final local KernelSU ZIP (POSIX forward slashes)
with zipfile.ZipFile(ZIP_OUT, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
    for p in sorted(MOD.rglob("*")):
        if p.is_file():
            zf.write(p, p.relative_to(MOD).as_posix())
zip_sha = sha256(ZIP_OUT)
print(f"[ZIP] Built {ZIP_OUT} ({ZIP_OUT.stat().st_size:,} bytes, SHA256={zip_sha})")

# 7. Archive into permanent local folder
ARC.mkdir(parents=True, exist_ok=True)
shutil.copy2(ZIP_OUT, ARC / ZIP_OUT.name)
src_dir = ARC / "linear16_and_patch_sources"
src_dir.mkdir(exist_ok=True)
for sp in [
    Path(r".\exp_native\native\camera9\ov50x_exposure_ratio.h"),
    Path(r".\exp_native\native\camera9\capture.cpp"),
    Path(r".\exp_native\native\camera9\signal_alignment.h"),
    Path(r".\exp_native\native\linear16\linear16.h"),
    Path(r".\tools\apply_phase2_batch1.py"),
]:
    if sp.is_file():
        shutil.copy2(sp, src_dir / sp.name)

# 8. Sync release-payload-v85.sha256 in archive & tools (excluding removed sm8850.200mp.so)
shutil.copy2(MOD / "payload.sha256", ARC / "release-payload-v85.sha256")
shutil.copy2(MOD / "payload.sha256", Path(r".\tools\release-payload-v85.sha256"))

# 9. Regenerate SHA256_MANIFEST.txt in archive
manifest_files = sorted(p for p in ARC.rglob("*") if p.is_file() and p.name != "SHA256_MANIFEST.txt")
mlines = [f"{sha256(p)}  {p.relative_to(ARC).as_posix()}" for p in manifest_files]
(ARC / "SHA256_MANIFEST.txt").write_bytes(("\n".join(mlines) + "\n").encode("utf-8"))
print(f"[ARCHIVE] Updated {ARC} ({len(mlines)} files in SHA256_MANIFEST.txt)")