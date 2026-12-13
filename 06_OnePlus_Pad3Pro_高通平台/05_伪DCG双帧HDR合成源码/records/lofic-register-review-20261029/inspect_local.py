"""Read-only ELF inventory; no vendor code execution or device access."""
import datetime as dt
import hashlib
import json
import lzma
import pathlib
import struct

OUT = pathlib.Path(__file__).resolve().parent
BASE = pathlib.Path('<ODM_ROOT>') / 'lib64'
REF = pathlib.Path('<REFERENCE_ROOT>') / 'references/Xiaomi17Ultra-lofic-DCG-HDR-8e5-OV50X-drive'
started = dt.datetime.now(dt.timezone.utc).isoformat()

def sha(data):
    return hashlib.sha256(data).hexdigest()

def sections(data):
    assert data[:6] == b'\x7fELF\x02\x01'
    shoff = struct.unpack_from('<Q', data, 40)[0]
    entsize, count, names = struct.unpack_from('<HHH', data, 58)
    rows = [struct.unpack_from('<IIQQQQIIQQ', data, shoff+i*entsize) for i in range(count)]
    namebytes = data[rows[names][4]:rows[names][4]+rows[names][5]]
    return [(namebytes[r[0]:].split(b'\0')[0].decode(), r) for r in rows]

def symbols(data):
    rows = sections(data)
    found = []
    for _, r in rows:
        if r[1] not in (2, 11):
            continue
        names = rows[r[6]][1]
        strings = data[names[4]:names[4]+names[5]]
        for at in range(r[4], r[4]+r[5], r[9]):
            name, info, other, section, value, size = struct.unpack_from('<IBBHQQ', data, at)
            text = strings[name:].split(b'\0')[0].decode(errors='replace')
            if any(x in text for x in ('CalculateExposure', 'FillExposureSettings', 'ConvertSensorCGRatio', 'ExposureTimeToLineCount')):
                found.append({'name': text, 'value': hex(value), 'size': size})
    return found

sensor = BASE / 'com.qti.sensor.nezha_semco_ovx10500u_wide_i.so'
module = BASE / 'com.qti.sensormodule.nezha_semco_ovx10500u_wide_i.bin'
data = sensor.read_bytes()
result = {'started_utc': started, 'scope': 'Static bytes only; extracted directory not newly proven against odm.img; no device/payload observation',
          'sensor': {'path': str(sensor), 'sha256': sha(data), 'symbols': symbols(data)},
          'module': {'path': str(module), 'sha256': sha(module.read_bytes())}, 'reference_files': []}
for name, row in sections(data):
    if name == '.gnu_debugdata':
        debug = lzma.decompress(data[row[4]:row[4]+row[5]])
        result['sensor']['mini_debug'] = {'compressed_bytes': row[5], 'decoded_sha256': sha(debug), 'symbols': symbols(debug)}
for name in ('tools/lofic_unity/patch_sensor.py', 'tools/native50_qbayer/patch_module.py', 'app/src/local/jc/mainraw/FastHybridSensorMetadata.java'):
    content = (REF / name).read_bytes()
    blob = hashlib.sha1(b'blob '+str(len(content)).encode()+b'\0'+content).hexdigest()
    result['reference_files'].append({'path': str(REF / name), 'sha256': sha(content), 'git_blob': blob})
result['ended_utc'] = dt.datetime.now(dt.timezone.utc).isoformat()
(OUT / 'inspection.json').write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
print(json.dumps(result, ensure_ascii=False, indent=2))
