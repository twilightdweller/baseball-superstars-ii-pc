"""Verify three GBC finishes, series bonuses and the completed tournament save."""
import argparse
from pathlib import Path

from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_SP

from test_boot import EPOCH_MS, reference
from test_display import start_display, touches
from test_modes import SEASON, TOURNAMENT, from_disk, run_replays


def ninth(apk, image, saved, delay, side, score):
    """Simulate up to a ninth-inning boundary in a private ARM test profile.

    Use the game's own simulation, team objects and serializer. Each round
    starts with the matchup actually saved by the preceding menu or win.
    The chosen clock offsets give the player's team a lead to defend.
    """
    def prepare(arm, set_clock, callbacks, disk):
        manager = arm.word(0x1fb7e0)
        controllers, objects = [], []
        frame = -1

        def remember(cpu, pc, size, unused):
            controllers.append(cpu.reg_read(UC_ARM_REG_R0))

        def observe_object(cpu, pc, size, unused):
            if frame>=210 and len(objects)<3:
                args = tuple(cpu.reg_read(reg) for reg in arm.regs)
                objects.append((*args, arm.word(cpu.reg_read(UC_ARM_REG_SP))))

        arm.hook(0xeb5e8, remember)  # CSimulation::Init
        arm.hook(0x17f69c, observe_object)  # CBBGDataMgr::AddObject
        start_display(arm)
        inputs = touches({150:(240,110)})
        for frame in range(271):
            set_clock(EPOCH_MS+delay+55*frame)
            if frame in inputs:
                arm.call(0x186030, 0, 0, *inputs[frame], 0)
            callbacks()
            arm.call(0x1876b8, 0, 0, 0)

        game = arm.word(0x1fc8fc)
        assert game and arm.word(0x1fc8f8)==10 and controllers
        assert [obj[1] for obj in objects]==[72,72,73]  # two teams and game state
        assert all(obj[0]==manager for obj in objects) and objects[2][2]==game
        for _ in range(220):
            inning = arm.cpu.mem_read(game+303,1)[0]
            half = arm.cpu.mem_read(game+9,1)[0]
            if (inning, half)==(8, side):
                break
            arm.call(0xeca8c, controllers[0])  # Simulate
            arm.call(0xecb78, controllers[0], 1)  # CheckRun
        else:
            raise AssertionError('Tournament never reached the requested half-inning')
        assert arm.cpu.mem_read(game+6,1)[0]==0
        assert tuple(arm.cpu.mem_read(game+322,2))==score
        arm.call(0x17f6e8, manager)  # ClearObjects
        for obj in objects:
            arm.call(0x17f69c, *obj)
        assert arm.call(0x182a68, manager, 1, 1)==1  # SaveObjects

    disk, *_ = reference(apk, image, saved.contents(), EPOCH_MS+delay, 0, prepare)
    assert disk[b'game_s.sav']==saved.contents()[b'game_s.sav']
    assert disk[b'game_t.sav']!=saved.contents()[b'game_t.sav']
    return from_disk(disk)


def finish(advance, pitches, result, first=False, final=False):
    taps = {150:(240,110), **{i:(225,156) for i in advance}}
    for i in pitches:
        taps[i] = (334,285)
        taps[i+14] = (211,174) if first else (183,134)
        taps[i+(23 if first else 22)] = (242,142)
    # Results, bracket, accept the series bonus, then enter the new matchup.
    taps.update({result:(459,300),result+28:(459,300),result+56:(240,218)})
    if not final:
        taps.update({result+i:(459,300) for i in (85,115,149)})
    return taps


