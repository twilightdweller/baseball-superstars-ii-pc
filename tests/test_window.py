"""Exercise the actual Win32 mouse and display path in a private test window."""
import ctypes as C
from contextlib import contextmanager
import os
import tempfile
from ctypes import wintypes as W
from pathlib import Path
import shutil
import subprocess
import sys
import time
import zipfile

from test_boot import EPOCH_MS, load_dll, resources
from test_display import PIXELS, TAPS, touches
from window_capture import capture, ui

ENUM = C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
ui.EnumWindows.argtypes = [ENUM, W.LPARAM]
ui.GetWindowThreadProcessId.argtypes = [W.HWND, C.POINTER(W.DWORD)]
ui.GetClassNameW.argtypes = ui.GetWindowTextW.argtypes = [W.HWND, W.LPWSTR, C.c_int]
ui.SendMessageW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]
ui.GetClassLongPtrW.argtypes = [W.HWND, C.c_int]
ui.GetClassLongPtrW.restype = C.c_size_t

# Compare stable text and labels. The Windows process has its own real clock,
# so its pitchers, menu animation phase and stadium background can vary.
REGIONS = {
    120: ('main menu', (158,100,320,125)),
    150: ('Exhibition', (158,100,320,125)),
    173: ('new game dialog', (165,76,303,94)),
    211: ('player team', (310,171,373,181)),
    260: ('CPU team', (325,171,350,181)),
    309: ('stadium', (0,0,162,18)),
    343: ('super players', (0,0,189,18)),
    378: ('game info', (0,0,129,18)),
    # Frame 440 still shows the moving sky in the stadium flyover.
    462: ('first inning', (118,5,145,16)),
}


def targets(apk_path, library, directory):
    inputs = touches(TAPS)
    dll = load_dll(library)
    image = (directory/'program-data.bin').read_bytes()
    with zipfile.ZipFile(apk_path) as apk:
        files = resources(apk)
    program = dll.bs2_program_open(image, len(image), files, len(files), 0, EPOCH_MS, None)
    assert program
    expected = {}
    try:
        assert dll.bs2_program_start(program, 480, 320)==0
        pixels = (C.c_uint16*PIXELS)()
        for i in range(max(REGIONS)+1):
            if i in inputs:
                assert dll.bs2_program_touch(program, *inputs[i])==0
            assert dll.bs2_program_render(program, EPOCH_MS+i*55, pixels, PIXELS)==0
            if i in REGIONS:
                x0,y0,x1,y1 = REGIONS[i][1]
                expected[i] = [pixels[y*480+x] for y in range(y0,y1) for x in range(x0,x1)]
                assert len(set(expected[i]))>2
        return expected
    finally:
        dll.bs2_program_close(program)


def find(process):
    hits = []
    @ENUM
    def visit(hwnd, unused):
        pid = W.DWORD()
        ui.GetWindowThreadProcessId(hwnd, C.byref(pid))
        if pid.value==process.pid:
            name = C.create_unicode_buffer(100)
            ui.GetClassNameW(hwnd, name, len(name))
            if name.value=='BaseballSuperstarsII':
                hits.append(hwnd)
        return True
    ui.EnumWindows(visit, 0)
    return hits[0] if hits else None


@contextmanager
def game_window(exe, directory):
    startup = subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = 0
    # The game must be able to start and resume with only Windows on PATH.
    system = Path(os.environ['SystemRoot'])
    env = dict(os.environ, LOCALAPPDATA=str(directory.parent),
               PATH=os.pathsep.join(map(str, [system/'System32', system])))
    env.pop('BS2_PROFILE_DIR', None)
    process = subprocess.Popen([str(exe),'--mute'], startupinfo=startup, cwd=exe.parent, env=env)
    try:
        deadline = time.monotonic()+20
        while not (hwnd := find(process)):
            assert process.poll() is None and time.monotonic()<deadline
            time.sleep(.05)
        assert ui.SetWindowPos(hwnd, None, -16300, -16300, 0, 0, 0x55)
        assert ui.GetClassLongPtrW(hwnd, -14), 'Missing application icon'
        capture(hwnd)  # Establish a 480 by 320 client.
        yield process, hwnd
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()


