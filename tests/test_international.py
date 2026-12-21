"""Verify both International League brackets from an earned All Stars unlock."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path

from test_boot import EPOCH_MS, Profile, reference
from test_modes import goals, run_replays
from test_season import main as run_season
from test_tournament import ninth

SEASON = b'game_s.sav'
BRACKET = b'game_t.sav'
REOPEN = {150:(240,110)}


def points(apk, image, saved, amount):
    """Check the persisted balance through the original option reader."""
    def check(arm, *unused):
        options = arm.call(0x17ee70, arm.word(0x1fb7e0))
        assert options
        actual = arm.call(0xd5650, options)  # GetGPoint
        assert actual==amount, (actual, amount)

    reference(apk, image, saved.contents(), EPOCH_MS, 0, check)


def chance(start, last, speed=False):
    # Bracket, game information, optional speed arrow, then Chance Play taps.
    taps = {start:(240,290),start+32:(459,300)}
    if speed:
        taps[start+101] = (318,104)
    taps.update({i:(433,264) for i in range(start+109,last+1,15)})
    return taps


def season(apk, image, play, *, saved):
    # Start at the Season title, before collecting the first-place award.
    champion = Profile.from_buffer_copy(saved)
    semi, _ = play('Season, beat Dominica', 1545,
                   {150:(240,218),180:(240,110),**chance(278,1542,True)},
                   'd67a10842ced1f75', champion, 's',
                   {149:'8ea0394fbdabbcc8',278:'826c354870cca68f',379:'bd209f7bf22da8a3',
                    980:'35b95af036ed3251',1355:'f26a5a006804da7e'})
    points(apk, image, semi, 4717)

    # Two independent runs from the same semifinal. The first ends in the
    # bottom of the eleventh. The second advances to the final against Korea.
    play('Season, US wins 3-2 in eleven innings', 2215, {**REOPEN,**chance(269,2208)},
         'd2e7443ef9c6ccf8', semi, 's', {269:'ef85b342e37fa9e2',1620:'169e276b3a3f8b96',
                                         2140:'a6c3033394f20a25',2153:'722133603fa10ea5'})
    final, _ = play('Season, All Stars 3-1 US', 1541, {**REOPEN,**chance(270,1534,True)},
                    '2a7040081c5f455d', semi, 's',
                    {269:'ef85b342e37fa9e2',302:'68bab92a178b4985',1479:'0dc94ed64caa0c92'})
    taps = {**REOPEN,**chance(269,1953),1960:(240,290),1990:(240,218),2028:(240,218),
            2094:(433,264),2116:(433,264),2138:(433,264),2160:(240,218),
            **goals(2188),2298:(433,264),2320:(433,264)}
    year, _ = play('Season, All Stars 3-1 Korea and new goals', 2342, taps,
                        'dc9d3b67627ec360', final, 's', {
                            269:'68dd306bdeb96891',1898:'ce01066124306afa',1960:'8145b616569504cd',
                            1990:'59b50c9749dc066c',2028:'c53ed46a02b9518e',2062:'994281c6049b25b8',
                            2188:'c7ae63752dd2b2ed',2251:'c87ce53cc540449f'})
    points(apk, image, year, 5720)
    resumed, _ = play('Season, year two with International League rewards', 250, REOPEN,
                      '2e060e35bb10db33', year, 's', {149:'214383446f4c0b95'})
    points(apk, image, resumed, 5720)
    assert BRACKET not in resumed.contents()


def finish(advance, pitches, result, aims=((230,141),), buttons=((334,285),), delays=(9,),
           *, next_round=False):
    taps = {**REOPEN, **{i:(225,156) for i in advance}}
    for j, i in enumerate(pitches):
        taps[i] = buttons[j % len(buttons)]
        taps[i+14] = aims[j % len(aims)]
        taps[i+14+delays[j % len(delays)]] = (242,142)
    if result is not None:
        taps.update({result:(459,300),result+28:(459,300),result+56:(240,218)})
        if next_round:
            taps.update({result+i:(459,300) for i in (85,115,149)})
    return taps


def tournament(apk, image, play, *, saved):
    team = Profile.from_buffer_copy(saved)
    opening, _ = play('Tournament, All Stars against Korea', 450,
                      {**REOPEN,292:(240,290),321:(458,301),350:(458,301)},
                      '7b9fcc0d1278d15b', team, 't', {201:'f113e618527cee67',350:'944515d846f96db8'})
    quarter = ninth(apk, image, opening, 2002, 0, (0,2))
    taps = finish([298,312,458,914,1308,1428],
                  [319,348,465,534,638,707,776,921,990,1059,1147,1216,1315], 1442, next_round=True)
    taps[319] = (75,170)
    second, _ = play('Korea 0-2 All Stars, 1000 bonus', 1701, taps, '6f1f95765689ca29', quarter, 't',
                     {287:'0ef7f5acdb54600d',1442:'40373e710c03cee4',
                      1498:'a4c8f79ac83c7c99',1591:'027e9bdb13b07984'})
    points(apk, image, second, 5787)
    play('Reopen semifinal', 210, REOPEN, '631a03d46f4dde7e', second, 't',
         {149:'3acd7d984ba81857'}, read_only=True)

    semi = ninth(apk, image, second, 4004, 0, (4,5))
    taps = finish([298,312,537,762,985], [319,384,449,544,609,674,769,834,899], 999,
                  ((177,134),(285,177),(177,175),(289,136)), next_round=True)
    third, _ = play('US 4-5 All Stars, 1500 bonus', 1258, taps, '777ec949d0629bba', semi, 't',
                    {287:'8f3cbeb653408e9e',999:'c1cf09d10ed53406',
                     1055:'3c002bd419614711',1148:'d12749c13440489f'})
    points(apk, image, third, 7371)
    play('Reopen final', 210, REOPEN, '025d71779a7ba58a', third, 't',
         {149:'f49593be2fbcbf74'}, read_only=True)

    # Three different pitch sequences from the same bottom of the ninth.
    final = ninth(apk, image, third, 3003, 1, (5,4))
    taps = finish([298,312,430,619,880,1140,1323,1511],
                  [319,437,506,626,697,768,887,958,1029,1147,1216,1330], 1525,
                  ((207,150),(230,141),(236,185),(231,141)))
    lost, _ = play('Venezuela walk-off 7-5', 1617, taps, '72b843bbe9d48428', final,
                   observe={287:'2083771fc163e2a2',1295:'db804202e7c34d51',
                            1525:'a38c52dd76fa4220',1581:'b60f9716c8aa7776'}, removed=(BRACKET,))
    after_loss, _ = play('Eliminated, new tournament', 222, REOPEN, 'd293547cae61f7b0',
                         lost, observe={149:'72b843bbe9d48428'})
    points(apk, image, after_loss, 7411)

    taps = finish([298,312,439,588,946,1242,1400,1674,1688,1730],
                  [319,446,595,667,743,820,953,1067,1142,1249,1407,1478,1553], None,
                  ((197,151),(273,178),(201,193),(268,145)),
                  ((376,105),(334,285),(375,231),(385,170)), (8,9,10,9))
    taps.update({1771:(430,263),1835:(430,263)})
    tied, _ = play('Tie 5-5 in tenth', 1850, taps, 'a853d3529f4a8966', final, 't',
                   {1664:'ddbb68132a31edf0',1720:'b65001290b56ed0d'})
    play('Tenth after restart', 287, REOPEN, '9604372b4979e326', tied, 't')

    taps = finish([298,312,431,705,907,1230,1474],
                  [319,438,515,587,712,783,914,985,1061,1130,1237,1308,1384], 1488,
                  ((201,142),(274,144),(204,187),(240,155)),
                  ((334,285),(376,105),(376,231),(385,170)), (8,10,11,7))
    taps[1580] = (240,217)
    title, states = play('International League title and Venezuela unlock', 1620, taps,
                         '70af75013346b2fe', final, observe={
                             287:'2083771fc163e2a2',1488:'a4f0b329c959b669',
                             1516:'4ef3952faa05d9d5',1544:'269cc08d1106e872',
                             1580:'211ed77413ddf68f'}, removed=(BRACKET,))
    points(apk, image, title, 9439)
    # Recover the saved win even if the program closed before confirming it.
    won = states[1488]
    points(apk, image, won, 7439)
    claimed, _ = play('Reopen the saved victory and claim 2000', 356,
                      {**REOPEN,225:(240,290),263:(240,217),316:(240,217)},
                      '70af75013346b2fe', won, observe={
                          149:'b79d0c626896f253',207:'a3c92189d0c2650c',
                          263:'269cc08d1106e872',316:'211ed77413ddf68f'}, removed=(BRACKET,))
    points(apk, image, claimed, 9439)
    fresh, _ = play('New competition without a second payout', 246, {**REOPEN,185:(335,212)},
                    '8d34ca9841675bd8', claimed, observe={149:'70af75013346b2fe',185:'5b8c4101ef385f2f'})
    points(apk, image, fresh, 9439)
    for profile in (after_loss, title, claimed, fresh):
        assert SEASON in profile.contents() and profile.contents()[SEASON]==team.contents()[SEASON]
        assert BRACKET not in profile.contents()


def main(apk, directory):
    champion, team = run_season(apk, directory, False)
    with ProcessPoolExecutor(max_workers=2) as pool:
        jobs = [pool.submit(run_replays, apk, directory/'game-tests.dll', directory,
                            partial(route, saved=bytes(profile)))
                for route, profile in ((season,champion),(tournament,team))]
        visits = [case for job in jobs for case in job.result()[1]]
    frames = sum(v['frames'] for v in visits)
    taps = sum(v['taps'] for v in visits)
    print(f'International League passed across {len(visits)} visits, {frames} frames and {taps} taps.')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('apk', type=Path)
    parser.add_argument('directory', type=Path)
    args = parser.parse_args()
    main(args.apk.resolve(), args.directory.resolve())
