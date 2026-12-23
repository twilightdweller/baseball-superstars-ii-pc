"""Play My League from a new career or a verified annual test save."""
import argparse
import ctypes as C
from concurrent.futures import ProcessPoolExecutor
import hashlib
import struct
from pathlib import Path
from tempfile import TemporaryDirectory
import zipfile

from league_raster import raster_mask, render_pixels
from test_boot import EPOCH_MS, Profile, load_dll, points, reference, resources
from test_careers import BAT, PITCH, SELECT, advance, pitcher_opening
from test_display import PIXELS, start_display, touches
from test_exhibition import native
from test_modes import BATTER, PITCH_MISSION, goals
from test_profile import Store
from test_retirement import HALL, ROLE, SLOT, batting_mission_inputs, check_profile

# Scheduled games completed, frames since startup, final RGB565 digest and profile digest.
# The last session includes the awards, playoffs and contract negotiation.
SESSIONS = {
    BAT: [(9,8951,'85f7fdae20e5c28a','dea52fe903de613f'), (18,10646,'86acc75bf769f83a','d21c82751f181a52'),
          (27,9816,'701ada4f55f752ae','d5422548b6c107fc'), (36,11495,'a9a707520a8ab191','543a733c7e4a0804'),
          (45,15942,'f4d6711fb5249d35','61580040670c500f')],
    PITCH: [(6,8227,'a975f1cc3f7570c3','df2f974e86b9c7c8'), (9,5466,'4a73f0781cb43833','cefdeb29ec163868'),
            (18,19463,'b99c44427166db53','56c9e119fa40ce9a'), (27,17491,'f4f461118961eaaa','34fdc9828903a534'),
            (36,17983,'8e69ce4f4aedee22','6e98048d6039768f'), (45,18235,'97f0024935816c5b','e32dfe75d67235c1')],
}

# The profile hashes come from fully rendered Windows replays. A pixel-skipping
# session can validate saves but cannot validate even the final screen because
# the game caches previously drawn images.
def profile_digest(saved):
    h = hashlib.sha256()
    for name, data in sorted(saved.contents().items()):
        h.update(name+b'\0'+struct.pack('<I', len(data))+data)
    return h.hexdigest()[:16]


# Observe the translated draw handlers after each frame. The last applicable
# handler takes precedence, e.g. a scoreboard on top of the simulation.
DRAW = {
    0x147b10:'review', 0x147b48:'salary', 0x147be4:'ending', 0x147c9c:'event complete', 0x147cbc:'event',
    0x147b2c:'goals', 0x147b64:'mvp', 0x147b80:'award', 0x147b9c:'international',
    0x147bb8:'playoff intro', 0x147c4c:'playoffs', 0x147fac:'menu',
    0x147fd4:'evaluation', 0x147fe4:'schedule', 0x153514:'matchup',
    0x1725d0:'defense mission', 0x175b4c:'simulation', 0x17739c:'result',
    0x1773e0:'board', 0x17ccc4:'relief', 0x17cd34:'mission', 0x17cfbc:'bat mission',
    0x17d004:'pitch', 0x17d55c:'aim', 0x17d75c:'choose pitch', 0x17d7b8:'player',
}


def renewal(n):
    # Dismiss the international results, accept the offer, then start the
    # new season. Pitchers have an extra position choice before goal setting.
    return {**{n+i:(447,256) for i in (220,249,278)},
            n+307:(240,294),n+338:(460,303),n+373:(240,218),
            **{n+i:(443,259) for i in range(408,696,16)}, n+698:(144,239),
            **advance(n+724,n+884,20),**goals(n+884),**advance(n+993,n+1161,21)}


def off_season(n):
    """In years without an international event the coach opens negotiations directly."""
    return {**advance(n+220,n+400,20),n+400:(144,239),**advance(n+426,n+586,20),
            **goals(n+586),**advance(n+695,n+863,21)}


