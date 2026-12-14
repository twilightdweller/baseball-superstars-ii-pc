"""Check the rendered field, keyboard input and pitch delivery in an off-screen viewer."""
import ctypes as C
from ctypes import wintypes as W
from pathlib import Path
from PIL import Image, ImageChops
from viewer_capture import capture
import subprocess
import sys
import time

ui = C.WinDLL('user32', use_last_error=True)
enum_callback = C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
ui.EnumWindows.argtypes = [enum_callback, W.LPARAM]
ui.GetWindowThreadProcessId.argtypes = [W.HWND, C.POINTER(W.DWORD)]
ui.GetClassNameW.argtypes = [W.HWND, W.LPWSTR, C.c_int]
ui.GetWindowTextW.argtypes = [W.HWND, W.LPWSTR, C.c_int]
ui.SendMessageW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]
ui.PostMessageW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]
ui.SetWindowPos.argtypes = [W.HWND, W.HWND, C.c_int, C.c_int, C.c_int, C.c_int, W.UINT]

def wait_for(check, description):
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        value = check()
        if value:
            return value
        if viewer.poll() is not None:
            raise RuntimeError(f'viewer exited with {viewer.returncode} while waiting for {description}')
        time.sleep(0.025)
    last_title = title() if "hwnd" in globals() else "<window unavailable>"
    raise TimeoutError(f"{description}. Last window title: {last_title}")

def window():
    hits = []
    @enum_callback
    def visit(hwnd, lparam):
        pid = W.DWORD()
        ui.GetWindowThreadProcessId(hwnd, C.byref(pid))
        if pid.value == viewer.pid:
            name = C.create_unicode_buffer(128)
            ui.GetClassNameW(hwnd, name, len(name))
            if name.value == 'BS2PitchMotion':
                hits.append(hwnd)
                return False
        return True
    ui.EnumWindows(visit, 0)
    return hits[0] if hits else None

def title():
    buf = C.create_unicode_buffer(200)
    ui.GetWindowTextW(hwnd, buf, len(buf))
    return buf.value

def key(code):
    assert ui.PostMessageW(hwnd, 0x100, code, 0), C.get_last_error()

def check_art(preset, preview=False):
    build = Path(sys.argv[1]).resolve().parent
    with Image.open(build / f'batting-view-{preset}.bmp') as reference:
        rendered = capture(hwnd)
        scenes = [(0, 90, 480, 320), (205, 152, 275, 209),
                  (130, 204, 213, 294) if preset == 1 else (267, 204, 350, 294)]
        for box in scenes:
            crop = rendered.crop(box)
            expected = reference.crop(box)
            assert len(crop.getcolors(crop.width * crop.height)) > 40, (preset, box, 'missing artwork')
            diff = ImageChops.difference(crop, expected).convert('RGB')
            same = sum(n for n, color in diff.getcolors(crop.width*crop.height) if color == (0, 0, 0))
            assert same >= crop.width*crop.height*0.95, (preset, box, same)
        if preview:
            filename = 'at-bat-preview.png' if preset == 1 else 'at-bat-preview-left.png'
            rendered.save(build / filename)

def pitch(number, result, score, terminal=False, bases=""):
    # On the first delivery, the only moving artwork below the scoreboard is the ball.
    region = (185, 140, 285, 285)
    first_delivery = number == 1 and result == 'Called strike'
    if first_delivery:
        before = capture(hwnd).crop(region)
    key(0x20)
    if first_delivery:
        def ball_moved():
            diff = ImageChops.difference(capture(hwnd).crop(region), before)
            bounds = diff.getbbox()
            return bounds and bounds[3] - bounds[1] > 10
        wait_for(ball_moved, 'ball moving from the pitcher toward the plate')
    expected = f'BS2 At-Bat | Pitch {number} | {result} | {score} | ' + ('Complete' if terminal else 'Ready')
    wait_for(lambda: title() == expected + bases, expected + bases)

def swing_contact(preset, score="Balls 0, Strikes 0, Outs 0"):
    # The first curve's judge tick is 15. Send synchronously so message-queue
    # latency before the delivery does not eat the one-tick timing margin.
    ui.SendMessageW(hwnd, 0x100, 0x20, 0)
    time.sleep(0.305)
    ui.SendMessageW(hwnd, 0x100, ord('X'), 0)
    wait_for(lambda: '| Ball in play |' in title(), 'ball released after contact')
    # Above the plate, between the HUD and the batter's swing artwork.
    field = (0, 89, 480, 180)
    start = capture(hwnd).crop(field)
    wait_for(lambda: ImageChops.difference(start, capture(hwnd).crop(field)).getbbox(),
             'batted ball traveling over the field')
    wait_for(lambda: f'| Contact | {score} | ' in title() and ' pattern' in title(), 'timed swing selected a batting pattern')
    build = Path(sys.argv[1]).resolve().parent
    with Image.open(build / f'swing-{preset}.bmp') as atlas:
        region = (96, 185, 355, 307)
        last = atlas.height - 320
        expected = atlas.crop((region[0], region[1]+last, region[2], region[3]+last))
        # The zone is drawn on top of the frame. Sample the batter's box.
        box = (0, 0, 100, 122) if preset == 1 else (178, 0, 259, 122)
        expected = expected.crop(box).tobytes()
        wait_for(lambda: capture(hwnd).crop(region).crop(box).tobytes() == expected, 'original swing follow-through')
    key(0x20)
    wait_for(lambda: 'Pitch 0 | Ready' in title(), 'fresh count after contact')


