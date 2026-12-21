"""Click the offline G Points menu in the standalone game and reopen its saves."""
import ctypes as C
from io import BytesIO
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
import time
import zipfile

from PIL import Image
from test_boot import Profile, load_dll, points, resources
from test_exhibition import native
from test_modes import BATTER
from test_profile import Store
from test_window import capture, game_window, ui

# Independent expectations for the five visible coin-and-amount labels.
BUTTONS = {3000:(149,134), 17500:(330,134), 40000:(149,178),
           135000:(330,178), 250000:(149,222)}
BACK = (330,222)


def rgb565(image):
    return [((r>>3)<<11) | ((g>>2)<<5) | (b>>3) for r,g,b in image.getdata()]


def labels(apk):
    expected = []
    for amount, (x,y) in BUTTONS.items():
        original = Image.open(BytesIO(apk.read(f'res/drawable/point_{amount}.png'))).convert('RGB')
        # Include the right edge of the final zero. A truncated label must fail.
        width, offset = {4:(64,33), 5:(76,38), 6:(87,44)}[len(str(amount))]
        pixels = rgb565(original.crop((9,8,9+width,25)))
        expected.append(((x-offset,y-9,x-offset+width,y+8),pixels))
    return expected


def visit(exe, profile, expected, amounts, shop=False):
    with game_window(exe, profile) as (process, hwnd):
        def tap(x, y, drag=False):
            ui.SendMessageW(hwnd, 0x201, 1, x|(y<<16))
            if drag:
                ui.SendMessageW(hwnd, 0x200, 1, 230|(70<<16))
            ui.SendMessageW(hwnd, 0x202, 0, x|(y<<16))
            time.sleep(.35)

        def panel(visible):
            deadline = time.monotonic()+6
            while True:
                assert process.poll() is None
                text = C.create_unicode_buffer(200)
                ui.GetWindowTextW(hwnd, text, len(text))
                assert 'Stopped' not in text.value and 'Save failed' not in text.value, text.value
                image = capture(hwnd)
                matches = [rgb565(image.crop(box))==value for box,value in expected]
                if all(m==visible for m in matches):
                    return
                assert time.monotonic()<deadline, (visible, matches, text.value)
                time.sleep(.06)

        time.sleep(.6)
        for amount in amounts:
            if shop:
                tap(335,240)
                time.sleep(.7)
                tap(240,110)
                shop = False
            else:
                tap(430,8)
            panel(True)
            if not amount:
                tap(10,80)  # outside the dialog
                tap(*BUTTONS[40000], drag=True)  # cancel before releasing
                panel(True)
                tap(*BACK)
            else:
                tap(*BUTTONS[amount])
            panel(False)
        ui.SendMessageW(hwnd, 0x100, 0x1b, 0)
        assert process.wait(timeout=10)==0


def spend(apk, directory, image, store, path):
    """Use the insufficient-funds prompt in My League and buy one item."""
    dll, files = load_dll(directory/'game-tests.dll'), resources(apk)
    batter = native(dll, image, files, Profile(), 1595, {i:t for i,t in BATTER.items() if i<1595},
                    {1595:'f9e5fe72a822007e'})
    initial = store.round_trip(path, batter)
    points(apk, image, initial, 0)
    # G Point Item, Broiled eels, go to store, add 3000, select one and confirm.
    taps = {150:(240,110),175:(169,216),269:(327,261),298:(327,261),
            327:(239,258),356:(239,258),385:(118,83),414:(159,214),443:(149,133),
            525:(119,85),554:(134,232),583:(241,219),661:(134,232),690:(241,219)}
    states = {472:None}
    spent = native(dll, image, files, initial, 754, taps, {
        472:'ae698c7bb16f8405',554:'edc7cb71b4eca992',
        690:'4cc9f31464decc23',754:'3057f606e6d39135'}, states)
    points(apk, image, states[472], 3000)
    saved = store.round_trip(path, spent)
    points(apk, image, saved, 2200)
    resumed = native(dll, image, files, saved, 269, {150:(240,110),175:(169,216)},
                     {269:'3d6ab5d75ca488c5'})
    points(apk, image, resumed, 2200)
    print('My League item, 800-point deduction and restart passed.')


def check(apk_path, directory, game):
    store = Store(directory)
    image = (directory/'program-data.bin').read_bytes()
    with TemporaryDirectory(dir=directory) as tmp, zipfile.ZipFile(apk_path) as apk:
        folder = Path(tmp)/'standalone'
        folder.mkdir()
        exe = folder/game.name
        shutil.copyfile(game, exe)
        profile = Path(tmp)/'BaseballSuperstarsII'
        profile.mkdir()
        expected = labels(apk)
        # Every row is a new Windows process on the same private profile.
        for shop, amounts, balance in (
            (True, [0], 0), (False, [3000], 3000), (True, [17500], 20500),
            (False, [40000], 60500), (False, [135000], 195500),
            (False, [250000], 445500), (False, [0], 445500),
            (False, [250000]*3, 999999), (False, [3000], 999999),
        ):
            visit(exe, profile, expected, amounts, shop)
            with store.opened(profile) as handle:
                saved = store.current(handle)
            points(apk, image, saved, balance)
            print(f'{"Shop" if shop else "Bar"} {amounts} saved {balance} points', flush=True)
        assert list(folder.iterdir())==[exe]
        spend(apk, directory, image, store, Path(tmp)/'batter')


if __name__=='__main__':
    check(*(Path(arg).resolve() for arg in sys.argv[1:]))
