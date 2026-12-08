#!/usr/bin/env bash
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
PARENT="$(dirname "$DIR")"
BASE="x90_multi_oc_exp"
SRC="$DIR/${BASE}.c"
OUT_KO="$DIR/${BASE}.ko"
LLD=ld.lld-18
tmp="$(mktemp -d "$DIR/tmp/build_ko.XXXXXXXX")"
trap 'rm -rf -- "$tmp"' EXIT

sed -e "s/kprobe_pre_test/${BASE}/g" \
    -e "s/\.zero (56 - 15)$/\.zero (56 - ${#BASE})/" \
    "$PARENT/modmeta.S" > "$tmp/modmeta.S"
clang-18 --target=aarch64-linux-gnu -c "$tmp/modmeta.S" -o "$tmp/modmeta.o"

extra_flags=("$@")
if [[ ${#extra_flags[@]} -eq 0 && -n "${EXTRA_CFLAGS:-}" ]]; then
  read -r -a extra_flags <<< "$EXTRA_CFLAGS"
fi

clang-18 --target=aarch64-linux-gnu -O2 -mcmodel=small -ffreestanding -fno-builtin \
  -mgeneral-regs-only -Wall -Wextra \
  -fno-stack-protector -fno-PIE -fvisibility=hidden -fdirect-access-external-data -flto \
  -fsanitize=cfi -fsanitize-cfi-cross-dso -fsanitize-cfi-canonical-jump-tables \
  -fno-sanitize-ignorelist -fsanitize=shadow-call-stack \
  -mbranch-protection=pac-ret+bti -ffixed-x18 "${extra_flags[@]}" \
  -c "$SRC" -o "$tmp/helper.bc"

"$LLD" -r -m aarch64linux -T "$PARENT/module.lds" "$tmp/helper.bc" "$tmp/modmeta.o" -o "$tmp/${BASE}.ko"
mv -fT -- "$tmp/${BASE}.ko" "$OUT_KO"
printf 'Built %s (%s bytes) [%s]\n' "$OUT_KO" "$(stat -c%s "$OUT_KO")" "${EXTRA_CFLAGS:-default}"