ui.SetProcessDPIAware()
startup = subprocess.STARTUPINFO()
startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
startup.wShowWindow = 0

def mouse(message, x=200, y=180, buttons=0):
    ui.SendMessageW(hwnd, message, buttons, (y << 16) | (x & 65535))


def click(x=200, y=180):
    mouse(0x201, x, y, 1)
    mouse(0x202, x, y)


def wheel(delta):
    point = W.POINT(200, 180)
    assert ui.ClientToScreen(hwnd, C.byref(point))
    mouse(0x20a, point.x, point.y, (delta & 65535) << 16)


if '--runner-controls' in sys.argv[2:]:
    viewer = subprocess.Popen([sys.argv[1], '--game', '--seed', '12'],startupinfo=startup)
    try:
        hwnd = wait_for(window, 'game window')
        assert ui.SetWindowPos(hwnd, None, -16300, -16300, 0, 0, 0x55)
        capture(hwnd)  # Establish a 480 by 320 client before sending clicks.
        click()
        wait_for(lambda: 'Pitch 1 | Ball |' in title() and 'Ready' in title(), 'first ball')
        click()
        time.sleep(0.304)
        click()
        wait_for(lambda: 'Ball in play' in title() or 'Fielding' in title(), 'live runners')
        def selected():
            frame=capture(hwnd).convert('RGB')
            return [x for x in (16,172,328) if frame.getpixel((x,288))==(255,208,104)]
        assert selected()==[172],title()
        for x in (328,16,172):
            click(x,300)
            assert selected()==[x],(title(),x)
        for code,x in ((ord('A'),16),(0x27,328),(ord('S'),172)):
            ui.SendMessageW(hwnd,0x100,code,0)
            assert selected()==[x],(title(),code)
        bases=[(455,35),(427,21),(399,35),(427,49)]
        for i,(x,y) in enumerate(bases):
            click(x,y)
            assert capture(hwnd).convert('RGB').getpixel((x-10,y-10))==(255,208,104), (title(),i)
        for keycode,i in (('2',1),('3',2),('1',0),('H',3),('1',0),('4',3)):
            ui.SendMessageW(hwnd,0x100,ord(keycode),0)
            x,y=bases[i]
            assert capture(hwnd).convert('RGB').getpixel((x-10,y-10))==(255,208,104), (title(),keycode)
        click(172,300)
        assert selected()==[172],title()
        wait_for(lambda: ' | Complete' in title(), 'runner control play')
        print('Mouse and keyboard runner controls passed.',title())
    finally:
        if viewer.poll() is None:
            viewer.kill()
    sys.exit(0)

if '--game' in sys.argv[2:]:
    viewer = subprocess.Popen([sys.argv[1], '--game', '--seed', '12'], startupinfo=startup)
    try:
        hwnd = wait_for(window, 'game window')
        assert ui.SetWindowPos(hwnd, None, -16300, -16300, 0, 0, 0x55)
        innings = set()
        saw_flight = saw_field = False
        field_sample = None
        saw_animated_field = False

        def resolved():
            global saw_flight, saw_field, field_sample, saw_animated_field
            text = title()
            assert ' | Error' not in text, text
            if ' | Fielding |' in text and not saw_animated_field:
                field_view = capture(hwnd).crop((0,80,480,320)).convert('RGB')
                if field_sample is None:
                    assert sum(count for count,color in field_view.getcolors(480*320)
                               if color != (0,0,0)) > 480*100, 'Field artwork missing'
                    field_sample = field_view
                else:
                    saw_animated_field = bool(ImageChops.difference(field_sample,field_view).getbbox())
            saw_flight |= ' | Ball in play |' in text
            saw_field |= ' | Fielding |' in text or 'runners advancing' in text
            return text.endswith(' | Ready') or ' | Ready |' in text or ' | Complete' in text

        for action in range(600):
            text = title()
            innings.add(int(text.split(' | Inning ')[1].split(' |')[0]))
            if ' | Final - ' in text:
                assert set(range(1, 10)) <= innings and saw_flight and saw_field and saw_animated_field
                print(f'Full game completed with mouse input in {action} actions. {text}')
                click()
                assert 'Inning 1 | Score 0-0 | Slot 1 | Pitch 0 | Ready' in title()
                break
            click()
            if 'In flight' in title() and action % 3:
                time.sleep(0.304)
                click()
            wait_for(resolved, 'next pitch or completed play')
        else:
            raise AssertionError(f'Game never finished. {title()}')
    finally:
        if viewer.poll() is None:
            viewer.kill()
            viewer.wait()
    sys.exit(0)


