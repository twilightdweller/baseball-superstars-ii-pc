"""Compile the supplied game's Thumb field routines to C at build time.

Only fixed executable addresses become native labels. Literal pools and relocated
data are stored separately. The Windows game never decodes a guest instruction.
"""
from bisect import bisect_right
from collections import defaultdict
from io import BytesIO
from pathlib import Path
import struct
import sys
import zipfile

from elftools.elf.elffile import ELFFile
from field_scene import setup_scene
from extract_simulation import machine
from extract_batted_flight import DEFENSE, GAME, PATTERNS, PLAY, NORMAL_GROUPS
from extract_fly_outs import seed_for

# Android presentation and statistics consumers omitted by the ARM fixture.
SKIPS = {0xab6cc, 0xab59c, 0xb02e4, 0x12d48c, 0x88690, 0x880f0, 0xc6448,
         0xc3930, 0xc391c, 0xc44ec, 0xc6888, 0x1660e4, 0x165154, 0xd2050,
         0x165178, 0xc60b0, 0xc6394, 0xc38f0, 0x8842c, 0x17db48, 0x1b1324,
         0x1b12f4, 0x17dba4, 0x16b924}
HOST = SKIPS | {0x17ee70, 0xd8ea0, 0x189b18, 0x18d2a4, 0x18d2ac, 0x7764c,
                0x77850, 0x189af8, 0x18d294, 0xbc5bc, 0xbc574, 0xbc434, 0xbc5a8}

def read16(data, pos):
    return struct.unpack_from('<H', data, pos)[0]

def signed(value, bits):
    return (value ^ (1 << (bits-1))) - (1 << (bits-1))

def branch(data, pc):
    h=read16(data, pc)
    if h>>11 == 0x1e:
        lo=read16(data,pc+2)
        dest=pc+4+(signed(h&2047,11)<<12)+((lo&2047)<<1)
        return dest & (~3 if lo>>11==0x1d else ~1)
    if h>>11==0x1c:
        return pc+4+2*signed(h&2047,11)
    if h>>12==13 and (h>>8)&15<14:
        return pc+4+2*signed(h&255,8)

