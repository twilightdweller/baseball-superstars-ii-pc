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


class Flight(C.Structure):
    _fields_ = [('samples',C.c_void_p),('count',C.c_uint),('foul',C.c_uint)]


def capture_scene(arm, archive):
    setup_scene(arm,archive)
    arm.put(0x1ed2f8,0x615000)
    ops=bytearray()
    lines=[]
    alpha=255
    def append(x,y,depth,sheet,frame,operation,parameter):
        ops.extend(struct.pack('<III4H',x,y,depth,sheet,frame,operation,parameter & 65535))
    def graphics(cpu,pc,*args):
        nonlocal alpha
        a,b,c,d=(cpu.reg_read(r) for r in arm.regs)
        sp=cpu.reg_read(UC_ARM_REG_SP)
        if pc==0x17daa0 or pc==0x17dc04:
            cpu.reg_write(arm.regs[0],SPRITES+256*b+(128 if pc==0x17dc04 else 0))
        elif pc==0x192500 and a==SPRITES+7*256+128:
            assert b==0, ('Unexpected uniform palette',b)
        elif pc==0x18893c and b==4:
            alpha=c & 255
        elif pc==0x7cde0:
            alpha=255
        elif pc==0x7ed78:
            lines.append((b,c,d,arm.word(sp),arm.word(sp+4),alpha))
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
    for pc in (0x18893c,0x7cde0,0x7ed78,0x17daa0,0x17dc04,TILE_DRAW,0xd3938,0xcfcdc,0xcfd10,0x192500,0x17dba4,0x16b924):
        arm.hook(pc,graphics)
    def draw():
        ops.clear()
        lines.clear()
        arm.call(0xafc78,DRAW,0,0,0,0)
        for pc in (0xaecf8,0xaf840,0xaedbc,0xaf430,0xaf104,0xaf20c):
            arm.call(pc,DRAW)
        clipped = bytearray()
        for x,y,end_x,end_y,color,opacity in lines:
            coords = 0x618000
            arm.cpu.mem_write(coords,struct.pack('<4I',x,y,end_x,end_y))
            if arm.call(0x7ca90,0x615000,coords,coords+4,coords+8,coords+12):
                clipped.extend(arm.cpu.mem_read(coords,16))
                clipped.extend(struct.pack('<HH',color,opacity))
        return bytes(ops),bytes(clipped)
    return draw


