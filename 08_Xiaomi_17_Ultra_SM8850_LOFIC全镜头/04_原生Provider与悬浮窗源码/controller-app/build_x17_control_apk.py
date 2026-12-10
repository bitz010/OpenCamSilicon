#!/usr/bin/env python3
"""Rebuild and sign X17-Control.apk from controller_src + webroot while preserving Xposed hooks."""
import hashlib
import json
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
import zlib
from pathlib import Path

ROOT = Path(r"<WORK_ROOT>")
MOD = ROOT / "module_v85"
APK_PATH = MOD / "controller" / "X17-Control.apk"
WEBROOT = MOD / "webroot"
SRC_DIR = ROOT / "controller_src"
KEYSTORE = ROOT / "tools" / "x17_control_v85.jks"
ANDROID_JAR = Path(r"<ANDROID_SDK_ROOT>\platforms\android-35\android.jar")
BUILD_TOOLS = Path(r"<ANDROID_SDK_ROOT>\build-tools\35.0.1")
JAVAC = Path(r"<JDK21_JAVAC>")
JDK_BIN = JAVAC.parent


def read_uleb128(data: bytes, off: int):
    val = 0
    shift = 0
    while True:
        b = data[off]
        off += 1
        val |= (b & 0x7F) << shift
        if (b & 0x80) == 0:
            break
        shift += 7
    return val, off


def strip_control_classes_from_dex(dex_bytes: bytes) -> bytes:
    """Remove Lcom/x17uleica/control/* entries from DEX class_defs while keeping all other classes."""
    buf = bytearray(dex_bytes)
    str_ids_size, str_ids_off = struct.unpack_from("<II", buf, 56)
    type_ids_size, type_ids_off = struct.unpack_from("<II", buf, 64)
    class_defs_size, class_defs_off = struct.unpack_from("<II", buf, 96)

    def get_string(idx: int) -> str:
        s_off = struct.unpack_from("<I", buf, str_ids_off + idx * 4)[0]
        _, p = read_uleb128(buf, s_off)
        end = buf.index(0, p)
        return buf[p:end].decode("utf-8", errors="replace")

    def get_type_name(type_idx: int) -> str:
        str_idx = struct.unpack_from("<I", buf, type_ids_off + type_idx * 4)[0]
        return get_string(str_idx)

    kept_defs = []
    removed = []
    for i in range(class_defs_size):
        entry_off = class_defs_off + i * 32
        entry = bytes(buf[entry_off:entry_off + 32])
        class_idx = struct.unpack_from("<I", entry, 0)[0]
        name = get_type_name(class_idx)
        if name.startswith("Lcom/x17uleica/control/"):
            removed.append(name)
        else:
            kept_defs.append(entry)

    print(f"Stripped {len(removed)} com.x17uleica.control classes, kept {len(kept_defs)} Xposed classes")
    assert len(kept_defs) > 0, "No Xposed classes left in DEX!"

    # Rewrite class_defs in place (tail bytes become harmless padding)
    for i, entry in enumerate(kept_defs):
        buf[class_defs_off + i * 32:class_defs_off + (i + 1) * 32] = entry
    for i in range(len(kept_defs), class_defs_size):
        buf[class_defs_off + i * 32:class_defs_off + (i + 1) * 32] = b"\x00" * 32
    struct.pack_into("<I", buf, 96, len(kept_defs))

    # Also update map_list count for TYPE_CLASS_DEF_ITEM (0x0006)
    map_off = struct.unpack_from("<I", buf, 52)[0]
    if map_off:
        map_size = struct.unpack_from("<I", buf, map_off)[0]
        for m in range(map_size):
            item_off = map_off + 4 + m * 12
            item_type, _, item_cnt, item_pos = struct.unpack_from("<HHII", buf, item_off)
            if item_type == 0x0006 and item_pos == class_defs_off:
                struct.pack_into("<I", buf, item_off + 4, len(kept_defs))
                break

    # Fix SHA-1 (bytes 12..32 over 32..end) and Adler-32 (bytes 8..12 over 12..end)
    sha1 = hashlib.sha1(buf[32:]).digest()
    buf[12:32] = sha1
    adler = zlib.adler32(buf[12:]) & 0xFFFFFFFF
    struct.pack_into("<I", buf, 8, adler)
    return bytes(buf)


