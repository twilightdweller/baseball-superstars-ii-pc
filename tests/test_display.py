"""Compare the original RGB565 uploads and sound requests through Exhibition."""
import argparse
import ctypes as C
import hashlib
import json
from pathlib import Path
import struct
import zipfile

from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0,
                               UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R8, UC_ARM_REG_SP)
from test_boot import EPOCH_MS, HOST, Profile, load_dll, reference, resources


GLES = {
    0x77610, 0x7761c, 0x77628, 0x77640, 0x77664, 0x77670, 0x77688, 0x776d0,
    0x77724, 0x77754, 0x77778, 0x777d8, 0x777f0, 0x77820, 0x7785c, 0x77868,
    0x77874, 0x778b0, 0x778f8, 0x77904, 0x77934, 0x7794c,
}
ANDROID = {0x187530, 0x186b78, 0x186ef4, 0x186f38, 0x186f7c, 0x187010, 0x18709c, 0x187058, 0x1870fc}
PIXELS = 480*320
# One queued event before NativeRender, as in NexusGLRenderer.drawFrame.
# Exhibition, confirm, New Game, player team, CPU team, stadium,
# special players, start the match, dismiss the introduction, swing and field.
TAPS = {120:(239,30), 150:(239,110), 173:(240,184), 211:(346,222),
        229:(229,225), 260:(235,225), 274:(235,225), 309:(458,302), 343:(458,302),
        378:(458,302), 462:(207,150), 495:(430,262), 513:(431,268)}
# Bat until the side changes.
TAPS.update({i:(430,262) for i in range(651,1050,16)})


def touches(taps):
    events = {i+j:(23+j,x,y) for i,(x,y) in taps.items() for j in (0,1)}
    assert len(events)==2*len(taps)
    return events


def exhibition(fastballs=False):
    taps = TAPS.copy()
    if fastballs:
        # Repeated Fast and aim input without stopping the meter exercises CPU scoring.
        taps.update({1060:(334,286),1090:(242,248)})
        for i in range(1180,2830,92):
            taps[i], taps[i+20] = (335,285), (232,191)
        return 2850, taps

    # Select a pitch, aim 14 frames later, then tap the moving gauge.
    # The test supplies only touch events. Both games choose the outcomes.
    pitches = (((334,285),(177,141),8), ((376,231),(273,189),9),
               ((374,105),(202,178),7), ((335,285),(269,132),10),
               ((375,170),(207,214),6), ((377,231),(188,184),11))
    starts = (1047,1112,1234,1305,1428,1495,1626,1691,1763,1834,1899,
              2009,2158,2223,2309,2438,2503,2570,2642,2707,2779)
    for j,i in enumerate(starts):
        pitch, target, delay = pitches[j%len(pitches)]
        taps[i], taps[i+14], taps[i+14+delay] = pitch, target, (248,145)
    for i in (1220,1414,1612,2424):
        taps[i] = (212,146)
    taps[2144] = taps[2914] = (335,285)
    return 2968, taps


