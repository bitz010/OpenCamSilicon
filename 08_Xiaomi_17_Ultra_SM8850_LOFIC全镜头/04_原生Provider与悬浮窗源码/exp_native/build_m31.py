"""Reproduce and verify both M31 DAG trial images from the factory image."""
import hashlib
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, r"<user_home>/.codex\skills\android-cam-unlock-standalone\scripts")
from qti_v6_inspect import CamXv6Binary, camx_crc64

CORPUS = Path(r"<CORPUS_ROOT>")
LENSES = CORPUS / "x17u_all_lenses"
OUT = Path(__file__).resolve().parents[1] / "staging/modes/semco-wide-i"

def build(stock, lut, mode, fps, fll, vts, expected_crc, expected_sha):
    original = CamXv6Binary(stock, strict_crc=True)
    body = bytearray(stock[:-8])
    symbols = {}
    for offset, size, sid in original.symbols:
        if size == 4:
            value, = struct.unpack_from("<I", stock, original.data_start + offset)
            symbols[value] = min(sid, symbols.get(value, sid))
    sym_start, sym_size = struct.unpack_from("<II", stock, 0xB8)
    table = bytearray(stock[sym_start:sym_start + sym_size])
    appended = []

    def set_ref(offset, value):
        if value not in symbols:
            sid = len(table) // 12
            symbols[value] = sid
            table.extend(struct.pack("<III", len(body) - original.data_start, 4, sid))
            body.extend(struct.pack("<I", value))
            appended.append(value)
        struct.pack_into("<I", body, offset, symbols[value])

    _, regs_start = original.symbol(mode["regSym"])
    assert len(mode["regs"]) == 1124
    struct.pack_into("<I", body, 0x10B995 + 0x38, fll)
    struct.pack_into("<d", body, 0x10B995 + 0x50, fps)
    body[0x17F5B0] = 0x2D
    struct.pack_into("<I", body, 0x17F5C5, 14)
    set_ref(0x18116E, vts >> 8)
    set_ref(0x1811AA, vts & 0xFF)
    for offset, value in (
        (0x18206E, 0x12), (0x183EE6, 0x75), (0x182ABE, 0x3F),
        (0x1857FA, 0x03), (0x185836, 0x04), (0x185872, 0x00),
        (0x182D16, 0x43), (0x182D8E, 0x50),
    ):
        set_ref(offset, value)

    cursor = changed = 0
    for entry in lut:
        addr = entry["addr"]
        while mode["regs"][cursor][0] != addr:
            cursor += 1
        old = int(entry["bank1_M0"], 16)
        new = int(entry["bank4_M7_ISZ"], 16)
        assert mode["regs"][cursor][1] == old
        # Each 60-byte register record has its value symbol reference at +36.
        ref = regs_start + cursor * 60 + 36
        sid, = struct.unpack_from("<I", stock, ref)
        raw, _ = original.symbol(sid)
        assert raw == struct.pack("<I", old), (cursor, hex(ref), raw)
        if new != old:
            set_ref(ref, new)
            changed += 1
        cursor += 1

    assert changed == 369
    assert appended == ([0xD7, 0x39] if fps == 24 else [0x39])
    struct.pack_into("<I", body, 0xD4, len(body) - original.data_start)
    struct.pack_into("<II", body, 0xB8, len(body), len(table))
    body.extend(table)
    struct.pack_into("<I", body, 0x1C, len(body))
    crc = camx_crc64(body)
    result = bytes(body) + struct.pack("<Q", crc)
    CamXv6Binary(result, strict_crc=True)
    digest = hashlib.sha256(result).hexdigest()
    assert (crc, digest) == (expected_crc, expected_sha), (f"{crc:016X}", digest)
    return OUT / f"wide_i_m31_8k_dag_{fps}fps.bin", result

def main():
    stock = (LENSES / "odm_bins/com.qti.sensormodule.nezha_semco_ovx10500u_wide_i.bin").read_bytes()
    assert hashlib.sha256(stock).hexdigest() == "dd38771f4aa864fda6b80933da794c2097eef8ee12fc748f5189fd98a656e613"
    lut = json.loads((CORPUS / "extracted/ov50x_929_decoded.json").read_bytes())["all929"]
    mode = next(m for m in json.loads((LENSES / "decoded/ov50x_wide_i_full.json").read_bytes())["modes"] if m["modeIndex"] == 31)
    outputs = [
        build(stock, lut, mode, 24, 3282, 3287, 0x8BEAAC65291BB6F8,
              "13e485c09fa593de2062e71afc0ef95d55c3ba86bb95b63906c50844c3c804c8"),
        build(stock, lut, mode, 30, 2626, 2630, 0xAF73EA1FC42E4624,
              "ee83c6db9db43e5e028a02a76e0828abe7b9dfbbdbe117ceea8ee18e472dde0d"),
    ]
    for path, payload in outputs:
        path.write_bytes(payload)
        actual = path.read_bytes()
        CamXv6Binary(actual, strict_crc=True)
        assert actual == payload
        print(f"{path.name}: CRC64={struct.unpack_from('<Q', actual, len(actual)-8)[0]:016X} SHA-256={hashlib.sha256(actual).hexdigest()}")

if __name__ == "__main__":
    main()
