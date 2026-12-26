"""Compile the supplied game's Thumb routines to C at build time.

Only fixed executable addresses become native labels. Literal pools and relocated
data are stored separately. The Windows game never decodes a guest instruction.
"""
from bisect import bisect_right
from collections import defaultdict
from io import BytesIO
from pathlib import Path
import json
import re
import struct
import sys
import zipfile

from elftools.elf.elffile import ELFFile
from android_scope import inventory as dex_inventory

# Dispatch at each original loop boundary used by the startup, roster and
# gameplay comparisons, even when the preceding instruction falls through.
BOUNDARIES = {0xecaf8, 0x1832bc, 0x1832d6, 0x1832ee, 0x134194, 0x134250,
              0x134288, 0x1342b0, 0x134356, 0x13451a, 0x134534, 0x13453a,
              0x1345e0, 0x1346cc, 0x134700, 0x1832f4, 0x183452}


def thunk(data,pc,funcs):
    """Decode the ARM vtable adapters in this build, including hidden sret."""
    load,add,sub,bx,offset=struct.unpack_from('<5I',data,pc)
    reg=(sub>>12)&15
    target=(pc+12+offset)&0xffffffff
    if ((load,add,bx)!=(0xe59fc008,0xe08fc00c,0xe12fff1c) or reg not in (0,1)
            or (sub&0xffffff00)!=(0xe2400000|(reg<<16)|(reg<<12))
            or not target&1 or (target&~1) not in funcs):
        raise ValueError(f'Unrecognized ARM adapter at {pc:#x}')
    return f'r[12]={target}u;r[{reg}]-={sub&255}u;J(r[12]);'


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

def emit(data, pc, local_target=None):
    h=read16(data,pc)
    dst,src,third=h&7,(h>>3)&7,(h>>6)&7
    d,s=f'r[{dst}]',f'r[{src}]'
    i=(h>>6)&31
    def go(target,link=False):
        if not link and target == local_target:
            return f'LOCAL_JUMP({target});'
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

def program_data(elf,regions,types,base,end):
    """Relocate the supported ELF's data without executing any ARM code."""
    memory=bytearray(0x1000000)
    for segment in elf.iter_segments():
        if segment['p_type']=='PT_LOAD':
            start=segment['p_vaddr']
            memory[start:start+segment['p_filesz']]=segment.data()
    for section in elf.iter_sections():
        if section['sh_type']!='SHT_REL':
            continue
        symbols=elf.get_section(section['sh_link'])
        for relocation in section.iter_relocations():
            symbol=symbols.get_symbol(relocation['r_info_sym'])
            if symbol['st_shndx']=='SHN_UNDEF':
                continue
            kind,addr=relocation['r_info_type'],relocation['r_offset']
            value=symbol['st_value']
            if kind==2:  # R_ARM_ABS32
                value+=struct.unpack_from('<I',memory,addr)[0]
            elif kind not in (21,22):  # R_ARM_GLOB_DAT, R_ARM_JUMP_SLOT
                continue
            struct.pack_into('<I',memory,addr,value & 0xffffffff)
    # Exclude instructions. Retain data embedded in the text section.
    buf=memory[0x1000:]
    for sec in elf.iter_sections():
        address,size=sec['sh_addr'],sec['sh_size']
        if not address or address<0x1000:continue
        if sec['sh_flags']&4 or address<base:
            buf[address-0x1000:address-0x1000+size]=bytes(size)
    for start,stop in zip(regions,regions[1:]):
        if base<=start<stop<=end and types[start]=='d':
            buf[start-0x1000:stop-0x1000]=memory[start:stop]
    return buf


def write_image(path,buf):
    parts=[]
    for i in range(0,len(buf),256):
        chunk=buf[i:i+256]
        if any(chunk):parts.append(struct.pack('<I',i+0x1000)+chunk)
    header=struct.pack('<4sIIII',b'RTM1',0x800000,len(parts),0,0)
    path.write_bytes(header+b''.join(parts))
    return len(parts)


