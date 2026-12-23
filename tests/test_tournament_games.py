"""Play complete Tournament games with a mouse driver that follows the game's draw handlers."""
import argparse
import ctypes as C
from functools import partial
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import zipfile

from test_boot import EPOCH_MS, Profile, load_dll, points, resources
from test_display import PIXELS, touches
from test_exhibition import CORNERS, compare, native
from test_modes import SEASON, TOURNAMENT, run_replays
from test_profile import Store
from test_season import main as run_season


# CBBGGameRun::DRAW_HANDLER_GSTATE_* in the supported library.
BOARD, PLAYER, SELECT, AIM, PITCH, RESULT = 0x1773e0, 0x17d7b8, 0x17d75c, 0x17d55c, 0x17d004, 0x17739c
HANDLERS = (BOARD, PLAYER, SELECT, AIM, PITCH, RESULT)


def game(dll, image, files, saved, opening, start, home, boards, result, digest,
         *, swing=23, plan=CORNERS, relief=None, last_inning=False):
    """Drive one game without changing guest memory. Record the taps for independent replay."""
    dll.bs2_test_take_coverage.argtypes = [C.c_void_p, C.c_void_p]
    dll.bs2_test_take_coverage.restype = None
    hits = (C.c_ubyte*(0x1c0000//16))()
    pixels = (C.c_uint16*PIXELS)()
    taps = dict(opening)
    events = touches(taps)
    screens = {}
    previous, half, pitches = None, -1, 0
    last = max(taps)
    entered = 0
    ninth = None
    replaced = False

    def tap(i, xy):
        nonlocal last
        assert last+1<i<result-1
        taps[i] = xy
        events[i], events[i+1] = (23,*xy), (24,*xy)
        last = i

    def snapshot():
        p = Profile()
        assert dll.bs2_program_save(program, p)==0
        return p

    program = dll.bs2_program_open(image, len(image), files, len(files), 0, EPOCH_MS, saved)
    assert program
    try:
        assert dll.bs2_program_start(program, 480, 320)==0
        for frame in range(result):
            if frame in events:
                assert dll.bs2_program_touch(program, *events[frame])==0, frame
            assert dll.bs2_program_render(program, EPOCH_MS+55*frame, pixels, PIXELS)==0, frame
            n = frame+1
            if n<start:
                continue
            dll.bs2_test_take_coverage(program, hits)
            if n==start:
                continue
            draw = next((pc for pc in HANDLERS if hits[pc>>4] & (1<<((pc>>1)&7))), None)
            if draw!=previous:
                entered, previous = n, draw
                if draw==BOARD:
                    half += 1
                    if boards is not None and half:
                        if half==len(boards)+1:
                            assert n==result-24, ('unexpected final scoreboard', n)
                        else:
                            assert n in boards, ('unexpected scoreboard', n, half)
                            screens[n] = hashlib.sha256(pixels).hexdigest()[:16]
                            assert screens[n]==boards[n], (n, screens[n])
                    if half==16:
                        ninth = snapshot()
                    if boards is not None and half%2==0 and half<=16:
                        print(f'Inning {half//2+1} at frame {n}', flush=True)
            age = n-entered
            if n<=last+1:
                continue
            if draw in (BOARD, PLAYER) and age%18==10:
                tap(n, (225,156))
            elif draw==SELECT and half%2!=home and age%29==5:
                if relief is not None and not replaced:
                    tap(n, (373,16))  # Time, then select and confirm a reliever.
                    tap(n+20, (162,relief))
                    tap(n+32, (162,relief))
                    replaced = True
                    continue
                button, aim, delay = plan[pitches%len(plan)]
                tap(n, button)
                tap(n+14, aim)
                tap(n+14+delay, (241,145))
                pitches += 1
            elif draw==AIM and age>30 and age%17==1:
                tap(n, (235,142))
            elif draw==PITCH and half%2==home and age==swing:
                tap(n, (430,263))
        if boards is None:
            if last_inning:
                assert previous==RESULT and age==12 and half>=1
            else:
                assert previous==BOARD and age==6 and half==2
            assert replaced==(relief is not None)
        else:
            assert previous==RESULT and ninth is not None and screens==boards and half==len(boards)+1
        screens[result] = hashlib.sha256(pixels).hexdigest()[:16]
        if boards is not None:
            assert screens[result]==digest, (result, screens[result])
        return snapshot(), ninth, taps, screens
    finally:
        dll.bs2_program_close(program)


# First frame of each new half-inning after the opening scoreboard.
GBC_BOARDS = {
    1158:'54ed65fe058c8ffe', 2713:'70de949ca1ac75b3', 3407:'c9748d2a97c781ae',
    4529:'b3db28d3dab3d1c2', 5155:'5671b90b99108326', 8467:'9a04fc5406f6a054',
    9117:'5c57b7cc28a36718', 11070:'acbf76bfa5b65c03', 11771:'fde89e10c2872303',
    13139:'29aa8d18a181637f', 13843:'acf702135b6ae99e', 18412:'7f0703995d381aeb',
    19012:'2e0cd931d91e27ff', 21542:'417a0d9d1c25a216', 22046:'f5462730e026e87e',
    24898:'c912bacbc4f8a64e',
}

IL_BOARDS = {
    2596:'48047c2b696d4932', 3169:'47c264f4572d3123', 4593:'6cc0d7fd8d845cb5',
    5224:'414f1e704471c98e', 7341:'bb154c15525ce816', 8152:'182ddcc1923b8e2a',
    11055:'81bb20a885efe2bd', 11746:'7cc69bf07459f52f', 13250:'f03e69fa52ba30f6',
    13850:'a64e6fc38580751b', 21565:'0df1dc4e36192539', 22288:'323d307f55aa00b7',
    24029:'efc8f09e85e87e84', 24728:'5137a2d7c6d9d85f', 28692:'c220e717ceefef45',
    29271:'b6574a5d0b1c65ac', 34747:'ae47b05aa8efbe2f',
}


def full_game(dll, image, files, saved, international):
    if international:
        opening = {150:(240,110),292:(240,290),321:(458,301),350:(458,301)}
        return game(dll, image, files, saved, opening, 430, True, IL_BOARDS,
                    35473, '6231b720797c0fcd')
    opening = {i:xy for i,xy in TOURNAMENT.items() if i<452}
    return game(dll, image, files, saved, opening, 452, False, GBC_BOARDS,
                25630, '1b4bee77a62f21db')


def check_saves(apk, image, play, *, international, team, ninth, finished):
    # Reopen two independent checkpoints. The mid-game visit must not replace
    # the completed bracket we use to confirm elimination.
    if international:
        balance = 4717
        stadium, scoreboard = '8f50cf4fd4aed420', '691e542a3cb066b4'
        menu, bracket, notice = 'adce9679a3d20b20', 'a81495a7c713b759', '235db997a6061145'
        new_game = 'ef6e2721d276ecaf'
    else:
        balance = 3000
        stadium, scoreboard = 'b7022c75c17f2c8d', '13836d2f35845c8f'
        menu, bracket, notice = '39f831b258cb9305', 'f34cc95de671290d', '73b4ec95364aaf9a'
        new_game = 'b62ceb9c4e47733a'
    points(apk, image, team, balance)
    points(apk, image, finished, balance+104)
    reopen = {150:(240,110)}
    resumed, _ = play('Return in the top of the ninth', 287, reopen, scoreboard,
                      ninth, 't', {208:stadium})
    cleared, _ = play('Confirm elimination after restart', 385,
                      {**reopen,315:(459,300),344:(240,218)}, menu, finished,
                      observe={149:menu,315:bracket,344:notice}, removed=(b'game_t.sav',))
    restarted, _ = play('New competition, no duplicate award', 222, reopen, new_game,
                        cleared, observe={149:menu})
    for profile in (cleared, restarted):
        assert b'game_t.sav' not in profile.contents()
        points(apk, image, profile, balance+104)
    for profile in (ninth, resumed, finished, cleared, restarted):
        assert profile.contents()[b'game_s.sav']==team.contents()[b'game_s.sav']


def main(apk_path, directory, international, arm):
    library = directory/'game-tests.dll'
    dll = load_dll(library)
    image = (directory/'program-data.bin').read_bytes()
    with zipfile.ZipFile(apk_path) as apk:
        files = resources(apk)
    store = Store(directory)
    label = 'International League' if international else 'GBC'
    if international:
        # Earn All Stars by winning Season and entering the Tournament bracket.
        _, team = run_season(apk_path, directory, False)
    else:
        # Carry a grant across Season and Tournament and check it survives elimination.
        funded = native(dll, image, files, Profile(), 202,
                        {150:(426,7),176:(149,134)}, {202:'b6ab8631a3c3d5fc'})
        team = native(dll, image, files, funded, 444,
                      {i:xy for i,xy in SEASON.items() if i<444}, {444:'819f609a8fadd245'})
    with TemporaryDirectory(dir=directory) as private:
        team = store.round_trip(Path(private)/'team', team)
        finished, ninth, taps, screens = full_game(dll, image, files, team, international)
    frames = max(screens)
    print(f'{label} reached results on Windows in {frames} frames and {len(taps)} taps.', flush=True)
    verify = partial(check_saves, international=international, team=team, ninth=ninth, finished=finished)
    _, visits = run_replays(apk_path, library, directory, verify)
    print(f"{len(visits)} return visits matched ARM across {sum(v['frames'] for v in visits)} frames.")
    if arm:
        compare(apk_path, directory, (label, frames, screens, taps), bytes(team), finished.contents())


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('apk', type=Path)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--international', action='store_true',
                        help='Win Season and play the International League opener instead of GBC.')
    parser.add_argument('--arm', action='store_true',
                        help='Also compare the entire game with ARM using the captured inputs.')
    args = parser.parse_args()
    main(args.apk.resolve(), args.directory.resolve(), args.international, args.arm)