def check(archive, dll, image, flight, plays, seed=None, *, automatic=False, inputs=None, finish=None, pitches=None):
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
        for play,(group,order,slot,outs) in enumerate(plays):
            if automatic:
                # Give only the field scene to the original offensive controller.
                arm.put(arm.word(GAME+0x290)+0x10,1)
                assert dll.bs2_field_runner_control(handle,0)==0
            if seed is not None:
                if not total:
                    arm.call(0xc84d4,0x580000)
                    arm.call(0xac3f0,DEFENSE,0)
                    arm.call(0x982f0,0x580000)
                    arm.call(0x99bac)
                    arm.call(0x97aa4,1)
                arm.call(0x981b8,0x580000,1)
                arm.call(0x982f0,0x580000)
                arm.call(0x99bac)
                arm.call(0x97aa4,1)
                arm.put(0x1fbad8,GAME)
                arm.call(0x163c0c,15,0)
                arm.put(0x1fbad8,0x610000)
                if group!=-1:
                    arm.call(0x981b8,0x580000,1)
            if pitches:
                # Repeat the original pitch-selection reset between contacts.
                # Preserve the count after two fouls, then apply the called ball
                # through the APK event dispatcher, independently of the bridge.
                seed,called_ball=pitches[play]
                ab.play[0x11]=1
                cpu.mem_write(PLAY,bytes(ab.play))
                arm.call(0xd7f64,PLAY)
                assert dll.bs2_field_prepare_pitch(handle,ab)==0
                assert bytes(ab.play)==cpu.mem_read(PLAY,0x180)
                if called_ball:
                    ab.play[5]+=1
                    ab.play[11]=ab.play[12]=2
                    arm.call(0xcf5e4,GAME+0x60,0xbba,2,0)
                    assert arm.word(GAME+0x330)==2
                    assert cpu.mem_read(PLAY+11,1)==b'\x02'
                    arm.call(0xd7f64,PLAY)
                    assert dll.bs2_field_prepare_pitch(handle,ab)==0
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
            if seed is not None:
                arm.put(SEED,seed)
                if walk:
                    # Start the independent walk reference with a fresh dead ball.
                    arm.call(0xb9728,arm.word(DEFENSE+4))
            if not walk:
                arm.put(0x1fbad8,GAME)
                for _ in range(order): arm.call(0x9554c,PATTERNS,group)
                index=arm.call(0x95510,PATTERNS,group)
                if seed is not None:
                    arm.put(0x1fbad8,0x620000)
                    ball=0x6200e8
                    arm.call(0xb9728,ball)
                    arm.call(0xaa910,group,index)
                    arm.put(0x1fbad8,GAME)
                arm.call(0x163c0c,group,index)
                if seed is None:
                    arm.put(SEED,seed_for(flight,group,order))
            arm.call(0xad114,DEFENSE)
            arm.put(0x1fbad8,0x610000)
            if seed is None:
                assert dll.bs2_field_begin(handle,ab,group,order)==0
            else:
                launch=Flight()
                cursor=C.c_uint(order)
                assert dll.bs2_field_begin_game(handle,ab,group,cursor,seed,launch)==0
                if not walk:
                    assert launch.count==arm.word(ball+0x9b0)
                    assert C.string_at(launch.samples,12*launch.count)==cpu.mem_read(ball+0x48,12*launch.count)
                    count=struct.unpack_from('<I',flight,8*group)[0]
                    assert cursor.value==(order+1)%count
                assert dll.bs2_field_seed(handle)==arm.word(SEED)
            for tick in range(1,601):
                key=None
                if inputs and (play,tick) in inputs:
                    direction=inputs[play,tick]
                    arm.put(arm.word(GAME+0x290)+0x10,int(direction==0))
                    assert dll.bs2_field_runner_control(handle,direction)==0
                    if direction:
                        key={-1:0xfffffff0,1:0x30}[direction]
                        arm.call(0xab170,DEFENSE,key)
                state=arm.call(0xad5b4,DEFENSE)
                if key is not None:
                    arm.call(0xab174,DEFENSE,key)
                if cpu.mem_read(PLAY+0x142,1)[0]!=ab.play[0x142]:
                    cpu.mem_write(GAME+0x1241,b'\x01')
                cpu.mem_write(arm.word(0x1f9d44)+0xb8,bytes([bool(arm.call(0x16bc54,GAME))]))
                expected,trail=draw()
                result=dll.bs2_field_tick(handle,ab)
                where=(group,order,slot,tick)
                address=C.c_uint()
                assert result>=0,(where,hex(dll.bs2_field_fault(handle,address)),hex(address.value))
                pointer=C.c_void_p()
                count=dll.bs2_field_sprites(handle,pointer)
                assert expected==C.string_at(pointer,count*20),(where,'scene')
                commands+=count
                line_count=dll.bs2_field_lines(handle,pointer)
                assert line_count>=0 and trail==C.string_at(pointer,line_count*20),(where,'trail')
                count=dll.bs2_field_frame(handle,pointer)
                assert map_frame()==struct.pack('<H',count)+C.string_at(pointer,count*12),(where,'map')
                assert bytes(ab.play)==bytes(cpu.mem_read(PLAY,0x180)),(where,'play state')
                assert (ab.reserved,ab.next_slot)==tuple(cpu.mem_read(ATT_ENTRY+k,1)[0] for k in (0x295,0x297)),(where,'lineup')
                assert result==(arm.word(DEFENSE+0x18) if state else 0),(where,'end state')
                if seed is not None:
                    seed=arm.word(SEED)
                    assert dll.bs2_field_seed(handle)==seed,(where,'random state')
                if state and (seed is not None or automatic):
                    bases=[arm.call(0xc8528,0x580000,i,1) for i in (1,2,3)]
                    assert list(map(bool,bases))==list(map(bool,(ab.first,ab.second,ab.third)))
                    assert sum(map(bool,bases))==arm.word(0x58000c),(where,'duplicate base')
                total+=1
                if state:break
            else: raise AssertionError(('Play never ended',group,order))
        if pitches:
            assert (ab.reserved,ab.next_slot)==(1,2)
            assert (ab.play[4],ab.play[5])==(2,1)
        if finish is not None:
            actual=(ab.play[6],ab.first,ab.second,ab.third,ab.play[0x142])
            assert actual==finish,(plays,actual,finish)
    finally: dll.bs2_field_close(handle)
    return total,commands