def play(dll, image, files, saved, role, previous_day, session, mask=None, year=1):
    day, frames, digest, expected_save = session
    hits = (C.c_ubyte*(0x1c0000//16))()
    pixels = (C.c_uint16*PIXELS)()
    events = touches({150:(240,110),175:SELECT[role]})
    last, entered, results = 175, 200, 0
    previous = None
    playoffs = renewing = False
    review = False

    def tap(i, x, y):
        nonlocal last
        assert i>last+1 and i+1<frames
        events[i], events[i+1] = (23,x,y), (24,x,y)
        last = i

    program = dll.bs2_program_open(image, len(image), files, len(files), 0, EPOCH_MS, saved)
    assert program
    try:
        assert dll.bs2_program_start(program, 480, 320)==0
        if mask is not None:
            render_pixels(dll, program, mask, False)
        for i in range(frames):
            if i==frames-64 and mask is not None:
                render_pixels(dll, program, mask, True)
            if i in events:
                assert dll.bs2_program_touch(program, *events[i])==0, (role,day,i)
            assert dll.bs2_program_render(program, EPOCH_MS+i*55, pixels, PIXELS)==0, (role,day,i)
            n = i+1
            if n==frames:
                break
            if n<200 or renewing:
                continue
            dll.bs2_test_take_coverage(program, hits)
            if n==200:
                continue
            scene = next((DRAW[a] for a in reversed(DRAW) if hits[a>>4] & (1<<((a>>1)&7))), None)
            if scene!=previous:
                entered, previous = n, scene
                if scene=='result':
                    results += 1
                if scene=='playoffs' and not playoffs:
                    assert day==45 and results==day-previous_day
                    playoffs = True
                if scene in ('international','salary') and year<6:
                    assert day==45 and playoffs, (year,day,n,scene)
                    # The same handler can reappear between lines of dialogue.
                    national = scene=='international'
                    end = n+(1173 if national else 877)
                    assert end<=frames and (year>1 or end==frames), (year,day,n,scene)
                    frames = end
                    events.update(touches(renewal(n) if national else off_season(n)))
                    renewing = True
                    continue
            t = n-entered
            # The recorded second season paused for seven frames on the
            # standings after the ninth result. Preserve the match seeds.
            if year==2 and scene=='schedule' and results==9:
                t -= 7
            # After five renewals these players face dismissal. Reopen the
            # postseason save to exercise both answers to the coach's offer.
            if scene in ('review','international') and t==216:
                assert year>=6 and day==45 and playoffs, (role,year,scene)
                review = True
                break
            if t>600:
                raise AssertionError(('no progress',role,year,results,scene,n))
            if t<0 or n<=last+1:
                continue
            if scene in ('schedule','matchup','playoffs') and t%18==9:
                tap(n,459,301)
            elif scene=='relief' and t%17==6:
                tap(n,*((160,219) if t%34==23 else (446,258)))
            elif scene in ('player','board','mission','defense mission','bat mission') and t%16==5:
                tap(n,*((239,216) if t in (37,69,101,133,165) else (222,150)))
            elif scene=='simulation' and t==2:
                tap(n,318,104)
            elif scene=='pitch' and role==BAT and t==25:
                tap(n,430,263)
            elif scene=='choose pitch' and role==PITCH and t%29==5:
                tap(n,335,285)
                tap(n+14,211,174)
                tap(n+23,241,140)
            elif scene=='aim' and role==PITCH and t>=30 and t%13==4:
                tap(n,239,145)
            elif scene in ('result','evaluation','event','event complete','playoff intro','goals','award','mvp') and t%15==10:
                tap(n,433,264)
            elif scene=='menu' and t%15==7:
                tap(n,*((41,241) if t==67 else (241,218) if t in (112,157) else (438,259)))
        assert (renewing or review)==(day==45)
        if year==1:
            expected = day-previous_day+(5 if day==45 and role==BAT else 0)
            assert results==expected, (role,day,results,expected)
        if digest and mask is None:
            actual = hashlib.sha256(pixels).hexdigest()[:16]
            assert actual==digest, (role,day,actual,digest)
        if year>1:
            print(f'{ROLE[role]}, year {year}, {results} results, {n} frames.', flush=True)
        out = Profile()
        assert dll.bs2_program_save(program,out)==0
        if expected_save:
            actual = profile_digest(out)
            assert actual==expected_save, (role, day, actual, expected_save)
        return out, review
    finally:
        dll.bs2_program_close(program)


# Each entry describes the saved start of the following season. The original
# library must agree on the salary (hundreds) and G Points after reopening it.
ANNUAL = {
    BAT: [
        ('61580040670c500f',22,10), ('7014ab835b189ad9',23,35),
        ('63879f51d01878f2',24,60), ('58f6030f15e46d1e',25,65),
        ('2ba0babc8a5e2239',26,75), ('ca1bf522001879ae',26,30090),
        ('ef03e0b1d996cb24',26,20118), ('41caf053b9464301',26,10123),
        ('99c6d420ee38c42b',26,141),
        ('f761fd797e1372f7',26,30171),
    ],
    PITCH: [
        ('ab6e88d2d472a1f1',22,1280), ('6e627e879f4098a7',23,2058),
        ('61dfbf94b76f06f8',24,2821), ('5102269fad6b1bd3',25,3605),
        ('10912d7d1b8cad05',26,3739), ('662acc13bbfb65f9',26,33896),
        ('c81011b0772b1d7b',26,24091),
        ('6e181d8aeb161d10',26,14293),
        ('cfb962795f053f62',26,4416),
        ('afdebb510c21ed91',26,34568),
    ],
}


def verify_year(apk, dll, image, files, role, restored, year, alternate=None):
    expected, pay, total = ANNUAL[role][year-1]
    if alternate:
        expected = alternate
    actual = profile_digest(restored)
    assert actual==expected, (ROLE[role],year+1,actual,expected)
    resume = {150:(240,110),175:SELECT[role]}
    screen = 'ac36ba06335a7f87' if role==BAT else '1700d3fed11d99f8'
    native(dll, image, files, restored, 269, resume, {269:screen if year==1 else ''})

    def read(arm, set_clock, callbacks, disk):
        start_display(arm)
        inputs = touches(resume)
        for i in range(246):
            set_clock(EPOCH_MS+55*i)
            if i in inputs:
                arm.call(0x186030, 0, 0, *inputs[i], 0)
            callbacks()
            arm.call(0x1876b8, 0, 0, 0)
        assert arm.word(0x1fc8f8)==role
        manager = arm.word(0x1fb7e0)
        league = arm.call(0x17f5b0, manager, role)
        mode = arm.call(0x17f2d0, manager, role)
        options = arm.call(0x17ee70, manager)
        assert league and mode and options
        assert arm.call(0xdfd54, league)==year  # Year and game are zero based.
        assert arm.call(0xdfd5c, league, 0)==0
        salary = arm.call(0xdef78, mode)
        balance = arm.call(0xd5650, options)
        assert (salary,balance)==(pay,total), (role,year,salary,balance)
        print(f'{ROLE[role]} loaded year {year+1}, salary {salary*100}, {balance} G Points.', flush=True)

    reference(apk, image, restored.contents(), EPOCH_MS, 0, read)


def postseason(role, year):
    """Open the playoff results and reach the dismissal dialogue."""
    if year%2:
        # The international competition follows the playoffs in odd years.
        taps = {150:(240,110),175:SELECT[role],405:(460,302),475:(460,302),
                546:(239,217),602:(447,256),631:(240,294),662:(460,303),697:(240,218)}
        offer = 813
    else:
        taps = {168:(240,110),193:SELECT[role],319:(460,302),389:(460,302),460:(239,217)}
        offer = 574
    taps.update({offer-58:(436,258),offer-29:(436,258)})
    return taps, offer


def accept(offer):
    return {offer:(158,218),**advance(offer+36,offer+176,20),**goals(offer+176),
            **advance(offer+285,offer+453,21)}


def dismissal(apk, dll, image, files, store, path, role, saved, year):
    taps, offer = postseason(role, year)
    if year==6 and role==BAT:
        # Branch from the same 90-point save. Declining keeps the ending
        # across a restart. The other branch visits the store via the prompt.
        declined = native(dll, image, files, saved, 738, {**taps,574:(321,218),628:(236,219)},
                          {628:'451fd7895cfeb135',738:'53517da2b4ea3fd1'})
        ended = store.round_trip(path, declined)
        points(apk, image, ended, 90)
        native(dll, image, files, ended, 239, {150:(240,110),175:SELECT[role]},
               {239:'a3e279a49276877e'})
        visit = {**taps,574:(158,218),628:(158,218),657:(149,178),694:(432,265),**accept(790)}
        retry = native(dll, image, files, saved, 1261, visit,
                       {628:'2552c331c387364e',657:'9cd59b22fb608c38',
                        790:'d9df79d5ec594184',1261:'275e89bfd5e22682'})
        verify_year(apk, dll, image, files, role, store.round_trip(path, retry), year,
                    '2556bdbe06826a29')
    if year in (6,10):
        # Four continuations per 40,000-point visit to the free menu.
        taps.update({125:(430,8),139:(149,178)})
    end = offer+471
    return native(dll, image, files, saved, end, {**taps,**accept(offer)},
                  {offer:'16d5656fe5dadad2',end:''})


RETIREMENT = {
    BAT: (30176,'b79074632f3570c6','5a86d3ad7ec1b2f5'),
    PITCH: (34717,'b79074632f3570c6','55f7fe9364296afa'),
}


def retire(apk, dll, image, files, store, path, role, saved):
    # In year eleven the same coach dialogue leads to the retirement party.
    # Advance the story, let the credits finish, and confirm registration.
    taps, party = postseason(role, 11)
    taps.update({party:(240,155),1050:(240,155),1280:(240,155),2880:(235,165),
                 2920:(239,217),2960:(157,217),3000:(239,217)})
    before, unlock, menu = RETIREMENT[role]
    check_profile(apk, image, saved, before)
    states = {2960:None,3000:None}
    registered = native(dll, image, files, saved, 3085, taps,
                        {2920:'f12a6a88b570cc42',2960:'ee1689c63a634f35',3000:unlock,3085:menu},
                        states)
    check_profile(apk, image, states[2960], before+6000)
    assert states[2960].contents()[HALL]==saved.contents()[HALL]
    remaining = before+6000-30000
    check_profile(apk, image, states[3000], remaining, role)
    assert SLOT[role] in states[3000].contents() and SLOT[role] not in registered.contents()
    member = store.round_trip(path, registered)
    check_profile(apk, image, member, remaining, role)
    print(f'{ROLE[role]} registered after year 11 with {remaining} G Points.', flush=True)
    return member


def batting_progress(apk, dll, image, files, store, path, member):
    # Repeat the two wins from test_retirement with the player who just retired.
    select, first, second = batting_mission_inputs()
    one = native(dll, image, files, member, 1493, first, {1493:'9f57522ca072fe7a'})
    one = store.round_trip(path, one)
    check_profile(apk, image, one, 6676, BAT)
    native(dll, image, files, one, 276, {**select,252:(120,104)},
           {252:'06f29f883533582a',276:'d31122aaa9a2a39f'})
    two = native(dll, image, files, one, 1028, second, {1028:'eb15ee76cca7fa49'})
    two = store.round_trip(path, two)
    opened = native(dll, image, files, two, 276, {**select,252:(180,104)},
                    {252:'3d31b43b08f7b11c',276:'a455793e6de7af68'})
    assert member.contents()[HALL]==opened.contents()[HALL]
    check_profile(apk, image, opened, 7176, BAT)
    print('Mission 3 available with two wins and 7,176 G Points.', flush=True)


def pitching_mission(apk, dll, image, files, store, path, member):
    # Start with the Super pitch inputs from the short mission test. This
    # pitcher still needs two outs, so finish the ninth with normal pitches.
    taps = {i:xy for i,xy in PITCH_MISSION.items() if i<485}
    for i in range(485,1800,119):
        taps.update({i:(75,170),i+15:(230,141),i+24:(241,147),
                     i+74:(430,265)})
        if i+97<1890:
            taps[i+97]=(217,140)
    taps.update({2006:(222,150),2250:(222,150)})
    for i in (1896,2013,2086,2159,2257):
        taps.update({i:(335,285),i+14:(211,174),i+23:(241,140)})
    won = native(dll, image, files, member, 2407, taps,
                 {485:'b1f666752f395826',1675:'34b6b94c75d5e23e',2407:'803a096ec875db74'})
    restored = native(dll, image, files, store.round_trip(path, won), 276,
                      {150:(240,110),174:(332,213),214:(135,180),252:(120,104)},
                      {252:'7a339634dfc1a2d7',276:'589f2e52536c8bc1'})
    assert member.contents()[HALL]==restored.contents()[HALL]
    check_profile(apk, image, restored, 11217, PITCH)
    print('Pitching Mission 2 available with one win and 11,217 G Points.', flush=True)


def next_year(apk, dll, image, files, store, path, role, saved, year):
    if role==PITCH:
        # Reopen after choosing a pitching position and set the new goals.
        taps = {150:(240,110),175:SELECT[role],**advance(275,355,20),355:(145,80),366:(145,111),
                377:(145,141),395:(240,277),442:(161,218),**advance(490,650,20)}
        saved = native(dll, image, files, store.round_trip(path, saved), 662, taps,
                       {269:'559026a955797d88',662:'b52c12af4c7ae884'} if year==1 else {662:''})
    restored = store.round_trip(path, saved)
    verify_year(apk, dll, image, files, role, restored, year)
    return restored


def first_year(dll, image, files, store, path, role, mask):
    if role==BAT:
        saved = native(dll, image, files, Profile(), 3108, BATTER, {3108:'916a0835972c8c7a'})
    else:
        saved = native(dll, image, files, Profile(), 5610, pitcher_opening(), {5610:'5e367bdc7e438741'})
    day = 1
    for session in SESSIONS[role]:
        current = store.round_trip(path, saved)
        saved, review = play(dll, image, files, current, role, day, session, mask)
        assert not review
        day = session[0]
        print(f'{ROLE[role]}, day {day}, {session[1]} frames passed.', flush=True)
    return saved


def check(apk_path, directory, role, first, last, fast):
    dll = load_dll(directory/'game-tests.dll')
    dll.bs2_test_take_coverage.argtypes = [C.c_void_p, C.c_void_p]
    dll.bs2_test_take_coverage.restype = None
    image = (directory/'program-data.bin').read_bytes()
    store = Store(directory)
    cache = directory/'league-tests'/ROLE[role].lower()
    cache.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=directory) as temp, zipfile.ZipFile(apk_path) as apk:
        files = resources(apk)
        path = Path(temp)/'saves'
        mask = raster_mask(apk) if fast else None
        if first>1:
            checkpoint = cache/f'year-{first}'
            if not checkpoint.is_dir():
                raise FileNotFoundError(f'Play through year {first-1} first to create {checkpoint}')
            with store.opened(checkpoint) as handle:
                saved = store.current(handle)
            verify_year(apk, dll, image, files, role, saved, first-1)
        for year in range(first,last+1):
            if year==1:
                saved = first_year(dll, image, files, store, path, role, mask)
            else:
                session = (45,200000,None,None)
                saved, review = play(dll, image, files, saved, role, 0, session, mask, year)
                assert review==(year>=6), (role,year,review)
                if review:
                    saved = store.round_trip(path, saved)
                    if year==11:
                        member = retire(apk, dll, image, files, store, path, role, saved)
                        if role==BAT:
                            batting_progress(apk, dll, image, files, store, path, member)
                        else:
                            pitching_mission(apk, dll, image, files, store, path, member)
                        return
                    saved = dismissal(apk, dll, image, files, store, path, role, saved, year)
            saved = next_year(apk, dll, image, files, store, path, role, saved, year)
            # Only keep an annual checkpoint after both runtimes have opened it.
            saved = store.round_trip(cache/f'year-{year+1}', saved)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('apk', type=Path)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--role', choices=('both','batter','pitcher'), default='both')
    parser.add_argument('--start-year', type=int, choices=range(1,12), default=1,
                        help='Resume a verified annual test save instead of playing earlier seasons.')
    parser.add_argument('--through-year', type=int, choices=range(1,12),
                        help='Last season to play, inclusive. Defaults to the starting year.')
    parser.add_argument('--fast', action='store_true', help='Omit intermediate raster writes in the test DLL.')
    args = parser.parse_args()
    last = args.through_year or args.start_year
    if last<args.start_year:
        parser.error('--through-year must be at least --start-year')
    roles = [r for r in (BAT,PITCH) if args.role in ('both', ROLE[r].lower())]
    with ProcessPoolExecutor(max_workers=len(roles)) as pool:
        jobs = [pool.submit(check, args.apk, args.directory, role, args.start_year, last, args.fast)
                for role in roles]
        for job in jobs:
            job.result()
