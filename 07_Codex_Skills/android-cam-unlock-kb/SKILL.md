---
name: android-cam-unlock-kb
description: Baby-proof, low-context, fail-closed Android camera sensor reverse-engineering, all-lens full-resolution/HFR/DCG/LOFIC unlocking, pixel-pure overclocking, and reversible KernelSU module packaging anchored to the OpenCamSilicon Knowledge Base (KB_ROOT). Built with a 4-Card Router + 1-page sensor index + 3-round circuit breaker so even local 35B quantized models can safely unlock every lens without looping or hallucinating.
metadata:
  short-description: Baby-proof fail-closed live Android camera unlock (4-card router)
---

# Android Camera Live Unlock & OC — Baby-Proof Router Card (v8.0)

You are unlocking ALL physical camera lenses (Full-Res 50MP/200MP, 4K60/120, 8K, ISZ, HFR, and verified hardware DCG/LOFIC) on a rooted Android phone via a **100% reversible KernelSU/Magisk module**, anchored to `<KB_ROOT>`.

## Resolve `<KB_ROOT>` (Never Run Recursive Search Over `<KB_ROOT>`!)
1. Env `CAM_UNLOCK_KB_ROOT` (if set and contains `01_通用移植教程/`).
2. `<SKILL_DIR>/../..` (when invoked from inside the cloned OpenCamSilicon repo).
3. Current working directory (if it contains `01_通用移植教程/`).

## 4 Iron Rules (NEVER Break These)
1. **Read ONE Card at a Time — Never Drown Your Context**: Never read giant historical manuals or run `Get-ChildItem -Recurse` over `<KB_ROOT>`. Start with `<KB_ROOT>/hardware-database/BABY_QUICK_INDEX.md` (1 page) + the single Card for your current stage below.
2. **All Lenses, Both Tracks, Retail Floor, Never Skip `audit_gate.py`**: Every physical lens (Front `4k` + every Rear `full_res`, `4k`/`isz`, `1080p_hfr`, BOTH `raw` & `video` tracks) must stay `>= max(retailSpecFps, stockFps)` and pass `scripts/audit_gate.py --workspace <WS> --through <stage> --scope <SCOPE>` (`VERDICT=PASS`) before advancing. Never hand-write `AUDIT_SCORECARD.md`.
3. **100% Reversible & Hardware-Safe**: Never flash `/vendor` directly; never pipe `dumpsys media.camera` into `head` (`SIGPIPE` kills provider); never patch a shared `symbolID` in-place on CamX v6; never binary-patch `camera.qcom.core.so` before proving `persist.vendor.camera.maxRAWSizes=55` failed in `04-experiments.json`; never write dumps to low-space `C:`.
4. **3-Round Circuit Breaker & Anti-Hallucination**: Never claim DCG/LOFIC without static register + `.so` + live RAW16 pixel-purity (`code step == 1`) proof. If any crash or unknown binary fails 3 focused attempts, immediately roll back via **Card D** and emit `<WS>/HANDOFF.md` instead of looping.

---

## 4-Card Stage Router (Follow Strictly in Order)

| Stage | Goal & Gate | Open ONLY This Card |
|---|---|---|
| **Stage 0–2** | Read-only ADB recon (`cam_recon.py`), 1-page KB lookup (`BABY_QUICK_INDEX.md`), binary inventory (`ocs_atlas.py` / `qti_v6_inspect.py` / `elf_arm64_inspect.py`) → `01-baseline.json` + `02-inventory.json` | [Card A: Recon & KB Lookup](references/card-a-recon-and-kb.md) |
| **Stage 3–4** | Full-lens matrix (`03-capabilities.json`), Qualcomm `maxRAWSizes=55` / MTK metastore unlock, line-rate `L = FLL×fps` optimization, reversible KSU `.zip` → `--through package` | [Card B: All-Lens Full-Res & HFR Unlock](references/card-b-all-lens-unlock.md) |
| **Stage 4–6** | Hardware DCG/LOFIC verification (Sony `0x3170` trap / OV / Samsung / SmartSens), `cam2_oc_bench` RAW16 pixel-purity test, 2-pass adversarial `--through live-verified`, PR-ready KB sync (`validate_hardware_db.py`) | [Card C: HDR/DCG & Live Pixel Verification](references/card-c-hdr-dcg-verify.md) |
| **Emergency / Stuck** | Camera black-screen / crash rollback, 30-line `logcat` triage, 3-round circuit breaker → `HANDOFF.md` | [Card D: Failure Recovery & 3-Round Breaker](references/card-d-safety-breaker.md) |

## Bundled Deterministic Scripts & Deep References
- **Scripts** (`<SKILL_DIR>/scripts/`): `cam_recon.py`, `qti_v6_inspect.py`, `elf_arm64_inspect.py`, `audit_gate.py` (plus sibling `../android-cam-offline-atlas/scripts/ocs_atlas.py` for Chromatix v3/v5/v6 decoding).
- **Deep References** (open ONLY when needed by Cards A–D): `references/audit-scorecard.md`, `references/platform-and-pitfalls.md`, `references/re-thought-chain.md`, `references/kb-map.md`.
- **Standalone Offline Mode Atlas Only?** If you have an unpacked OTA folder with NO physical phone, stop and use sibling skill `07_Codex_Skills/android-cam-offline-atlas/SKILL.md` instead!
