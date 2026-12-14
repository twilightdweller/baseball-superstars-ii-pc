"""Compare each native CPU pitch with the dispatch loop in the supplied APK."""
import ctypes as C
from pathlib import Path
import struct
import sys
import zipfile

from unicorn.arm_const import UC_ARM_REG_R4, UC_ARM_REG_R6
from extract_simulation import (ATT_ENTRY, PLAY, RUNNERS, RUNNER_MGR, SEED, SIM,
                                VARIANTS, advance_reserved_batter, machine)


class CpuPitch(C.Structure):
    _fields_ = [('seed', C.c_uint32), ('slot', C.c_ubyte), ('changed', C.c_ubyte),
                ('play', C.c_ubyte*0x180)]


def cases():
    for inning in (1, *range(10,20)):
        for slot in range(9):
            for k in range(VARIANTS if inning==1 else VARIANTS//4):
                yield slot, inning, 1+slot*VARIANTS+k+(0 if inning==1 else inning*9*VARIANTS)
    for inning in (2, 8, 9, 14, 20, 32):
        for slot in range(9):
            for seed in (0, 0x12345678, 0x80000000, 0xffffffff):
                yield slot, inning, seed


def arm_pitch(arm):
    """Run the original dispatch, including the separate inning-14 branch."""
    cpu=arm.cpu
    arm.call(0xd7f64,PLAY)
    arm.put(SIM+0xc4,0)
    cpu.reg_write(UC_ARM_REG_R4,SIM)
    cpu.reg_write(UC_ARM_REG_R6,arm.word(0xecb74))
    arm.call(0xecb1e,until=0xecaf8)
    changed=cpu.mem_read(ATT_ENTRY+0x295,1)[0]
    if changed:
        advance_reserved_batter(arm)
    return changed


def compare(apk, library, directory):
    dll=C.CDLL(str(Path(library).resolve()))
    ptr,u=C.c_void_p,C.c_uint32
    dll.bs2_field_open.argtypes=[ptr,C.c_size_t]
    dll.bs2_field_open.restype=ptr
    dll.bs2_field_close.argtypes=[ptr]
    dll.bs2_field_close.restype=None
    dll.bs2_field_fault.argtypes=[ptr,C.POINTER(u)]
    dll.bs2_field_runner_positions.argtypes=[ptr,C.POINTER(u)]
    dll.bs2_cpu_begin.argtypes=[ptr,u,ptr,u]
    dll.bs2_cpu_pitch.argtypes=[ptr,C.POINTER(CpuPitch)]
    image=(directory/'field-native.bin').read_bytes()
    legacy=(directory/'simulation.bin').read_bytes()
    assert legacy[:4]==b'SIM2'
    count=9*(VARIANTS+10*(VARIANTS//4))
    offsets=struct.unpack_from(f'<{count+1}I',legacy,12+72*9)
    assert offsets[-1]==len(legacy)
    with zipfile.ZipFile(apk) as archive:
        arm=machine(archive)
    cpu=arm.cpu
    address=u()
    actual=CpuPitch()
    positions=(u*4)()
    pitches=differences=0
    for index,(slot,inning,seed) in enumerate(cases()):
        arm.call(0xc84d4,RUNNER_MGR)
        cpu.mem_write(PLAY,bytes(0x180))
        cpu.mem_write(PLAY+9,bytes((1,0)))
        cpu.mem_write(PLAY+0x12d,bytes((9,0,inning)))
        if index>=count:
            # Supply a real line score, including a run in the current top half.
            cpu.mem_write(PLAY+0x130+2*(inning%9),bytes((1,0)))
            cpu.mem_write(PLAY+0x142,bytes((4,3)))
        cpu.mem_write(ATT_ENTRY+0x32,bytes([slot]))
        arm.put(SEED,seed)
        handle=dll.bs2_field_open(image,len(image))
        assert handle
        try:
            incoming=bytes(cpu.mem_read(PLAY,0x180))
            if not index:
                assert dll.bs2_cpu_begin(handle,9,incoming,1)<0
                assert dll.bs2_cpu_begin(handle,0,bytes(0x180),1)<0
            assert dll.bs2_cpu_begin(handle,slot,incoming,seed)==0
            events=bytearray()
            runs=incoming[0x143]
            for tick in range(512):
                where=(slot,inning,seed,tick)
                changed=arm_pitch(arm)
                expected=bytes(cpu.mem_read(PLAY,0x180))
                hitter=cpu.mem_read(ATT_ENTRY+0x32,1)[0]
                state=dll.bs2_cpu_pitch(handle,actual)
                assert state>=0,(where,hex(dll.bs2_field_fault(handle,address)),hex(address.value))
                assert state==(expected[6]==3),(where,'end state')
                assert bytes(actual.play)==expected,(where,'play',[
                    (hex(i),x,y) for i,(x,y) in enumerate(zip(actual.play,expected)) if x!=y][:8])
                assert (actual.slot,actual.changed,actual.seed)==(hitter,changed,arm.word(SEED)),(where,'lineup or RNG')
                n=dll.bs2_field_runner_positions(handle,positions)
                assert 0<=n<=4 and n==arm.word(RUNNER_MGR+12),(where,'runner count')
                assert list(positions[:n])==[arm.word(arm.word(RUNNERS+4*i)+0x8c)
                                             for i in range(n)],(where,'runner bases')
                if changed or expected[0x143]!=runs or state:
                    events.extend((expected[0x143]-runs,expected[6],hitter))
                    runs=expected[0x143]
                pitches+=1
                if state: break
            else: raise AssertionError((where,'CPU half never ended'))
            assert dll.bs2_cpu_pitch(handle,actual)<0
            if index<count and events!=legacy[offsets[index]:offsets[index+1]]:
                assert inning==14,(where,'unexpected recording mismatch')
                differences+=1
        finally:
            dll.bs2_field_close(handle)
        if (index+1)%576==0:
            print(f'{index+1} half-innings matched the ARM pitch selector.',flush=True)
    assert differences==124, differences
    print(f'{index+1} CPU halves, {pitches} pitches matched ARM. '
          f'{differences} legacy inning-14 recordings corrected.')


if __name__=='__main__':
    compare(sys.argv[1],sys.argv[2],Path(sys.argv[3]))
