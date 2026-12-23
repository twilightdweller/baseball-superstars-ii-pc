"""Verify both My League retirement paths, Hall of Fame fees and unlocked modes."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from test_boot import EPOCH_MS, reference
from test_careers import BAT, PITCH, SELECT, advance, final_day, pitcher_opening
from test_modes import (BATTER, BAT_MISSION, HOMERUN_RACE, PITCH_MISSION,
                        field_inputs, from_disk, run_replays)

HALL = b'game_fame.sav'
OPTIONS = b'game_o.sav'
SLOT = {BAT:b'game_br.sav', PITCH:b'game_pr.sav'}
ROLE = {BAT:'Batter', PITCH:'Pitcher'}


def check_profile(apk, image, saved, expected, member=None):
    """Read back the balance and both Hall rosters with the original game."""
    def read(arm, *unused):
        manager = arm.word(0x1fb7e0)
        options = arm.call(0x17ee70, manager)
        assert options
        actual = arm.call(0xd5650, options)  # GetGPoint
        assert actual==expected, (actual, expected)
        # Each career started with two empty rosters. JAX is the only inductee.
        for role, getter in ((BAT,0x17eeb4), (PITCH,0x17ee8c)):
            for index in range(20):
                player = arm.call(getter, manager, index)
                assert player
                name = bytes(arm.cpu.mem_read(player+2, 9)).split(b'\0',1)[0]
                want = b'JAX' if role==member and index==0 else b''
                assert name==want, (role, index, name, want)

    reference(apk, image, saved.contents(), EPOCH_MS, 0, read)


def exact_fee_fixture(apk, image, retired):
    """Give a private copy the 24,000 needed before its 6,000 ending award."""
    def arrange(arm, *unused):
        manager = arm.word(0x1fb7e0)
        options = arm.call(0x17ee70, manager)
        assert options
        arm.call(0xd55fc, options, 24000)  # SetGPoint
        assert arm.call(0xd5650, options)==24000
        assert arm.call(0x1828c0, manager)==1  # SaveOption

    before = retired.contents()
    disk, *_ = reference(apk, image, retired.contents(), EPOCH_MS, 0, arrange)
    assert disk.keys()==before.keys()
    assert {k for k in disk if disk[k]!=before[k]}=={OPTIONS}
    return from_disk(disk)


def register(apk, image, play, role, retired):
    # Reload during the ending. Read the balance on both sides of Yes.
    ready = exact_fee_fixture(apk, image, retired)
    taps = {150:(240,110),175:SELECT[role],750:(240,155),1010:(239,155),
            2090:(240,217),2140:(157,217),2190:(240,217),2220:(157,217),2258:(240,217)}
    member, states = play(ROLE[role]+', retire and register', 2292, taps, 'ec8b742befa3c112',
                          ready, 'fame', {149:'0ac0a777988a77b5',239:'04a4ccabc4e7598b',
                                          2190:'789ee579d239fed9',2220:'a45fe060eb5639fa',
                                          2258:'83faa49b5605de61'}, removed=(SLOT[role],))
    check_profile(apk, image, states[2220], 30000)
    check_profile(apk, image, states[2258], 0, role)
    check_profile(apk, image, member, 0, role)
    before, paid = ready.contents(), states[2258].contents()
    assert states[2220].contents()[HALL]==before[HALL]
    assert paid[HALL]!=before[HALL]
    # The menu transition removes the retired career after the item notice.
    assert SLOT[role] in paid
    return member


def race(apk, image, play, member):
    # At frame 1109 this batter has one attempt left. Finish before choosing Retry.
    taps = {**HOMERUN_RACE, **{i:(431,261) for i in range(1110,1177,18)}}
    result, _ = play('Homerun Race, ten attempts and two points', 1200, taps,
                     '016c53e7d5757f0a', member, 'br',
                     {222:'09b8a1b393bbd3ab',246:'0b529b89a50917ea',1109:'35cb0c17dbe37efd'})
    assert result.contents()[HALL]==member.contents()[HALL]
    reopened, _ = play('Homerun Race, saved points and roster', 230, {150:(240,110)},
                       'cf1940060cc4fb24', result, observe={149:'be9fb6984292e9e5'})
    assert reopened.contents()[HALL]==member.contents()[HALL]
    check_profile(apk, image, reopened, 2, BAT)


def mission(play, role, member):
    # Check the selected player's name on the field, then swing or pitch.
    if role==BAT:
        active, _ = play('JAX batting in Mission 1', 763, BAT_MISSION, 'd1e1339da7dfabbb', member,
                         observe={246:'97c38529f9da02fd',347:'bed6f4cb40f0af17',472:'c1e5b9f940d8b05e'})
    else:
        active, _ = play('JAX pitching in Mission 1', 1022, PITCH_MISSION, '379a1b09ac8bd796', member,
                         observe={246:'0d8a719007f5ca17',348:'93ebfd099e612ad3',485:'b1f666752f395826'})
    assert active.contents()[HALL]==member.contents()[HALL]


def batting_mission_inputs():
    select = {150:(240,110),174:(170,213),214:(135,180)}
    first = {i:xy for i,xy in BAT_MISSION.items() if i<=472}
    first.update({i:(430,263) for i in (515,584,651,796,865,930,1071,1137,1203,1315,1389)})
    first.update({i:(318,104) for i in (731,973,1246)})
    first.update({i:(222,150) for i in (753,991,1028,1272)})
    second = {**select,252:(180,104),280:(180,104),325:(161,217),410:(214,150),
              700:(318,104),723:(222,150),
              **{i:(430,263) for i in (454,499,582,642,808,891)}}
    return select, first, second


def batting_missions(apk, image, play, member):
    # The registered batter can clear both missions without spending points.
    # Leave at Retry, then reopen before choosing the next mission.
    select, first, second = batting_mission_inputs()
    won, _ = play('Quest for stardom, two hits', 1493, first, '43cce7794a1e9609', member, 'br',
                  {680:'c32f72d6e4425569',805:'ccde2aa382a434e1',1425:'b062a6610719d3e9'})
    check_profile(apk, image, won, 500, BAT)
    play('Mission 2 unlocked and one Mission 1 win', 276, {**select,252:(120,104)},
         '3105d0b808a6c587', won, 'br', {252:'504cbf74751eecac'}, read_only=True)
    cleared, _ = play('Loser Magician, beat Cycci', 1028, second, 'a23a6f6c61b16311', won, 'br',
                      {315:'5196f6968f2091b5',910:'c6007feb2a3ac511'})
    restored, _ = play('Mission 3 unlocked and one Mission 2 win', 276, {**select,252:(180,104)},
                       '6fd8eab477554eda', cleared, 'br', {252:'569887e505030470'}, read_only=True)
    assert restored.contents()[HALL]==member.contents()[HALL]
    check_profile(apk, image, restored, 1000, BAT)


def batter_ending(apk, image, play, eligible):
    taps = {150:(240,110),175:SELECT[BAT],**advance(285,1750),
            1800:(93,238),1828:(433,264),1856:(93,238),1882:(433,264),1906:(433,264),
            2080:(229,158),2117:(230,158),2450:(240,155),2484:(240,218),
            2690:(239,155),2729:(239,155),**{i:(232,165) for i in range(2870,3770,90)},
            3770:(239,217),3799:(239,217),3900:(156,217)}
    # Keep a snapshot before the award. Continue this first run with the
    # original balance, up to the insufficient funds prompt. Do not enter Store.
    short, states = play('Batter, retirement and insufficient points', 3936, taps,
                         '278de96304a183b5', eligible, 'br', {
                             239:'6d2fe36c701292ac',1485:'8fd5761d23bf2d8c',
                             1800:'03db21d3a850102b',1906:'f19b83f577cc8157',
                             2154:'3427e2d9d3ceea76',3770:'f12a6a88b570cc42',
                             3799:'ee1689c63a634f35'})
    assert short.contents()[HALL]==eligible.contents()[HALL]
    check_profile(apk, image, states[2154], 1000)
    check_profile(apk, image, short, 7000)
    return states[2154]


def pitcher_ending(play, eligible):
    taps = {150:(240,110),175:SELECT[PITCH],425:(230,140),**field_inputs(480,32),
            **{i:(430,264) for i in (4000,4021,4044,4105)},**advance(4240,4540),
            4570:(433,264),4596:(93,238),4624:(433,264),4652:(93,238),4678:(433,264)}
    retired, _ = play('Pitcher, final game and retirement', 4930, taps, '15cc84a7d8ba6cc6',
                      eligible, 'pr', {3990:'bfdbcedab9e6ba13',4105:'0ec5eaf649110ec6',
                                       4240:'e5619a1038294d44',4570:'e146d4df137b9fd3',
                                       4596:'82cb0bf7fecdfd20',4652:'6de65d1ed5e7b54c',
                                       4780:'cad02d64c8d2c4e7'})
    assert retired.contents()[HALL]==eligible.contents()[HALL]
    return retired


def batter(apk, image, play):
    opening, _ = play('Batter, first scheduled win', 3108, BATTER, '916a0835972c8c7a', file='br')
    eligible = final_day(apk, image, opening, BAT, qualify=True)
    retired = batter_ending(apk, image, play, eligible)
    member = register(apk, image, play, BAT, retired)
    race(apk, image, play, member)
    mission(play, BAT, member)
    batting_missions(apk, image, play, member)


def pitcher(apk, image, play):
    opening, _ = play('Pitcher, first scheduled game', 5610, pitcher_opening(),
                      '5e367bdc7e438741', file='pr')
    eligible = final_day(apk, image, opening, PITCH, qualify=True)
    retired = pitcher_ending(play, eligible)
    member = register(apk, image, play, PITCH, retired)
    mission(play, PITCH, member)


def main(apk, directory):
    with ProcessPoolExecutor(max_workers=2) as pool:
        jobs = [pool.submit(run_replays, apk, directory/'game-tests.dll', directory, scenario)
                for scenario in (pitcher, batter)]
        sessions = [s for job in jobs for s in job.result()[1]]
    count = sum(s['frames'] for s in sessions)
    print(f'{len(sessions)} retirement sessions matched across {count} frames.')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('apk', type=Path)
    parser.add_argument('directory', type=Path)
    args = parser.parse_args()
    main(args.apk.resolve(), args.directory.resolve())
