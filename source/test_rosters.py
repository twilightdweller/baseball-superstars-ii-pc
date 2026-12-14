"""Compare clean native data manager startup to the original ARM code."""
import ctypes as C
from io import BytesIO
from pathlib import Path
import struct
import sys
import zipfile
import zlib

from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R5
from arm_reference import ArmReference


class Resource(C.Structure):
    _fields_ = [('path', C.c_char_p), ('data', C.c_char_p), ('size', C.c_uint32)]


def reference(apk, language):
    arm = ArmReference(BytesIO(apk.read('lib/armeabi/libgameDSO.so')))
    requests = []

    def service(cpu, pc, size, context):
        a, b, n = (cpu.reg_read(r) for r in arm.regs[:3])
        if pc == 0x8f348:
            name = bytes(cpu.mem_read(a, 128)).split(b'\0')[0].decode('ascii')
            requests.append(name)
            data = zlib.decompress(apk.read('assets/'+name)[8:])
            ptr = arm.heap
            arm.blocks[ptr] = (len(data)+7)&~7
            arm.heap += arm.blocks[ptr]
            cpu.mem_write(ptr, data)
            arm.put(b, len(data))
            cpu.reg_write(arm.regs[0], ptr)
        elif pc == 0x77784:
            cpu.mem_write(a, bytes(cpu.mem_read(b, n)))
        elif pc == 0x18b72c:
            arm.blocks.pop(a)
        elif pc == 0x77990:
            cpu.reg_write(arm.regs[0], language)
        elif pc == 0x189978:
            cpu.reg_write(arm.regs[0], 0xffffffff)
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    for pc in (0x8f348, 0x77784, 0x18b72c, 0x77990, 0x189978, 0x87df8, 0x87e90):
        arm.hook(pc, service)
    arm.put(0x1eb8e8, 0x614000)
    arm.put(0x614000, 0x13572468)
    manager = arm.call(0x18d2ac, 0x1110)
    arm.call(0x181d84, manager)
    assert arm.word(0x1fb7e0)==manager
    arm.cpu.reg_write(UC_ARM_REG_R5, manager)
    arm.call(0x1832bc, until=0x1832d6)
    options = arm.call(0x17ee70, manager)
    assert options and not arm.word(options+72)
    arm.put(options+72, language)
    arm.call(0x1832d6, until=0x1832ee)
    assert len(set(requests))==len(requests)==5
    assert all(('/kor/' in name)==(language==0) for name in requests)
    teams = bytearray()
    for i in range(20):
        ptr = arm.call(0x17f18c, manager, i)
        assert (arm.word(ptr+12), arm.word(ptr+16))==(8, 12)
        teams += arm.cpu.mem_read(ptr, 0x4e4)
    teams += arm.cpu.mem_read(options+0x7914, 5*52)
    teams += arm.cpu.mem_read(options+0x7a18, 5*44)
    return bytes(teams)


def compare(apk, library, directory):
    image = (directory/'program-data.bin').read_bytes()
    dll = C.CDLL(str(Path(library).resolve()))
    load = dll.bs2_load_rosters
    load.argtypes = [C.c_void_p, C.c_size_t, C.c_uint, C.POINTER(Resource),
                     C.c_uint, C.c_void_p, C.c_size_t]
    tables = []
    for prefix in ('data/', 'data/kor/'):
        for role in ('TEAM', 'BATTER', 'PITCHER', 'ACE_BAT', 'ACE_PIT'):
            name = prefix+'Xls'+role+'_DATA.zt1'
            packed = apk.read('assets/'+name)
            raw = zlib.decompress(packed[8:])
            assert struct.unpack_from('<II', packed)==(len(packed), len(raw))
            tables.append(Resource(name.encode(), raw, len(raw)))
    files = (Resource*len(tables))(*tables)
    for language in (0, 1):
        expected = reference(apk, language)
        output = C.create_string_buffer(len(expected))
        assert load(image, len(image), language, files, len(files), output, len(output))==0
        assert output.raw==expected, (language, next(
            (hex(i), x, y) for i,(x,y) in enumerate(zip(output.raw,expected)) if x!=y))
        print(f'Language {language}: 20 teams, 160 pitchers, 240 batters and 10 aces matched ARM '
              f'({len(expected)} bytes).')
    before = output.raw
    # Every missing table must fail even though Initialization ignores individual return codes.
    for i in range(len(tables)):
        partial = (Resource*9)(*tables[:i], *tables[i+1:])
        assert load(image, len(image), int(i<5), partial, len(partial), output, len(output))<0
        assert output.raw==before
    files[0].size -= 1
    assert load(image, len(image), 1, files, len(files), output, len(output))<0
    assert output.raw==before


if __name__=='__main__':
    with zipfile.ZipFile(sys.argv[1]) as archive:
        compare(archive, sys.argv[2], Path(sys.argv[3]))