def check(exe, expected, directory, resume=False):
    if not resume:
        # Force the first commit to fail without filling a real disk.
        blocked = Path(directory)/'profile.tmp'
        blocked.mkdir()
    with game_window(exe, directory) as (process, hwnd):

        def status():
            assert process.poll() is None
            text = C.create_unicode_buffer(200)
            ui.GetWindowTextW(hwnd, text, len(text))
            assert 'Stopped' not in text.value, text.value
            return text.value

        samples = 0
        def observe(seconds):
            nonlocal samples
            until = time.monotonic()+seconds
            while time.monotonic()<until:
                assert capture(hwnd).getbbox(), ('Black client', samples, status())
                samples += 1
                time.sleep(.03)
            status()

        def tap(x, y):
            ui.SendMessageW(hwnd, 0x201, 1, x | (y<<16))
            ui.SendMessageW(hwnd, 0x202, 0, x | (y<<16))

        def wait_for(frame):
            name, box = REGIONS[frame]
            deadline = time.monotonic()+10
            while time.monotonic()<deadline:
                status()
                region = capture(hwnd).crop(box)
                rgb565 = [((r>>3)<<11) | ((g>>2)<<5) | (b>>3) for r,g,b in region.getdata()]
                if rgb565==expected[frame]:
                    print('Window matched', name, flush=True)
                    return
                time.sleep(.08)
            raise AssertionError(('Window did not reach', name, status()))

        if resume:
            wait_for(150)  # Exhibition is still centered after process exit.
            observe(1.5)
            tap(239,110)
            wait_for(173)
            observe(.9)
            tap(240,150)
            wait_for(462)
            observe(.5)
            ui.SendMessageW(hwnd, 0x100, 0x1b, 0)
            assert process.wait(timeout=10)==0
            print('Exhibition resumed through Continue in a separate Windows process.')
            return
        deadline = time.monotonic()+10
        while 'Save failed' not in status():
            assert time.monotonic()<deadline, status()
            time.sleep(.05)
        ui.SendMessageW(hwnd, 0x100, 0x74, 0)  # F5 must not discard a pending save.
        assert 'Save failed' in status() and not list(Path(directory).glob('profile-*.dat'))
        blocked.rmdir()
        ui.SendMessageW(hwnd, 0x100, ord('R'), 0)
        assert 'Save failed' not in status() and (directory/'profile-0.dat').exists(), status()
        print('Save failure, restart protection and retry passed.', flush=True)
        wait_for(120)
        title = status()
        assert 'Muted' in title or 'Audio unavailable' in title, title
        for w,h,x,y in ((680,320,100,0),(480,420,0,50),(960,640,0,0)):
            bounds = capture(hwnd,w,h).getbbox()
            assert bounds and bounds[0]>=x and bounds[1]>=y and bounds[2]<=w-x and bounds[3]<=h-y
            assert bounds[2]-bounds[0]>=(w-2*x)*.9 and bounds[3]-bounds[1]>=(h-2*y)*.9
        capture(hwnd)
        # The main menu appears before its input handler becomes active.
        last = 104
        for frame in sorted(set(REGIONS) | {i for i in TAPS if i<max(REGIONS)}):
            observe((frame-last)*.065)
            if frame in REGIONS:
                wait_for(frame)
            if frame in TAPS:
                tap(*TAPS[frame])
            last = frame
        for _ in range(12):
            observe(.8)
            tap(430,262)
        observe(.5)
        assert status()==title
        print(f'{samples} visible window samples, resize and swing input passed.', flush=True)
        ui.SendMessageW(hwnd, 0x100, 0x74, 0)  # F5
        wait_for(150)
        assert status()==title
        ui.SendMessageW(hwnd, 0x100, 0x1b, 0)
        assert process.wait(timeout=10)==0
        print('Mouse navigation, restart and exit passed.')


if __name__=='__main__':
    directory = Path(sys.argv[3]).resolve()
    expected = targets(sys.argv[1], sys.argv[2], directory)
    # Keep the executable isolated from both the checkout and the test user's
    # Local AppData. The latter needs a volume that permits atomic renames.
    with tempfile.TemporaryDirectory() as private, tempfile.TemporaryDirectory(dir=directory) as user:
        isolated = Path(private)/'Game only'
        isolated.mkdir()
        exe = isolated/'BaseballSuperstarsII.exe'
        shutil.copyfile(sys.argv[4], exe)
        profile = Path(user)/'BaseballSuperstarsII'
        profile.mkdir()
        check(exe, expected, profile)
        assert any(b'game_nr.sav' in path.read_bytes() for path in profile.glob('profile-*.dat'))
        check(exe, expected, profile, resume=True)
        assert list(isolated.iterdir())==[exe]
        print('Standalone game passed in an isolated folder with no sidecar files.')
