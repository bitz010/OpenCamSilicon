"""Stage the factory RAW10 calibration and exact power-of-two transfers."""
from pathlib import Path
import struct

SOURCE = Path(r"<sensor_corpus>/x17u_all_lenses\hal_modules\x17_camera9_os4\payload\parameters.bin")
OUT = Path(__file__).resolve().parents[1] / "staging/exp"
PARAMETERS = struct.Struct("<4I24f")

def main():
    original = SOURCE.read_bytes()
    fields = PARAMETERS.unpack(original)
    assert fields[:4] == (4096, 3072, 7168, 5120)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "parameters_14_10.bin").write_bytes(original)
    for bits, stride in ((12, 6144), (14, 7168)):
        factor = 1 << (bits - 10)
        values = list(fields)
        values[3] = stride
        for phase in range(4):
            values[8 + phase] *= factor
            values[16 + phase] /= factor
        data = PARAMETERS.pack(*values)
        assert PARAMETERS.unpack(data) == tuple(values)
        (OUT / f"parameters_14_{bits}.bin").write_bytes(data)

if __name__ == "__main__":
    main()
