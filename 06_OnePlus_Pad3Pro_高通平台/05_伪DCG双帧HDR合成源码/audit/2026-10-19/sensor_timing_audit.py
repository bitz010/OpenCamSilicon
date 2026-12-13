"""Read-only, artifact-specific relocation parser for the icelandmain sensor blob.

This validates a reverse-engineered container layout; it is not the vendor XSD.
It never opens a camera, accesses registers, or modifies any input artifact.
Run from repository root: python audit/2026-10-19/sensor_timing_audit.py
"""
from pathlib import Path
import hashlib
import json
import struct

SOURCE = Path('com.qti.sensormodule.icelandmain.bin')
b = SOURCE.read_bytes()

def u32(offset):
    return struct.unpack_from('<I', b, offset)[0]

# Container section records are (section_id, file_offset, byte_length).
sections = [struct.unpack_from('<III', b, 0x9c + 12*i)
            for i in range(u32(0x98))]
index_section = next(s for s in sections if s[0] == 3)
data_section = next(s for s in sections if s[0] == 1)
INDEX_BASE, INDEX_SIZE = index_section[1:]
DATA_BASE, DATA_SIZE = data_section[1:]
assert INDEX_SIZE % 12 == 0
assert DATA_BASE + DATA_SIZE <= len(b)

def pointer(index):
    assert 0 <= index < INDEX_SIZE // 12
    offset, size, canonical = struct.unpack_from('<III', b, INDEX_BASE + index*12)
    absolute = DATA_BASE + offset
    assert offset + size <= DATA_SIZE
    return absolute, size, canonical

def regs(index, count):
    start, size, canonical = pointer(index)
    assert canonical == index and size == count*60
    result = []
    for n in range(count):
        obj = start + n*60
        fields = struct.unpack_from('<15I', b, obj)
        assert fields[0] == 56
        assert fields[8] == fields[13] == 1
        assert fields[10:13] == (2, 1, 0)
        value_offset, value_size, alias = pointer(fields[9])
        assert value_size == 4
        mask_offset, mask_size, _ = pointer(fields[14])
        assert mask_size == 4
        result.append(dict(register=f'0x{fields[7]:04x}', value=u32(value_offset),
                           object_offset=hex(obj), address_offset=hex(obj+28),
                           data_reference=fields[9], data_offset=hex(value_offset),
                           canonical_data_reference=alias,
                           mask=u32(mask_offset)))
    return result

def byte_pair(regmap, high):
    return (regmap[high] << 8) | regmap[high+1]

# These two reference IDs are identified by repeated records + dimension checks.
mode_array_offset, mode_array_size, mode_array_id = pointer(33)
assert mode_array_id == 33 and mode_array_size == 1840
modes = []
for number in range(4):
    root = mode_array_offset + 460*number
    assert u32(root) == 456
    stream_ref = u32(root+44)
    stream_offset, stream_size, _ = pointer(stream_ref)
    dimensions = struct.unpack_from('<III', b, stream_offset+25)
    count, regref = struct.unpack_from('<II', b, root+156)
    settings = regs(regref, count)
    values = {int(x['register'], 16):x['value'] for x in settings}
    output = [byte_pair(values, 0x3208), byte_pair(values, 0x320a)]
    assert output == list(dimensions[:2])
    modes.append(dict(index=number, descriptor_offset=hex(root),
        descriptor_size=460, stream_reference=stream_ref,
        dimension_offset=hex(stream_offset+25), dimensions_bits=list(dimensions),
        line_candidate=dict(offset=hex(root+64), value=u32(root+64)),
        frame_candidate=dict(offset=hex(root+68), value=u32(root+68)),
        undecoded_zero_field=dict(offset=hex(root+72), raw=b[root+72:root+80].hex()),
        clock_candidate=dict(offset=hex(root+80), value=u32(root+80),
                             warning='Clock domain/unit unverified; not established VT pixel clock'),
        bin_candidates=list(struct.unpack_from('<II', b, root+84)),
        fps=dict(offset=hex(root+92), value=struct.unpack_from('<d', b, root+92)[0]),
        register_reference=regref, register_count=count,
        crop_coordinate_pairs=[byte_pair(values, x) for x in (0x3200,0x3202,0x3204,0x3206)],
        output_from_registers=output, registers=settings))

assert all(m['fps']['value'] == 30.0 for m in modes)
assert all(m['line_candidate']['value'] == 1250 and m['frame_candidate']['value'] == 3200 for m in modes)
initialization = regs(767, 165)
initvals = {int(x['register'],16):x['value'] for x in initialization}
assert [byte_pair(initvals,0x320c), byte_pair(initvals,0x320e)] == [1250,3200]
result = dict(file=str(SOURCE), length=len(b), sha256=hashlib.sha256(b).hexdigest(),
    limitations=['Artifact-specific inferred structure, not the Parameter Parser V6.0.6 vendor schema',
                 'Register writes are configured values, not live register readback',
                 'Register bit meanings, PLL formula, and CSI lane rate remain undocumented'],
    container=dict(section_records=[dict(id=s[0],offset=hex(s[1]),bytes=s[2]) for s in sections],
                   reference_table_offset=hex(INDEX_BASE), reference_count=INDEX_SIZE//12,
                   data_base=hex(DATA_BASE)),
    probe_config=dict(slave_addr=dict(offset='0x59b4',value=u32(0x59b4)),
                      chip_id_reg=dict(offset='0x59c0',value=u32(0x59c0)),
                      expected_chip_id=dict(offset='0x59c4',value=u32(0x59c4)),
                      mask=dict(offset='0x59c8',value=u32(0x59c8))),
    modes=modes, initialization_reference=767, initialization=initialization,
    init_timing_register_pairs=dict(registers='0x320c/0x320d, 0x320e/0x320f',
                                    values=[1250,3200]))
print(json.dumps(result, indent=2))
