"""Play Exhibition through the original menus and resume from on-disk profiles."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import ctypes as C
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import zipfile

from test_boot import EPOCH_MS, Profile, load_dll, resources
from test_display import PIXELS, exhibition, touches, verify_replay
from test_profile import Store


# Pitch button, aim point, then frames until the meter tap.
MIXED = [
    ((334,285),(180,140),8), ((376,231),(270,180),9), ((376,105),(202,132),7),
    ((335,285),(266,140),10), ((385,170),(205,211),6), ((377,231),(190,184),11),
]
CORNERS = [
    ((376,105),(177,134),9), ((334,285),(293,192),9), ((376,231),(173,201),9),
    ((385,170),(299,135),9), ((334,285),(175,190),9), ((376,105),(286,202),9),
]


def resume(swings, advance, pitches, plan=CORNERS, extra=()):
    taps = {150:(239,110), 180:(240,152)}  # Exhibition, Continue
    for start, count in swings:
        for i in range(count):
            taps[start+16*i] = (430,262)
    for i in advance:
        taps[i] = (226,153)
    for index, i in enumerate(pitches):
        button, aim, delay = plan[index % len(plan)]
        taps[i], taps[i+14], taps[i+14+delay] = button, aim, (241,145)
    for i, x, y in extra:
        taps[i] = (x,y)
    assert len(taps)==2+sum(n for _, n in swings)+len(advance)+3*len(pitches)+len(extra)
    return taps


def sessions():
    # Each tuple holds the label, frame count, screen checks and touch inputs.
    # Start without a save. The same profile must carry every later session.
    frames, taps = exhibition()
    yield 'Opening inning', frames, {frames:'adbe04da2787b465'}, taps
    yield 'Second through top of third', 4500, {290:'9704b5c5430005c0', 4500:'3f403bba48006d58'}, resume(
        [(290,43),(3738,29)],
        [1248,1296,1632,2160,2400,2736,3072,3408,4464],
        [1298, 1362, 1634, 1704, 1768, 1834, 1906, 2162, 2402, 2472, 2738, 2804, 3074, 3138,
         3410, 3480, 3544, 3610], MIXED)
    yield 'Bottom of third through top of fourth', 2560, {290:'6e7c9340a3401cc2', 2560:'b2fbc4039b41f8cb'}, resume(
        [(1806,45)],
        [396,540,648,684,1116,1152,1296,1332,1548,1656,1764],
        [398, 462, 550, 686, 750, 816, 888, 952, 1038, 1154, 1218, 1334, 1406, 1470, 1556, 1658], MIXED)
    yield 'Bottom of fourth', 3123, {290:'3ecd854ffeeb8f75', 3123:'cef4def6897130f3'}, resume(
        [],
        [396, 612, 648, 1008, 1044, 1224, 1476, 1512, 1620, 1980, 2016, 2052, 2340, 2376, 2484,
         2592, 2628, 2664, 2700, 3060],
        [398, 468, 532, 650, 716, 780, 850, 920, 1046, 1118, 1234, 1300, 1372, 1514, 1622, 1694,
         1762, 1828, 1900, 2054, 2120, 2192, 2260, 2378, 2486, 2702, 2768, 2840, 2908, 2974])
    yield 'Inning 5', 5873, {290:'37ccb9ef754ee5a8', 5873:'fe019d78c23dc42b'}, resume(
        [(290,43)],
        [1080, 1116, 1404, 1584, 1620, 1836, 1872, 2160, 2196, 2232, 2376, 2412, 2448, 2484,
         2520, 2880, 2916, 3096, 3132, 3276, 3312, 3348, 3384, 3420, 3456, 3888, 3924, 4032,
         4068, 4104, 4140, 4176, 4536, 4572, 4932, 4968, 5076, 5256, 5292, 5328, 5436, 5472,
         5832],
        [1118, 1190, 1256, 1328, 1416, 1482, 1622, 1694, 1760, 1874, 1942, 2008, 2080, 2234,
         2300, 2522, 2590, 2658, 2730, 2802, 2918, 2992, 3134, 3200, 3458, 3530, 3598, 3672,
         3740, 3808, 3926, 4178, 4246, 4320, 4388, 4456, 4574, 4646, 4714, 4788, 4856, 4970,
         5078, 5150, 5330, 5474, 5542, 5610, 5682, 5754])
    yield 'Inning 6', 4415, {290:'f547b9cac9f4666b', 4415:'7d5016100f38f84f'}, resume(
        [(290,43)],
        [1584, 1620, 1800, 1836, 2196, 2232, 2340, 2376, 2556, 2592, 2880, 2916, 3204, 3240,
         3564, 3672, 3708, 3996, 4032, 4068, 4356],
        [1142, 1214, 1280, 1354, 1422, 1490, 1622, 1714, 1838, 1912, 1980, 2048, 2120, 2234,
         2378, 2450, 2594, 2660, 2732, 2804, 2918, 2992, 3060, 3128, 3242, 3314, 3382, 3456,
         3566, 3710, 3782, 3854, 3922, 4070, 4138, 4206, 4278],
        extra=[(1052, 376, 16), (1083, 152, 200)])
    yield 'Inning 7', 6955, {290:'7270852971c2b7eb', 6955:'ef7c0a490e49023c'}, resume(
        [(290,36)],
        [1332, 1368, 1512, 1548, 1656, 1692, 1836, 1944, 1980, 2016, 2160, 2196, 2556, 2592,
         2628, 2880, 3060, 3096, 3384, 3420, 3456, 3636, 3672, 4032, 4068, 4284, 4320, 4644,
         4896, 4932, 5400, 5436, 5544, 5580, 5688, 5724, 5904, 6300, 6336, 6480, 6516, 6624,
         6912],
        [1032, 1104, 1170, 1244, 1370, 1438, 1550, 1694, 1762, 1854, 2018, 2086, 2198, 2270,
         2338, 2412, 2480, 2630, 2702, 2774, 2882, 2956, 3098, 3166, 3238, 3310, 3458, 3532,
         3674, 3742, 3814, 3886, 3954, 4070, 4138, 4206, 4322, 4394, 4462, 4536, 4654, 4722,
         4794, 4934, 5022, 5096, 5164, 5252, 5324, 5438, 5582, 5726, 5796, 5906, 5978, 6050,
         6118, 6192, 6338, 6406, 6518, 6626, 6694, 6768, 6836],
        extra=[(942, 376, 16), (973, 152, 157)])
    yield 'Inning 8', 3431, {290:'600389980d0d334f', 3431:'3afc2cfd18356cca'}, resume(
        [(290,35)],
        [1332, 1440, 1476, 1836, 1872, 2016, 2052, 2088, 2412, 2448, 2484, 2592, 2628, 2916,
         2952, 3096, 3132, 3384],
        [1012, 1084, 1150, 1224, 1342, 1478, 1550, 1622, 1688, 1762, 1874, 1942, 2090, 2162,
         2230, 2304, 2486, 2630, 2702, 2774, 2840, 2954, 3022, 3134, 3206, 3278],
        extra=[(922, 376, 16), (953, 152, 261)])

    # The two-run homer, third out, final score, reward breakdown and menu.
    yield 'Ninth inning and results', 2102, {
        290:'2e7074586fbd542c', 990:'00e55598c1237c65', 1730:'977d209ede24c33e',
        1950:'8fe1a88b91ba2e4d', 1990:'2fe99744f718ded2', 2025:'25b947f9068f7016',
        2102:'6c883e5abc73a7fd',
    }, resume([(290,52),(1160,32)], [], [],
              extra=[(1950,231,148),(1990,238,306),(2025,240,250),(2056,227,168)])


def postgame():
    # All three screens show the 45 earned points. Continue now opens team
    # selection and leaves the completed Exhibition file alone.
    return 'Restart after results', 290, {
        145:'6caf0db85f976d82', 202:'34c0e78eb7f7eb42', 290:'8426fdab15175700',
    }, {150:(239,110),205:(240,152)}


def native(dll, image, files, saved, frames, taps, screens, snapshots=None):
    inputs = touches(taps)
    pixels = (C.c_uint16*PIXELS)()
    program = dll.bs2_program_open(image, len(image), files, len(files), 0, EPOCH_MS, saved)
    assert program and max(inputs)<frames and frames in screens
    try:
        assert dll.bs2_program_start(program, 480, 320)==0
        for i in range(frames):
            if i in inputs:
                assert dll.bs2_program_touch(program, *inputs[i])==0, i
            assert dll.bs2_program_render(program, EPOCH_MS+i*55, pixels, PIXELS)==0, i
            if i+1 in screens:
                digest = hashlib.sha256(pixels).hexdigest()
                assert digest.startswith(screens[i+1]), (i+1, digest)
            if snapshots is not None and i+1 in snapshots:
                snapshot = Profile()
                assert dll.bs2_program_save(program, snapshot)==0
                snapshots[i+1] = snapshot
        result = Profile()
        assert dll.bs2_program_save(program, result)==0
        return result
    finally:
        dll.bs2_program_close(program)


def compare(apk, directory, session, initial, expected):
    # Each worker independently replays one whole app session. Its initial
    # profile is the preceding session's exact output, including all other modes.
    label, frames, screens, taps = session
    saved = Profile.from_buffer_copy(initial)
    dll = load_dll(directory/'game-tests.dll')
    image = (directory/'program-data.bin').read_bytes()
    with zipfile.ZipFile(apk) as archive:
        files = resources(archive)
        program = dll.bs2_program_open(image, len(image), files, len(files), 0, EPOCH_MS, saved)
        assert program
        try:
            result, pixels, _, events, sounds = verify_replay(
                archive, dll, image, program, frames, taps, saved.contents())
        finally:
            dll.bs2_program_close(program)
    assert result.contents()==expected, label
    assert hashlib.sha256(pixels).hexdigest().startswith(screens[frames]), label
    print(f'{label} matched ARM across {frames} frames, {len(events)} transfers, {sounds} sounds',
          flush=True)


def main(apk, directory, arm):
    dll = load_dll(directory/'game-tests.dll')
    image = (directory/'program-data.bin').read_bytes()
    with zipfile.ZipFile(apk) as archive:
        files = resources(archive)
    store = Store(directory)
    total = 0
    pending = []
    with TemporaryDirectory(dir=directory) as private, ProcessPoolExecutor(max_workers=4) as pool:
        saved = Profile()
        restart = postgame()
        for session in (*sessions(), restart):
            label, frames, screens, taps = session
            before = saved.contents()
            result = native(dll, image, files, saved, frames, taps, screens)
            restored = store.round_trip(Path(private)/'profile', result)
            after = restored.contents()
            assert after[b'game_nr.sav'], label
            if session is restart:
                assert before[b'game_nr.sav']==after[b'game_nr.sav'], label
            else:
                assert before.get(b'game_nr.sav')!=after[b'game_nr.sav'], label
            if arm:
                pending.append(pool.submit(compare, apk, directory, session, bytes(saved), after))
            saved = restored
            total += frames
            print(f'{label} passed on Windows ({frames} frames, {len(taps)} taps)', flush=True)
            for task in pending:
                if task.done():
                    task.result()
        for task in pending:
            task.result()
    print(f'Exhibition passed across {total} frames.')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('apk', type=Path)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--arm', action='store_true', help='Also compare every frame with the ARM library.')
    args = parser.parse_args()
    main(args.apk.resolve(), args.directory.resolve(), args.arm)
