# Windows, ADB, Android `mksh` & KernelSU Hard Invariants

Every pitfall below was hit on real Android devices and solved permanently. Follow ALL of them strictly.

## 1. Windows Host & ADB Survival Rules

1. **Zero System-Drive (`C:`) Scratch Writes**:
   - Check drive free space before pulling dumps or building packages.
   - Always point `TEMP`, `TMP`, staging folders, and outputs to a roomy workspace/data drive (never `C:\Users\...\AppData\Local\Temp` when `C:` is tight).
2. **Non-ASCII / Chinese Path `adb pull` Failure**:
   - Windows `adb.exe` corrupts or fails on non-ASCII destination paths.
   - **Rule**: Prefer `scripts/cam_recon.py`'s read-only `adb exec-out` tar streaming + Python `tarfile` extraction (zero device writes, full Unicode path support). Only if `exec-out` is unavailable, fall back to a temporary ASCII tar archive in `/data/local/tmp/` and clean it up immediately.
3. **PowerShell Quoting with `adb shell su -c`**:
   - Nested quotes in PowerShell `adb shell "su -c '...'"` frequently break `$var` expansion or drop inner quotes.
   - **Rule**: Prefer binary LF-only stdin (`adb shell su -c sh` via Python `subprocess.run(..., input=lf_bytes, text=False)`, as implemented in `scripts/cam_recon.py`) for zero device writes. Only when interactive/multi-step device execution is required, write an LF-only script to `/data/local/tmp/run.sh`, execute it, and delete it afterward.
4. **Python Auto-Discovery**:
   - On Windows, `python` may not be on `PATH`. Check `python`, `py -3`, `%LOCALAPPDATA%\Programs\Python\Python3*\python.exe`, or custom drive Python installs before giving up.
5. **Windows ACLs on Created Skill/Tool Files**:
   - If running under restricted sandboxes on Windows, reset inherited permissions (`icacls <dir> /reset /T`) when installing shared tools/skills so other agent sandboxes can read them.
6. **Headless Root Camera2 RAW/FPS Probing (NEVER `adb install` GUI APKs!)**:
   - Chinese OEM ROMs (ColorOS/OxygenOS, MIUI/HyperOS, OriginOS, MagicOS) show interactive USB-install confirmation popups that hang/timeout on a locked screen when running `adb install`.
   - **Rule**: ALWAYS write and compile a **headless CLI Camera2 probe** and run it directly from `/data/local/tmp` as **`su 1000`** (`AID_SYSTEM` holds `android.permission.CAMERA` headless with ZERO APK install, ZERO UI popup, and works even when the screen is locked!):
     - **Method A (Preferred — Native Android NDK CLI)**: Locate `aarch64-linux-android*-clang++` under `$ANDROID_NDK_HOME`, `$ANDROID_HOME/ndk/*`, or `%LOCALAPPDATA%/Android/Sdk/ndk/*`; write a minimal C++17 probe using `libcamera2ndk` + `libmediandk` (capture `ACAMERA_SENSOR_TIMESTAMP`, `ACAMERA_SENSOR_SENSITIVITY`, `ACAMERA_SENSOR_EXPOSURE_TIME`, `ACAMERA_SENSOR_FRAME_DURATION`, and RAW16 pixel-purity stats: `mean`, `std`, `min/max`, `zero_fraction`, `stuck_rows`, Bayer `R/Gr/Gb/B`), compile with **`-O2 -std=c++17 -lcamera2ndk -lmediandk -landroid -static-libstdc++`** (**`-static-libstdc++` is MANDATORY** because Android `/system/lib64` does NOT ship NDK `libc++_shared.so`!), push to `/data/local/tmp/`, `chmod 755`, and run via `su 1000 -c '/data/local/tmp/<probe> ...'`.
     - **Method B (Zero-NDK Fallback — Headless DEX via `app_process64`)**: If no NDK is installed, push a compiled `.dex` to `/data/local/tmp/probe.dex` (`chmod 644`) and invoke headless via `su 1000 -c 'CLASSPATH=/data/local/tmp/probe.dex app_process64 /system/bin <MainClass> ...'`.
7. **Magisk/KSU `resetprop -p -d` Persistent-Delete Quirk**:
   - If a `persist.*` property is already absent from runtime memory, `resetprop -p -d KEY` exits with `not found` and **leaves `/data/property/persistent_properties` untouched**!
   - **Fix**: When purging persistent storage, run `resetprop -n KEY 1 && resetprop -p -d KEY`, then verify BOTH `getprop` and `resetprop -P` are clean.

## 2. Android `mksh` & KernelSU Module Hard Invariants

1. **`/mnt` Is Mounted `noexec` — NEVER Bind-Mount `.so` Directly From `/mnt` or `/data`**:
   - If you bind-mount a `.so` file backed by a `noexec` filesystem, `dlopen` fails silently or crashes `vendor.camera-provider`!
   - **Fix**: Create a dedicated module mountpoint (e.g. `/dev/<mod>_stage` or `/mnt/vendor/<mod>_stage`), mount a private `tmpfs` with **`-o mode=0755,exec,seclabel`**, copy staged files into it, mirror exact SELinux contexts via Android Toybox-safe `stat -c %C` + `chcon` (**Android Toybox `chcon` has NO `--reference` flag!** Always run: `CTX=$(stat -c %C "$STOCK_TARGET") && chcon "$CTX" "$STAGED_FILE"`), and bind-mount from that `exec` tmpfs onto the `/odm` or `/vendor` targets.
