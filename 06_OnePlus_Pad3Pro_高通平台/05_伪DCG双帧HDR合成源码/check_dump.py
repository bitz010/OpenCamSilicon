with open('dumpsys_fresh.txt', 'r', encoding='utf-16') as f:
    text = f.read()

import re
matches = [m.start() for m in re.finditer(r'availableStreamConfigurations\s*\(d000a\)', text)]
match2 = text[matches[2]:matches[2]+40000]

formats = set()
for line in match2.splitlines()[:250]:
    line = line.strip()
    m = re.match(r'\[(\d+)\s+(\d+)\s+(\d+)\s+([A-Z]+)\s*\]', line)
    if m:
        fmt, w, h, io = m.groups()
        formats.add(int(fmt))
        if int(w) == 4160:
            print(f"fmt: {fmt}, {w}x{h} {io}")

print("All formats:", sorted(list(formats)))
