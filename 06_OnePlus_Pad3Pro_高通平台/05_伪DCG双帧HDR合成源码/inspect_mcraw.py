import struct, json

with open(r'<PROJECT_ROOT>\sample.mcraw', 'rb') as f:
    data = f.read()

print("Read data length:", len(data))
# First 8 bytes magic?
magic = data[:8]
print("Magic:", magic)

# Search for json boundary
json_start = data.find(b'{"')
if json_start != -1:
    # Find matching brace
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
    if json_end != -1:
        header_str = data[json_start:json_end].decode('utf-8', errors='ignore')
        header = json.loads(header_str)
        print("Header JSON keys:", list(header.keys()))
        print("Raw payload offset:", json_end)
        
        # Look at payload immediately after header
        payload = data[json_end:]
        print("Remaining payload length:", len(payload))
        
        # Inspect first 1000 uint16 values
        u16 = struct.unpack(f'<{min(len(payload)//2, 1000)}H', payload[:min(len(payload)//2, 1000)*2])
        print("First 20 u16 values:", u16[:20])
        print("Min u16:", min(u16), "Max u16:", max(u16), "Average:", sum(u16)/len(u16))
        
        # Count frequency of values
        import collections
        counter = collections.Counter(u16)
        print("Most common values:", counter.most_common(10))