def entry_scope(elf,data,funcs,region,all_functions,translated):
    """Static direct Thumb branches only. Record indirect calls as open edges."""
    roots={s['st_value']&~1:s.name for s in elf.get_section_by_name('.dynsym').iter_symbols()
           if s.name=='JNI_OnLoad' or s.name.startswith('Java_')}
    reached=set()
    indirect=set()
    pending=set(roots)&all_functions
    while pending:
        a=pending.pop()
        if a in reached:continue
        reached.add(a)
        if a not in funcs:continue
        pc=a
        while pc<a+funcs[a]:
            if region(pc)!='t':
                pc+=2
                continue
            h=read16(data,pc)
            target=branch(data,pc)
            if target in all_functions and target not in reached:pending.add(target)
            if h&0xff87==0x4780:indirect.add(pc)  # BLX register
            pc+=4 if h>>11==0x1e else 2
    return {'roots':{name:hex(a) for a,name in sorted(roots.items())},
            'direct_functions':len(reached),'translated':len(reached & translated),
            'untranslated_entries':[hex(a) for a in sorted(reached-translated)],
            'indirect_call_sites':[hex(pc) for pc in sorted(indirect)]}


# These routines account for most jumps when drawing sprites, blending
# backgrounds and unpacking resources. Compile nearby blocks together.
HOT_ROUTINE = re.compile(r'DrawOP_|Screen_.*16|ScreenZoomBlur|MC_grpDrawLine|'
                         r'inflate_fast|inflate_codes|adler32|Gcx_MM_Alloc')


def write_translation(output, data, pages, funcs, names):
    routines = [(a, a + size) for a, size in funcs.items() if HOT_ROUTINE.search(names[a])]
    hot = {pc >> 10 for start, end in routines for pc in range(start & ~1023, end, 1024)}
    groups = defaultdict(dict)
    owners = {}
    for page, cases in sorted(pages.items()):
        owner = page & ~3 if page >> 2 in hot else page
        groups[owner].update(cases)
        owners[page] = owner

    # Only non-linking branches inside one routine can skip dispatch.
    # Returns, service calls, indirect branches and test boundaries stay external.
    jumps = {}
    for start, end in routines:
        for pc in range(start, end, 2):
            if pc not in pages.get(pc >> 8, ()) or read16(data, pc) >> 11 == 0x1e:
                continue
            dst = branch(data, pc)
            if (dst is not None and start < dst < end and pc >> 10 == dst >> 10
                    and dst not in funcs and dst not in BOUNDARIES and dst in pages.get(dst >> 8, ())):
                jumps[pc] = dst
    labels = set(jumps.values())
    with output.open('w') as f:
        # Full optimization of every cold switch is costly on the build machine.
        # Keep optimization enabled for the inner loops and dispatcher.
        for optimize in (True, False):
            if not optimize:
                print('#ifdef __clang__\n#pragma clang optimize off\n#else\n#pragma optimize("",off)\n#endif', file=f)
            for owner, cases in sorted(groups.items()):
                if (owner >> 2 in hot) != optimize:
                    continue
                print(f'static void page_{owner:x}(Machine *m){{uint32_t *r=m->r,t;(void)t;(void)r; switch(m->pc){{', file=f)
                prev = None
                last = None
                for pc, line in sorted(cases.items()):
                    if prev is not None and (prev != pc or pc in BOUNDARIES or last >> 8 != pc >> 8):
                        print(f'J({prev}u);', file=f)
                    if pc in jumps:
                        line = emit(data, pc, jumps[pc])
                    label = f'target_{pc}:' if pc in labels else ''
                    print(f'case {pc}u:{label}{line}', file=f)
                    last = pc
                    prev = pc + (4 if read16(data, pc) >> 11 == 0x1e else 2)
                print(f'J({prev}u);default:fault(m,m->pc);}}}}', file=f)
        print('#ifdef __clang__\n#pragma clang optimize on\n#else\n#pragma optimize("",on)\n#endif', file=f)
        print('void runtime_dispatch(Machine *m){switch(m->pc>>8){', file=f)
        for page, owner in owners.items():
            print(f'case {page}:page_{owner:x}(m);return;', file=f)
        print('default:fault(m,m->pc);}}', file=f)
    return len(jumps)


def size_tournament_notice(pages):
    """Give the tournament reward its own full formatter-sized stack slot."""
    # In the supported build this local starts at SP+40 and ends at SP+140.
    # The English championship notification requires 110 bytes including NUL.
    # Keep the same alignment, other locals and stack checks. Move the saved
    # guard up by the same amount as the frame grows on entry and return.
    extra = (1024 - 100 + 7) & ~7  # format_text in program.c
    layout = {
        0x13a4f4: ('r[13]-=148u;', f'r[13]-={148+extra}u;'),
        0x13a502: ('SW(r[13]+140u,r[3]);', f'SW(r[13]+{140+extra}u,r[3]);'),
        0x13a604: ('r[2]=W(r[13]+140u);', f'r[2]=W(r[13]+{140+extra}u);'),
        0x13a60e: ('r[13]+=148u;', f'r[13]+={148+extra}u;'),
    }
    if pages[0x13a8d8>>8].get(0x13a8d8)!='r[1]=r[13]+40u;':
        raise ValueError('Unexpected tournament notification destination')
    for pc, (original, replacement) in layout.items():
        if pages[pc>>8].get(pc)!=original:
            raise ValueError(f'Unexpected tournament stack layout at {pc:#x}')
        pages[pc>>8][pc] = replacement