viewer = subprocess.Popen([sys.argv[1], '--fixed-seed'], startupinfo=startup)
try:
    hwnd = wait_for(window, 'mouse test window')
    assert ui.SetWindowPos(hwnd, None, -16300, -16300, 0, 0, 0x55)
    original = capture(hwnd)
    click(445, 60)
    assert capture(hwnd).crop((0, 26, 300, 44)).tobytes() != original.crop((0, 26, 300, 44)).tobytes()
    click(331, 60)
    click(389, 60)
    assert capture(hwnd).crop((112, 270, 162, 280)).tobytes() != original.crop((112, 270, 162, 280)).tobytes()
    click(389, 60)
    click(415, 22)
    wait_for(lambda: 'Pitch 0 | Ready' in title(), 'click Bat')
    def target():
        return capture(hwnd).crop((12, 27, 275, 44)).tobytes()
    center = target()
    # The two black bars are outside the game even during a resize.
    assert ui.SetWindowPos(hwnd, None, 0, 0, 900, 380, 0x16)
    click(5, 150)
    assert 'Pitch 0 | Ready' in title()
    assert target() == center
    mouse(0x201, buttons=1)
    ui.SendMessageW(hwnd, 0x1f, 0, 0)  # WM_CANCELMODE
    mouse(0x202)
    assert 'Pitch 0 | Ready' in title()
    mouse(0x201, 331, 60, 1)
    mouse(0x202, 200, 180)
    assert target() == center and 'Pitch 0 | Ready' in title()
    click(445, 60)
    right = target()
    assert right != center
    click(389, 60)
    assert target() == center
    for keycode, expected in ((ord('D'), right), (ord('A'), center), (0x27, right), (0x24, center)):
        ui.SendMessageW(hwnd, 0x100, keycode, 0)
        assert target() == expected
    wheel(60)
    assert target() == center
    wheel(60)
    assert target() == right
    wheel(-120)
    assert target() == center
    for _ in range(6):
        click(445, 60)
    click()
    wait_for(lambda: 'Pitch 1 | Ball | Balls 1, Strikes 0, Outs 0 | Ready' in title(), 'take with mouse')
    click(389, 60)
    click()
    time.sleep(0.305)
    mouse(0x201, buttons=1)
    wait_for(lambda: 'Safe at first | Balls 1, Strikes 0, Outs 0 | Complete' in title(), 'mouse swing')
    mouse(0x202)
    assert 'Complete' in title() and 'On first: Ara' in title()
    click()
    wait_for(lambda: 'Slot 2: Medica | On first: Ara' in title(), 'mouse advance')
    click()
    wait_for(lambda: 'Called strike | Balls 0, Strikes 1, Outs 0 | Ready | On first: Ara' in title(),
             'mouse take after a hit')
    print('PASS: Mouse-only play, drag cancellation, borders, wheel steps and keyboard aiming matched.')
finally:
    if viewer.poll() is None:
        viewer.kill()
        viewer.wait()

