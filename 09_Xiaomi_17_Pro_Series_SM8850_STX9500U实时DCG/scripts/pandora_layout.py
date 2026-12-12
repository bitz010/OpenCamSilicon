import struct
from qti_v6_inspect import CamXv6Binary, SENSOR_DRIVER_HASH, PD_CONFIG_HASH, audit_shared_values, decode_container, decode_mode, u32, f64, require

def decode_pandora(blob):
    b=CamXv6Binary(blob); e=b.modules[SENSOR_DRIVER_HASH][0]
    if e['size']!=884:return decode_container(blob)
    o=blob[e['fileOffset']:e['fileOffset']+e['size']]
    require(u32(o,0)==880,'unexpected 884-byte schema')
    ri,ro=b.symbol(u32(o,0x178));require(len(ri)==20 and u32(ri,0)==16,'invalid resolution-info')
    addr,at,dt,idreg,chip,mask=struct.unpack_from('<6I',o,0x4c)
    pu=[struct.unpack_from('<4I',x) for loc,x in b.counted(o,0x90,16)]
    require(all(x[0]==12 for x in pu),'invalid power record')
    mclk=next((x[2] for x in pu if x[1]==0),None)
    pd={};pdnotes=[]
    if PD_CONFIG_HASH in b.modules:
        pe=b.modules[PD_CONFIG_HASH][0];pd['header']=blob[pe['fileOffset']:pe['fileOffset']+pe['size']].hex();pd['fileOffset']=pe['fileOffset']
        pdobj=bytes.fromhex(pd['header']);pd['geometry']=[]
        if pe['size']==56:
            pc,ps=struct.unpack_from('<II',pdobj,0x30)
            if pc:
                pt,po=b.symbol(ps);stride=len(pt)//pc
                require(len(pt)%pc==0 and stride>=44,'unexpected PD entry size')
                pd['entryStride']=stride
                for off,ent in b.counted(pdobj,0x30,stride):
                    sym=u32(ent,8);pat,pato=b.symbol(sym)
                    if len(pat)==52 and u32(pat,0)==48:
                        pd['geometry'].append(list(struct.unpack_from('<II',pat,0x20)))
                    else:pdnotes.append(f'PD pattern symbol {sym}: size {len(pat)}')
    else:pd['geometry']=[]
    def get_indirect(raw,ref):
        count,idx=struct.unpack_from('<II',raw,ref)
        out=[]
        for loc,x in b.counted(raw,ref,12):
            require(u32(x,0)==8,f'aux table descriptor at 0x{loc:x}')
            out.append(b.register_table(x,4))
        return out
    modes=[]
    for i,(loc,m) in enumerate(b.counted(ri,0x0C,472)):
        require(u32(m,0)==468,'invalid 472-byte mode record')
        # Proved from independent MBA refs, 89-byte stream headers and 60-byte register records.
        # Reuse the decoder only for the common prefix; no synthetic bytes reach the underlying container.
        common=struct.pack('<I',480)+m[4:0xa0]+bytes(484-0xa0)
        d=decode_mode(b,common,loc,i)
        d['registerListsA0']=get_indirect(m,0xA0)
        d['registerListsA8']=get_indirect(m,0xA8)
        d['rawModeRecordHex']=m.hex()
        d['modeClassValues']=[u32(ent,0) for _,ent in b.counted(m,0x14,4)]
        d['pdafConfigured']=[d['width'],d['height']] in pd['geometry']
        for s,(_,ent) in zip(d['streams'],b.counted(m,0x24,89),strict=True):
            require(u32(ent,0)==85,'invalid stream record')
            s['headerWord4']=u32(ent,4);s['rawStreamRecordHex']=ent.hex()
        modes.append(d)
    require(bool(modes),'no modes')
    init=[]
    for loc,x in b.counted(o,0x274,24):
        require(u32(x,0)==20,'invalid init descriptor')
        if u32(x,16):
            t,to=b.symbol(u32(x,20));require(len(t)==12 and u32(t,0)==8,'invalid init subtable')
            init.append(b.register_table(t,4))
    seq={f'0x{ref:03X}':b.register_table(o,ref) for ref in (0x228,0x234,0x240,0x24C)}
    for ref in (0x27c,0x284,0x344,0x34c,0x364):
        for i,t in enumerate(get_indirect(o,ref)):
            seq[f'0x{ref:03X}[{i}]']=t
    extra=[]
    for loc,node in b.counted(o,0x36c,12):
        require(u32(node,0)==8,'invalid tail table node')
        for off,item in b.counted(node,4,44):
            require(u32(item,0)==40,'invalid tail record')
            row={'fileOffset':off,'hex':item.hex(),'words':list(struct.unpack('<11I',item))}
            for field,cn,sy in [('arrayA',0x1c,0x20),('arrayB',0x24,0x28)]:
                count,idx=u32(item,cn),u32(item,sy)
                sub,locsub=b.symbol(idx)
                row[field]={'count':count,'symbolID':idx,'fileOffset':locsub,'hex':sub.hex()}
            extra.append(row)
    min_lc=u32(b.symbol(u32(o,0x1ac))[0],0) if u32(o,0x1a8) else None
    shared=audit_shared_values(init + list(seq.values()) + [t for m in modes for t in [m['resSettings'],*m['registerListsA0'],*m['registerListsA8']]],'valueSymbolID')
    def optional_regs(off):return [f'0x{u32(x,0):04X}' for _,x in b.counted(o,off,4)]
    return b,dict(schemaSupported=True, partialDecode=bool(pdnotes),warnings=pdnotes,fileOffset=e['fileOffset'],layout='pandora-884/472',**shared,
        slaveInfo=dict(sensorName=b.symbol(u32(o,0x1c))[0].rstrip(b'\0').decode(),sensorId=f'0x{chip:04X}',sensorIdReg=f'0x{idreg:04X}',sensorIdMask=f'0x{mask:04X}',slaveAddr8Bit=f'0x{addr:02X}',slaveAddr7Bit=f'0x{addr>>1:02X}',mclkHz=mclk),
        exposureControlInfo=dict(frameLengthLinesAddr=f'0x{u32(o,0xc4):04X}',coarseIntegrationTimeAddr=f'0x{u32(o,0xe4):04X}',coarseIntegrationAdditionalReg1=optional_regs(0xe8),coarseIntegrationAdditionalReg2=optional_regs(0xf0),globalAnalogGainAddr=f'0x{u32(o,0xf8):04X}',analogGainAdditionalReg1=optional_regs(0xfc),analogGainAdditionalReg2=optional_regs(0x104),maxAnalogGain=f64(o,0x180),maxDigitalGain=f64(o,0x188),verticalOffset=u32(o,0x198),maxLineCount=u32(o,0x1a4),minLineCount=min_lc),
        resolutionData=modes,initSettings=init,additionalSensorRegisterTables=seq,tail44ByteRecords=extra,powerUpRaw=pu,powerDownRaw=[struct.unpack_from('<4I',x) for _,x in b.counted(o,0x9c,16)],pdConfig=pd,activeArray=[u32(o,0x2cc),u32(o,0x2d0)],rawDriverRecordHex=o.hex())
