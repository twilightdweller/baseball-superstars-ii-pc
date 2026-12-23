"""Win GBC through normal game controls, reloading at each inning break."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from test_boot import Profile, load_dll, points, resources
from test_exhibition import CORNERS, MIXED, native
from test_league_year import profile_digest
from test_modes import SEASON, TOURNAMENT, run_replays
from test_profile import Store
from test_tournament_games import game


# Pitch selection, aim and delay until release, in frames.
PLANS = {
    0:CORNERS, 1:MIXED, 2:[((334,285),(183,134),8)], 5:[((335,285),(255,210),10)],
    6:[((335,285),(180,216),10)],
}


def inning(dll, image, files, saved, stage, number, offset, swing, plan, relief, frames):
    if stage==0 and number==1:
        opening = {i:xy for i,xy in TOURNAMENT.items() if i<452}
        start = 452
    else:
        opening = {150+offset:(240,110)}
        start = 240+offset
    result, _, taps, screens = game(
        dll, image, files, saved, opening, start, stage==2, None, frames, None,
        swing=swing, plan=PLANS[plan], relief=relief or None, last_inning=number==9)
    return result, taps, screens[frames]


# Each row gives the resume delay, swing timing, pitch plan, relief row
# (zero keeps the current pitcher), frame count, final screen and profile.
# Game 2 continues into the tenth during the last visit.
SERIES = (
    (  # Dragons 7-3 Lions
        ( 0, 25, 2,   0, 4965, '200205a77b6801c4', 'ddaab2ddd36bac49'),
        ( 0, 25, 2,   0, 3521, '8ca1025edce10e23', '84b40d4384cce66b'),
        ( 0, 25, 1,   0, 2727, '364e6e2210904a92', '26515d6f74e7469d'),
        ( 0, 26, 6,   0, 2205, 'ecb154c025890bd4', '6d80df21fad1e912'),
        ( 0, 25, 1,   0, 2301, 'e12b721129e79958', '7e79cee4705af211'),
        ( 0, 24, 5,   0, 2376, 'e70400c35a455931', '72d7ad84017e402f'),
        ( 0, 26, 2,   0, 1790, 'f79c4bd5bd35502c', '43ed2c118a5a9e79'),
        (16, 25, 1, 217, 2476, 'e878cc72e0abf356', 'f4d979ac3588933c'),
        ( 4, 25, 1, 259, 2350, '8b7d456a3a3f747d', 'd628d981334c41a9'),
    ),
    (  # Dragons 9-8 Superstars
        (11, 25, 5,   0, 2045, 'be5b1322720adf16', 'e505587484bf3592'),
        (16, 25, 1,   0, 3926, '2f1a83e58c4cef86', 'a04e69ccdee29f6c'),
        (11, 25, 5,   0, 1522, '8456fa419b38cb95', 'b014edb463dce462'),
        (32, 25, 0, 217, 3051, 'c08692dfdcad5b19', '7591d232cce87c08'),
        ( 0, 25, 5,   0, 1943, '9c0bbc5feb98ac39', 'd781c5e9af09d434'),
        ( 4, 25, 1,   0, 3482, '9d966b8d5e5dedff', '427beb6b6dbb127a'),
        ( 4, 25, 1, 239, 3190, '5d098a9de470efec', '6911ff320910f3cf'),
        ( 4, 25, 1,   0, 2410, 'c8a1b8243873525b', '9431f367383fec8e'),
        (32, 25, 0, 259, 6074, '1495404bb4031eeb', '06119a955ce94bd4'),
    ),
    (  # Gamevils 8-9 Dragons
        ( 4, 25, 1,   0, 2195, 'c006b7718fc12145', '32080ff8d6652aee'),
        (11, 25, 5,   0, 3962, 'f9638a6b0b634ee2', '231c277069505e04'),
        (32, 25, 0,   0, 2745, '39d538749e799527', '289d742a1d1db65f'),
        ( 4, 25, 1, 217, 3693, 'd82c6ce738078866', '5b26db9adf8cf90c'),
        ( 2, 25, 2,   0, 2362, '6db7ccf5f1b5418a', 'dfb7087957413573'),
        ( 4, 25, 1,   0, 3713, 'a0fca37f47047786', '299e73f6fad9de98'),
        ( 0, 25, 5, 239, 1798, '10fa005e086a9e99', '68b8425495d7ae74'),
        ( 4, 25, 1,   0, 2566, 'fbda5f905a18d795', 'a0925c8e97f649a1'),
        ( 4, 25, 1, 259, 1274, 'b3d771f549c04e58', '098ba95f53b193cb'),
    ),
)


ROUND = ('Quarterfinal', 'Semifinal', 'Final')
BONUS = (500,1000,1500)


def advance(play, apk, image, stage, finished, before, bracket, offer, end):
    """The tournament controller awards the series bonus after reopening."""
    points(apk, image, finished, before)
    taps = {150:(240,110),315:(459,300),344:(240,218)}
    final = stage==2
    if not final:
        taps.update({375:(459,300),405:(459,300),439:(459,300)})
    current, _ = play(ROUND[stage]+' bonus', 390 if final else 500, taps,
                      end, finished, None if final else 't', {315:bracket,344:offer},
                      removed=(b'game_t.sav',) if final else ())
    assert current.contents()[b'game_s.sav']==finished.contents()[b'game_s.sav']
    points(apk, image, current, before+BONUS[stage])
    return current


PRIZES = (
    (3108,'3e73f832d0ce53ff','9aedb2ced9abb472','b445ff6a72d9b8e6'),
    (3743,'2e7d2a9d908d8cea','c80a70c9e8cfc49c','d49a7f9de360f216'),
    (4861,'d4f03137e72f81f7','57cb87fbaa290df8','365cdf6075fa69ce'),
)
FRESH = 'ade712a2867f2eac'


def campaign(apk_path, directory):
    library = directory/'game-tests.dll'
    dll = load_dll(library)
    store = Store(directory)

    def play_series(apk, image, play):
        files = resources(apk)
        funded = native(dll, image, files, Profile(), 202,
                        {150:(426,7),176:(149,134)}, {202:'b6ab8631a3c3d5fc'})
        saved = native(dll, image, files, funded, 444,
                       {i:xy for i,xy in SEASON.items() if i<444}, {444:'819f609a8fadd245'})
        season = saved.contents()[b'game_s.sav']
        totals = [0,0]
        with TemporaryDirectory(dir=directory) as private:
            for stage, visits in enumerate(SERIES):
                assert len(visits)==9
                for number, visit in enumerate(visits, 1):
                    delay, swing, plan, relief, frames, screen, digest = visit
                    current = store.round_trip(Path(private)/'profile', saved)
                    saved, taps, frame = inning(dll, image, files, current, stage, number,
                                                delay, swing, plan, relief, frames)
                    assert frame==screen, (stage,number,frame,screen)
                    assert profile_digest(saved)==digest, (stage,number,profile_digest(saved),digest)
                    assert saved.contents()[b'game_s.sav']==season
                    totals[0] += frames
                    totals[1] += len(taps)
                    print(f'{ROUND[stage]}, inning {number} visit passed.', flush=True)
                saved = advance(play, apk, image, stage, saved, *PRIZES[stage])
        fresh, _ = play('New GBC after championship', 222, {150:(240,110)}, FRESH,
                        saved, observe={149:PRIZES[2][-1]})
        assert b'game_t.sav' not in fresh.contents()
        assert fresh.contents()[b'game_s.sav']==season
        points(apk, image, fresh, PRIZES[2][0]+BONUS[2])
        print(f'Games completed in {totals[0]} frames with {totals[1]} taps.', flush=True)

    run_replays(apk_path, library, directory, play_series)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('apk', type=Path)
    parser.add_argument('directory', type=Path)
    args = parser.parse_args()
    campaign(args.apk.resolve(), args.directory.resolve())
