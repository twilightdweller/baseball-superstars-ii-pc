"""Exercise the actual Win32 mouse and display path in a private test window."""
import ctypes as C
from ctypes import wintypes as W
from pathlib import Path
import subprocess
import sys
import time
import zipfile

from test_boot import EPOCH_MS, load_dll, resources
from test_display import INPUT, PIXELS, TAPS
from viewer_capture import capture, ui

ENUM = C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
ui.EnumWindows.argtypes = [ENUM, W.LPARAM]
ui.GetWindowThreadProcessId.argtypes = [W.HWND, C.POINTER(W.DWORD)]
ui.GetClassNameW.argtypes = ui.GetWindowTextW.argtypes = [W.HWND, W.LPWSTR, C.c_int]
ui.SendMessageW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]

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
    440: ('first inning', (118,5,145,16)),
}


def targets(apk_path, library, directory):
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
            if i in INPUT:
                assert dll.bs2_program_touch(program, *INPUT[i])==0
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
            if name.value=='BS2Original':
                hits.append(hwnd)
        return True
    ui.EnumWindows(visit, 0)
    return hits[0] if hits else None


def check(exe, expected):
    startup = subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = 0
    process = subprocess.Popen([str(exe)], startupinfo=startup)
    try:
        deadline = time.monotonic()+20
        while not (hwnd := find(process)):
            assert process.poll() is None and time.monotonic()<deadline
            time.sleep(.05)
        assert ui.SetWindowPos(hwnd, None, -16300, -16300, 0, 0, 0x55)
        capture(hwnd)  # Establish a 480 by 320 client.

        def wait_for(frame):
            name, box = REGIONS[frame]
            deadline = time.monotonic()+10
            while time.monotonic()<deadline:
                assert process.poll() is None
                title = C.create_unicode_buffer(200)
                ui.GetWindowTextW(hwnd, title, len(title))
                assert 'Stopped' not in title.value, title.value
                region = capture(hwnd).crop(box)
                rgb565 = [((r>>3)<<11) | ((g>>2)<<5) | (b>>3) for r,g,b in region.getdata()]
                if rgb565==expected[frame]:
                    print('Window matched', name, flush=True)
                    return
                time.sleep(.08)
            raise AssertionError(('Window did not reach', name, title.value))

        last = 104
        for frame in sorted(set(REGIONS) | {i for i in TAPS if i<max(REGIONS)}):
            time.sleep((frame-last)*.065)
            if frame in REGIONS:
                wait_for(frame)
            if frame in TAPS:
                x,y = TAPS[frame]
                ui.SendMessageW(hwnd, 0x201, 1, x | (y<<16))
                ui.SendMessageW(hwnd, 0x202, 0, x | (y<<16))
            last = frame
        ui.SendMessageW(hwnd, 0x100, 0x74, 0)  # F5
        wait_for(120)
        ui.SendMessageW(hwnd, 0x100, 0x1b, 0)
        assert process.wait(timeout=10)==0
        print('Mouse navigation, restart and exit passed.')
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()


if __name__=='__main__':
    check(Path(sys.argv[4]), targets(sys.argv[1], sys.argv[2], Path(sys.argv[3])))
