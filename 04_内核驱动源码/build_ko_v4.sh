#!/usr/bin/env bash
set -euo pipefail

die() { printf '%s\n' "$*" >&2; exit 1; }

[[ $# -eq 0 ]] || die "Usage: $0"
export LC_ALL=C
DIR="$(cd "$(dirname "$0")" && pwd)"
BASE=x90_dcg_helper_v4
SRC="$DIR/$BASE.c"
OUT_KO="$DIR/$BASE.ko"

LLD=ld.lld-18
compiler_version="$(clang-18 --version)" || die "Clang 18 is required"
grep -qE 'clang version 18\.' <<< "$compiler_version" || die "Clang 18 is required"
lld_version="$("$LLD" --version)" || die "LLD 18 is required"
grep -qE '(^|[[:space:]])LLD[[:space:]]+18\.' <<< "$lld_version" || die "LLD 18 is required"

tmp="$(mktemp -d "$DIR/.build_ko_v4.XXXXXXXX")"
trap 'rm -rf -- "$tmp"' EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM
tmp_ko="$tmp/${BASE}.ko"

# Resize the __this_module name only. The duplicate filler in __versions is fixed.
sed -e "s/kprobe_pre_test/${BASE}/g" \
    -e "/^  \.ascii \"${BASE}\"$/ { n; s/\.zero (56 - 15)$/\.zero (56 - ${#BASE})/; }" \
    "$DIR/modmeta.S" > "$tmp/modmeta.S"
clang-18 --target=aarch64-linux-gnu -c "$tmp/modmeta.S" -o "$tmp/modmeta.o"

clang-18 --target=aarch64-linux-gnu -O2 -mcmodel=small -ffreestanding -fno-builtin \
  -mgeneral-regs-only \
  -fno-stack-protector -fno-PIE -fvisibility=hidden -fdirect-access-external-data -flto \
  -fsanitize=cfi -fsanitize-cfi-cross-dso -fsanitize-cfi-canonical-jump-tables \
  -fno-sanitize-ignorelist -fsanitize=shadow-call-stack \
  -mbranch-protection=pac-ret+bti -ffixed-x18 \
  -c "$SRC" -o "$tmp/helper.bc"

"$LLD" -r -m aarch64linux -T "$DIR/module.lds" "$tmp/helper.bc" "$tmp/modmeta.o" -o "$tmp_ko"

header="$(llvm-readelf-18 -h "$tmp_ko")"
grep -qE 'Class:[[:space:]]+ELF64' <<< "$header" &&
  grep -qE 'Type:[[:space:]]+REL\b' <<< "$header" &&
  grep -qE 'Machine:[[:space:]]+AArch64' <<< "$header" || die "Expected an AArch64 ELF64 relocatable module"

llvm-objcopy-18 --dump-section ".modinfo=$tmp/modinfo" \
  --dump-section "__versions=$tmp/versions" \
  --dump-section ".gnu.linkonce.this_module=$tmp/this_module" "$tmp_ko" "$tmp/verified-copy.ko"
modinfo="$(tr '\000' '\n' < "$tmp/modinfo")"
name="$(grep '^name=' <<< "$modinfo")"
vermagic="$(grep '^vermagic=' <<< "$modinfo")"
expected_vermagic='vermagic=5.15.197-android13-8-g57f014ab7710-dirty SMP preempt mod_unload modversions aarch64'
[[ "$name" == "name=$BASE" && "$vermagic" == "$expected_vermagic" ]] || die "Unexpected module name or vermagic"
[[ "$(stat -c%s "$tmp/this_module")" == 960 ]] || die "Unexpected __this_module size"
[[ "$(stat -c%s "$tmp/versions")" == 256 ]] || die "Unexpected __versions size"
printf '%s' "$BASE" > "$tmp/name"
head -c "$((56 - ${#BASE}))" /dev/zero >> "$tmp/name"
dd if="$tmp/this_module" bs=1 skip=24 count=56 status=none | cmp -s "$tmp/name" - || die "Invalid __this_module name field"

symbols="$(llvm-readelf-18 -sW "$tmp_ko")"
grep -qE 'FUNC[[:space:]]+GLOBAL[[:space:]]+DEFAULT[[:space:]]+[0-9]+[[:space:]]+__cfi_check$' <<< "$symbols" ||
  die "Missing __cfi_check definition"

size="$(stat -c%s "$tmp_ko")"
mv -fT -- "$tmp_ko" "$OUT_KO"
printf 'Built: %s (%s bytes)\n' "$OUT_KO" "$size"
sha256sum -- "$OUT_KO"
