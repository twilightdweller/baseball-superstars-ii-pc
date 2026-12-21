"""Take a new Season team through the championship and into year two using taps."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import zipfile

from test_boot import Profile, load_dll, resources
from test_exhibition import compare, native
from test_modes import SEASON, goals
from test_profile import Store


def schedule(starts, runs, singles, extra):
    """Replay Chance Play. Each run specifies inclusive first and last taps."""
    taps = dict(extra)
    for start in starts:
        # Standings, player selection, matchup, then the speed button.
        for offset in (0, 19, 47):
            taps[start+offset] = (459,301)
        taps[start+113] = (318,104)
    for start, end in runs:
        assert (end-start)%15==0
        taps.update({i:(433,264) for i in range(start,end+1,15)})
    taps.update({i:(433,264) for i in singles})
    return taps


def sessions():
    yield 'Team setup and training', 1239, {
        444:'282fee13c48f6695',1239:'9847eba1b1394423',
    }, SEASON

    yield 'Games 1 to 9', 10360, {
        1260:'f2641c952ae8b8e8',3430:'d5b29f771c581425',4360:'8f1e78e8accfd96d',
        5575:'ad14e9ab0b747b52',6490:'cd8160484603b311',8455:'24bfddc950fbb19a',
        9850:'78be0a2232332dc5',10360:'7769ceed886552b1',
    }, schedule(
        [1273,1780,3430,4360,5575,6490,8455,9850],
        [(645,1215),(1424,1649),(1931,3416),(3581,4346),(4511,5561),(5726,6386),
         (6641,8441),(8606,9836),(10001,10346)],
        [1766,4341,6351,6367,6383,6399,6431,6462,6476,9831],
        {150:(240,110),219:(427,258),254:(426,260),286:(456,302),328:(459,303),
         364:(241,303),409:(230,244),433:(230,244),462:(351,118),479:(459,300),
         502:(159,218),539:(459,301),611:(318,104),1652:(93,239),1676:(439,257),
         1695:(240,217),1719:(438,258),1737:(438,258),6415:(93,239),6447:(236,216)})

    yield 'Games 10 to 18', 16249, {
        274:'7769ceed886552b1',2509:'b09a01a2751e3984',3244:'c762bea9a6d8444a',
        5299:'54e6262777320f2a',7624:'31ecfe894464570a',9874:'9a8102c952130501',
        12529:'a75a78e47d4d93b4',13369:'5d2ff5ae9c265fd7',13984:'202986cc7d2f016b',
        16249:'9278feed0bfe079f',
    }, schedule(
        [274,2509,3244,5299,7624,9874,12529,13369,13984],
        [(230,260),(425,2405),(2660,3230),(3395,5285),(5450,7610),(7775,9860),
         (10025,12515),(12680,13355),(13520,13970),(14135,16235)],
        [2370,2386,2402,2418,2450,2481,2495,5280,9855,13320,13336,13352,16230],
        {150:(240,110),2434:(93,239),2466:(236,216)})

    yield 'Games 19 to 27', 11959, {
        244:'9278feed0bfe079f',1009:'0e82254bf646c150',2674:'ee6dedf7cb37ad12',
        4339:'a2c0fb795ce9752f',6019:'442ccaac432153c0',7354:'b76891f07260b520',
        8689:'abda3ee006de0ec1',9169:'56b1f7185857719c',10504:'8a740af789714033',
        11959:'070aa3d3bebac535',
    }, schedule(
        [244,1009,2674,4339,6019,7354,8689,9169,10504],
        [(395,995),(1160,2660),(2825,4325),(4490,6005),(6170,7340),(7505,8675),
         (8840,9155),(9320,10490),(10655,11945)],
        [224,230,2655,6000,8670,10485], {150:(240,110)})

    yield 'Games 28 to 36', 11479, {
        274:'070aa3d3bebac535',1819:'9c0dde3ba206af5a',2599:'b706e20325494fce',
        3034:'7252e86a4f98a03e',4339:'607bad5aa6a21a1d',4639:'d2723eace7ed99bd',
        5329:'b3a3bd336935fefa',7099:'19a04b9889bf59d3',8869:'b09a35c84e3fef31',
        11479:'7baaf10944fc3d63',
    }, schedule(
        [274,1819,2599,3034,4339,4639,5329,7099,8869],
        [(230,260),(425,1805),(1970,2585),(2750,3020),(3185,4325),(4490,4625),
         (4790,5315),(5480,7085),(7250,8855),(9020,11465)],
        [1800,3015,4620,7080,11430,11446,11462], {150:(240,110)})

    yield 'Games 37 to 45 and the championship', 18716, {
        244:'7baaf10944fc3d63',2389:'4e69732ec43b3e03',2929:'9d1f89b225a92bd8',
        3694:'ed353196a07065a8',4459:'5f4182114c14bc29',6214:'fd5d8b5d7d04c879',
        7429:'1a49646d1d224789',8599:'9b643a828275bc5a',9814:'46a8e2227dd4ec04',
        10618:'56f7579e6071d8a6',10642:'ace2b17a6261c0fa',10710:'335fe7976fd075d5',
        10765:'1827c69c0be2c164',10821:'5dd1d9aa156504d9',10870:'af1994e6ba5c7757',
        10935:'653ab7d7d91f2bce',10966:'7fdee9b28cd0a159',
        12178:'fce6ead8b174943b',13204:'55ec828c9be44f9e',14104:'f2fdf5ae9f4bf71b',
        15124:'1706f9d7354918bd',16099:'1f08196683bcc649',17890:'13f4c1f60fa5b166',
        18460:'7b34dace3ea9ac65',18485:'5668d63046a82172',18551:'e10ee5ba2c5b086f',
        18716:'66b7964e60ff0578',
    }, schedule(
        [244,2389,2929,3694,4459,6214,7429,8599,9814],
        [(395,2375),(2540,2915),(3080,3680),(3845,4445),(4610,6200),(6365,7415),
         (7580,8585),(8750,9800),(9965,10955),(11045,12230),(12320,13070),
         (13091,13256),(13346,14156),(14246,15176),(15266,16151),(16232,17942),
         (18032,18707)],
        [224,230,2910,4440,7380,7396,7412,9795],
        {150:(240,110),10968:(459,301),11034:(318,104),12243:(459,301),
         12309:(318,104),13269:(459,301),14169:(459,301),15189:(459,301),
         16164:(459,301),17955:(459,301)})


def playoffs():
    return 'Postseason bracket after restart', 278, {
        149:'0ed19d75c73ae677',278:'0ee93c9af56c880e',
    }, {150:(240,218),180:(240,110)}


def tournament():
    return 'Earned All Stars in Tournament', 421, {
        149:'8ea0394fbdabbcc8',320:'a0eb81067ef571f3',352:'2b15efdfb3b52b81',
        421:'dfe14ff1b6d51a10',
    }, {150:(240,218),180:(240,145),209:(240,110),234:(335,212),286:(228,225),
        320:(238,223),352:(241,290),389:(458,301)}


def rollover():
    return 'Season International League and year two goals', 1915, {
        149:'8ea0394fbdabbcc8',278:'826c354870cca68f',1355:'eca843220d6a9273',
        1545:'89fb0a2cfae3812e',1601:'aff2fc70a831233f',1761:'07980a6b770a68da',
        1893:'19a9195783e0aa24',1915:'76f44ccc10ab03c4',
    }, schedule([], [(387,1542)], [1667,1689,1711,1871,1893], {
        150:(240,218),180:(240,110),278:(240,290),310:(459,300),1545:(240,290),
        1573:(240,290),1601:(240,218),1733:(240,218),**goals(1761)})


def restart():
    return 'Year two and no duplicate award', 250, {
        148:'de3063108ae71b05',250:'ff75f164343ab114',
    }, {150:(240,110)}


def main(apk, directory, arm):
    dll = load_dll(directory/'game-tests.dll')
    image = (directory/'program-data.bin').read_bytes()
    with zipfile.ZipFile(apk) as archive:
        files = resources(archive)
    store = Store(directory)
    pending = []
    frames_seen = taps_seen = 0
    with TemporaryDirectory(dir=directory) as private, ProcessPoolExecutor(max_workers=4) as pool:
        def play(session, source, snapshots=None, slot=b'game_s.sav'):
            nonlocal frames_seen, taps_seen
            label, frames, screens, taps = session
            saved = store.round_trip(Path(private)/str(frames_seen), source) if source else Profile()
            before = saved.contents()
            result = native(dll, image, files, saved, frames, taps, screens, snapshots)
            after = result.contents()
            assert before.keys()<=after.keys() and after[slot] and before.get(slot)!=after[slot], label
            if arm:
                pending.append(pool.submit(compare, apk, directory, session, bytes(saved), after))
            frames_seen += frames
            taps_seen += len(taps)
            print(f'{label} passed on Windows ({frames} frames, {len(taps)} taps)', flush=True)
            for task in pending:
                if task.done():
                    task.result()
            return result

        profile = None
        bracket = {10966:None}
        for session in sessions():
            profile = play(session, profile, bracket if 10966 in session[2] else None)

        # Two independent return visits. Neither may replace the championship
        # save used to continue Season through the International League.
        assert bracket[10966] is not None
        play(playoffs(), bracket[10966])
        team = play(tournament(), profile, slot=b'game_t.sav')
        assert team.contents()[b'game_s.sav']==profile.contents()[b'game_s.sav']
        second = play(rollover(), profile)
        play(restart(), second)
        for task in pending:
            task.result()
    print(f'Season passed across {frames_seen} frames and {taps_seen} taps.')
    # Independent copies for the two International League routes.
    return profile, team


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('apk', type=Path)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--arm', action='store_true', help='Compare every frame with the ARM library.')
    args = parser.parse_args()
    main(args.apk.resolve(), args.directory.resolve(), args.arm)
