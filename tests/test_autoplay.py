"""Check Exhibition Auto Play, extra innings and the return to manual play."""
import argparse
from functools import partial
from pathlib import Path

from test_boot import Profile, load_dll, points, resources
from test_display import TAPS
from test_exhibition import native, postgame, resume
from test_modes import run_replays


MENU = '762042fb767331fe'  # Exhibition highlighted, 2,900 points
PROMPT = 'b73a97b932942440'  # Confirm the 100-point fee


def start(delay=0):
    # Shift the opening taps together to get different games at the same clock.
    taps = {i:xy for i,xy in TAPS.items() if i<=462}
    taps.update({485:(451,14), 514:(392,54), 543:(156,216)})
    return {i+delay:xy for i,xy in taps.items()}


def results(info):
    # Inspect the breakdown, dismiss it and return to the mode carousel.
    return {info:(238,306), info+29:(240,250), info+58:(227,168)}


def finish_tenth():
    # Continue with one out. Bat until the half changes, then throw eight pitches.
    advance = [299,526,753,767,1040,1485]
    pitches = [774,851,920,1047,1076,1145,1222,1299]
    swings = [339,403,467,566,636,700]
    return {**resume([], [], pitches), **{i:(225,156) for i in advance},
            **{i:(430,263) for i in swings}, **results(1499)}


def check(apk, image, play, *, library):
    poor, _ = play('Declined for insufficient points, resume batting', 630,
                   {**start(),572:(241,216),601:(451,16)}, 'ddd336b829c71c1c', file='nr',
                   observe={514:'63ec9e28c4e948bd',543:PROMPT,572:'e2c71b4033240df6'})
    points(apk, image, poor, 0)

    # Only the two taps on the offline shop use the Windows host alone.
    # Start each independent match from a disk round trip of the same grant.
    funded = native(load_dll(library), image, resources(apk), Profile(), 202,
                    {150:(426,7),176:(149,134)}, {202:'b6ab8631a3c3d5fc'})
    points(apk, image, funded, 3000)
    for label, delay, board, screens in (
        ('Nine innings, Dragons win 6-5', 0, 767,
         {583:'4f2626a9fe51d622',656:'cabd8cd97581839c',767:'629db0a82f275c61',
          796:'c54795507afef9ed',825:'1be6abbdd832f1e7'}),
        ('Eleven innings, Dragons win 4-3', 3, 742,
         {658:'6cdb79d6326b62e9',663:'ab06da97cf824823',675:'711c6d7cbb2afa96',
          742:'45c9a073c4e4f5e8',771:'13e0a6e47210d227',800:'bdd6b8df32f318e5'}),
        ('Twelve innings, Seamews win 7-6', 28, 767,
         {694:'88c7a1f649a6df7f',700:'5e53f2f159b34259',705:'13e68f0ac0fb7564',
          718:'4a5ef3bbad3b9b08',767:'67dfba119775669d',796:'f36dc981a70e6d37',
          825:'277729f5dc763f60'}),
    ):
        taps = {**start(delay),583+delay:(318,104),board:(231,148),**results(board+29)}
        done, _ = play(label, board+139, taps, MENU, funded, 'nr', {543+delay:PROMPT,**screens})
        points(apk, image, done, 2900)

    # Stop during the tenth, then quit and continue on a fresh instance.
    stopped, saves = play('Stop Auto Play at 1-1 in the tenth', 743,
                          {**start(5),588:(318,104),666:(239,313),714:(158,216)},
                          '414e59f86548d83e', funded, 'nr',
                          {548:PROMPT,660:'1ec960dd26f321f4',666:'720a3660db9c2177',
                           714:'7acf5dde1ac57123'})
    assert saves[714].contents()[b'game_nr.sav']!=stopped.contents()[b'game_nr.sav']
    points(apk, image, stopped, 2900)
    done, _ = play('Resume the tenth and finish manually, Seamews win 2-1', 1609,
                   finish_tenth(), MENU, stopped, 'nr',
                   {145:MENU,288:'0dcbb7adf1cbb8c0',743:'748ab9e282edf425',
                    774:'3a74a39d73843654',1485:'e5fe0e18b53fe9a2',
                    1499:'c27168c603431552',1528:'d9f177c06bd3f726'})
    _, frames, _, taps = postgame()
    # The menu can skip reading the finished match. Its file must remain intact.
    reopened, _ = play('Continue returns to team selection', frames, taps, 'add51a1bd09aa508',
                       done, observe={145:MENU,202:'de6e7ea5d582cf11'})
    assert reopened.contents()[b'game_nr.sav']==done.contents()[b'game_nr.sav']
    points(apk, image, reopened, 2900)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('apk', type=Path)
    parser.add_argument('directory', type=Path)
    args = parser.parse_args()
    root = args.directory.resolve()
    library = root/'game-tests.dll'
    _, visits = run_replays(args.apk.resolve(), library, root, partial(check, library=library))
    print(f"{len(visits)} visits matched across {sum(v['frames'] for v in visits)} frames "
          f"and {sum(v['taps'] for v in visits)} taps.")
