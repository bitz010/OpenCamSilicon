import json, os, struct

import sys
jpath = sys.argv[1] if len(sys.argv) > 1 else 'Sony_原厂55场景.json'
with open(jpath, 'r', encoding='utf-8') as f:
    j = json.load(f)

for chip, scens in [('IMX758', [0, 2, 5, 9, 12, 13]), ('IMX663', [0, 5, 6]), ('IMX989', [0, 7, 12, 17, 18, 20])]:
    print(f'=== {chip} ===')
    for sc in j['sensors'][chip]:
        if sc['scenario'] not in scens:
            continue
        t = sc['stock_mode_table']
        flds = sc['fields']
        fds = [(d['vc'], d['csi_data_type'], d['width'], d['height']) for d in sc['frame_desc']]
        print(
            f"sc={sc['scenario']:2d} {sc['name']:12s} out={sc['sensor_output']} "
            f"tbl={t['symbol']} pairs={t['write_count']} mode_off=0x{sc['mode_struct_file_offset']:x} "
            f"tbl_off=0x{t['file_offset']:x} pclk={flds['pclk']} ll={flds['linelength']} "
            f"fl={flds['framelength']} mipi={flds['mipi_pixel_rate']} fd={fds}"
        )
