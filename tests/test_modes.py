"""Replay the actual menu, progression and return visits with no memory edits.

Each test input consists of taps at fixed render indices. Named observations
pin RGB565 hashes so a route cannot pass by stopping on an earlier screen.
A new program and a disk round trip separate each visit.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import ctypes as C
import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import zipfile

from test_boot import EPOCH_MS, HOST, Profile, load_dll, reference, resources
from test_display import ANDROID, TAPS, verify_replay
from test_profile import Store


def editor(start):
    # JAX on the game's multi-tap keyboard, then Enter.
    return {start:(235,185), start+6:(236,150), start+11:(300,221),
            start+16:(300,221), start+21:(303,114)}


def goals(start):
    return {start:(144,64), start+8:(142,91), start+16:(144,117),
            start+25:(239,290), start+64:(160,217)}


SEASON = {
    150:(240,148),179:(240,110),233:(232,225),269:(181,191),**editor(287),
    326:(459,300),362:(161,218),444:(439,259),499:(239,217),546:(240,215),
    579:(437,258),625:(240,216),**goals(659),767:(440,259),813:(440,258),
    846:(440,258),879:(40,243),913:(440,258),945:(237,260),981:(439,259),
    1012:(148,258),1037:(148,258),1070:(52,260),1098:(160,218),
}

CAREER = {150:(240,110),233:(145,228),275:(148,226),315:(230,225),**editor(363),
          402:(459,300),438:(161,218)}
BATTER = {
    **CAREER,174:(169,216),195:(144,226),346:(190,211),
    # Opening ninth inning, then set objectives and train Hit.
    520:(439,259),655:(213,150),713:(430,262),748:(430,262),804:(241,154),
    862:(439,259),907:(442,259),947:(442,259),984:(440,258),1016:(240,218),
    **goals(1050),1158:(440,258),1196:(440,258),1227:(440,258),1257:(440,258),
    1290:(42,237),1325:(444,259),1357:(240,261),1395:(440,258),
    1425:(145,261),1448:(144,262),1481:(54,260),1507:(157,216),
    # Complete the first scheduled game and advance to the next matchup.
    1595:(200,148),1625:(25,305),1658:(426,257),1688:(425,258),1725:(460,302),
    1767:(458,301),1855:(231,150),1915:(430,265),1949:(433,263),1983:(431,269),
    2017:(432,266),2062:(432,266),2109:(432,266),
    **{i:(432,265) for i in range(2362,2868,23)},
    2868:(218,140),2923:(458,302),2965:(440,258),3003:(245,150),3037:(440,260),3075:(440,260),
}
PITCHER = {
    **CAREER,174:(330,211),195:(148,226),346:(180,211),
    # Pick three pitches, finish the opening relief appearance and train Control.
    520:(237,218),543:(213,193),555:(221,219),567:(221,247),583:(457,300),619:(161,217),
    701:(440,259),751:(235,150),804:(420,264),842:(335,284),857:(234,151),867:(241,128),
    960:(234,152),1003:(442,259),1038:(442,259),1073:(440,258),1105:(240,218),
    1139:(440,258),1171:(240,218),**goals(1204),1312:(440,258),1350:(143,78),
    1360:(146,140),1370:(237,276),1402:(160,218),1445:(440,258),1481:(440,258),
    1513:(440,258),1550:(440,258),1586:(40,240),1621:(442,260),1653:(240,260),
    1688:(441,259),1720:(440,259),1750:(440,259),1781:(441,259),1813:(146,260),
    1836:(145,261),1870:(54,260),1896:(157,216),
}
TOURNAMENT = {
    150:(240,145),179:(240,110),204:(146,216),256:(228,225),292:(240,290),
    339:(458,303),374:(459,302),461:(208,150),519:(431,264),547:(433,266),
}
MATCH = {150:(240,172),179:(240,110),229:(240,218),253:(210,173),**editor(273),312:(239,218)}


def gated_fixture(apk, image, group):
    """Test only. Use the ARM game to create a prerequisite profile.

    This separates testing gated gameplay from earning the prerequisites.
    It never touches a user's profile or the EXE.
    """
    def add_players(arm, *unused):
        manager = arm.word(0x1fb7e0)
        assert manager
        if group=='international':
            # DoHiddenOpen(9, false) uses the game's own option writer.
            # This test supplies an eligible team before opening the menu.
            result = arm.call(0x121f58, 0, 9, 0)
            assert result==1
            return
        options = arm.call(0x17ee70, manager)
        assert options
        arm.call(0x180948, manager, options+0x7a18, 0, 0)  # first ace batter
        arm.call(0x180994, manager, options+0x7914, 0, 0)  # first ace pitcher
        arm.call(0x182808, manager)  # SaveHallOfFame
    disk, *_ = reference(apk, image, {}, EPOCH_MS, 0, add_players)
    return from_disk(disk)


def from_disk(disk):
    p = Profile()
    for f, (name, data) in zip(p.files, disk.items()):
        f.name, f.size = name, len(data)
        f.data[:len(data)] = data
    assert p.contents()==disk
    return p


def field_inputs(start, count):
    taps = {}
    for i in range(start, start+110*count, 110):
        taps.update({i:(335,285),i+14:(211,174),i+23:(242,142),i+68:(432,265),i+95:(218,140)})
    return taps


def scheduled_game():
    # Finish the first Season fixture in Chance Play. The original controller
    # selects each situation and simulates the intervening plays.
    taps = {
        **SEASON,1239:(180,138),1272:(21,306),1299:(427,258),1334:(426,260),
        1366:(456,302),1408:(459,303),1444:(241,303),1489:(232,167),1517:(457,301),
        1595:(227,165),1690:(158,218),1730:(462,301),1818:(192,158),
        **{i:(430,264) for i in range(1890,2154,22)},
        2154:(220,149),2209:(429,258),2402:(231,148),2434:(426,269),
        **{i:(427,264) for i in range(2480,2930,45)},**field_inputs(3286,21),
    }
    for i in range(2930,3286,89):
        taps.update({i:(333,285),i+15:(220,156),i+24:(244,153)})
    return taps


def cases(group, play, fixture=None):
    if group=='international':
        taps = {150:(240,172),179:(240,110),204:(335,212),256:(228,225),292:(240,290),
                339:(458,303),374:(459,302),460:(458,303),513:(458,301),
                570:(235,150),641:(430,265)}
        active, _ = play('International League bracket, All Stars vs Venezuela', 725,
                         taps, '53febc6d8701ba35', fixture, 't',
                         {373:'cea13682d038b0e5',509:'083d48e9aac72259'})
        play('International League reload at All Stars Stadium', 209, {150:(240,110)},
             'b98e2920e9cef68a', active, 't', read_only=True)
    elif group=='reward':
        # Close out the ninth with the original Super pitch button. End at
        # the retry prompt, before spending any of the earned points.
        taps = {150:(240,82),179:(240,110),203:(332,213),246:(135,180),
                270:(118,101),300:(119,101),348:(162,217),430:(213,150)}
        for i in range(485,1800,119):
            taps.update({i:(75,170),i+15:(230,141),i+24:(241,147),i+74:(430,265)})
            if i+97<1890:
                taps[i+97] = (217,140)
        won, _ = play('Mission 1 pitching win and 500 G Points', 1890, taps,
                      'cb56b8b374af1662', fixture, 'pr', {895:'daf1d6e52e985a47',1675:'b7b412c9a9ca5adc'})
        # The first screen selects the newly available second mission.
        # Select the first again to check the persisted success count.
        play('Mission 2 available and Mission 1 cleared once', 276,
             {150:(240,110),174:(332,213),214:(135,180),252:(120,104)},
             'dd510a3bc2d41482', won, 'pr', {252:'f671a3e795ea0657'}, read_only=True)
    elif group=='long_season':
        season, _ = play('First Season game through postgame', 5596, scheduled_game(),
                         '294aad0480325215', file='s', observe={1239:'9847eba1b1394423'})
        play('Season standings and earned points', 230, {150:(240,110)}, 'f51397908eac4c66', season, 's')
    elif group=='mixed':
        # Only game input and a normal reload between modes. Preserve the
        # preceding modes byte for byte as each new save joins the profile.
        profile = None
        for slot, frames, taps, digest in (
            ('br',1595,BATTER,'f9e5fe72a822007e'), ('pr',701,PITCHER,'73445bf4286a9c39'),
            ('s',444,SEASON,'282fee13c48f6695'), ('t',589,TOURNAMENT,'c00554e151a578a7'),
            ('nr',596,{**TAPS,120:(240,172)},'6c7451262c5c288a')):
            before = profile.contents() if profile is not None else {}
            profile, _ = play(f'Shared profile, add {slot}', frames,
                              {i:xy for i,xy in taps.items() if i<frames}, digest, profile, slot)
            after = profile.contents()
            if before:
                assert after.keys()-before.keys()=={f'game_{slot}.sav'.encode()}
                for name in before.keys()-{b'game_o.sav', b'game_rg.sav'}:
                    assert after[name]==before[name], (slot, name)
    elif group=='batter':
        next_game, trained = play('Batter, first win and next game', 3108, BATTER, '916a0835972c8c7a',
                                  file='br', observe={1595:'f9e5fe72a822007e',2868:'b1321a803453c658'})
        play('Batter standings, 1-0', 235, {150:(240,110),175:(166,211)},
             'aacfc46c1e6d3134', next_game, 'br', read_only=True)
        play('Batter Hit 124 to 129', 410, {150:(240,110),175:(166,211),217:(144,257),
             239:(145,262),270:(51,261),295:(161,217)}, '97b21c6b1557848b', trained[1595], 'br')
    elif group=='pitcher':
        trained, _ = play('Pitcher rookie win and Control 124', 2018, PITCHER, 'd43cb5c8efed8c38', file='pr')
        play('Pitcher Control 124 to 128', 417, {150:(240,110),175:(329,210),220:(142,259),
             242:(144,262),277:(52,260),302:(161,217)}, '9ac62bbf39929229', trained, 'pr')
    elif group=='season':
        trained, states = play('Season pitching 384', 1239, SEASON, '9847eba1b1394423',
                               file='s', observe={444:'282fee13c48f6695'})
        play('Season pitching 384 to 387', 399, {150:(240,110),205:(145,260),226:(144,258),
             259:(52,260),284:(161,217)}, '365d803d9d9335a6', trained, 's')
        game, _ = play('GBC bracket and live first inning', 589, TOURNAMENT, 'c00554e151a578a7',
                       states[444], 't', {292:'356250d152f60601'})
        play('Tournament resumes the saved matchup', 209, {150:(240,110)}, '10d6baea5bb84d27',
             game, 't', read_only=True)
        offline, _ = play('Match registration without a network', 432, MATCH, '4f04f888cc423119', states[444])
        assert b'game_vs.sav' not in offline.contents()
    elif group=='exhibition':
        active, _ = play('Exhibition swing', 596, {i:t for i,t in TAPS.items() if i<596},
                         '6c7451262c5c288a', file='nr')
        play('Exhibition Continue', 275, {150:(239,110),180:(240,152)}, '332b4d575120d6e9',
             active, 'nr', read_only=True)
    elif group=='hall':
        play('Homerun Race through ten attempts', 1109, {
            150:(240,56),179:(240,110),222:(131,179),246:(127,194),298:(243,151),
            348:(127,194),425:(230,151),459:(429,263),526:(431,262),
            **{i:(431,261) for i in range(554,1004,18)},1004:(427,265),1037:(432,269),
        }, 'ed2c8274df32b301', fixture, 'br')
        mission = {150:(240,82),179:(240,110),430:(213,150)}
        play('Mission 1 batting', 763, {
            **mission,203:(170,213),246:(134,181),270:(117,102),299:(118,100),347:(162,215),
            472:(430,263),**{i:(429,263) for i in range(542,763,17)},
        }, 'd4833d05a5586ce5', fixture)
        play('Mission 1 pitching and fielding', 1022, {
            **mission,203:(332,213),246:(135,180),270:(118,101),300:(119,101),348:(162,217),
            485:(333,284),500:(198,143),508:(234,138),**field_inputs(582,4),
        }, '729ddea6f0f83a0a', fixture)
    elif group=='unlocks':
        for label, y, option, digest in (
            ('Homerun Race needs Hall of Fame',56,None,'1ef68f63919b605c'),
            ('Mission batter needs Hall of Fame',82,(170,213),'3579486ba045c38f'),
            ('Mission pitcher needs Hall of Fame',82,(332,213),'3579486ba045c38f'),
            ('GBC needs Season',172,(150,213),'2fc312922f209c34'),
            ('International needs Superstars',172,(335,212),'8426f366b05f7a5c'),
            ('Match needs Season',197,None,'36c9cb63d0b54048')):
            taps = {150:(240,y),179:(240,110)}
            if option:
                taps[203] = option
            play(label, 241 if option else 203, taps, digest)
    else:
        raise ValueError(group)


def run_group(group, apk_path, library, directory):
    def scenario(apk, image, play):
        fixture = gated_fixture(apk, image, group) if group in ('hall', 'reward', 'international') else None
        cases(group, play, fixture)

    return run_replays(apk_path, library, directory, scenario)


def run_replays(apk_path, library, directory, scenario):
    """Run a sequence of visits with ARM comparisons and private Windows saves."""
    dll, store = load_dll(library), Store(directory)
    image = (directory/'program-data.bin').read_bytes()
    scope = json.loads((directory/'translation.json').read_text())
    entries = {int(a,16) for m in scope['modules'].values() for a in m['entries']}-HOST-ANDROID
    reached, results = set(), []
    with TemporaryDirectory(dir=directory) as private, zipfile.ZipFile(apk_path) as apk:
        files = resources(apk)

        def play(label, frames, taps, digest, initial=None, file=None, observe=None, read_only=False,
                 removed=()):
            snapshots = {}
            path = Path(private)/str(len(results))
            saved = store.round_trip(path, initial) if initial is not None else Profile()
            previous = saved.contents()
            p = dll.bs2_program_open(image, len(image), files, len(files), 0, EPOCH_MS, saved)
            assert p, label
            print(f'{label} starting ({frames} frames)', flush=True)

            def inspect(step, pixels, disk):
                if not observe or step not in observe:
                    return
                assert hashlib.sha256(pixels).hexdigest().startswith(observe[step]), (label, step)
                snapshot = Profile()
                assert dll.bs2_program_save(p, snapshot)==0 and snapshot.contents()==disk, (label, step)
                snapshots[step] = snapshot

            try:
                profile, pixels, hits, transfers, sounds = verify_replay(
                    apk, dll, image, p, frames, taps, previous, inspect=inspect)
            finally:
                dll.bs2_program_close(p)
            actual = hashlib.sha256(pixels).hexdigest()
            assert actual.startswith(digest), (label, actual)
            assert set(snapshots)==set(observe or {})
            disk = profile.contents()
            if file:
                name = f'game_{file}.sav'.encode()
                assert disk[name]
                if name in previous:
                    assert ('read', name) in transfers
                if read_only:
                    assert disk[name]==previous[name] and ('write', name) not in transfers
                else:
                    assert ('write', name) in transfers and disk[name]!=previous.get(name)
            assert previous.keys()-disk.keys()==set(removed), label
            store.round_trip(path, profile)
            covered = {pc for pc in entries if hits[pc>>4] & (1<<((pc>>1)&7))}
            reached.update(covered)
            results.append(dict(label=label, frames=frames, taps=len(taps), entries=len(covered),
                                transfers=len(transfers), sounds=sounds, last_frame=actual))
            print(f'{label} matched ({len(covered)} entries, {len(transfers)} transfers)', flush=True)
            return profile, snapshots

        scenario(apk, image, play)
    return reached, results


def main(apk, library, directory, extended=False):
    groups = (('long_season', 'mixed', 'reward', 'international') if extended else
              ('batter', 'hall', 'season', 'pitcher', 'unlocks', 'exhibition'))
    reached, results = set(), []
    with ProcessPoolExecutor(max_workers=min(4, os.cpu_count() or 1)) as pool:
        jobs = [pool.submit(run_group, g, apk, library, directory) for g in groups]
        for job in jobs:
            entries, cases_run = job.result()
            reached.update(entries)
            results.extend(cases_run)
    report = {'mode_entries': [hex(pc) for pc in sorted(reached)], 'cases': results}
    for key in ('frames', 'taps', 'transfers', 'sounds'):
        report[key] = sum(case[key] for case in results)
    filename = 'progression-coverage.json' if extended else 'modes-coverage.json'
    (directory/filename).write_text(json.dumps(report, indent=2)+'\n')
    print(f"{len(results)} sessions, {report['frames']} frames, {report['taps']} taps, "
          f"{report['transfers']} transfers, {report['sounds']} sound events, "
          f"{len(reached)} unique translated entries matched.", flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('apk', type=Path)
    parser.add_argument('library', type=Path)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--extended', action='store_true',
                        help='Run Season, shared profile, Mission reward and International League tests.')
    args = parser.parse_args()
    main(args.apk.resolve(), args.library.resolve(), args.directory.resolve(), args.extended)
