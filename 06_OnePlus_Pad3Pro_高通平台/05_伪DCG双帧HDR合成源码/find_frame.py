with open(r'<PROJECT_ROOT>\sample.mcraw', 'rb') as f:
    data = f.read()

import json, struct

json_start = data.find(b'{"')
depth = 0
json_end = -1
for i in range(json_start, len(data)):
    if data[i:i+1] == b'{':
        depth += 1
    elif data[i:i+1] == b'}':
        depth -= 1
        if depth == 0:
            json_end = i + 1
            break

print("JSON header length:", json_end - json_start)

# Let's inspect the binary structures after JSON
# MotionCam .mcraw stores frames: each frame has a binary header followed by RAW data or compressed RAW.
# Let's search for 4160 and 3120 in uint32 or uint16 after json_end
import struct
for offset in range(json_end, json_end + 1000):
    val32 = struct.unpack('<I', data[offset:offset+4])[0]
    if val32 == 4160:
        val32_next = struct.unpack('<I', data[offset+4:offset+8])[0]
        print(f"Found 4160 at offset {offset}, next uint32: {val32_next}")