def start_display(arm, notify=None, uploads=None):
    """Start the original renderer, optionally observing its platform calls."""
    def tournament_notice(cpu, pc, size, unused):
        # The APK's English title notice outgrows its 100-byte destination.
        # Independently give only an oversized ARM message scratch space in
        # the test host. The Windows translation uses a larger local instead.
        fmt = bytes(cpu.mem_read(cpu.reg_read(UC_ARM_REG_R1), 256)).split(b'\0', 1)[0]
        amount = cpu.reg_read(UC_ARM_REG_R2)
        required = len(fmt % amount) + 1
        if required>100:
            assert required<=1024
            assert cpu.reg_read(UC_ARM_REG_R8)==cpu.reg_read(UC_ARM_REG_SP)+40
            cpu.reg_write(UC_ARM_REG_R8, 0x380400)  # reserved below CALENDAR

    def callback(cpu, pc, size, unused):
        if pc in ANDROID:
            if notify is not None:
                notify(cpu, pc)
            cpu.reg_write(UC_ARM_REG_R0, 0)
        elif pc==0x7794c:  # glGenTextures
            assert cpu.reg_read(UC_ARM_REG_R0)==1
            cpu.mem_write(cpu.reg_read(UC_ARM_REG_R0+1), struct.pack('<I', 1))
        elif pc==0x778b0 and uploads is not None:  # glTexSubImage2D
            args = struct.unpack('<5I', cpu.mem_read(cpu.reg_read(UC_ARM_REG_SP), 20))
            assert args[:4]==(480, 320, 0x1907, 0x8363)
            uploads.append(bytes(cpu.mem_read(args[4], PIXELS*2)))
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    for pc in GLES | ANDROID:
        arm.hook(pc, callback)
    arm.hook(0x13a90e, tournament_notice)  # destination of MC_knlSprintk
    arm.call(0x1862d4, 0, 0, 480, 320)
    arm.call(0x1867a8, 0, 0, 480, 320)