def run(cmd, env=None):
    print("+", " ".join(str(x) for x in cmd))
    r = subprocess.run([str(x) for x in cmd], capture_output=True, text=True, env=env)
    if r.returncode != 0:
        print(r.stdout)
        print(r.stderr, file=sys.stderr)
        sys.exit(r.returncode)
    return r.stdout


def main():
    # Validate app.js syntax first
    run([r"node", "--check", str(WEBROOT / "app.js")])

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        classes_dir = tmp / "classes"
        classes_dir.mkdir()
        dex_out = tmp / "dex_out"
        dex_out.mkdir()

        # 1. Extract original APK pieces & strip old com.x17uleica.control classes from classes.dex
        with zipfile.ZipFile(APK_PATH, "r") as zin:
            orig_dex = zin.read("classes.dex")
            manifest = zin.read("AndroidManifest.xml")
            resources = zin.read("resources.arsc")
            orig_xposed_init = zin.read("assets/xposed_init").decode("utf-8")

        init_lines = [ln.strip() for ln in orig_xposed_init.splitlines() if ln.strip()]
        if "com.x17uleica.control.Camera9FilterHook" not in init_lines:
            init_lines.append("com.x17uleica.control.Camera9FilterHook")
        xposed_init = ("\n".join(init_lines) + "\n").encode("utf-8")

        stripped_dex = tmp / "xposed_only.dex"
        stripped_dex.write_bytes(strip_control_classes_from_dex(orig_dex))

        # 1b. Compile minimal compileOnly Xposed API stubs (NOT bundled into APK classes.dex!)
        stubs_src = tmp / "xposed_stubs_src"
        stubs_cls = tmp / "xposed_stubs_cls"
        stubs_cls.mkdir()
        stub_files = {
            "de/robv/android/xposed/IXposedHookLoadPackage.java": (
                "package de.robv.android.xposed;\n"
                "import de.robv.android.xposed.callbacks.XC_LoadPackage;\n"
                "public interface IXposedHookLoadPackage {\n"
                "    void handleLoadPackage(XC_LoadPackage.LoadPackageParam lpparam) throws Throwable;\n"
                "}\n"
            ),
            "de/robv/android/xposed/callbacks/XC_LoadPackage.java": (
                "package de.robv.android.xposed.callbacks;\n"
                "public abstract class XC_LoadPackage {\n"
                "    public static final class LoadPackageParam {\n"
                "        public String packageName;\n"
                "        public String processName;\n"
                "        public ClassLoader classLoader;\n"
                "    }\n"
                "}\n"
            ),
            "de/robv/android/xposed/XC_MethodHook.java": (
                "package de.robv.android.xposed;\n"
                "public abstract class XC_MethodHook {\n"
                "    protected void beforeHookedMethod(MethodHookParam param) throws Throwable {}\n"
                "    protected void afterHookedMethod(MethodHookParam param) throws Throwable {}\n"
                "    public static final class MethodHookParam {\n"
                "        public Object thisObject;\n"
                "        public Object[] args;\n"
                "        public Object getResult() { return null; }\n"
                "        public void setResult(Object result) {}\n"
                "    }\n"
                "    public class Unhook { public void unhook() {} }\n"
                "}\n"
            ),
            "de/robv/android/xposed/XposedBridge.java": (
                "package de.robv.android.xposed;\n"
                "public final class XposedBridge {\n"
                "    public static void log(String text) {}\n"
                "    public static void log(Throwable t) {}\n"
                "}\n"
            ),
            "de/robv/android/xposed/XposedHelpers.java": (
                "package de.robv.android.xposed;\n"
                "public final class XposedHelpers {\n"
                "    public static XC_MethodHook.Unhook findAndHookMethod(Class<?> clazz, String methodName, Object... parameterTypesAndCallback) { return null; }\n"
                "}\n"
            ),
        }
        stub_paths = []
        for rel, content in stub_files.items():
            sp = stubs_src / rel
            sp.parent.mkdir(parents=True, exist_ok=True)
            sp.write_text(content, encoding="utf-8")
            stub_paths.append(str(sp))
        run([JAVAC, "--release", "11", "-encoding", "UTF-8", "-d", str(stubs_cls), *stub_paths])

        # 2. Compile new com/x17uleica/control/*.java against android.jar + compileOnly Xposed stubs
        java_files = sorted(SRC_DIR.rglob("*.java"))
        run([
            JAVAC, "--release", "11",
            "-encoding", "UTF-8",
            "-cp", f"{ANDROID_JAR};{stubs_cls}",
            "-d", str(classes_dir),
            *[str(f) for f in java_files],
        ])

        # 3. Merge new .class files + stripped Xposed DEX with d8 (stubs passed ONLY as --classpath!)
        import os
        env = os.environ.copy()
        env["PATH"] = str(JDK_BIN) + ";" + env.get("PATH", "")
        env["JAVA_HOME"] = str(JDK_BIN.parent)
        class_files = sorted(classes_dir.rglob("*.class"))
        run([
            BUILD_TOOLS / "d8.bat",
            "--min-api", "30",
            "--release",
            "--lib", str(ANDROID_JAR),
            "--classpath", str(stubs_cls),
            "--output", str(dex_out),
            str(stripped_dex),
            *[str(f) for f in class_files],
        ], env=env)

        merged_dex = dex_out / "classes.dex"
        assert merged_dex.exists(), "d8 did not produce classes.dex"
        assert not (dex_out / "classes2.dex").exists(), "Unexpected multidex classes2.dex"

        # 4. Pack unsigned APK
        unsigned_apk = tmp / "unsigned.apk"
        aligned_apk = tmp / "aligned.apk"
        signed_apk = tmp / "signed.apk"
        with zipfile.ZipFile(unsigned_apk, "w", compression=zipfile.ZIP_DEFLATED) as zout:
            zout.writestr("AndroidManifest.xml", manifest)
            zout.writestr("resources.arsc", resources, compress_type=zipfile.ZIP_STORED)
            zout.writestr("classes.dex", merged_dex.read_bytes())
            zout.writestr("assets/xposed_init", xposed_init)
            zout.writestr("assets/index.html", (WEBROOT / "index.html").read_bytes())
            zout.writestr("assets/style.css", (WEBROOT / "style.css").read_bytes())
            zout.writestr("assets/app.js", (WEBROOT / "app.js").read_bytes())

        run([BUILD_TOOLS / "zipalign.exe", "-f", "-p", "4", str(unsigned_apk), str(aligned_apk)])
        run([
            BUILD_TOOLS / "apksigner.bat", "sign",
            "--ks", str(KEYSTORE),
            "--ks-pass", "pass:x17v85pass",
            "--key-pass", "pass:x17v85pass",
            "--ks-key-alias", "x17v85",
            "--out", str(signed_apk),
            str(aligned_apk),
        ], env=env)
        run([BUILD_TOOLS / "apksigner.bat", "verify", "--verbose", str(signed_apk)], env=env)

        shutil.copy2(signed_apk, APK_PATH)

    apk_bytes = APK_PATH.read_bytes()
    sha = hashlib.sha256(apk_bytes).hexdigest()
    (MOD / "controller" / "apk.sha256").write_text(f"{sha}  controller/X17-Control.apk\n", encoding="utf-8", newline="\n")

    vj_path = MOD / "variant.json"
    vj = json.loads(vj_path.read_text(encoding="utf-8"))
    vj["controller_apk_sha256"] = sha
    vj["default_profile"] = "exp-12-60"
    vj_path.write_text(json.dumps(vj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(f"SUCCESS: X17-Control.apk rebuilt ({len(apk_bytes)} bytes), SHA256={sha}")


if __name__ == "__main__":
    main()