2. **Tmpfs Owner Sentinel File (Prevent Foreign Unmount)**:
   - Immediately after mounting your private `tmpfs`, write an owner sentinel file (e.g. `$STAGE_DIR/.<mod_id>_owner`).
   - On `off` / `uninstall`, ONLY `umount "$STAGE_DIR"` if that sentinel file exists! Never blindly `umount` a path you didn't mount.
3. **STOP Camera Provider BEFORE `umount` AND Wait for Camera2 Registration After `start`**:
   - Running `umount` on a bind-mounted `.so` currently `mmap`'d by `vendor.camera-provider` / `camerahalserver` fails with `EBUSY`.
   - **Post-restart readiness trap**: `init.svc.vendor.camera-provider=running` turns true BEFORE `cameraserver` finishes enumerating cameras (sampling `dumpsys media.camera` immediately can read `0 cameras`!).
   - **Exact Sequence for `on` / `off`**:
     1. Acquire lock (inline `9>"$LOCK"`).
     2. `stop <camera_provider_service>` and wait until `pidof` is empty (~5s timeout).
     3. Perform all `umount` / `mount --bind` operations + property updates (`resetprop -n` / `resetprop --delete`, checking BOTH runtime `getprop` and persistent `resetprop -P` if cleaning).
     4. `start <camera_provider_service>` and poll `dumpsys media.camera | awk '/static information:/ {c++} END {print c+0}'` (drained to EOF!) until expected camera count registers (~15s timeout).
   - **Never reboot the device unnecessarily** during live probes unless strictly required for recovery or explicitly requested.
4. **Global Mount Namespace (`nsenter -t 1 -m`)**:
   - KernelSU / Magisk root shells may run in a private mount namespace. Always execute `mount` and `umount` via `nsenter -t 1 -m -- ...` so `init` and restarted HAL daemons see the mounts globally.
5. **`mksh` `exec 9>` `O_CLOEXEC` Trap (Breaks `flock` with `EBADF`)**:
   - In Android's `mksh`, `exec 9>"$LOCKFILE"` marks FD 9 `O_CLOEXEC`, so spawning `/system/bin/flock -n 9` immediately fails with `EBADF`!
   - **Fix**: ALWAYS use inline subshell/block redirection so FD 9 is inherited by `flock`:
     ```sh
     {
       flock -n 9 || { echo "busy"; exit 1; }
       # ... critical section ...
     } 9>"$LOCKFILE"
     ```
6. **`mksh` `E2BIG` AND `SIGPIPE` Traps on `dumpsys media.camera`**:
   - **`E2BIG` trap**: `dumpsys media.camera` frequently exceeds 1 MB. Storing it in a shell variable (`OUT=$(dumpsys media.camera)`) and passing it to `/system/bin/printf` or `echo` hits Linux's `MAX_ARG_STRLEN=128KiB` and fails with `Argument list too long (E2BIG)`!
   - **`SIGPIPE` HAL-crash trap**: NEVER pipe `dumpsys media.camera` into `head` or an `awk` script that calls `exit` early! Closing the pipe before EOF sends `SIGPIPE` into the Binder dump writer and **crashes/restarts `vendor.camera-provider`**!
   - **Fix**: ALWAYS stream `dumpsys media.camera` to EOF — either redirect to a file or pipe into `awk` that reads every line to EOF without early `exit`.
7. **Async `service.sh` + Offline Candidate Boot-Disable Guard**:
   - Never restart camera HAL or block inside `post-fs-data.sh` (causes bootloops).
   - In `service.sh`, background a subshell `( ... ) &` waiting for `sys.boot_completed=1`.
   - **Offline Candidate Safety**: Unverified offline candidate ZIPs MUST default to boot-disabled (require an explicit opt-in / verified sentinel file before auto-applying on boot, and write a fuse marker on failure so a failed boot does not retry forever!).
   - Return **non-zero exit codes** from `<dev>cam.sh status` whenever state is `degraded` or `needs-recovery`!
8. **Strict `customize.sh` Firmware Guard**:
   - Verify `ro.board.platform`, `ro.product.device` / `ro.build.product`, and **exact stock SHA-256** of every file to be overlaid. Abort install cleanly (`abort "..."`) if ANY stock file mismatches — never blindly overlay binaries across different ROM versions!
9. **True Runtime Mapping Verification (`/proc/<pid>/map_files`)**:
   - `mount | grep` only proves the VFS mount exists; it does NOT prove the running camera daemon loaded your patched `.so`!
   - Always verify live loaded binaries via:
     `sha256sum /proc/$(pidof <camera_provider>)/map_files/*` (matching your patched `.so` SHA-256) AND confirm unlocked capabilities in `dumpsys media.camera`.
10. **Clean Idempotency & Rollback Test**:
    - Every module MUST pass `on -> status -> off -> status -> on -> status` cleanly with zero leftover mounts, zero `EBUSY` warnings, and exact property restore (`persist.vendor.camera.maxRAWSizes` on Qualcomm).
11. **CamX Offline Log Bloat & Cleanup Check.** Audit `/data/vendor/camera/offlinelog/` for accumulated debug dumps. Set `enableTxtLogging=0`, `offlineLogNumber=0`, `xiaomiBinLogNumber=0`, and `xiaomiBinConfigLogNumber=0` in `camxoverridesettings.txt`. Clear existing debug dumps as needed and verify the directory stays small after capture.
12. **Non-Blocking KSU WebUI / Floating Overlay Control.** Run HAL restarts asynchronously. Poll the module's actual state and config files, clear loading indicators when the operation succeeds or fails, and preserve user mode selections across upgrades.