def emit(data, pc):
    h=read16(data,pc)
    dst,src,third=h&7,(h>>3)&7,(h>>6)&7
    d,s=f'r[{dst}]',f'r[{src}]'
    i=(h>>6)&31
    def go(target,link=False):
        return (f'r[14]={pc+5}u;' if link else '')+f'J({target}u);'
    if h<0x1800:
        op=('LSL','LSR','ASR')[h>>11]
        return f'{d}=shift(m,{s},{i if i or op=="LSL" else 32},{op});'
    if h<0x2000:
        arg=str(third)+'u' if h&1024 else f'r[{third}]'
        return f'{d}={("sub" if h&512 else "add")}(m,{s},{arg},0);'
    if h<0x4000:
        d=f'r[{(h>>8)&7}]';v=h&255
        return [f'{d}=nz(m,{v}u);',f'sub(m,{d},{v}u,0);',
                f'{d}=add(m,{d},{v}u,0);',f'{d}=sub(m,{d},{v}u,0);'][(h>>11)&3]
    if h<0x4400:
        return [f'{d}=nz(m,{d}&{s});',f'{d}=nz(m,{d}^{s});',
                f'{d}=shift(m,{d},{s}&255,LSL);',f'{d}=shift(m,{d},{s}&255,LSR);',
                f'{d}=shift(m,{d},{s}&255,ASR);',f'{d}=add(m,{d},{s},m->c);',
                f'{d}=sub(m,{d},{s},!m->c);',f'{d}=shift(m,{d},{s}&255,ROR);',
                f'nz(m,{d}&{s});',f'{d}=sub(m,0,{s},0);',f'sub(m,{d},{s},0);',
                f'add(m,{d},{s},0);',f'{d}=nz(m,{d}|{s});',f'{d}=nz(m,{d}*{s});',
                f'{d}=nz(m,{d}&~{s});',f'{d}=nz(m,~{s});'][(h>>6)&15]
    if h<0x4800:
        hi=dst+((h>>4)&8);src=(h>>3)&15
        s=f'r[{src}]' if src!=15 else f'{pc+4}u'
        d=f'r[{hi}]' if hi!=15 else f'{pc+4}u'
        op=(h>>8)&3
        if op==1:return f'sub(m,{d},{s},0);'
        if op==3:return (f't={s};r[14]={pc+3}u;J(t);' if h&128 else f'J({s});')
        val=f'{d}+{s}' if not op else s
        return f'J({val});' if hi==15 else f'{d}={val};'
    if h<0x5000:
        return f'r[{(h>>8)&7}]=W({((pc+4)&~3)+4*(h&255)}u);'
    if h<0x6000:
        addr=f'{s}+r[{third}]'
        return [f'SW({addr},{d});',f'SH({addr},{d});',f'SB({addr},{d});',
                f'{d}=(uint32_t)(int8_t)B({addr});',f'{d}=W({addr});',f'{d}=H({addr});',
                f'{d}=B({addr});',f'{d}=(uint32_t)(int16_t)H({addr});'][(h>>9)&7]
    if h<0x9000:
        kind='H' if h>=0x8000 else 'B' if h&0x1000 else 'W'
        addr=f'{s}+{i*{"B":1,"H":2,"W":4}[kind]}u'
        return f'{d}={kind}({addr});' if h&2048 else f'S{kind}({addr},{d});'
    if h<0xa000:
        a=f'r[13]+{4*(h&255)}u';d=f'r[{(h>>8)&7}]'
        return f'{d}=W({a});' if h&2048 else f'SW({a},{d});'
    if h<0xb000:
        a='r[13]' if h&2048 else f'{(pc+4)&~3}u'
        return f'r[{(h>>8)&7}]={a}+{4*(h&255)}u;'
    if h>>8==0xb0:
        return f'r[13]{("-=" if h&128 else "+=")}{4*(h&127)}u;'
    if h&0xf600==0xb400 or h>>12==12:
        stack=h>>12==11
        load=bool(h&2048)
        regs=[i for i in range(8) if h&(1<<i)]
        if stack and h&256:regs.append(15 if load else 14)
        base=13 if stack else (h>>8)&7
        seq=[]
        if stack and not load:seq.append(f'r[13]-={4*len(regs)}u;')
        seq.append(f't=r[{base}];')
        for j,rr in enumerate(regs):
            a=f't+{4*j}u'
            seq.append(f'r[{rr}]=W({a});' if load else f'SW({a},r[{rr}]);')
        if (not stack or load) and not (load and base in regs):
            seq.append(f'r[{base}]=t+{4*len(regs)}u;')
        if 15 in regs:seq.append('J(r[15]);')
        return ''.join(seq)
    conditions=('m->z','!m->z','m->c','!m->c','m->n','!m->n','m->v','!m->v',
                'm->c&&!m->z','!m->c||m->z','m->n==m->v','m->n!=m->v',
                '!m->z&&m->n==m->v','m->z||m->n!=m->v')
    if h>>12==13 and ((h>>8)&15)<14:
        return f'if({conditions[(h>>8)&15]}){{{go(branch(data,pc))}}}'
    if h>>11==0x1c:return go(branch(data,pc))
    if h>>11==0x1e:return go(branch(data,pc),True)
    return f'fault(m,{pc}u);return;'

