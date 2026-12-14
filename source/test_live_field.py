"""Compare the live field and ordered drawing requests with the APK at every tick."""
import ctypes as C
import struct
import sys
import zipfile
from pathlib import Path

from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R4, UC_ARM_REG_SP
from extract_batted_flight import DEFENSE, PATTERNS
from extract_fly_outs import RUNNERS, minimap, seed_for
from extract_simulation import ATT_ENTRY, GAME, PLAY, SEED, machine
from field_scene import ANIMATIONS, DRAW, SPRITES, TILES, TILE_DRAW, setup_scene


class AtBat(C.Structure):
    _fields_ = [('play', C.c_ubyte*0x180)] + [(k,C.c_ubyte) for k in
               ('slot','reserved','next_slot','action','first','second','third')]


def capture_scene(arm, archive):
    setup_scene(arm,archive)
    arm.put(0x1ed2f8,0x615000)
    ops=bytearray()
    def append(x,y,depth,sheet,frame,operation,parameter):
        ops.extend(struct.pack('<III4H',x,y,depth,sheet,frame,operation,parameter & 65535))
    def graphics(cpu,pc,*args):
        a,b,c,d=(cpu.reg_read(r) for r in arm.regs)
        sp=cpu.reg_read(UC_ARM_REG_SP)
        if pc==0x17daa0 or pc==0x17dc04:
            cpu.reg_write(arm.regs[0],SPRITES+256*b+(128 if pc==0x17dc04 else 0))
        elif pc==0x192500 and a==SPRITES+7*256+128:
            assert b==0, ('Unexpected uniform palette',b)
        elif pc==TILE_DRAW:
            append(b,c,0x80000000,11,(a-TILES-0x1000)//32,d,arm.word(sp))
        elif pc==0xd3938:
            append(d,arm.word(sp),0x80000000,(a-SPRITES)//256,b,arm.word(sp+4),arm.word(sp+8))
        elif pc in (0xcfcdc,0xcfd10):
            sheet=(arm.word(sp)-SPRITES)//256
            frame=arm.word(sp+4)
            if pc==0xcfcdc and sheet==0:
                ani=arm.word(ANIMATIONS+256+4*frame)
                cursor=cpu.mem_read(arm.word(ani+8),1)[0]
                frame=arm.word(arm.word(ani+16)+12*cursor)
            if sheet==101 and cpu.reg_read(UC_ARM_REG_LR)==0xaefb9:
                runner=arm.word(RUNNERS+4*cpu.reg_read(UC_ARM_REG_R4))
                if arm.word(runner+0x9c)==0: sheet=102
            append(b,c,d,sheet,frame,arm.word(sp+8),arm.word(sp+12))
        cpu.reg_write(UC_ARM_REG_PC,cpu.reg_read(UC_ARM_REG_LR))
    for pc in (0x17daa0,0x17dc04,TILE_DRAW,0xd3938,0xcfcdc,0xcfd10,0x192500,0x17dba4,0x16b924):
        arm.hook(pc,graphics)
    def draw():
        ops.clear()
        arm.call(0xafc78,DRAW,0,0,0,0)
        for pc in (0xaecf8,0xaf840,0xaedbc,0xaf430):
            arm.call(pc,DRAW)
        return bytes(ops)
    return draw


def check(archive, dll, image, flight, plays):
    arm=machine(archive)
    cpu=arm.cpu
    draw=capture_scene(arm,archive)
    map_frame=minimap(arm)
    ab=AtBat()
    ab.play[0x12d]=9
    ab.play[0x12f]=1
    ab.play[10]=1
    handle=dll.bs2_field_open(image,len(image))
    assert handle
    total=commands=0
    try:
        for group,order,slot,outs in plays:
            ab.slot=slot
            ab.play[6]=outs
            walk=group==-1
            ab.play[11]=3 if walk else 0
            ab.play[0x1c]=ab.play[0x1e]=ab.play[0x1f]=0
            cpu.mem_write(PLAY,bytes(ab.play))
            cpu.mem_write(ATT_ENTRY+0x32,bytes([slot]))
            cpu.mem_write(ATT_ENTRY+0x295,bytes([walk]))
            cpu.mem_write(ATT_ENTRY+0x297,bytes([(slot+1)%9]))
            cpu.mem_write(PLAY+0x11,bytes([not walk]))
            cpu.mem_write(PLAY+0x26,bytes([2 if walk else 1]))
            arm.put(arm.word(0x1f9d44)+0xc0,2 if walk else 1)
            if not walk:
                arm.put(0x1fbad8,GAME)
                for _ in range(order): arm.call(0x9554c,PATTERNS,group)
                arm.call(0x163c0c,group,arm.call(0x95510,PATTERNS,group))
                arm.put(SEED,seed_for(flight,group,order))
            arm.call(0xad114,DEFENSE)
            arm.put(0x1fbad8,0x610000)
            assert dll.bs2_field_begin(handle,ab,group,order)==0
            for tick in range(1,601):
                state=arm.call(0xad5b4,DEFENSE)
                if cpu.mem_read(PLAY+0x142,1)[0]!=ab.play[0x142]:
                    cpu.mem_write(GAME+0x1241,b'\x01')
                cpu.mem_write(arm.word(0x1f9d44)+0xb8,bytes([bool(arm.call(0x16bc54,GAME))]))
                expected=draw()
                result=dll.bs2_field_tick(handle,ab)
                where=(group,order,slot,tick)
                address=C.c_uint()
                assert result>=0,(where,hex(dll.bs2_field_fault(handle,address)),hex(address.value))
                pointer=C.c_void_p()
                count=dll.bs2_field_sprites(handle,pointer)
                assert expected==C.string_at(pointer,count*20),(where,'scene')
                commands+=count
                count=dll.bs2_field_frame(handle,pointer)
                assert map_frame()==struct.pack('<H',count)+C.string_at(pointer,count*12),(where,'map')
                assert bytes(ab.play)==bytes(cpu.mem_read(PLAY,0x180)),(where,'play state')
                assert (ab.reserved,ab.next_slot)==tuple(cpu.mem_read(ATT_ENTRY+k,1)[0] for k in (0x295,0x297)),(where,'lineup')
                assert result==(arm.word(DEFENSE+0x18) if state else 0),(where,'end state')
                total+=1
                if state:break
            else: raise AssertionError(('Play never ended',group,order))
    finally: dll.bs2_field_close(handle)
    return total,commands


def sweep(dll, image, flight):
    """Exercise every launch with varied lineup slots and starting outs."""
    plays = ticks = 0
    for group in range(24):
        count = struct.unpack_from('<I',flight,8*group)[0]
        for order in range(count):
            ab = AtBat()
            ab.play[0x12d] = 9
            ab.play[0x12f] = ab.play[10] = 1
            ab.play[6] = order % 3
            ab.slot = (order+group) % 9
            handle = dll.bs2_field_open(image,len(image))
            assert handle
            try:
                assert dll.bs2_field_begin(handle,ab,group,order)==0
                for tick in range(1,601):
                    state = dll.bs2_field_tick(handle,ab)
                    if state < 0:
                        address = C.c_uint()
                        pc = dll.bs2_field_fault(handle,address)
                        raise AssertionError((group,order,tick,hex(pc),hex(address.value)))
                    if state:
                        assert state in (14,16,25), (group,order,state)
                        break
                else:
                    raise AssertionError(('Unfinished',group,order))
                plays += 1
                ticks += tick
            finally:
                dll.bs2_field_close(handle)
    print(f'{plays} native launches finished in {ticks} ticks.')


def main(apk, library, directory):
    dll=C.CDLL(str(Path(library).resolve()))
    ptr=C.c_void_p
    for name,result,args in (
            ('open',ptr,[ptr,C.c_size_t]),('close',None,[ptr]),
            ('begin',C.c_int,[ptr,C.POINTER(AtBat),C.c_int,C.c_uint]),
            ('tick',C.c_int,[ptr,C.POINTER(AtBat)]),('fault',C.c_uint,[ptr,C.POINTER(C.c_uint)]),
            ('sprites',C.c_int,[ptr,C.POINTER(ptr)]),('frame',C.c_int,[ptr,C.POINTER(ptr)])):
        fn=getattr(dll,'bs2_field_'+name)
        fn.restype=result
        fn.argtypes=args
    image=(directory/'field-native.bin').read_bytes()
    flight=(directory/'batted-flight.bin').read_bytes()
    if '--sweep' in sys.argv:
        sweep(dll,image,flight)
    cases=[[(4,0,0,0),(-1,0,1,0),(15,0,2,0)],[(1,0,1,2)],
           [(0,81,8,0)],[(21,0,0,0)],[(9,0,0,0)],[(22,15,1,0)],[(18,0,0,0)],[(16,0,7,0)]]
    ticks=commands=0
    with zipfile.ZipFile(apk) as archive:
        for plays in cases:
            n,ops=check(archive,dll,image,flight,plays)
            ticks+=n
            commands+=ops
            print(f'{plays}: {n} matched updates',flush=True)
    print(f'{ticks} updates, {commands} stadium and sprite commands matched the original ARM routines.')

if __name__=='__main__':
    main(sys.argv[1],sys.argv[2],Path(sys.argv[3]))
