with open(r'<PROJECT_ROOT>\sample.mcraw', 'rb') as f:
    data = f.read()

import struct

# Offset 2057 to 2200
print("Bytes at 2057..2150 in hex:")
print(data[2057:2150].hex())

# Let's inspect uint32 values around 2057
for i in range(2057, 2157, 4):
    u = struct.unpack('<I', data[i:i+4])[0]
    print(f"Offset {i}: {u} (0x{u:08x})")
