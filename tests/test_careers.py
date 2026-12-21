"""Verify My League games, year rollover and discharge with isolated profiles."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from test_boot import EPOCH_MS, reference
from test_display import start_display, touches
from test_modes import BATTER, PITCHER, field_inputs, from_disk, goals, run_replays

PITCH, BAT = 3, 4
SELECT = {PITCH: (329,211), BAT: (166,211)}


def qualifying_record(arm, manager, role, instance):
    """Supply a synthetic record for the retirement branch, before the final game."""
    sim, game, _, stats = instance
    mode = arm.call(0x17f2d0, manager, role)  # GetRaiseMode
    assert mode and stats and arm.word(stats+24)==mode
    # Finish a simulated game so the stats manager has a result to post.
    for _ in range(150):
        arm.call(0xeca8c, sim)  # Simulate
        arm.call(0xecb78, sim, 1)  # CheckRun
        if (arm.cpu.mem_read(game+303,1)[0]==8 and arm.cpu.mem_read(game+9,1)[0]==1
                and arm.cpu.mem_read(game+6,1)[0]==3):
            break
    else:
        raise AssertionError('Expected three outs in the bottom of the ninth')
    # Reuse one result to model the missing years. Never insert a Hall player.
    for _ in range(405 if role==BAT else 600):
        arm.call(0xc4f7c, stats)  # SetRaiseModePopularityAndRecord
    arm.call(0xe0fb4, mode, 850)  # SetReputation
    return mode


def final_day(apk, image, saved, role, *, qualify=False):
    """Build a test-only year 10 fixture using the original game's simulator.

    The input is the actual save after game one. Load game two to initialize
    both teams and the simulation controller. Simulate all five matchups per
    date, then let the game write its own save. No career events or decisions
    from the skipped years are implied by this fixture.
    """
    # Choose a simulation with positive batter stats for the retirement case.
    epoch = EPOCH_MS + (1001 if qualify and role==BAT else 0)

    def advance(arm, set_clock, callbacks, disk):
        instances = []

        def remember(cpu, pc, size, unused):
            instances.append(tuple(cpu.reg_read(r) for r in arm.regs))

        arm.hook(0xeb5e8, remember)  # CSimulation::Init
        start_display(arm)
        inputs = touches({150:(240,110),175:(330 if role==PITCH else 166,211),
                          230:(459,301),260:(459,301)})
        for frame in range(351 if qualify else 324):
            set_clock(epoch+55*frame)
            if frame in inputs:
                arm.call(0x186030, 0, 0, *inputs[frame], 0)
            callbacks()
            arm.call(0x1876b8, 0, 0, 0)
        assert instances and instances[0][0] and arm.word(0x1fc8f8)==role
        sim = instances[0][0]
        manager = arm.word(0x1fb7e0)
        league = arm.call(0x17f5b0, manager, role)  # GetLeague
        assert league and arm.call(0xdfd5c, league, 0)==1
        if qualify:
            mode = qualifying_record(arm, manager, role, instances[0])
        arm.call(0xdfdb4, league, 9)  # SetSeasonYear, zero based
        for day in range(1, 44):
            # Sim_Pennantrace normally skips the human team. Index 10
            # leaves all ten clubs in the simulation for this fixture.
            arm.call(0xed188, sim, role, league, 10)
            arm.call(0xdfdac, league)  # DoNextGame
            assert arm.call(0xdfd5c, league, 0)==day+1
        for club in range(10):
            wins = arm.call(0xdfe2c, league, club, 1)
            losses = arm.call(0xdfeb4, league, club, 1)
            assert wins+losses==44, (club, wins, losses)
        if qualify:
            assert arm.call(0xdf3c8, mode)==2  # GetNormalEnding
        assert arm.call(0x182f80, manager, role)==1  # SaveGameMode

    disk, *_ = reference(apk, image, saved.contents(), epoch, 0, advance)
    return from_disk(disk)


def first_year(apk, image, final):
    """Use the same simulated standings to exercise a nonterminal year."""
    def change_year(arm, *unused):
        manager = arm.word(0x1fb7e0)
        arm.call(0x1838e0, manager, BAT, 0)  # Open
        league = arm.call(0x17f5b0, manager, BAT)
        assert league and arm.call(0xdfd54, league)==9
        assert arm.call(0xdfd5c, league, 0)==44
        arm.call(0xdfdb4, league, 0)
        assert arm.call(0x182f80, manager, BAT)==1

    disk, *_ = reference(apk, image, final.contents(), EPOCH_MS, 0, change_year)
    return from_disk(disk)


def pitcher_opening():
    # Enter in relief, pitch through the seventh and review the team's stats.
    return {**PITCHER,2018:(200,148),2048:(25,305),2081:(426,257),2111:(425,258),
            2148:(460,302),2190:(458,301),2320:(230,140),2371:(335,285),2385:(211,174),
            2394:(241,140),**field_inputs(2475,28),5555:(335,285),5569:(211,174),5578:(242,142)}


def advance(start, end, interval=15):
    return {i:(433,264) for i in range(start,end,interval)}


def batter(apk, image, play):
    opening, _ = play('Batter, first scheduled win', 3108, BATTER, '916a0835972c8c7a', file='br')
    final = final_day(apk, image, opening, BAT)
    resume = {150:(240,110),175:SELECT[BAT]}
    # Finish the regular season, see awards and the international results,
    # accept the offer, select three new goals and open next year's schedule.
    taps = {**resume, **advance(285,2040), 2040:(241,291),2070:(458,301),2104:(238,217),
            **advance(2130,2430,20),2430:(144,239),**advance(2456,2616,20),**goals(2616),
            **advance(2725,2893,21)}
    second, _ = play('Batter, salary and year two goals', 2910, taps, 'dc67cfbe8246ee28',
                     first_year(apk,image,final), 'br', {
                         1440:'80d3459849af698a',2040:'86576d6dcfb70fea',2104:'53db26d196914a2d',
                         2430:'5f8a55568b94ee0d',2616:'d6a6a3e9f2f0cc8c',2719:'675dda56c5e5a4ac'})
    play('Batter, year two standings after restart', 241, resume, 'ac36ba06335a7f87',
         second, 'br', read_only=True)

    taps = {**resume, **advance(285,1666),1714:(318,217),1739:(241,218)}
    ended, _ = play('Batter, final game and discharge', 1790, taps, '5dedddce6f5d1c58',
                    final, 'br', {1440:'2a590e7429958bd9',1600:'15dba67e3c1faf68',
                                  1654:'c7c36a20bf458139',1714:'4117fa503b96cd73',
                                  1739:'451fd7895cfeb135'})
    play('Batter, ending after restart', 239, resume, 'a3e279a49276877e', ended, 'br', read_only=True)


def pitcher(apk, image, play):
    opening, _ = play('Pitcher, first scheduled game and stats', 5610, pitcher_opening(),
                      '5e367bdc7e438741', file='pr', observe={
                          2018:'d43cb5c8efed8c38',2320:'d757663c745b1ed7',5390:'b110f3062afad104',
                          5480:'870cf883449a4218',5525:'e395c39a30495f90'})
    resume = {150:(240,110),175:SELECT[PITCH]}
    play('Pitcher, 0-1 and five points after restart', 250, resume, 'e395c39a30495f90',
         opening, 'pr', read_only=True)
    final = final_day(apk, image, opening, PITCH)
    taps = {**resume,425:(230,140),**field_inputs(480,32),
            **{i:(430,264) for i in (4000,4021,4044,4105)},4137:(318,217),4168:(241,218)}
    ended, _ = play('Pitcher, final game and discharge', 4216, taps, '5c8a14584a5409c4',
                    final, 'pr', {3190:'bf4801d24fd3b998',4000:'53d37e3ee7644ac1',
                                  4105:'c42d3a1f9cd08679',4137:'f154a1c37b511e99',
                                  4168:'01ab8dec3a96fcb7'})
    play('Pitcher, ending after restart', 239, resume, 'a3e279a49276877e', ended, 'pr', read_only=True)


def main(apk, directory):
    with ProcessPoolExecutor(max_workers=2) as pool:
        jobs = [pool.submit(run_replays, apk, directory/'game-tests.dll', directory, scenario)
                for scenario in (pitcher, batter)]
        sessions = [s for job in jobs for s in job.result()[1]]
    count = sum(s['frames'] for s in sessions)
    print(f'{len(sessions)} career sessions matched across {count} frames.')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('apk', type=Path)
    parser.add_argument('directory', type=Path)
    args = parser.parse_args()
    main(args.apk.resolve(), args.directory.resolve())