def elimination(play, semi):
    # Change only the pitch sequence to let the home team come back in the ninth.
    taps = {150:(240,110),1465:(459,300),1494:(459,300),1523:(240,218)}
    taps.update({i:(225,156) for i in (302,385,563,669,902,1026,1146,1451)})
    for i in (392,421,450,570,676,909,1033,1153,1228):
        taps[i] = (75,170) if i<450 else (376,105)
        taps[i+14] = (211,174)
        taps[i+23] = (242,142)
    out, _ = play('Semifinal loss, 5-8', 1560, taps, 'ae609b87a01965d1', semi,
                  observe={287:'04c4fa236c60f376',1465:'67cfe5c72d0754a7',
                           1494:'c78fd16a332a6dcc',1523:'21c827c0a5a3c6fb'},
                  removed=(b'game_t.sav',))
    restarted, _ = play('Eliminated, 638 G Points after restart', 222, {150:(240,110)},
                        '31da48a9100411f9', out, observe={149:'ae609b87a01965d1'})
    assert b'game_t.sav' not in restarted.contents()
    assert restarted.contents()[b'game_s.sav']==semi.contents()[b'game_s.sav']


def championship(apk, image, play):
    team, _ = play('New Season team', 444, {i:p for i,p in SEASON.items() if i<444},
                   '282fee13c48f6695', file='s')
    opening, _ = play('GBC quarterfinal', 589, TOURNAMENT, 'c00554e151a578a7', team, 't')
    quarter = ninth(apk, image, opening, 1001, 1, (7,2))
    taps = finish([302,385,690,808,850,971,1227,1345,1468,1668],
                  [392,461,697,857,978,1234,1352,1475,1544], 1682, first=True)
    second, _ = play('Dragons 7-5 Lions, 500 G Points', 1946, taps, '07688c20207c615b',
                     quarter, 't', {287:'88ed7b20dd96f1e6',1682:'be1f1b103c796260',
                                    1710:'360d81ba8061fa31',1738:'8eaeac50c373efc5',
                                    1767:'0db7bd57ddeeddde',1831:'e7cb0cb1ff6b2566'})
    play('Semifinal restart', 209, {150:(240,110)}, '4e7d04473407f5df', second, 't', read_only=True)

    semi = ninth(apk, image, second, 0, 1, (5,4))
    elimination(play, semi)
    taps = finish([302,385,508,626,940,1396,1512,1637],
                  [392,515,633,704,775,846,947,1018,1089,1160,1231,1302,1403,1519], 1651)
    third, _ = play('Dragons 5-4 Superstars, 1000 G Points', 1915, taps, 'cb267d085498717a',
                    semi, 't', {287:'04c4fa236c60f376',1651:'db19db2ab520faca',
                                1679:'77d4da05663538d7',1707:'3e953cda0f64591e',
                                1736:'a42cd819c166c81d',1800:'b5cec9ffb2aea11f'})
    play('Final restart', 209, {150:(240,110)}, '781bf83d2f835297', third, 't', read_only=True)

    final = ninth(apk, image, third, 2002, 0, (0,4))
    taps = finish([302,385,714,1135,1177,1439,1814,1933,1975,2477,2694,2736,3119],
                  [392,461,530,599,721,790,859,928,997,1184,1253,1446,1515,1584,1653,
                   1722,1821,1982,2053,2124,2195,2266,2337,2484,2555,2743,2814,2885,2956,3027],
                  3133, final=True)
    champion, _ = play('Dragons 4-2 Gamevils, 1500 G Points', 3218, taps, '36cd8d5222865819',
                       final, observe={287:'4717c77363a6b927',3133:'517d8f1fad16ed30',
                                       3161:'1d7fcc9570894023',3189:'b6b11f5ae386eb5a'},
                       removed=(b'game_t.sav',))
    restarted, _ = play('New tournament menu, 3223 G Points', 222, {150:(240,110)},
                        'f46e9611f3337ac7', champion, observe={149:'36cd8d5222865819'})
    assert b'game_t.sav' not in restarted.contents()
    assert restarted.contents()[b'game_s.sav']==team.contents()[b'game_s.sav']


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('apk', type=Path)
    parser.add_argument('directory', type=Path)
    args = parser.parse_args()
    root = args.directory.resolve()
    _, visits = run_replays(args.apk.resolve(), root/'game-tests.dll', root, championship)
    count = sum(v['frames'] for v in visits)
    print(f'{len(visits)} GBC sessions matched across {count} frames.')
