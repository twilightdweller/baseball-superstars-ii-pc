"""Exercise the offline item shop, then let the original ARM game load the saves."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import zipfile

from test_boot import EPOCH_MS, Profile, load_dll, points, reference, resources
from test_display import start_display, touches
from test_exhibition import native
from test_modes import BATTER, PITCHER, SEASON
from test_profile import Store

# Role, opening input, stop before the first scheduled game, save file, icon order.
# Activate an unselected icon first and Agent last for the reward comparison.
CASES = {
    4: (BATTER, 1595, 'f9e5fe72a822007e', b'game_br.sav', (4,2,3,0,1)),
    3: (PITCHER, 2018, 'd43cb5c8efed8c38', b'game_pr.sav', (3,2,0,1)),
    2: (SEASON, 1239, '9847eba1b1394423', b'game_s.sav', (4,2,3,0,1)),
}
# Shop, first grant, duplicate, last grant, duplicate after restart, exit to management.
SCREENS = {
    4: ('abb22af3b61ba6f9','94760257dbbabf20','1616bcdb1be9c734',
        'bd0481b5fd45402a','a909b5db2dd90f5a','7790a4071bb7e518'),
    3: ('e454e65ea2a13b61','f21d8fa75f969b98','38d979f54eb4646c',
        '2e3ad9b783208b13','ec1144526c54a3e8','13a26af0a646eaf4'),
    2: ('01d79226b14ed137','aa66638c46567b23','76e53a24f481b18e',
        '7b7f78a56ecc7c17','7f7ca449763298ab','bf674fe4f3374c8c'),
}


def enter(role):
    return {150:(240,110), **({175:(169 if role==4 else 330,216)} if role!=2 else {})}


def inspect(apk, image, saved, role):
    """Open through the ARM main menu. Only the active character's data is loaded."""
    def check(arm, set_clock, callbacks, disk):
        start_display(arm)
        inputs = touches({125:(240,216), **enter(role)})  # Hidden team notification
        for i in range(246):
            set_clock(EPOCH_MS+55*i)
            if i in inputs:
                arm.call(0x186030, 0, 0, *inputs[i], 0)
            callbacks()
            arm.call(0x1876b8, 0, 0, 0)
        assert arm.word(0x1fc8f8)==role
        manager = arm.word(0x1fb7e0)
        options = arm.call(0x17ee70, manager)
        assert options and arm.call(0xd5650, options)==0
        assert arm.cpu.mem_read(options+112,10)==bytes([1])*10  # All ten Super Players
        assert arm.cpu.mem_read(options+514,2)==bytes([1,1])  # Agent and Heroes
        mode = arm.call(0x17f204, manager) if role==2 else arm.call(0x17f2d0, manager, role)
        assert mode
        # Immortality, Super Eagle, Top Negotiator, Awakening.
        expected = {4:[1,1,0,1], 3:[1,0,0,1], 2:[1,1,1,0]}
        assert arm.cpu.mem_read(mode+404,4)==bytes(expected[role])
        assert arm.cpu.mem_read(mode+376,1)==bytes([0 if role==3 else 99])

    reference(apk, image, saved.contents(), EPOCH_MS, 0, check)


def matches(play, apk, image, role, start, before_agent, complete, resume):
    # Same seed, same schedule and same input. Inspect the pitch locator,
    # the Super pitch count and the actual saved reward after the final out.
    game = {545:(438,259),560:(438,259),571:(459,301),591:(459,301),
            609:(459,301),680:(318,104)}
    if role==4:
        game.update({697:(222,150),704:(222,150),720:(222,150)})
        play(start, 755, {**enter(role),**game}, {755:'1f1faabd28407234'})
        play(complete, 755, {**resume,**game}, {755:'ce38909e62e0cec8'})
    if role==3:
        game[744] = (222,150)
        play(start, 751, {**enter(role),**game}, {751:'f58357c706c86d60'})  # Super x2
        for i in (751,824,897,995,1068,1183,1256,1329):
            game.update({i:(335,285),i+14:(211,174),i+23:(241,140)})
        game.update({988:(222,150),1176:(222,150),1416:(318,104),1421:(318,104),
                     1434:(222,150),1450:(222,150),1462:(433,264),1484:(433,264),
                     1499:(433,264)})
        for saved, reward, screen, final in (
            (before_agent, 10, '58b0f5c3ad7b831d', 'b84b2944684e42be'),
            (complete, 15, '7bdc4edd0ddfa611', 'c2306f2fa35aec95'),
        ):
            result = play(saved, 1508, {**resume,**game},
                          {751:'a55013c4458f4e87',1460:screen,1508:final})  # Super x6
            points(apk, image, result, reward)

def check(apk_path, directory, role):
    dll = load_dll(directory/'game-tests.dll')
    store = Store(directory)
    image = (directory/'program-data.bin').read_bytes()
    with TemporaryDirectory(dir=directory) as temp, zipfile.ZipFile(apk_path) as apk:
        files = resources(apk)

        def play(*args):
            return native(dll, image, files, *args)

        opening, end, digest, filename, icons = CASES[role]
        menu, success, owned, agent, again, back = SCREENS[role]
        start = play(Profile(), end, {i:t for i,t in opening.items() if i<end}, {end:digest})
        shop = {**enter(role),269:(327,261),298:(327,261),327:(425,262),356:(425,262)}
        taps = {**shop,385:(180,128),414:(350,166)}  # Two empty slots
        states = {385:None,443:None}
        for index, icon in enumerate(icons):
            i = 443+116*index
            button = (120+60*icon,84)
            taps.update({i:button,i+29:(241,217),i+58:button})
            if index+1<len(icons):
                taps[i+87] = (241,217)
            states.update({i+29:None,i+87:None})

        # Snapshot the actual save while each notification is still open.
        last = 443+116*(len(icons)-1)
        play(start, last+87, taps, {385:menu,472:success,530:owned,last+29:agent,
                                  last+87:{4:'33671cf0a3af7228',3:'6c1be4073e87eaf6',
                                           2:'7424a81b4739fdd3'}[role]}, states)
        previous = states[385].contents()
        assert previous==states[443].contents()
        for index, icon in enumerate(icons):
            i = 443+116*index
            current = states[i+29].contents()
            assert current.keys()==previous.keys()
            changed = {f for f in current if current[f]!=previous[f]}
            assert changed=={b'game_o.sav', b'game_rg.sav' if icon<2 else filename}, (icon,changed)
            assert current==states[i+87].contents()
            previous = current

        saved = store.round_trip(Path(temp)/'saves', states[last+29])
        inspect(apk, image, saved, role)
        resume = {125:(240,216),**shop,385:(119,84),414:(241,219),443:(23,305),472:(23,305)}
        reopened = {385:None,414:None}
        notice = '3d152c04dc1da2e1' if role==2 else '80827b66251e0557'
        play(saved, 537, resume, {125:notice,414:again,537:back}, reopened)
        assert reopened[385].contents()==reopened[414].contents()
        matches(play, apk, image, role, start, states[last-116+29], saved, resume)
        print(f'{filename.decode()} passed {len(icons)} item grants, duplicates and restart.')


if __name__=='__main__':
    apk, directory = map(Path, sys.argv[1:])
    with ProcessPoolExecutor(max_workers=3) as pool:
        jobs = [pool.submit(check, apk, directory, role) for role in CASES]
        for job in jobs:
            job.result()