def generate(archive, directory):
    raw=archive.read('lib/armeabi/libgameDSO.so')
    elf=ELFFile(BytesIO(raw))
    text=elf.get_section_by_name('.text')
    base,end=text['sh_addr'],text['sh_addr']+text['sh_size']
    data=bytes(base)+text.data()
    types={}
    all_functions=set()
    classes=defaultdict(set)
    funcs={}
    adapters=set()
    names={}
    for sym in elf.get_section_by_name('.symtab').iter_symbols():
        a=sym['st_value']&~1
        if sym.name in ('$t','$a','$d'):types[a]=sym.name[1:]
        if sym['st_info']['type']=='STT_FUNC' and sym['st_size'] and base<=a<end:
            all_functions.add(a)
            names[a]=sym.name
            if not sym['st_value']&1 and sym.name.startswith('_ZTh') and sym['st_size']==20:
                adapters.add(a)
            # Group by the first length-prefixed name in a nested C++ symbol.
            match=re.match(r'_ZNK?(\d+)(.*)',sym.name)
            if match:
                classes[match[2][:int(match[1])]].add(a)
        if sym['st_info']['type']=='STT_FUNC' and sym['st_size'] and sym['st_value']&1:
            funcs[a]=max(funcs.get(a,0),sym['st_size'])
    regions=sorted(types)
    def region(pc):return types[regions[bisect_right(regions,pc)-1]]
    pages=defaultdict(dict)
    # Translate each distinct Thumb function, including virtual methods and
    # address-taken callbacks that no direct call graph can discover.
    for start,size in sorted(funcs.items()):
        pc=start
        while pc<start+size:
            mode=region(pc)
            if mode=='d':
                pc+=2
                continue
            if mode!='t':raise ValueError(f'Non-Thumb code at {pc:#x}')
            h=read16(data,pc)
            line=emit(data,pc)
            if line.startswith('fault('):
                raise ValueError(f'Unsupported instruction {h:#x} at {pc:#x}')
            if h>>11==0x1e and read16(data,pc+2)>>11 not in (0x1d,0x1f):
                raise ValueError(f'Invalid long branch at {pc:#x}')
            pages[pc>>8][pc]=line
            pc+=4 if h>>11==0x1e else 2
    for a in adapters:
        pages[a>>8][a]=thunk(data,a,funcs)
    size_tournament_notice(pages)
    translated=set(funcs)|adapters
    report={name:{'functions_added':len(group),'blocks_added':0,
                  'entries':[hex(a) for a in sorted(group)]}
            for name,group in [('thumb',funcs),('arm_adapters',adapters)]}
    missing=[a for a in translated if a not in pages[a>>8]]
    if missing:raise ValueError(f'Function entry has no label: {missing[0]:#x}')
    inventory={'sized_text_functions':len(all_functions),
               'jni':entry_scope(elf,data,funcs,region,all_functions,translated),
               'translated_functions':len(translated),
               'partial_blocks':0,
               'arm_runtime':{hex(a):names[a] for a in sorted(all_functions-translated)},
               'instruction_labels':sum(map(len,pages.values())),
               'skipped_callbacks':0,'modules':report,
               'classes':{k:{'translated':len(v & translated),'total':len(v)}
                          for k,v in sorted(classes.items())}}
    inventory['dex']=dex_inventory(archive.read('classes.dex'),inventory['jni']['roots'])
    (directory/'translation.json').write_text(json.dumps(inventory,indent=2)+'\n')
    count=write_translation(directory/'game_native.inc',data,pages,funcs,names)
    print(f'{count} direct loop branches')
    write_image(directory/'program-data.bin',program_data(elf,regions,types,base,end))
    print(f"{len(funcs)} Thumb functions, {len(adapters)} ARM adapters, "
          f"{inventory['instruction_labels']} native labels")


if __name__=='__main__':
    with zipfile.ZipFile(sys.argv[1]) as archive:
        generate(archive, Path(sys.argv[2]))
