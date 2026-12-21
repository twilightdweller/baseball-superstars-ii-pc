"""Compare complete app initialization on a new profile and the next launch."""
import ctypes as C
from io import BytesIO
import json
from pathlib import Path
from random import Random
import re
import struct
import sys
import time
import zipfile

from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_SP
from arm_reference import ArmReference
from test_program import projected_memory
from test_rosters import Resource

MEMORY = 0x1000000
GUARD, CALENDAR, FILE_BASE, HEAP = 0x380000, 0x381000, 0x382000, 0x400000
EPOCH_MS = 1704200000345


class Save(C.Structure):
    _fields_ = [('name', C.c_char*64), ('size', C.c_uint32), ('data', C.c_ubyte*32768)]


class Profile(C.Structure):
    _fields_ = [('files', Save*32)]

    def contents(self):
        return {s.name:bytes(s.data[:s.size]) for s in self.files if s.name}


def load_dll(path):
    dll = C.CDLL(str(Path(path).resolve()))
    ptr, u = C.c_void_p, C.c_uint32
    dll.bs2_program_open.argtypes = [ptr, C.c_size_t, C.POINTER(Resource), u, u,
                                     C.c_uint64, C.POINTER(Profile)]
    dll.bs2_program_open.restype = ptr
    dll.bs2_program_close.argtypes = [ptr]
    dll.bs2_program_close.restype = None
    dll.bs2_program_start.argtypes = [ptr, u, u]
    dll.bs2_program_render.argtypes = [ptr, C.c_uint64, ptr, C.c_size_t]
    dll.bs2_program_touch.argtypes = [ptr, u, u, u]
    dll.bs2_program_save.argtypes = [ptr, C.POINTER(Profile)]
    dll.bs2_test_snapshot.argtypes = [ptr, C.POINTER(u), ptr]
    dll.bs2_test_snapshot.restype = ptr
    dll.bs2_test_arithmetic.argtypes = [ptr, u, C.POINTER(u)]
    return dll


def resources(archive):
    files = []
    for info in archive.infolist():
        if info.filename.startswith('assets/') and info.file_size:
            name = info.filename[len('assets/'):].encode('utf8')
            files.append(Resource(name, archive.read(info), info.file_size))
    return (Resource*len(files))(*files)


