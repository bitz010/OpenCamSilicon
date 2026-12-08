#!/usr/bin/env bash
set -euo pipefail

die() { printf '%s\n' "$*" >&2; exit 1; }

[[ $# -ge 1 && $# -le 2 ]] || die "Usage: $0 <source.c> [out_name]"

SRC="$1"
DIR="$(cd "$(dirname "$0")" && pwd)"
SOURCE_BASE="$(basename "$SRC" .c)"
BASE="$SOURCE_BASE"
if [[ $# == 2 ]]; then
  BASE="$2"
elif [[ "$SOURCE_BASE" == x90_dcg_helper ]]; then
  BASE=x90_dcg_helper1
fi

# modmeta.S reserves 56 bytes including the terminating NUL.
export LC_ALL=C
[[ "$BASE" =~ ^[a-zA-Z0-9_]{1,55}$ ]] || die "Invalid module name: $BASE (use 1-55 ASCII letters, digits, or underscores)"
OUT_KO="$DIR/${BASE}.ko"

# Split flags on whitespace without shell evaluation or pathname expansion.
extra_flags=()
read -r -d '' -a extra_flags < <(printf '%s\0' "${EXTRA_CFLAGS:-}")
LLD=ld.lld
if command -v ld.lld-18 >/dev/null 2>&1; then
  LLD=ld.lld-18
fi
if [[ "${BASE,,}" == x90_dcg_helper1 ]]; then
  [[ "$BASE" == x90_dcg_helper1 ]] || die "Use the exact production module name x90_dcg_helper1"
  expected_src="$(realpath -e -- "$DIR/x90_dcg_helper.c")" || die "Missing production source: $DIR/x90_dcg_helper.c"
  actual_src="$(realpath -e -- "$SRC")" || die "Cannot resolve source: $SRC"
  [[ "$actual_src" == "$expected_src" ]] || die "$BASE requires $DIR/x90_dcg_helper.c"
  SRC="$expected_src"
  # Preserve extra trailing newlines so the version check rejects blank lines.
  lld_version="$("$LLD" --version && printf '.')" || die "Cannot query linker version: $LLD"
  lld_version="${lld_version%.}"
  lld_version="${lld_version%$'\n'}"
  lld_version_pattern='^((Ubuntu|Debian)[[:space:]]+)?LLD[[:space:]]+18\.[0-9]+(\.[0-9]+)*([[:space:]]+\(compatible[[:space:]]+with[[:space:]]+GNU[[:space:]]+linkers\))?$'
  [[ "$lld_version" != *$'\n'* && "$lld_version" =~ $lld_version_pattern ]] ||
    die "$BASE requires LLD 18 (found ${lld_version@Q})"
  for flag in "${extra_flags[@]}"; do
    case "$flag" in
      -DOG_FPS=80|-DOC4K_FPS=120) ;;
      *) die "Unsupported production EXTRA_CFLAGS option: $flag (use a distinct output name for experiments)" ;;
    esac
  done
  extra_flags=(-DOG_FPS=80 -DOC4K_FPS=120 -DX90_DCG_PRODUCTION=1)
fi

tmp="$(mktemp -d "$DIR/.build_ko.XXXXXXXX")"
trap 'rm -rf -- "$tmp"' EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM
tmp_ko="$tmp/${BASE}.ko"

sed -e "s/kprobe_pre_test/${BASE}/g" \
    -e "s/\.zero (56 - 15)$/\.zero (56 - ${#BASE})/" \
    "$DIR/modmeta.S" > "$tmp/modmeta.S"
clang-18 --target=aarch64-linux-gnu -c "$tmp/modmeta.S" -o "$tmp/modmeta.o"

clang-18 --target=aarch64-linux-gnu -O2 -mcmodel=small -ffreestanding -fno-builtin \
  -mgeneral-regs-only \
  -fno-stack-protector -fno-PIE -fvisibility=hidden -fdirect-access-external-data -flto \
  -fsanitize=cfi -fsanitize-cfi-cross-dso -fsanitize-cfi-canonical-jump-tables \
  -fno-sanitize-ignorelist -fsanitize=shadow-call-stack \
  -mbranch-protection=pac-ret+bti -ffixed-x18 "${extra_flags[@]}" \
  -c "$SRC" -o "$tmp/helper.bc"

"$LLD" -r -m aarch64linux -T "$DIR/module.lds" "$tmp/helper.bc" "$tmp/modmeta.o" -o "$tmp_ko"

header="$(llvm-readelf-18 -h "$tmp_ko")"
grep -qE 'Class:[[:space:]]+ELF64' <<< "$header" &&
  grep -qE 'Type:[[:space:]]+REL\b' <<< "$header" &&
  grep -qE 'Machine:[[:space:]]+AArch64' <<< "$header" || die "Expected an AArch64 ELF64 relocatable module"

llvm-objcopy-18 --dump-section ".modinfo=$tmp/modinfo" \
  --dump-section ".gnu.linkonce.this_module=$tmp/this_module" "$tmp_ko" "$tmp/verified-copy.ko"
modinfo="$(tr '\000' '\n' < "$tmp/modinfo")"
name="$(grep '^name=' <<< "$modinfo")"
vermagic="$(grep '^vermagic=' <<< "$modinfo")"
expected_vermagic='vermagic=5.15.197-android13-8-g57f014ab7710-dirty SMP preempt mod_unload modversions aarch64'
[[ "$name" == "name=$BASE" && "$vermagic" == "$expected_vermagic" ]] || die "Unexpected module name or vermagic"
[[ "$(stat -c%s "$tmp/this_module")" == 960 ]] || die "Unexpected __this_module size"
printf '%s' "$BASE" > "$tmp/name"
head -c "$((56 - ${#BASE}))" /dev/zero >> "$tmp/name"
dd if="$tmp/this_module" bs=1 skip=24 count=56 status=none | cmp -s "$tmp/name" - || die "Invalid __this_module name field"
if [[ "$BASE" == x90_dcg_helper1 ]]; then
  symbols="$(llvm-readelf-18 -sW "$tmp_ko")"
  grep -qE 'FUNC[[:space:]]+GLOBAL[[:space:]]+DEFAULT[[:space:]]+[0-9]+[[:space:]]+__cfi_check$' <<< "$symbols" ||
    die "Missing production __cfi_check definition"
fi

size="$(stat -c%s "$tmp_ko")"
mv -fT -- "$tmp_ko" "$OUT_KO"
printf 'Built: %s (%s bytes)\n' "$OUT_KO" "$size"
