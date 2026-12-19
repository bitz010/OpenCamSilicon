# Card 3: No-Decoder Anti-Dead-End Playbook

Use this card ONLY when `ocs_atlas.py scan` printed `ROUTE : CARD_3_NO_DECODER_PLAYBOOK`.

## 3 Anti-Loop Iron Rules (CRITICAL FOR SMALL MODELS)

1. **NEVER read `ocs_atlas.py` source code** and **NEVER hand-write `proto_extract.py` or `probe1..20.py`!** Reading a 1,000-line script causes context-forgetting loops.
2. **Maximum 10 shell commands total in Card 3.** Everything is done through `probe --deep --emit-layout` + `extract --layout` (a 20-line JSON offset map!).
3. **If the file is NOT `QTI Chromatix Header` (e.g. MediaTek, Kirin, encrypted, or unknown binary):** DO NOT guess or write a parser — jump straight to **Step 4 (`handoff`)** after Step 1!

---

## Step 1 — Run Deep Anatomy Probe & Auto-Emit `layout_guess.json`

Pick the largest unsupported sensor `.bin` (usually the main wide lens) and its sibling `.so` (if present), then run:

```bash
<PYTHON> <SKILL_DIR>/scripts/ocs_atlas.py probe "<TARGET_BIN>" --deep \
  --emit-layout "<WORK_DIR>/layout_guess.json" --out "<WORK_DIR>/probe_bin.json"
<PYTHON> <SKILL_DIR>/scripts/ocs_atlas.py probe "<TARGET_SO>" --out "<WORK_DIR>/probe_so.json"
```

Check the output immediately:
- If it prints `PROBE UNKNOWN BINARY` (not QTI Chromatix) or `layout_guess.json` was NOT written → **Go straight to Step 4 (`handoff`)!**
- If it printed `LAYOUT_TEMPLATE_WRITTEN: .../layout_guess.json` → proceed to **Step 2**.

---

## Step 2 — Test `layout_guess.json` With Data-Driven `extract --layout` (Round 1)

Test the auto-discovered 20-line `layout_guess.json` on the target file first (and track the hard 3-round circuit breaker):

```bash
<PYTHON> <SKILL_DIR>/scripts/ocs_atlas.py extract "<INPUT_DIR>" \
  --layout "<WORK_DIR>/layout_guess.json" \
  --only-file "<TARGET_BIN_NAME>" \
  --breaker-state "<WORK_DIR>/breaker.json" \
  --out "<WORK_DIR>/draft_test.json"

<PYTHON> <SKILL_DIR>/scripts/ocs_atlas.py sanity "<WORK_DIR>/draft_test.json"
```

- **If `sanity` prints `VERDICT=PASS`**: You cracked the unknown Chromatix version! Now run `extract --layout "<WORK_DIR>/layout_guess.json"` WITHOUT `--only-file` to decode ALL lenses into `<WORK_DIR>/draft.json`, verify `sanity`, and jump directly to **Card 2 Steps 2–4** (`summary` → `review.json` → `finalize` → `ocs_render.py`)!
- **If `extract` or `sanity` fails**: Proceed to **Step 3** (max 2 tiny JSON edits = Round 2 and Round 3).

---

## Step 3 — Adjust ONLY `layout_guess.json` (Rounds 2 & 3 Max)

Read the exact error message from Step 2 and adjust ONLY the failing offset in the 20-line `<WORK_DIR>/layout_guess.json`:
- `body size != len-4` → change `crcBytes` between `4` and `8`.
- `Invalid symStride` → change `symStride` between `12` and `16`.
- `Invalid modStride` → change `modStride` between `32` and `60`.
- `PHYSICS_FPS` / `PHYSICS_TIMING` → check `modeFpsOff` (an IEEE-754 `<d` double `5.0..480.0`) and set `modeTimingOff = modeFpsOff - 28` (`0x1C`).
- `streamStride` / `PHYSICS_GEOM` → `streamStride` is typically `84` (`streamDtOff=8`, `streamUnpackFmt="<7I"`) or `89` (`streamDtOff=12`, `streamUnpackFmt="<B7I"`).
- `regStride` → typically `40` (`regAddrU32Index=2`), `56` (`regAddrU32Index=6`), or `60` (`regAddrU32Index=7`).

Re-run Step 2 (`extract --layout ... --breaker-state ...` + `sanity`).

---

## Step 4 — Mandatory 3-Round Circuit Breaker (`handoff`)

If `BREAKER_FAILED_ROUNDS=3/3` / `CIRCUIT_BREAKER_TRIPPED` is printed, OR `sanity` still fails after Round 3, OR the binary is non-Chromatix:

1. **STOP IMMEDIATELY.** Do not try Round 4, and do NOT write custom `v2_probe*.py` / parser scripts after tripping the breaker.
2. Write a short 10-line `<WORK_DIR>/attempts.md` noting which step failed and what `probe_bin.json` showed.
3. Run:

```bash
<PYTHON> <SKILL_DIR>/scripts/ocs_atlas.py handoff "<INPUT_DIR>" \
  --out "<WORK_DIR>/handoff_bundle" \
  --attempts "<WORK_DIR>/attempts.md"
```

4. **CIRCUIT-BREAKER COMPLETION RULE (Overrides generic "keep trying" instincts):** Generating `<WORK_DIR>/handoff_bundle/HANDOFF_REPORT.md` **IS the user's explicit completion condition** for an unsupported binary container. Update `<WORK_DIR>/WORK_STATE.md` with `STATUS=HANDOFF_READY`, report cleanly to the user with the path to `<WORK_DIR>/handoff_bundle/HANDOFF_REPORT.md`, and **END YOUR TURN IMMEDIATELY** (ZERO further tool calls!).