# Use a double for the unresolved-contact artwork checks. Singles now enter fielding.
viewer = subprocess.Popen([sys.argv[1], '--at-bat', '--seed', '854'], startupinfo=startup)
try:
    hwnd = wait_for(window, 'viewer window')
    key(ord('T'))
    wait_for(lambda: title() == 'BS2 Pitch Motion', 'default curve viewer')
    # Give DWM an off-screen client surface while keeping the user's focus.
    assert ui.SetWindowPos(hwnd, None, -16300, -16300, 0, 0, 0x55)
    check_art(1)
    with Image.open(Path(sys.argv[1]).resolve().parent / 'batting-view-2.bmp') as field:
        # This strip of the left batter's box changes with handedness and stays clear of the ball.
        strip = (112, 270, 162, 280)
        expected_strip = field.crop(strip).tobytes()
    key(0x26)
    wait_for(lambda: capture(hwnd).crop(strip).tobytes() == expected_strip, 'second batting view')
    check_art(2)
    key(ord('T'))
    wait_for(lambda: 'Pitch 0' in title(), 'left-handed plate appearance')
    check_art(2, preview=True)
    swing_contact(2)
    key(ord('T'))
    wait_for(lambda: title() == 'BS2 Pitch Motion', 'return from left-handed appearance')
    key(0x26)
    key(ord('T'))
    wait_for(lambda: 'Pitch 0' in title(), 'fresh plate appearance')
    check_art(1, preview=True)
    pitch(1, 'Called strike', 'Balls 0, Strikes 1, Outs 0')
    pitch(2, 'Called strike', 'Balls 0, Strikes 2, Outs 0')
    pitch(3, 'Called strikeout', 'Balls 0, Strikes 2, Outs 1', True)
    key(0x20)
    wait_for(lambda: 'Outs 1 | Ready | Slot 2: Medica' in title(), 'next batter after opening strikeout')
    pitch(1, 'Called strike', 'Balls 0, Strikes 1, Outs 1')
    # Return to the original matchup for the four-ball comparison.
    key(ord('T'))
    key(0x26)
    key(ord('T'))
    wait_for(lambda: 'Outs 0 | Ready' in title(), 'restart practice for the walk')
    for _ in range(6):
        key(0x27)
    for i in range(1, 5):
        pitch(i, 'Ball' if i < 4 else 'Walk', f'Balls {i}, Strikes 0, Outs 0', i == 4,
              ' | On first: Ara' if i == 4 else '')
    key(0x20)
    wait_for(lambda: 'Pitch 0 | Ready | Balls 0, Strikes 0, Outs 0 | Ready | Slot 2: Medica | On first: Ara' in title(),
             'fresh count with Ara on first after a walk')
    # Return to Ara for the original swing and artwork comparisons.
    key(ord('T'))
    key(0x26)
    key(ord('T'))
    wait_for(lambda: 'Pitch 0 | Ready' in title() and 'On first' not in title(), 'empty bases for swing test')
    swing_contact(1)
    for _ in range(6):
        key(0x27)
    pitch(1, 'Ball', 'Balls 1, Strikes 0, Outs 0')
    key(0x20)
    key(ord('X'))
    wait_for(lambda: 'Pitch 2 | Swinging strike | Balls 1, Strikes 1, Outs 0 | Ready' in title(), 'miss at 1-0')
    for _ in range(6):
        ui.SendMessageW(hwnd, 0x100, 0x25, 0)
    swing_contact(1, 'Balls 1, Strikes 1, Outs 0')
    for _ in range(6):
        key(0x27)
    for i in range(1, 4):
        key(0x20)
        key(ord('X'))
        key(ord('X'))
        expected = (f'Pitch {i} | Swinging strike | Balls 0, Strikes {i}, Outs 0 | Ready'
                    if i < 3 else 'Pitch 3 | Swinging strikeout | Balls 0, Strikes 2, Outs 1 | Complete')
        wait_for(lambda: expected in title(), expected)
    key(ord('T'))
    wait_for(lambda: title() == 'BS2 Pitch Motion', 'return to curve viewer')
    key(0x1b)
    assert viewer.wait(timeout=5) == 0
    # Exercise the same command-line entry point as Play-At-Bat.cmd.
    viewer = subprocess.Popen([sys.argv[1], '--at-bat'], startupinfo=startup)
    hwnd = wait_for(window, 'direct at-bat window')
    wait_for(lambda: 'Pitch 0 | Ready | Balls 0, Strikes 0, Outs 0' in title(), 'direct at-bat startup')
    key(0x1b)
    assert viewer.wait(timeout=5) == 0
    # Seed 25 selects this fly ball for an immediate swing on the first pitch.
    viewer = subprocess.Popen([sys.argv[1], '--at-bat', '--seed', '25'], startupinfo=startup)
    hwnd = wait_for(window, 'fielding test window')
    assert ui.SetWindowPos(hwnd, None, -16300, -16300, 0, 0, 0x55)
    ui.SendMessageW(hwnd, 0x100, 0x20, 0)
    ui.SendMessageW(hwnd, 0x100, ord('X'), 0)
    wait_for(lambda: '| Fielding |' in title(), 'defensive minimap')
    region = (121, 115, 359, 302)
    first = capture(hwnd).crop(region)
    assert len(first.getcolors(1000) or []) >= 5, 'missing fielders or field lines'
    wait_for(lambda: ImageChops.difference(first, capture(hwnd).crop(region)).getbbox(), 'fielder movement')
    wait_for(lambda: 'Fly out | Balls 0, Strikes 0, Outs 1 | Complete | Third baseman' in title(), 'fly out')
    key(0x20)
    wait_for(lambda: 'Pitch 0 | Ready | Balls 0, Strikes 0, Outs 1 | Ready | Slot 2: Medica' in title(),
             'second batter with one out')
    check_art(2, preview=True)
    pitch(1, 'Called strike', 'Balls 0, Strikes 1, Outs 1')
    pitch(2, 'Called strike', 'Balls 0, Strikes 2, Outs 1')
    pitch(3, 'Called strikeout', 'Balls 0, Strikes 2, Outs 2', True)
    key(0x20)
    wait_for(lambda: 'Outs 2 | Ready | Slot 3: Ara' in title(), 'third batter with two outs')
    pitch(1, 'Called strike', 'Balls 0, Strikes 1, Outs 2')
    pitch(2, 'Called strike', 'Balls 0, Strikes 2, Outs 2')
    key(0x20)
    wait_for(lambda: 'Outs 3 | Complete | Side retired' in title(), 'end of the half')
    key(0x20)
    wait_for(lambda: 'Pitch 0 | Ready | Balls 0, Strikes 0, Outs 0' in title(), 'restart after three outs')
    key(0x1b)
    assert viewer.wait(timeout=5) == 0
    print('PASS: A fly out displayed the moving defensive minimap and carried one out into the next batter\'s pitch.')
    viewer = subprocess.Popen([sys.argv[1], '--at-bat', '--seed', '46'], startupinfo=startup)
    hwnd = wait_for(window, 'ground-ball test window')
    assert ui.SetWindowPos(hwnd, None, -16300, -16300, 0, 0, 0x55)
    ui.SendMessageW(hwnd, 0x100, 0x20, 0)
    ui.SendMessageW(hwnd, 0x100, ord('X'), 0)
    wait_for(lambda: '| Fielding |' in title(), 'ground ball on the defensive minimap')
    wait_for(lambda: 'Ground out | Balls 0, Strikes 0, Outs 1 | Complete | Out at first' in title(),
             'ground out after the throw to first')
    key(0x20)
    wait_for(lambda: 'Outs 1 | Ready | Slot 2: Medica' in title(), 'next batter after ground out')
    pitch(1, 'Called strike', 'Balls 0, Strikes 1, Outs 1')
    key(0x1b)
    assert viewer.wait(timeout=5) == 0
    print('PASS: Seed 46 grounder reached first for the out, then Medica took a pitch with one out.')
    # Ara beats the throw on seed 5 even after taking the opening strike.
    viewer = subprocess.Popen([sys.argv[1], '--at-bat', '--seed', '5'], startupinfo=startup)
    hwnd = wait_for(window, 'safe-at-first test window')
    assert ui.SetWindowPos(hwnd, None, -16300, -16300, 0, 0, 0x55)
    pitch(1, 'Called strike', 'Balls 0, Strikes 1, Outs 0')
    ui.SendMessageW(hwnd, 0x100, 0x20, 0)
    ui.SendMessageW(hwnd, 0x100, ord('X'), 0)
    wait_for(lambda: 'Safe at first | Balls 0, Strikes 1, Outs 0 | Complete' in title()
             and 'On first: Ara' in title(), 'Ara beats the throw')
    key(0x20)
    wait_for(lambda: 'Balls 0, Strikes 0, Outs 0 | Ready | Slot 2: Medica | On first: Ara' in title(),
             'new batter and count with Ara on first')
    key(0x20)
    wait_for(lambda: 'Called strike | Balls 0, Strikes 1, Outs 0 | Ready | On first: Ara' in title(),
             'Medica takes a strike with Ara still on first')
    key(0x20)
    wait_for(lambda: 'Called strike | Balls 0, Strikes 2, Outs 0 | Ready | On first: Ara' in title(),
             'two strikes with Ara on first')
    key(0x20)
    wait_for(lambda: 'Called strikeout | Balls 0, Strikes 2, Outs 1 | Complete | On first: Ara' in title(),
             'strikeout leaves the runner on first')
    key(0x1b)
    assert viewer.wait(timeout=5) == 0
    print('PASS: Ara beat the throw, then stayed on first through Medica\'s first called strike.')
    viewer = subprocess.Popen([sys.argv[1], '--at-bat', '--seed', '1184'], startupinfo=startup)
    hwnd = wait_for(window, 'double-play test window')
    assert ui.SetWindowPos(hwnd, None, -16300, -16300, 0, 0, 0x55)
    ui.SendMessageW(hwnd, 0x100, 0x20, 0)
    ui.SendMessageW(hwnd, 0x100, ord('X'), 0)
    wait_for(lambda: 'Safe at first | Balls 0, Strikes 0, Outs 0 | Complete' in title(), 'leadoff single')
    key(0x20)
    wait_for(lambda: 'Slot 2: Medica | On first: Ara' in title(), 'force play set up')
    ui.SendMessageW(hwnd, 0x100, 0x20, 0)
    ui.SendMessageW(hwnd, 0x100, ord('X'), 0)
    wait_for(lambda: 'Force out at second | Balls 0, Strikes 0, Outs 1' in title(), 'throw to second')
    wait_for(lambda: 'Double play | Balls 0, Strikes 0, Outs 2 | Complete' in title(), 'relay to first')
    assert 'On first:' not in title()
    key(0x20)
    wait_for(lambda: 'Outs 2 | Ready | Slot 3: Ara' in title(), 'next batter after double play')
    pitch(1, 'Called strike', 'Balls 0, Strikes 1, Outs 2')
    key(0x1b)
    assert viewer.wait(timeout=5) == 0
    print('PASS: Seed 1184 single and double play carried two outs and empty bases into the next pitch.')
    viewer = subprocess.Popen([sys.argv[1], '--at-bat', '--seed', '1184'], startupinfo=startup)
    hwnd = wait_for(window, 'two-out force test')
    assert ui.SetWindowPos(hwnd, None, -16300, -16300, 0, 0, 0x55)
    for outs in (0, 1):
        pitch(1, 'Called strike', f'Balls 0, Strikes 1, Outs {outs}')
        pitch(2, 'Called strike', f'Balls 0, Strikes 2, Outs {outs}')
        pitch(3, 'Called strikeout', f'Balls 0, Strikes 2, Outs {outs+1}', True)
        key(0x20)
        wait_for(lambda: f'Outs {outs+1} | Ready | Slot' in title(), 'next batter')
    ui.SendMessageW(hwnd, 0x100, 0x20, 0)
    ui.SendMessageW(hwnd, 0x100, ord('X'), 0)
    wait_for(lambda: 'Safe at first | Balls 0, Strikes 0, Outs 2 | Complete' in title(), 'two-out single')
    key(0x20)
    wait_for(lambda: 'Slot 4: Medica | On first: Ara' in title(), 'runner on with two outs')
    ui.SendMessageW(hwnd, 0x100, 0x20, 0)
    ui.SendMessageW(hwnd, 0x100, ord('X'), 0)
    wait_for(lambda: 'Ground out | Balls 0, Strikes 0, Outs 3 | Complete | Out at first | Side retired' in title(),
             'pitcher throws directly to first')
    key(0x20)
    wait_for(lambda: 'Pitch 0 | Ready | Balls 0, Strikes 0, Outs 0' in title(), 'restart after force')
    assert 'On first:' not in title()
    key(0x1b)
    assert viewer.wait(timeout=5) == 0
    print('PASS: The same grounder with two outs went directly to first and retired the side.')
    viewer = subprocess.Popen([sys.argv[1], '--at-bat', '--seed', '1184'], startupinfo=startup)
    hwnd = wait_for(window, 'forced walk test')
    assert ui.SetWindowPos(hwnd, None, -16300, -16300, 0, 0, 0x55)
    ui.SendMessageW(hwnd, 0x100, 0x20, 0)
    ui.SendMessageW(hwnd, 0x100, ord('X'), 0)
    wait_for(lambda: 'Safe at first' in title() and 'Complete' in title(), 'single before walk')
    key(0x20)
    wait_for(lambda: 'Slot 2: Medica | On first: Ara' in title(), 'Medica batting after single')
    for _ in range(6):
        key(0x27)
    for i in range(1, 4):
        pitch(i, 'Ball', f'Balls {i}, Strikes 0, Outs 0', bases=' | On first: Ara')
    key(0x20)
    region = (121, 115, 359, 302)
    wait_for(lambda: 'Pitch 4 | Walk' in title() and capture(hwnd).getpixel((5, 120))[:3] == (0, 0, 0),
             'walk minimap')
    initial = capture(hwnd).crop(region)
    wait_for(lambda: ImageChops.difference(initial, capture(hwnd).crop(region)).getbbox(), 'walk animation')
    occupied = ' | On first: Medica | On second: Ara'
    wait_for(lambda: 'Walk | Balls 4, Strikes 0, Outs 0 | Complete' + occupied in title(), 'both runners safe')
    key(0x20)
    wait_for(lambda: 'Balls 0, Strikes 0, Outs 0 | Ready | Slot 3: Ara' + occupied in title(), 'next batter')
    pitch(1, 'Called strike', 'Balls 0, Strikes 1, Outs 0', bases=occupied)
    key(0x1b)
    assert viewer.wait(timeout=5) == 0
    print('PASS: A single and walk advanced Ara to second and kept Medica on first through the next pitch.')
    viewer = subprocess.Popen([sys.argv[1], '--at-bat'], startupinfo=startup)
    hwnd = wait_for(window, 'bases-loaded walks')
    assert ui.SetWindowPos(hwnd, None, -16300, -16300, 0, 0, 0x55)
    occupied = ''
    runners = []
    for slot, name in enumerate(('Ara', 'Medica', 'Ara', 'Medica', 'Ara'), 1):
        for _ in range(6):
            key(0x27)
        for i in range(1, 4):
            pitch(i, 'Ball', f'Balls {i}, Strikes 0, Outs 0', bases=occupied)
        runners = [name, *runners[:2]]
        occupied = ''.join(f' | On {base}: {player}' for base, player in zip(('first', 'second', 'third'), runners))
        if slot > 3:
            occupied += f' | Score {slot-3}-0'
        pitch(4, 'Walk', 'Balls 4, Strikes 0, Outs 0', True, occupied)
        key(0x20)
        next_name = 'Medica' if name == 'Ara' else 'Ara'
        expected = f'Balls 0, Strikes 0, Outs 0 | Ready | Slot {slot+1}: {next_name}' + occupied
        wait_for(lambda: expected in title(), expected)
    pitch(1, 'Called strike', 'Balls 0, Strikes 1, Outs 0', bases=occupied)
    key(0x1b)
    assert viewer.wait(timeout=5) == 0
    print('PASS: Five walks produced two runs, bases loaded and a called strike for the sixth batter.')
    viewer = subprocess.Popen([sys.argv[1], '--at-bat', '--seed', '7'], startupinfo=startup)
    hwnd = wait_for(window, 'solo home run window')
    assert ui.SetWindowPos(hwnd, None, -16300, -16300, 0, 0, 0x55)
    wait_for(lambda: 'Pitch 0 | Ready' in title(), 'Ara ready')
    ui.SendMessageW(hwnd, 0x100, 0x20, 0)
    time.sleep(0.305)
    ui.SendMessageW(hwnd, 0x100, ord('X'), 0)
    wait_for(lambda: '| Ball in play |' in title(), 'home run flight')
    for bag in ('first', 'second', 'third'):
        wait_for(lambda: f'On {bag}: Ara' in title(), f'Ara rounding {bag}')
        assert 'Score' not in title()
    wait_for(lambda: 'Home run | Balls 0, Strikes 0, Outs 0 | Complete | Solo home run | Next batter ready | Score 1-0'
             in title(), 'solo home run with bases clear')
    key(0x20)
    wait_for(lambda: 'Slot 2: Medica | Score 1-0' in title(), 'next hitter after home run')
    pitch(1, 'Called strike', 'Balls 0, Strikes 1, Outs 0', bases=' | Score 1-0')
    key(0x1b)
    assert viewer.wait(timeout=5) == 0
    print('PASS: Ara rounded the bases and Medica took a strike with a 1-0 lead.')
    viewer = subprocess.Popen([sys.argv[1], '--at-bat', '--seed', '6676'], startupinfo=startup)
    hwnd = wait_for(window, 'two-run home run window')
    assert ui.SetWindowPos(hwnd, None, -16300, -16300, 0, 0, 0x55)
    ui.SendMessageW(hwnd, 0x100, 0x20, 0)
    ui.SendMessageW(hwnd, 0x100, ord('X'), 0)
    wait_for(lambda: 'Safe at first' in title() and 'Complete' in title(), 'single before home run')
    key(0x20)
    wait_for(lambda: 'Slot 2: Medica | On first: Ara' in title(), 'Medica batting with Ara on first')
    ui.SendMessageW(hwnd, 0x100, 0x20, 0)
    time.sleep(0.305)
    ui.SendMessageW(hwnd, 0x100, ord('X'), 0)
    wait_for(lambda: 'On first: Medica | On second: Ara' in title(), 'both runners advancing')
    wait_for(lambda: 'On third: Medica | Score 1-0' in title(), 'Ara scores before Medica')
    wait_for(lambda: 'Outs 0 | Complete | Two-run home run | Next batter ready | Score 2-0' in title(),
             'two-run home run with empty bases')
    key(0x20)
    wait_for(lambda: 'Slot 3: Ara | Score 2-0' in title(), 'third batter after two-run home run')
    pitch(1, 'Called strike', 'Balls 0, Strikes 1, Outs 0', bases=' | Score 2-0')
    key(0x1b)
    assert viewer.wait(timeout=5) == 0
    print('PASS: Medica drove in Ara and scored. Slot three took a strike with a 2-0 lead.')
    for seed, lead, hitter, outs in (('7', 'Ara', 'Medica', 0), ('169', 'Medica', 'Ara', 1)):
        viewer = subprocess.Popen([sys.argv[1], '--at-bat', '--seed', seed], startupinfo=startup)
        hwnd = wait_for(window, 'walk before a two-run home run')
        assert ui.SetWindowPos(hwnd, None, -16300, -16300, 0, 0, 0x55)
        if outs:
            for i in (1, 2):
                pitch(i, 'Called strike', f'Balls 0, Strikes {i}, Outs 0')
            pitch(3, 'Called strikeout', 'Balls 0, Strikes 2, Outs 1', True)
            key(0x20)
            wait_for(lambda: 'Slot 2: Medica' in title(), 'Medica leading off the sequence')
        for _ in range(6):
            key(0x27)
        for i in (1, 2, 3):
            pitch(i, 'Ball', f'Balls {i}, Strikes 0, Outs {outs}')
        pitch(4, 'Walk', f'Balls 4, Strikes 0, Outs {outs}', True, f' | On first: {lead}')
        key(0x20)
        wait_for(lambda: f'Slot {2+outs}: {hitter} | On first: {lead}' in title(), 'runner after ball four')
        ui.SendMessageW(hwnd, 0x100, 0x20, 0)
        time.sleep(0.305)
        ui.SendMessageW(hwnd, 0x100, ord('X'), 0)
        wait_for(lambda: f'On first: {hitter} | On second: {lead}' in title(), 'both runners advancing')
        wait_for(lambda: f'On third: {hitter} | Score 1-0' in title(), 'walked runner scores')
        wait_for(lambda: f'Outs {outs} | Complete | Two-run home run | Next batter ready | Score 2-0' in title(),
                 'home run after walk')
        key(0x20)
        wait_for(lambda: f'Slot {3+outs}: {lead} | Score 2-0' in title(), 'empty bases after both runs')
        pitch(1, 'Called strike', f'Balls 0, Strikes 1, Outs {outs}', bases=' | Score 2-0')
        key(0x1b)
        assert viewer.wait(timeout=5) == 0
        print(f'PASS: {lead} walked and {hitter} homered. Next pitch kept the 2-0 score and {outs} outs.')
    for walks, seed, verdict in ((2, '169', 'Three-run home run'), (3, '7', 'Grand slam')):
        viewer = subprocess.Popen([sys.argv[1], '--at-bat', '--seed', seed], startupinfo=startup)
        hwnd = wait_for(window, verdict)
        assert ui.SetWindowPos(hwnd, None, -16300, -16300, 0, 0, 0x55)
        lineup = ('Ara', 'Medica', 'Ara', 'Medica', 'Ara')
        occupied = ''
        for slot in range(walks):
            for _ in range(6):
                key(0x27)
            for i in (1, 2, 3):
                pitch(i, 'Ball', f'Balls {i}, Strikes 0, Outs 0', bases=occupied)
            occupied = ''.join(f' | On {bag}: {name}' for bag, name in
                               zip(('first', 'second', 'third'), reversed(lineup[:slot+1])))
            pitch(4, 'Walk', 'Balls 4, Strikes 0, Outs 0', True, occupied)
            key(0x20)
            expected = f'Slot {slot+2}: {lineup[slot+1]}' + occupied
            wait_for(lambda: expected in title(), expected)
        ui.SendMessageW(hwnd, 0x100, 0x20, 0)
        time.sleep(0.305)
        ui.SendMessageW(hwnd, 0x100, ord('X'), 0)
        for runs in range(1, walks+2):
            wait_for(lambda: f' | Score {runs}-0' in title(), f'{verdict}, run {runs}')
        score = f' | Score {walks+1}-0'
        expected = f'Outs 0 | Complete | {verdict} | Next batter ready' + score
        wait_for(lambda: expected in title(), expected)
        key(0x20)
        expected = f'Slot {walks+2}: {lineup[walks+1]}' + score
        wait_for(lambda: expected in title(), expected)
        pitch(1, 'Called strike', 'Balls 0, Strikes 1, Outs 0', bases=score)
        key(0x1b)
        assert viewer.wait(timeout=5) == 0
        print(f'PASS: {verdict} after {walks} walks, every run and next pitch verified.')
    # Seed 22 selects a normal foul on the first timed swing of this matchup.
    for seed, result, outs, bases in (('1', 'Safe at first', 0, ' | On first: Ara'),
                                      ('3', 'Ground out', 1, '')):
        viewer = subprocess.Popen([sys.argv[1], '--at-bat', '--seed', seed], startupinfo=startup)
        hwnd = wait_for(window, 'single pattern with live fielding')
        assert ui.SetWindowPos(hwnd, None, -16300, -16300, 0, 0, 0x55)
        ui.SendMessageW(hwnd, 0x100, 0x20, 0)
        time.sleep(0.305)
        ui.SendMessageW(hwnd, 0x100, ord('X'), 0)
        expected = f'{result} | Balls 0, Strikes 0, Outs {outs} | Complete'
        wait_for(lambda: expected in title() and title().endswith(bases), expected)
        key(0x20)
        wait_for(lambda: ('Slot 2: Medica' + bases) in title(), 'Medica after single pattern')
        pitch(1, 'Called strike', f'Balls 0, Strikes 1, Outs {outs}', bases=bases)
        key(0x1b)
        assert viewer.wait(timeout=5) == 0
        print(f'PASS: Single pattern ended in {result} and the next pitch matched.')
    # First shuffled fly after a single, an early infield call, then a scoring tag-up.
    for seed, walks, opening_out in (('718', 0, 0), ('25', 2, 0), ('8954', 3, 1)):
        viewer = subprocess.Popen([sys.argv[1], '--at-bat', '--seed', seed], startupinfo=startup)
        hwnd = wait_for(window, 'occupied fly test')
        assert ui.SetWindowPos(hwnd, None, -16300, -16300, 0, 0, 0x55)
        if opening_out:
            for code in (ord('T'), 0x26, ord('T')):
                ui.SendMessageW(hwnd, 0x100, code, 0)
            wait_for(lambda: 'Pitch 0 | Ready' in title(), 'Medica ready')
        if opening_out or not walks:
            ui.SendMessageW(hwnd, 0x100, 0x20, 0)
            if opening_out:
                time.sleep(0.305)
            ui.SendMessageW(hwnd, 0x100, ord('X'), 0)
            result = 'Fly out' if opening_out else 'Safe at first'
            wait_for(lambda: result in title() and 'Complete' in title(), result)
            key(0x20)
            wait_for(lambda: ('Slot 2: Ara' if opening_out else 'Slot 2: Medica') in title(), 'second batter')
        occupied = ''
        for slot in range(walks):
            for _ in range(6):
                key(0x27)
            for i in (1, 2, 3):
                pitch(i, 'Ball', f'Balls {i}, Strikes 0, Outs {opening_out}', bases=occupied)
            names = ['Ara' if i%2 == 0 else 'Medica' for i in range(slot+1)]
            occupied = ''.join(f' | On {bag}: {name}' for bag, name in
                               zip(('first', 'second', 'third'), reversed(names)))
            pitch(4, 'Walk', f'Balls 4, Strikes 0, Outs {opening_out}', True, occupied)
            key(0x20)
            wait_for(lambda: 'Ready | Slot' in title() and occupied in title(), 'walk before catch')
        ui.SendMessageW(hwnd, 0x100, 0x20, 0)
        if not walks or opening_out:
            time.sleep(0.305)
        ui.SendMessageW(hwnd, 0x100, ord('X'), 0)
        verdict = {0: 'Third baseman', 2: 'Infield fly', 3: 'Sacrifice fly'}[walks]
        remaining = {0: ' | On first: Ara', 2: occupied,
                     3: ' | On first: Ara | On second: Medica | Score 1-0'}[walks]
        expected = f'Outs {opening_out+1} | Complete | {verdict} | Next batter ready' + remaining
        wait_for(lambda: expected in title(), expected)
        key(0x20)
        wait_for(lambda: 'Ready | Slot' in title() and title().endswith(remaining), 'runners after catch')
        pitch(1, 'Called strike', f'Balls 0, Strikes 1, Outs {opening_out+1}', bases=remaining)
        key(0x1b)
        assert viewer.wait(timeout=5) == 0
        print(f'PASS: {verdict} with runners aboard and the next pitch matched.')
    viewer = subprocess.Popen([sys.argv[1], '--at-bat', '--seed', '22'], startupinfo=startup)
    hwnd = wait_for(window, 'foul test window')
    assert ui.SetWindowPos(hwnd, None, -16300, -16300, 0, 0, 0x55)
    for initial_strikes in (0, 2):
        for i in range(initial_strikes):
            pitch(i+1, 'Called strike', f'Balls 0, Strikes {i+1}, Outs 0')
        ui.SendMessageW(hwnd, 0x100, 0x20, 0)
        time.sleep(0.305)
        ui.SendMessageW(hwnd, 0x100, ord('X'), 0)
        strikes = min(2, initial_strikes+1)
        expected = f'Pitch {initial_strikes+1} | Foul ball | Balls 0, Strikes {strikes}, Outs 0 | Ready'
        wait_for(lambda: expected in title(), expected)
        if initial_strikes == 0:
            pitch(2, 'Called strike', 'Balls 0, Strikes 2, Outs 0')
            pitch(3, 'Called strikeout', 'Balls 0, Strikes 2, Outs 1', True)
            key(ord('T'))
            key(ord('T'))
            wait_for(lambda: 'Pitch 0 | Ready' in title(), 'reset after first foul test')
        else:
            pitch(4, 'Called strikeout', 'Balls 0, Strikes 2, Outs 1', True)
    key(0x1b)
    assert viewer.wait(timeout=5) == 0
    print('PASS: Untouched fouls at zero and two strikes kept the batter at the plate through the next pitch.')
finally:
    if viewer.poll() is None:
        viewer.kill()
        viewer.wait()
print('PASS: Both batters made timed contact. The viewer preserved a 1-1 count on contact, handled three misses outside the zone, and opened directly in at-bat mode.')
print('PASS: Both batting views and at-bat artwork rendered. Windows viewer accepted keyboard input, delivered three called strikes and a four-ball walk, reset, returned to curve view and exited.')