def native(dll, image, files, profile, milliseconds, locale=0):
    p = dll.bs2_program_open(image, len(image), files, len(files), locale, milliseconds, profile)
    assert p
    try:
        result = dll.bs2_program_start(p, 480, 320)
        regs = (C.c_uint32*24)()
        visited = (C.c_ubyte*(0x1c0000//16))()
        memory = C.string_at(dll.bs2_test_snapshot(p, regs, visited), MEMORY)
        assert result==0, ('native startup failed', [hex(i) for i in regs])
        out = Profile()
        assert dll.bs2_program_save(p, out)==0
        return out, list(regs), memory, bytes(visited)
    finally:
        dll.bs2_program_close(p)


HOST = {
    0x77634, 0x776ac, 0x776b8, 0x776e8, 0x77718, 0x77730, 0x7776c, 0x77784,
    0x77790, 0x7779c, 0x777b4, 0x777c0, 0x777e4, 0x77808, 0x778d4, 0x778e0,
    0x77958, 0x77990, 0x186aa8, 0x187a44, 0x187ebc, 0x1880f8, 0x188574,
    0x189978, 0x189b8c, 0x77844, 0x778c8, 0x77928, 0x77838, 0x776c4, 0x7782c, 0x777a8,
    0x77898, 0x778ec, 0x187144, 0x187968, 0x1879ac,
}


def reference(apk, image, previous, milliseconds, locale, replay=None):
    """Run the original JNI call. Only replace the platform and libc boundary."""
    arm = ArmReference(BytesIO(apk.read('lib/armeabi/libgameDSO.so')), original_heap=True,
                       timeout_us=30_000_000 if replay else 0)
    cpu = arm.cpu
    before = cpu.mem_read(0, MEMORY)
    arm.heap = HEAP
    arm.put(0x1eb8e8, GUARD)
    arm.put(GUARD, 0x13572468)
    disk, streams, events = previous.copy(), {}, []
    loads, speed, ui = 0, None, None
    timer = None
    seconds, ms = divmod(milliseconds, 1000)

    def set_clock(now):
        nonlocal seconds, ms
        seconds, ms = divmod(now, 1000)

    def callbacks():
        nonlocal ui, timer
        if ui in (36, 37):  # Java ReplyComponent$2.onClick, decline review
            ui = 14
            arm.call(0x186030, 0, 0, 41, 2, 0, 0)
        if timer and seconds*1000+ms>=timer[0]:
            (_, slot, stamp), timer = timer, None
            arm.call(0x186018, 0, 0, slot, stamp)

    def string(a, n=4096):
        return bytes(cpu.mem_read(a, n)).split(b'\0', 1)[0]

    def service(cpu, pc, size, context):
        nonlocal loads, speed, ui, timer
        a, b, n, d = (cpu.reg_read(r) for r in arm.regs)
        v = a
        if pc==0x776ac:
            arm.put(a, seconds)
            arm.put(a+4, ms*1000)
            v = 0
        elif pc==0x777e4:
            v = seconds
            if a:
                arm.put(a, v)
        elif pc in (0x187968, 0x1879ac):
            v = -1  # No connected Android network
        elif pc==0x77898:
            arm.put(GUARD+16, 101)  # ENETUNREACH, no network or account registration
            v = -1
        elif pc==0x778ec:
            v = GUARD+16
        elif pc==0x77808:
            t = time.gmtime(arm.word(a))
            v = CALENDAR
            cpu.mem_write(v, struct.pack('<9i', t.tm_sec, t.tm_min, t.tm_hour, t.tm_mday, t.tm_mon-1,
                                         t.tm_year-1900, (t.tm_wday+1)%7, t.tm_yday-1, 0))
        elif pc==0x777c0:
            fmt = string(b)
            fields = re.findall(rb'%[0-9]*([ds])', fmt.replace(b'%%', b''))
            values = struct.unpack('<'+'i'*len(fields), cpu.mem_read(n, 4*len(fields)))
            out = fmt % tuple(string(v) if kind==b's' else v for kind,v in zip(fields, values))
            cpu.mem_write(a, out+b'\0')
            v = len(out)
        elif pc==0x189978:
            assert string(a) in (b'PHONENUMBER', b'PHONEMODEL')
            v = -1
        elif pc==0x189b8c:
            pass  # log output
        elif pc==0x77838:  # single-threaded ARM C++ local static guard
            v = int(arm.word(a)&1==0)
        elif pc==0x776c4:
            arm.put(a, 1)
        elif pc==0x77784:
            cpu.mem_write(a, bytes(cpu.mem_read(b, n)))
        elif pc==0x77718:
            v = len(string(a))
        elif pc in (0x778e0, 0x776e8):
            limit = n if pc==0x776e8 else 4096
            x, y = string(a, limit), string(b, limit)
            v = (x>y)-(x<y)
        elif pc==0x77958:
            cpu.mem_write(a, string(b)+b'\0')
        elif pc==0x7782c:
            if n:
                cpu.mem_write(a, string(b, n).ljust(n, b'\0'))
        elif pc==0x77990:
            v = locale
        elif pc in (0x77928, 0x778d4):
            index = (string(a)+b'\0').find(bytes([b & 255])) if pc==0x77928 else string(a).find(string(b))
            v = a+index if index>=0 else 0
        elif pc in (0x776b8, 0x777a8):
            cpu.mem_write(a+len(string(a)), string(b, n if pc==0x777a8 else 4096)+b'\0')
        elif pc in (0x187a44, 0x187ebc):
            path = 'assets/'+string(a).decode('ascii')
            v = apk.getinfo(path).file_size if path in apk.NameToInfo else 0
            if pc==0x187ebc:
                assert v==n and n>0
                cpu.mem_write(b, apk.read(path))
                loads += 1
        elif pc==0x188574:
            cpu.mem_write(b, string(a)+b'\0')
            v = 1
        elif pc==0x77730:
            name = string(a)
            v = -1
            if name in disk:
                cpu.mem_write(b, bytes(104))
                arm.put(b+16, 0x8180)
                arm.put(b+48, len(disk[name]))
                v = 0
        elif pc==0x7776c:
            v = 0 if string(a) in disk else -1
        elif pc==0x77844:
            v = -1 if disk.pop(string(a), None) is None else 0
        elif pc==0x778c8:
            v = -1
            if string(a) in disk:
                disk[string(b)] = disk.pop(string(a))
                v = 0
        elif pc==0x777b4:
            name, mode = string(a), string(b)
            assert mode in (b'r', b'w+', b'w')
            if mode.startswith(b'w'):
                disk[name] = b''
            v = 0
            if name in disk:
                v = next(i for i in range(FILE_BASE, FILE_BASE+8*128, 128) if i not in streams)
                streams[v] = name, BytesIO(disk[name])
        elif pc==0x77790:
            name, stream = streams.pop(a)
            disk[name] = stream.getvalue()
            v = 0
        elif pc in (0x77634, 0x7779c):
            name, stream = streams[d]
            if pc==0x77634:
                v = stream.write(cpu.mem_read(a, b*n))//b
                events.append(('write', name))
            else:
                data = stream.read(b*n)
                cpu.mem_write(a, data)
                v = len(data)//b
                events.append(('read', name))
        elif pc==0x186aa8:
            speed, v = a, 0
        elif pc==0x1880f8:
            ui, v = a, 0
        elif pc==0x187144:
            timer, v = (seconds*1000+ms+a, b, n), 0
        else:
            raise AssertionError(hex(pc))
        cpu.reg_write(UC_ARM_REG_R0, v & 0xffffffff)
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    for pc in HOST:
        arm.hook(pc, service)
    assert arm.call(0x1860a8, 0, 0, 480, 320)==1 and not streams
    if replay:
        replay(arm, set_clock, callbacks, disk)
        assert not streams
    registers = [cpu.reg_read(r) for r in (*range(UC_ARM_REG_R0, UC_ARM_REG_R0+13),
                                           UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC)]
    registers.extend((0, 0, arm.heap, loads, speed, ui))
    registers.extend(sum(op==kind for op, _ in events) for kind in ('read', 'write'))
    expected = projected_memory(image, before, cpu.mem_read(0, MEMORY))
    return disk, registers, expected, events


def points(apk, image, saved, amount):
    """Check the persisted balance through the original option reader."""
    def check(arm, *unused):
        options = arm.call(0x17ee70, arm.word(0x1fb7e0))
        assert options
        actual = arm.call(0xd5650, options)  # GetGPoint
        assert actual==amount, (actual, amount)

    reference(apk, image, saved.contents(), EPOCH_MS, 0, check)


def arithmetic(apk, dll, image, files):
    arm = ArmReference(BytesIO(apk.read('lib/armeabi/libgameDSO.so')))
    cpu = arm.cpu
    p = dll.bs2_program_open(image, len(image), files, len(files), 0, EPOCH_MS, None)
    assert p
    rng = Random(35)
    count = 0

    def check(pc, args, results=1):
        nonlocal count
        words = (C.c_uint32*4)(*args)
        for reg, word in zip(arm.regs, words):
            cpu.reg_write(reg, word)
        cpu.reg_write(UC_ARM_REG_LR, arm.stop+1)
        cpu.reg_write(UC_ARM_REG_SP, arm.stack)
        cpu.emu_start(pc, arm.stop, count=1000)  # these helpers use ARM mode
        assert cpu.reg_read(UC_ARM_REG_PC)==arm.stop
        expected = [cpu.reg_read(reg) for reg in arm.regs[:results]]
        assert dll.bs2_test_arithmetic(p, pc, words)==0
        assert words[:results]==expected, (hex(pc), args, words[:results], expected)
        count += 1

    def floats(*values):
        return struct.unpack('<'+'I'*len(values), struct.pack('<'+'f'*len(values), *values))

    def doubles(*values):
        return struct.unpack('<'+'II'*len(values), struct.pack('<'+'d'*len(values), *values))

    try:
        edges = [0., -0., 0.5, -1.5, 1.5, 2**31-1, 2**31, -2**31, -2**32, 2**-140, 2**124]
        for x in edges + [rng.uniform(-2**32, 2**32) for _ in range(128)]:
            y = rng.choice(edges)
            integer = [int(x) & 0xffffffff]
            check(0x1bb66c, integer)
            check(0x1bb390, integer, 2)
            check(0x1bb3b8, floats(x), 2)
            check(0x1bb0c0, doubles(x, y), 2)
            check(0x1bb46c, doubles(x))
            check(0x1bbb08, floats(x))
            for pc in (0x1bb718, 0x1bb8b0, 0x1bbab8, 0x1bbaf4):
                check(pc, floats(x, y))
        for x in (float('inf'), float('-inf'), float('nan')):
            check(0x1bbb08, floats(x))
            check(0x1bb46c, doubles(x))
    finally:
        dll.bs2_program_close(p)
    print(f'{count} ARM floating point results matched across 10 runtime helpers.')


def check_profiles(dll, image, files):
    def create(profile):
        return dll.bs2_program_open(image, len(image), files, len(files), 0, EPOCH_MS, profile)

    profile = Profile()
    profile.files[0].size = 32769
    assert not create(profile)
    profile.files[0].size = 0
    profile.files[0].name = b'x'*64
    assert not create(profile)
    profile.files[0].name = profile.files[1].name = b'game_o.sav'
    assert not create(profile)
    p = create(None)
    assert p
    try:
        before = bytes(profile)
        assert dll.bs2_program_start(p, 0, 320)!=0
        assert dll.bs2_program_save(p, profile)!=0 and bytes(profile)==before
    finally:
        dll.bs2_program_close(p)
    for missing in (b'TouchOemIME.pzx', b'data/kor/XlsTEAM_DATA.zt1', b'ui/popup.pzx',
                    b'data/bb2011_480x320.fig'):
        index = next(i for i,item in enumerate(files) if item.path==missing)
        files[index].path = b'absent'
        p = create(None)
        assert p
        try:
            assert dll.bs2_program_start(p, 480, 320)!=0, missing
            assert dll.bs2_program_save(p, profile)!=0 and bytes(profile)==before
        finally:
            dll.bs2_program_close(p)
            files[index].path = missing
    print('Malformed profiles, invalid dimensions and four missing assets failed safely.')


def compare(apk, dll, image, files, entries, locale):
    profile, disk, reached = None, {}, set()
    for launch in range(2):
        ms = EPOCH_MS + locale*86400099 + launch*12345
        disk, regs, expected, events = reference(apk, image, disk, ms, locale)
        assert {key:len(value) for key,value in disk.items()}=={
            b'game_o.sav':6032, b'game_fame.sav':5216, b'game_rg.sav':504}
        assert regs[19:22]==[24, 20, 14]
        assert regs[22:]==([3, 0] if launch else [0, 5]), events
        if launch:
            assert set(events)=={('read', key) for key in disk}
        prior = bytes(profile) if launch else None
        output, actual_regs, actual, visited = native(dll, image, files, profile, ms, locale)
        if launch:
            assert bytes(profile)==prior and output.contents()==profile.contents()
        profile = output
        assert profile.contents()==disk, ('save mismatch', locale, launch)
        assert actual_regs==regs, [(i,hex(x),hex(y)) for i,(x,y) in enumerate(zip(actual_regs,regs)) if x!=y]
        # The original division helpers spill temporaries below SP. Compare
        # everything outside the returned call's stack, including freed heap.
        for start,end in ((0, 0xc00000), (ArmReference.stack, MEMORY)):
            if actual[start:end]!=expected[start:end]:
                pos = next(i for i in range(start,end) if actual[i]!=expected[i])
                raise AssertionError(('boot memory', locale, launch, hex(pos), actual[pos], expected[pos]))
        reached.update(pc for pc in entries if visited[pc>>4] & (1<<((pc>>1)&7)))
        print(f'Locale {locale}, launch {launch+1} matched ARM registers, non-stack memory, '
              f'{regs[19]} assets and 11,752 save bytes ({regs[22]} reads, {regs[23]} writes).')
    return reached


def main(apk_path, library, directory):
    dll = load_dll(library)
    image = (directory/'program-data.bin').read_bytes()
    scope = json.loads((directory/'translation.json').read_text())
    entries = {int(addr, 16) for module in scope['modules'].values() for addr in module['entries']}
    assert len(entries)==scope['translated_functions']==7252 and scope['sized_text_functions']==7329
    assert scope['partial_blocks']==0
    with zipfile.ZipFile(apk_path) as apk:
        files = resources(apk)
        check_profiles(dll, image, files)
        arithmetic(apk, dll, image, files)
        reached = set()
        for locale in (0, 1):
            reached.update(compare(apk, dll, image, files, entries-HOST, locale))
    assert 0x1860a8 in reached and 0x134194 in reached and 0x8f348 in reached
    report = {'startup_entries':[hex(pc) for pc in sorted(reached)]}
    (directory/'boot-coverage.json').write_text(json.dumps(report, indent=2)+'\n')
    print(f'{len(reached)} distinct translated function entries dispatched during startup, excluding host services.')


if __name__=='__main__':
    main(sys.argv[1], sys.argv[2], Path(sys.argv[3]))
