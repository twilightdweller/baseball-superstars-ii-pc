"""Compare the original JNI startup path through dispatch of EvAppStart."""
import ctypes as C
from io import BytesIO
import json
from pathlib import Path
import struct
import sys
import zipfile

from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_SP
from arm_reference import ArmReference

MEMORY = 0x1000000


def initial_image(image):
    tag, heap, blocks, variants, ball = struct.unpack_from('<4s4I', image)
    assert (tag, heap, variants, ball)==(b'RTM1', 0x800000, 0, 0)
    assert len(image)==20+260*blocks
    result = bytearray(MEMORY)
    for addr, data in struct.iter_unpack('<I256s', image[20:]):
        assert 0x1000<=addr<=MEMORY-256 and not addr%256
        result[addr:addr+256] = data
    return result


def trace_next_service(arm):
    """ARM only. Resume the original stack at the boundary reached by both builds."""
    requested = []
    def unavailable(cpu, pc, size, context):
        key = bytes(cpu.mem_read(cpu.reg_read(UC_ARM_REG_R0), 32)).split(b'\0', 1)[0]
        requested.append(key)
        cpu.reg_write(UC_ARM_REG_R0, 0xffffffff)
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    arm.put(0x1eb8e8, 0x614000)
    arm.put(0x614000, 0x13572468)
    arm.hook(0x189978, unavailable)
    arm.cpu.emu_start(0x134195, 0x189a18, count=1000000)
    assert requested==[b'PHONENUMBER'] and arm.cpu.reg_read(UC_ARM_REG_PC)==0x189a18
    print('ARM only: missing phone property reached the platform clock request.')


def projected_memory(image, before, after):
    expected = initial_image(image)
    # Project only changes onto the Windows image, which omits ARM instructions.
    for page in range(0, MEMORY, 4096):
        if before[page:page+4096]==after[page:page+4096]:
            continue
        if expected[page:page+4096]==before[page:page+4096]:
            expected[page:page+4096] = after[page:page+4096]
            continue
        for i in range(page, page+4096):
            if before[i]!=after[i]:
                expected[i] = after[i]
    return expected


def compare(program, dll, image, width, height):
    arm = ArmReference(BytesIO(program))
    cpu = arm.cpu
    arm.hook(0x189b8c, lambda u, pc, size, data: u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR)))
    before = cpu.mem_read(0, MEMORY)
    arm.call(0x1860a8, 0, 0, width, height, until=0x134194)
    after = cpu.mem_read(0, MEMORY)
    expected = projected_memory(image, before, after)
    changed = sum(a!=b for start in range(0, MEMORY, 4096)
                  if before[start:start+4096]!=after[start:start+4096]
                  for a,b in zip(before[start:start+4096], after[start:start+4096]))
    expected_regs = [cpu.reg_read(r) for r in (*range(UC_ARM_REG_R0, UC_ARM_REG_R0+13),
                                              UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC)]
    regs = (C.c_uint32*16)()
    native = (C.c_ubyte*MEMORY)()
    result = dll.bs2_test_startup(image, len(image), width, height, regs, native, MEMORY)
    assert result==0, ('startup failed', hex(-result), hex(regs[15]))
    assert list(regs)==expected_regs, [(i,hex(n),hex(a)) for i,(n,a) in
                                        enumerate(zip(regs,expected_regs)) if n!=a]
    actual = bytes(native)
    if actual!=expected:
        first = next(i for i,(n,a) in enumerate(zip(actual,expected)) if n!=a)
        raise AssertionError(('startup memory',hex(first),actual[first],expected[first]))
    print(f'{width}x{height} reached EvAppStart with matching registers and memory '
          f'({changed} bytes changed).')
    if (width,height)==(480,320):
        trace_next_service(arm)


if __name__=='__main__':
    dll = C.CDLL(str(Path(sys.argv[2]).resolve()))
    dll.bs2_test_loop.argtypes = []
    assert dll.bs2_test_loop()==0, 'Translated loop did not honor a stop, budget or memory fault'
    print('Direct loop stops, bounds and coverage passed.')
    dll.bs2_test_startup.argtypes = [C.c_void_p, C.c_size_t, C.c_uint, C.c_uint,
                                     C.c_void_p, C.c_void_p, C.c_size_t]
    directory = Path(sys.argv[3])
    image = (directory/'program-data.bin').read_bytes()
    scope = json.loads((directory/'translation.json').read_text())
    assert scope['dex']['native_declarations']==18 and scope['dex']['matching_exports']==16
    assert scope['jni']['roots']['Java_com_gamevil_nexus2_Natives_NativeInitWithBufferSize']=='0x1860a8'
    assert scope['translated_functions']==sum(m['functions_added'] for m in scope['modules'].values())
    assert scope['partial_blocks']==sum(m['blocks_added'] for m in scope['modules'].values())
    print('Verified the JNI entry point and translation inventory.')
    with zipfile.ZipFile(sys.argv[1]) as apk:
        program = apk.read('lib/armeabi/libgameDSO.so')
    for dimensions in ((480,320), (800,480), (960,640)):
        compare(program, dll, image, *dimensions)
