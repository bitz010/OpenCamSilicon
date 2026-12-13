"""Read-only byte evidence scanner, not a Qualcomm schema decoder.
Run from <WORKSPACE_ROOT> with Python 3. No ADB or writes to inputs.
"""
import hashlib,json,pathlib,struct
path=pathlib.Path('com.qti.sensormodule.icelandmain.bin')
b=path.read_bytes()
def hits(fmt,value):
 needle=struct.pack(fmt,value)
 return [hex(i) for i in range(len(b)-len(needle)+1) if b[i:i+len(needle)]==needle]
result={'file':str(path),'sha256':hashlib.sha256(b).hexdigest(),'length':len(b),
 'warning':'Byte matches and candidate grouping only; no authoritative binary schema available.',
 'candidate_records':[],'fps_byte_matches':{}}
for fps in (15,24,30,60,120,240):
 result['fps_byte_matches'][str(fps)]={'float32':hits('<f',fps),'float64':hits('<d',fps)}
for number,(fps_offset,dim_offset) in enumerate(zip((0x6e3a,0x7006,0x71d2,0x739e),(0x7527,0x7b10,0x80c5,0x867a))):
 result['candidate_records'].append({'ordinal':number,'candidate_fps_offset':hex(fps_offset),
  'float64':struct.unpack_from('<d',b,fps_offset)[0],
  'two_preceding_u32':struct.unpack_from('<II',b,fps_offset-8),
  'dimension_offset':hex(dim_offset),'u32_width_height_bits':struct.unpack_from('<III',b,dim_offset)})
print(json.dumps(result,indent=2))