def generate(archive, directory):
    raw=archive.read('lib/armeabi/libgameDSO.so')
    elf=ELFFile(BytesIO(raw))
    text=elf.get_section_by_name('.text')
    base,end=text['sh_addr'],text['sh_addr']+text['sh_size']
    data=bytes(base)+text.data()
    types={}
    funcs={}
    for sym in elf.get_section_by_name('.symtab').iter_symbols():
        a=sym['st_value']&~1
        if sym.name in ('$t','$a','$d'):types[a]=sym.name[1:]
        if sym['st_info']['type']=='STT_FUNC' and sym['st_size'] and sym['st_value']&1:
            funcs[a]=max(funcs.get(a,0),sym['st_size'])
    regions=sorted(types)
    starts=sorted(funcs)
    def region(pc):return types[regions[bisect_right(regions,pc)-1]]
    work={a for a in starts if 0x95000<=a<0xbc600 or 0xbcb00<=a<0xbdff0 or
          0xc0000<=a<0xc39b0 or 0xc8000<=a<0xc9700}
    # GsSqrt passes GsSquareFn and GsSquareDiff to the Newton solver as
    # function pointers, so the direct branch walk cannot discover them.
    work.update((0x801fc,0x80204))
    work.update((0x7ca90,0x1b2790,0x1b116c,0x1b11b8,0x1b1368,
                 0x163c0c,0x16bc54,0x164264,0xcc67c,0xd7f64,0xd7ed4,0xec2ec,0xd8230,0x188908,0x17f204))
    # Include event callbacks and the ARM-to-Thumb vtable thunks for DoEvent.
    for sym in elf.get_section_by_name('.dynsym').iter_symbols():
        if any(n in sym.name for n in ('CBBMovable','CBBEvt','CBBState','CBBGEntry','CBBGFlowMgr','DoEvent','EndOfDefense','JudgeDefense','CBBGRuleEngine','CBBGPlayData')):
            if sym['st_value']&1 and ('CBBG' in sym.name or 'CCL' in sym.name or 'CBB' in sym.name):
                work.add(sym['st_value']&~1)
    pages=defaultdict(dict)
    seen=set()
    while work:
        a=work.pop()
        if a in seen or a not in funcs or a in HOST:continue
        seen.add(a)
        pc=a
        while pc<a+funcs[a]:
            if region(pc)!='t':
                pc+=2
                continue
            h=read16(data,pc)
            target=branch(data,pc)
            if target in funcs and target not in seen and (target<0xdd000 or 0x163000<=target<0x179000):
                work.add(target)
            pages[pc>>8][pc]=emit(data,pc)
            pc+=4 if h>>11==0x1e else 2
    with (directory/'field_native.inc').open('w') as f:
        for page,cases in sorted(pages.items()):
            print(f'static void page_{page:x}(Machine *m){{uint32_t *r=m->r,t;(void)t;(void)r; switch(m->pc){{',file=f)
            prev=None
            for pc,line in sorted(cases.items()):
                if prev is not None and prev!=pc: print(f'J({prev}u);',file=f)
                print(f'case {pc}u:{line}',file=f)
                prev=pc+(4 if read16(data,pc)>>11==0x1e else 2)
            print(f'J({prev}u);default:fault(m,m->pc);}}}}',file=f)
        print('void dispatch(Machine *m){switch(m->pc>>8){',file=f)
        for page in sorted(pages):print(f'case {page}:page_{page:x}(m);return;',file=f)
        print('default:fault(m,m->pc);}}',file=f)
        print('int skipped(uint32_t pc){switch(pc){',file=f)
        print(''.join(f'case {a}:' for a in sorted(SKIPS))+'return 1;default:return 0;}}',file=f)
    # Initialized fixture. Only fixed data, constants and runtime objects enter
    # this resource. No executable sections are mapped by the Windows program.
    m=machine(archive)
    setup_scene(m,archive)
    m.put(0x1ed2f8,0x615000)
    m.cpu.mem_write(0x5c0058,bytes([1]))
    buf=bytearray(m.cpu.mem_read(0x1000,0xfff000))
    for sec in elf.iter_sections():
        address,size=sec['sh_addr'],sec['sh_size']
        if not address or address<0x1000:continue
        if sec['sh_flags']&4 or address<base:
            buf[address-0x1000:address-0x1000+size]=bytes(size)
    for start,stop in zip(regions,regions[1:]):
        if base<=start<stop<=end and types[start]=='d':
            buf[start-0x1000:stop-0x1000]=m.cpu.mem_read(start,stop-start)
    flight=(directory/'batted-flight.bin').read_bytes()
    variants=bytearray()
    for group in range(24):
        count=struct.unpack_from('<I',flight,group*8)[0]
        variants+=struct.pack('<I',count)
        for order in range(count):
            idx=m.call(0x95510,PATTERNS,group)
            variants+=struct.pack('<II',idx,seed_for(flight,group,order))
            m.call(0x9554c,PATTERNS,group)
    parts=[]
    for i in range(0,len(buf),256):
        chunk=buf[i:i+256]
        if any(chunk):parts.append(struct.pack('<I',i+0x1000)+chunk)
    header=struct.pack('<4sIIII',b'FLD1',m.heap,len(parts),len(variants),m.word(DEFENSE+4))
    (directory/'field-native.bin').write_bytes(header+variants+b''.join(parts))
    print(f'{len(seen)} field and support routines, {sum(map(len,pages.values()))} native labels, {len(parts)} data blocks')


if __name__=='__main__':
    with zipfile.ZipFile(sys.argv[1]) as archive:
        generate(archive, Path(sys.argv[2]))
