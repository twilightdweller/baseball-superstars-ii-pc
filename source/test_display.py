"""Compare the original RGB565 uploads with the native application path."""
import ctypes as C
import hashlib
import json
from pathlib import Path
import struct
import sys
import zipfile

from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_SP
from test_boot import EPOCH_MS, HOST, Profile, load_dll, reference, resources


GLES = {
    0x77610, 0x7761c, 0x77628, 0x77640, 0x77664, 0x77670, 0x77688, 0x776d0,
    0x77724, 0x77754, 0x77778, 0x777d8, 0x777f0, 0x77820, 0x7785c, 0x77868,
    0x77874, 0x778b0, 0x778f8, 0x77904, 0x77934, 0x7794c,
}
ANDROID = {0x187530, 0x186b78, 0x186ef4, 0x186f38, 0x18709c, 0x187058, 0x1870fc}
PIXELS = 480*320
FRAMES = 600
# One queued event before NativeRender, as in NexusGLRenderer.drawFrame.
# Exhibition, confirm, New Game, player team, CPU team, stadium,
# special players, start the match and dismiss the batter introduction.
TAPS = {120:(239,30), 150:(239,110), 173:(240,184), 211:(346,222),
        229:(229,225), 260:(235,225), 274:(235,225), 309:(458,302), 343:(458,302),
        378:(458,302), 462:(207,150)}
INPUT = {i+j:(23+j,x,y) for i,(x,y) in TAPS.items() for j in (0,1)}


def compare(apk, dll, image, program, directory):
    pixels = (C.c_uint16*PIXELS)()
    regs = (C.c_uint32*24)()
    visited = (C.c_ubyte*(0x1c0000//16))()
    distinct, visible, notifications = set(), [], []
    uploads = []

    def callback(cpu, pc, size, unused):
        if pc in ANDROID:
            notifications.append((pc, cpu.reg_read(UC_ARM_REG_R0)))
            cpu.reg_write(UC_ARM_REG_R0, 0)
        elif pc==0x7794c:  # glGenTextures
            assert cpu.reg_read(UC_ARM_REG_R0)==1
            cpu.mem_write(cpu.reg_read(UC_ARM_REG_R0+1), struct.pack('<I', 1))
        elif pc==0x778b0:  # glTexSubImage2D
            args = struct.unpack('<5I', cpu.mem_read(cpu.reg_read(UC_ARM_REG_SP), 20))
            assert args[:4]==(480, 320, 0x1907, 0x8363)
            uploads.append(bytes(cpu.mem_read(args[4], PIXELS*2)))
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    def replay(arm, set_clock):
        for pc in GLES | ANDROID:
            arm.hook(pc, callback)
        arm.call(0x1862d4, 0, 0, 480, 320)
        arm.call(0x1867a8, 0, 0, 480, 320)
        blank = bytes(PIXELS*2)
        for frame in range(FRAMES):
            now = EPOCH_MS + 55*frame
            set_clock(now)
            if frame in INPUT:
                event, x, y = INPUT[frame]
                arm.call(0x186030, 0, 0, event, x, y, 0)
                assert dll.bs2_program_touch(program, event, x, y)==0, ('touch', frame)
            arm.call(0x1876b8, 0, 0, 0, limit=300000000)
            assert len(uploads)==1, (frame, len(uploads))
            expected = uploads.pop()
            if dll.bs2_program_render(program, now, pixels, PIXELS):
                dll.bs2_test_snapshot(program, regs, visited)
                raise AssertionError(('native render', frame, [hex(x) for x in regs]))
            actual = bytes(pixels)
            if expected!=actual:
                offset = next(i for i,(a,b) in enumerate(zip(expected,actual)) if a!=b)
                raise AssertionError(('frame',frame,'pixel',offset//2,'ARM',expected[offset],
                                      'Windows',actual[offset]))
            if expected!=blank:
                visible.append(frame)
                distinct.add(hashlib.sha256(expected).digest())
            if frame in (0, 47, 104, 150, 180, 211, 260, 309, 343, 378, 410, 462, 510, 550, FRAMES-1):
                print(f'Frame {frame} matched, {len(distinct)} distinct nonblank screens.', flush=True)

    disk, state, _, events = reference(apk, image, {}, EPOCH_MS, 0, replay)
    dll.bs2_test_snapshot(program, regs, visited)
    assert list(regs[13:14])==state[13:14] and list(regs[15:])==state[15:], (list(regs), state)
    profile = Profile()
    assert dll.bs2_program_save(program, profile)==0 and profile.contents()==disk
    assert visible and visible[0]==104 and len(distinct)>1
    assert {0x186ef4, 0x186b78}<={pc for pc,_ in notifications}
    scope = json.loads((directory/'translation.json').read_text())
    entries = {int(addr, 16) for module in scope['modules'].values() for addr in module['entries']}
    reached = sorted(pc for pc in entries-HOST-ANDROID if visited[pc>>4] & (1<<((pc>>1)&7)))
    assert 0x1876b8 in reached
    report = {'display_entries':[hex(x) for x in reached], 'frames':FRAMES, 'nonblank':len(visible),
              'distinct_nonblank':len(distinct), 'first_nonblank':visible[0]}
    (directory/'display-coverage.json').write_text(json.dumps(report, indent=2)+'\n')
    print(f'{FRAMES} frames, {len(visible)} nonblank, {len(distinct)} distinct nonblank, '
          f'{len(visible)*PIXELS:,} nonblank-frame pixels, {len(disk)} files and {len(events)} transfers matched.')
    print(f'{len(reached)} translated entries dispatched during startup and display.')


def main(apk_path, library, directory):
    image = (directory/'program-data.bin').read_bytes()
    dll = load_dll(library)
    with zipfile.ZipFile(apk_path) as apk:
        files = resources(apk)
        program = dll.bs2_program_open(image, len(image), files, len(files), 0, EPOCH_MS, None)
        assert program
        try:
            assert dll.bs2_program_start(program, 480, 320)==0
            compare(apk, dll, image, program, directory)
        finally:
            dll.bs2_program_close(program)


if __name__=='__main__':
    main(sys.argv[1], sys.argv[2], Path(sys.argv[3]))