def check_game_paths(dll, image, flight):
    """Compare game mode against every saved APK batting path at its original seed."""
    handle=dll.bs2_field_open(image,len(image))
    assert handle
    samples=0
    try:
        for group in range(24):
            count,table=struct.unpack_from('<II',flight,8*group)
            for order in range(count):
                ab=AtBat()
                ab.play[10]=1
                ab.play[0x12d]=9
                ab.play[0x12f]=1+order%100
                n,pos,seed,_=struct.unpack_from('<4I',flight,table+16*order)
                launch=Flight()
                cursor=C.c_uint(order)
                assert dll.bs2_field_begin_game(handle,ab,group,cursor,seed,launch)==0,(group,order)
                assert launch.count==n and C.string_at(launch.samples,12*n)==flight[pos:pos+12*n],(group,order)
                samples+=n
    finally:
        dll.bs2_field_close(handle)
    print(f'{samples} batting positions matched the original launch seeds.',flush=True)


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
            ('prepare_pitch',C.c_int,[ptr,C.POINTER(AtBat)]),
            ('runner_control',C.c_int,[ptr,C.c_int]),('seed',C.c_uint,[ptr]),
            ('begin_game',C.c_int,[ptr,C.POINTER(AtBat),C.c_int,C.POINTER(C.c_uint),C.c_uint,C.POINTER(Flight)]),
            ('begin',C.c_int,[ptr,C.POINTER(AtBat),C.c_int,C.c_uint]),
            ('tick',C.c_int,[ptr,C.POINTER(AtBat)]),('fault',C.c_uint,[ptr,C.POINTER(C.c_uint)]),
            ('lines',C.c_int,[ptr,C.POINTER(ptr)]),('sprites',C.c_int,[ptr,C.POINTER(ptr)]),('frame',C.c_int,[ptr,C.POINTER(ptr)])):
        fn=getattr(dll,'bs2_field_'+name)
        fn.restype=result
        fn.argtypes=args
    image=(directory/'field-native.bin').read_bytes()
    flight=(directory/'batted-flight.bin').read_bytes()
    if '--sweep' in sys.argv:
        check_game_paths(dll,image,flight)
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
        # Exercise a catch with first occupied and an independent forced walk.
        sequences=[[(4,0,0,0),(15,4,1,0)],[(4,0,0,0),(-1,0,1,0)]]
        for plays in sequences:
            n,ops=check(archive,dll,image,flight,plays,seed=12)
            ticks+=n
            commands+=ops
            print(f'{plays}: {n} updates with continuous random state',flush=True)
        # Both former blockers run by default. Retain the old command-line flag
        # so the checkpoint 31 walk reproducer still exercises manual runners.
        walk_after_fly=sequences[0]+[(-1,0,2,1)]
        for plays,initial_seed,keys,expected in (
                (walk_after_fly,12,None,(1,3,1,0,0)),
                (sequences[0],None,None,(1,2,0,0,0)),
                (sequences[0],None,{(1,14):1},(2,0,0,0,0)),
                (sequences[0],None,{(1,14):-1,(1,15):0},(1,2,0,0,0))):
            n,ops=check(archive,dll,image,flight,plays,seed=initial_seed,automatic=True,
                        inputs=keys,finish=expected)
            ticks+=n
            commands+=ops
            print(f'{plays} input {keys}: {n} matched updates',flush=True)
        pitches=[(1846286945,False),(1871020492,False),(729726902,True)]
        n,ops=check(archive,dll,image,flight,[(10,0,1,0),(11,0,1,0),(15,3,1,0)],
                    seed=pitches[0][0],automatic=True,pitches=pitches,finish=(0,2,0,0,0))
        ticks+=n
        commands+=ops
        print(f'Foul, foul, ball, single: {n} matched updates',flush=True)
        if '--walk-after-fly' in sys.argv:
            n,ops=check(archive,dll,image,flight,walk_after_fly,seed=12,finish=(1,3,1,0,0))
            ticks+=n
            commands+=ops
    print(f'{ticks} updates, {commands} stadium and sprite commands matched the original ARM routines.')

if __name__=='__main__':
    main(sys.argv[1],sys.argv[2],Path(sys.argv[3]))
