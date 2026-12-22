"""Play the first My League year of both careers from the original intro through renewal."""
import ctypes as C
from concurrent.futures import ProcessPoolExecutor
import hashlib
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import zipfile

from test_boot import EPOCH_MS, Profile, load_dll, reference, resources
from test_careers import BAT, PITCH, SELECT, advance, pitcher_opening
from test_display import PIXELS, start_display, touches
from test_exhibition import native
from test_modes import BATTER, goals
from test_profile import Store

# Scheduled games completed, frames since startup, final RGB565 digest.
# The last session includes the awards, playoffs and contract negotiation.
SESSIONS = {
    BAT: [(9,8951,'85f7fdae20e5c28a'), (18,10646,'86acc75bf769f83a'),
          (27,9816,'701ada4f55f752ae'), (36,11495,'a9a707520a8ab191'),
          (45,15942,'f4d6711fb5249d35')],
    PITCH: [(6,8227,'a975f1cc3f7570c3'), (9,5466,'4a73f0781cb43833'),
            (18,19463,'b99c44427166db53'), (27,17491,'f4f461118961eaaa'),
            (36,17983,'8e69ce4f4aedee22'), (45,18235,'97f0024935816c5b')],
}

# Observe the translated draw handlers after each frame. The last applicable
# handler takes precedence, e.g. a scoreboard on top of the simulation.
DRAW = {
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


def play(dll, image, files, saved, role, previous_day, session):
    day, frames, digest = session
    hits = (C.c_ubyte*(0x1c0000//16))()
    pixels = (C.c_uint16*PIXELS)()
    events = touches({150:(240,110),175:SELECT[role]})
    last, entered, results = 175, 200, 0
    previous = None
    playoffs = renewing = False

    def tap(i, x, y):
        nonlocal last
        assert i>last+1 and i+1<frames
        events[i], events[i+1] = (23,x,y), (24,x,y)
        last = i

    program = dll.bs2_program_open(image, len(image), files, len(files), 0, EPOCH_MS, saved)
    assert program
    try:
        assert dll.bs2_program_start(program, 480, 320)==0
        for i in range(frames):
            if i in events:
                assert dll.bs2_program_touch(program, *events[i])==0, (role,day,i)
            assert dll.bs2_program_render(program, EPOCH_MS+i*55, pixels, PIXELS)==0, (role,day,i)
            n = i+1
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
                if scene=='international':
                    # This handler reappears between lines of dialogue.
                    # Schedule the complete renewal sequence on first entry.
                    assert day==45 and playoffs and n==frames-1173, (day,n,frames)
                    events.update(touches(renewal(n)))
                    renewing = True
                    continue
            t = n-entered
            if n<=last+1:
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
            elif scene in ('result','evaluation','playoff intro','goals','award','mvp') and t%15==10:
                tap(n,433,264)
            elif scene=='menu' and t%15==7:
                tap(n,*((41,241) if t==67 else (241,218) if t in (112,157) else (438,259)))
        assert renewing==(day==45)
        expected = day-previous_day+(5 if day==45 and role==BAT else 0)
        assert results==expected, (role,day,results,expected)
        actual = hashlib.sha256(pixels).hexdigest()[:16]
        assert actual==digest, (role,day,actual,digest)
        out = Profile()
        assert dll.bs2_program_save(program,out)==0
        return out
    finally:
        dll.bs2_program_close(program)


def year_two(apk, dll, image, files, store, path, role, saved):
    resume = {150:(240,110),175:SELECT[role]}
    if role==PITCH:
        # Reopen after choosing a pitching position and set the new goals.
        taps = {**resume,**advance(275,355,20),355:(145,80),366:(145,111),
                377:(145,141),395:(240,277),442:(161,218),**advance(490,650,20)}
        saved = native(dll, image, files, store.round_trip(path, saved), 662, taps,
                       {269:'559026a955797d88',662:'b52c12af4c7ae884'})
    screen = 'ac36ba06335a7f87' if role==BAT else '1700d3fed11d99f8'
    saved = native(dll, image, files, store.round_trip(path, saved), 269, resume, {269:screen})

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
        assert arm.call(0xdfd54, league)==1  # Year and game are zero based.
        assert arm.call(0xdfd5c, league, 0)==0
        assert arm.call(0xdef78, mode)==22  # Salary in hundreds.
        assert arm.call(0xd5650, options)==(10 if role==BAT else 1280)

    reference(apk, image, saved.contents(), EPOCH_MS, 0, read)
    print(f'Role {role} reopened year two and retained its earnings.', flush=True)


def check(apk_path, directory, role):
    dll = load_dll(directory/'game-tests.dll')
    dll.bs2_test_take_coverage.argtypes = [C.c_void_p, C.c_void_p]
    dll.bs2_test_take_coverage.restype = None
    image = (directory/'program-data.bin').read_bytes()
    store = Store(directory)
    with TemporaryDirectory(dir=directory) as temp, zipfile.ZipFile(apk_path) as apk:
        files = resources(apk)
        path = Path(temp)/'saves'
        if role==BAT:
            saved = native(dll, image, files, Profile(), 3108, BATTER, {3108:'916a0835972c8c7a'})
        else:
            saved = native(dll, image, files, Profile(), 5610, pitcher_opening(), {5610:'5e367bdc7e438741'})
        day = 1
        for session in SESSIONS[role]:
            current = store.round_trip(path, saved)
            saved = play(dll, image, files, current, role, day, session)
            day = session[0]
            print(f'Role {role}, day {day}, {session[1]} frames passed.', flush=True)

        year_two(apk, dll, image, files, store, path, role, saved)


if __name__=='__main__':
    apk, directory = map(Path, sys.argv[1:])
    with ProcessPoolExecutor(max_workers=2) as pool:
        jobs = [pool.submit(check, apk, directory, role) for role in (BAT,PITCH)]
        for job in jobs:
            job.result()
