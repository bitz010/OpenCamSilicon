import subprocess

script = """
import os, struct
pid_str = os.popen('pidof vendor.qti.camera.provider-service_64').read().strip()
if not pid_str:
    print('Process not running!')
    exit(1)
pid = int(pid_str.split()[0])
maps = open(f'/proc/{pid}/maps').read()
base = None
for l in maps.splitlines():
    if 'camx.provider-impl.so' in l and 'r--p' in l:
        base = int(l.split('-')[0], 16)
        break
print(f'PID: {pid}, camx.provider-impl.so base: {hex(base)}')
f = open(f'/proc/{pid}/mem', 'rb')
f.seek(base + 0x38058)
data = f.read(16)
p1, p2 = struct.unpack('<QQ', data)
print(f'vtable[8] (getCameraIdList): {hex(p1)}')
print(f'vtable[9] (getCameraDeviceInterface): {hex(p2)}')
print(f'p1 - base: {hex(p1 - base)}')
print(f'p2 - base: {hex(p2 - base)}')
"""

p = subprocess.run(['adb', 'shell', 'su', '-c', f'python3 -c "{script}"'], capture_output=True, text=True)
print(p.stdout)
if p.stderr:
    print('STDERR:', p.stderr)