def verify_replay(apk, dll, image, program, frames, taps, previous, directory=None, fastballs=False,
                  inspect=None):
    """Compare a full original/native session starting from the same virtual files."""
    inputs = touches(taps)
    pixels = (C.c_uint16*PIXELS)()
    regs = (C.c_uint32*24)()
    visited = (C.c_ubyte*(0x1c0000//16))()
    distinct, visible, notifications = set(), [], []
    uploads = []
    arm_audio, native_audio, vibrations = [], [], []
    sound = C.CFUNCTYPE(None, C.c_void_p, C.c_int, C.c_uint, C.c_uint)
    dll.bs2_program_set_sound.argtypes = [C.c_void_p, sound, C.c_void_p]
    dll.bs2_program_set_sound.restype = None
    frame = -1

    @sound
    def on_sound(user, sound_id, volume, loop):
        native_audio.append((frame, sound_id, volume, loop))

    def notify(cpu, pc):
        notifications.append((pc, cpu.reg_read(UC_ARM_REG_R0)))
        if pc==0x18709c:
            arm_audio.append((frame, *(cpu.reg_read(UC_ARM_REG_R0+i) for i in range(3))))
        elif pc==0x187058:
            arm_audio.append((frame, -1, 0, 0))
        elif pc==0x187010:
            vibrations.append(frame)

    def replay(arm, set_clock, callbacks, disk):
        nonlocal frame
        dll.bs2_program_set_sound(program, on_sound, None)
        assert dll.bs2_program_start(program, 480, 320)==0
        start_display(arm, notify, uploads)
        blank = bytes(PIXELS*2)
        for frame in range(frames):
            now = EPOCH_MS + 55*frame
            set_clock(now)
            if frame in inputs:
                event, x, y = inputs[frame]
                arm.call(0x186030, 0, 0, event, x, y, 0)
                assert dll.bs2_program_touch(program, event, x, y)==0, ('touch', frame)
            callbacks()
            arm.call(0x1876b8, 0, 0, 0)
            assert len(uploads)==1, (frame, len(uploads))
            expected = uploads.pop()
            if dll.bs2_program_render(program, now, pixels, PIXELS):
                dll.bs2_test_snapshot(program, regs, visited)
                raise AssertionError(('native render', frame, [hex(x) for x in regs]))
            actual = bytes(pixels)
            assert arm_audio==native_audio, (frame, arm_audio[-3:], native_audio[-3:])
            if expected!=actual:
                offset = next(i for i,(a,b) in enumerate(zip(expected,actual)) if a!=b)
                raise AssertionError(('frame',frame,'pixel',offset//2,'ARM',expected[offset],
                                      'Windows',actual[offset]))
            if expected!=blank:
                visible.append(frame)
                distinct.add(hashlib.sha256(expected).digest())
            if inspect:
                inspect(frame+1, expected, disk)
            if directory and frame in (0,47,104,150,211,309,378,462,514,565,625,841,940,1050,1104,1234,1510,2062,2614,2832,2915,frames-1):
                print(f'Frame {frame} matched, {len(distinct)} distinct nonblank screens.', flush=True)

    disk, state, expected, events = reference(apk, image, previous, EPOCH_MS, 0, replay)
    memory = dll.bs2_test_snapshot(program, regs, visited)
    assert list(regs[13:14])==state[13:14] and list(regs[15:])==state[15:], (list(regs), state)
    profile = Profile()
    assert dll.bs2_program_save(program, profile)==0 and profile.contents()==disk
    if directory is None:
        return profile, bytes(pixels), bytes(visited), events, len(arm_audio)
    # The second hard contact initializes ScreenZoomBlur's local lookup table.
    guard = 0x1fc8b4
    assert C.string_at(memory+guard, 4)==expected[guard:guard+4]==struct.pack('<I', 1)
    assert sorted(set(range(frames))-set(visible))==[*range(104),186,187,351,352,386,387]
    assert {0x186ef4, 0x186b78}<={pc for pc,_ in notifications}
    print(f'{len(taps)} taps, {len(arm_audio)} sound events matched. Vibration frames: {vibrations}.')
    assert {(47,1,100,1),(514,33,100,0),(940,35,100,0)}<=set(arm_audio)
    if fastballs:
        assert vibrations==[514,841,940,1234,1510,2062,2338,2614]
        assert {(1104,41,100,0),(2743,-1,0,0)}<=set(arm_audio)
    else:
        assert vibrations==[514,841,940,1160,1347,1545,1949,2058,2271,2357,2832]
        assert {(1075,41,100,0),(2832,25,100,0),(2917,49,100,0)}<=set(arm_audio)
        # Independently pin the final ARM image with Henson batting in inning two.
        assert hashlib.sha256(bytes(pixels)).hexdigest()=='adbe04da2787b465544377260bb7573d02af799b5cd4f178f0b09ef0f8a823a7'
    scope = json.loads((directory/'translation.json').read_text())
    entries = {int(addr, 16) for module in scope['modules'].values() for addr in module['entries']}
    reached = sorted(pc for pc in entries-HOST-ANDROID if visited[pc>>4] & (1<<((pc>>1)&7)))
    assert 0x1876b8 in reached
    report = {'display_entries':[hex(x) for x in reached], 'frames':frames, 'nonblank':len(visible),
              'distinct_nonblank':len(distinct), 'first_nonblank':visible[0],
              'sound_events':arm_audio, 'vibration_frames':vibrations}
    filename = 'fastballs-coverage.json' if fastballs else 'display-coverage.json'
    (directory/filename).write_text(json.dumps(report, indent=2)+'\n')
    print(f'{frames} frames, {len(visible)} nonblank, {len(distinct)} distinct nonblank, '
          f'{len(visible)*PIXELS:,} nonblank-frame pixels, {len(disk)} files and {len(events)} transfers matched.')
    print(f'{len(reached)} translated entries dispatched during startup and display.')


def main(apk_path, library, directory, fastballs=False):
    image = (directory/'program-data.bin').read_bytes()
    dll = load_dll(library)
    with zipfile.ZipFile(apk_path) as apk:
        files = resources(apk)
        program = dll.bs2_program_open(image, len(image), files, len(files), 0, EPOCH_MS, None)
        assert program
        try:
            verify_replay(apk, dll, image, program, *exhibition(fastballs), {}, directory, fastballs)
        finally:
            dll.bs2_program_close(program)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('apk', type=Path)
    parser.add_argument('library', type=Path)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--fastballs', action='store_true', help='Replay the separate CPU scoring route.')
    args = parser.parse_args()
    main(args.apk, args.library, args.directory, args.fastballs)
