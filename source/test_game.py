"""Compare the fixed-matchup game with the APK at the pitch and play boundaries."""
import ctypes as C
import struct
import sys
import zipfile
from pathlib import Path

from unicorn.arm_const import UC_ARM_REG_R6, UC_ARM_REG_PC
from extract_simulation import ATT_ENTRY, GAME, PLAY, RUNNER_MGR, SEED, SIM, machine
from test_simulation import arm_pitch
from extract_walk import bases, take_four
from extract_batted_flight import DEFENSE


class AtBat(C.Structure):
    _fields_ = [('play', C.c_ubyte*0x180)] + [(k, C.c_ubyte) for k in
                 ('slot', 'reserved', 'next_slot', 'action', 'first', 'second', 'third')]


class Game(C.Structure):
    _fields_ = [('data', C.c_void_p), ('size', C.c_size_t), ('seed', C.c_uint32)] + [
        (k, C.c_uint) for k in ('home_slot', 'runs', 'hits', 'hr', 'walks', 'k', 'pa', 'pitches')]


dll = C.CDLL(sys.argv[2])
data = (Path(sys.argv[3])/'match.bin').read_bytes()
image = (Path(sys.argv[3])/'field-native.bin').read_bytes()
U = C.c_uint32
P = C.POINTER
game, ab = Game(), AtBat()
pair = [P(Game), P(AtBat)]
dll.bs2_game_start.argtypes = pair+[C.c_void_p, C.c_size_t, U]
dll.bs2_game_next.argtypes = pair+[C.c_void_p, C.c_size_t]
dll.bs2_game_judged.argtypes = pair
dll.bs2_game_target.argtypes = pair+[P(U), P(C.c_int)]
dll.bs2_game_contact.argtypes = pair+[C.c_int, P(U)]
dll.bs2_game_score.argtypes = dll.bs2_game_switch.argtypes = [P(C.c_ubyte)]
dll.bs2_game_score.restype = None


def reset(seed=1):
    assert dll.bs2_game_start(game, ab, data, len(data), seed) == 0


def targets(z):
    a = machine(z)
    cpu = a.cpu
    # CPitchPattern and CArray, including byte offsets for getInt.
    pattern, table, arr = 0x642000, 0x643000, 0x644000
    a.put(0x1fc878,pattern)
    a.put(pattern+4,table)
    a.put(table+8,9)
    a.put(table+0xc,arr)
    a.put(table+0x10,9)
    a.put(table+0x14,arr+1)
    a.put(table+0x18,table+0x30)
    cpu.mem_write(table+0x30,bytes(range(9)))
    cpu.mem_write(arr,z.read('assets/data/pitchpattern_normal.arr'))
    a.put(GAME+0x1f4,RUNNER_MGR)
    n = 0
    kinds = set()

    def stop_pickoff(cpu, pc, size, context):
        nonlocal picked
        picked = True
        cpu.reg_write(UC_ARM_REG_PC, a.stop+1)

    a.hook(0x172f0e, stop_pickoff)
    for runners in range(4):
        if runners:
            a.call(0xec2ec, SIM, 1)
        a.put(0x1f9d24, runners)
        for slot in range(2):
            cpu.mem_write(ATT_ENTRY+0x32, bytes([slot]))
            reset()
            ab.slot = slot
            ab.first, ab.second, ab.third = (int(runners>i) for i in range(3))
            for count in range(36):
                key = bytes([count%3, count//3%4, count//12])
                ab.play[4:7] = key
                cpu.mem_write(PLAY+4, key)
                for initial in (1, 2, 3, 5, 9, 32, 0x123456, 0xffffffff):
                    a.put(SEED, initial)
                    point = (C.c_int*2)()
                    seed = U(initial)
                    kind = dll.bs2_game_target(game, ab, seed, point)
                    kinds.add(kind)
                    picked = False
                    a.call(0x172c6c, GAME)
                    assert picked == (kind==4), (slot, runners, key, initial, kind, picked)
                    if not picked:
                        x, y = struct.unpack('<ii', cpu.mem_read(GAME+0x33c, 8))
                        assert list(point)==[x, y+11], (slot, runners, key, initial, kind, list(point), x, y)
                    assert seed.value == a.word(SEED), (slot, runners, key, initial, kind)
                    n += 1
    assert kinds == set(range(5)), kinds
    print(f'{n} pitch decisions and RNG states matched, kinds {sorted(kinds)}')


def contacts(z):
    a = machine(z)
    cpu = a.cpu

    def inject(cpu, pc, size, context):
        # After BattingProcess returns, supply the live contact and its RNG.
        r = cpu.reg_read(UC_ARM_REG_R6)
        cpu.mem_write(r+6, bytes([1]))
        a.put(r+8, pattern)
        a.put(SEED, initial)

    a.hook(0xec586, inject)
    n = 0
    outcomes = set()
    for slot in range(2):
        cpu.mem_write(ATT_ENTRY+0x32, bytes([slot]))
        for mask in range(8):
            for outs in range(3):
                for pattern in (0, 3, 9, 15, 18, 21):
                    for initial in (1, 3, 5, 12, 32, 48, 0x80003246):
                        reset()
                        ab.slot = slot
                        ab.play[4:7] = [outs, 1, outs]
                        cpu.mem_write(PLAY, bytes(ab.play))
                        cpu.mem_write(ATT_ENTRY+0x295, bytes(1))
                        a.call(0xc84d4, RUNNER_MGR)
                        # Create the requested occupied bases by hitting into the gaps.
                        order = [i+1 for i in range(3) if mask & (1<<i)]
                        for i in reversed(range(len(order))):
                            a.call(0xec2ec, SIM, order[i]-(order[i-1] if i else 0))
                        ab.first, ab.second, ab.third = (7 if mask & (1<<i) else 0 for i in range(3))
                        assert tuple(map(bool, bases(a))) == tuple(map(bool, (ab.first, ab.second, ab.third)))
                        a.put(SEED, 1)
                        a.call(0xec3e4, SIM)
                        seed = U(initial)
                        result = dll.bs2_game_contact(game, ab, pattern+initial%3, seed)
                        outcomes.add(result)
                        expected = (tuple(cpu.mem_read(PLAY+4, 3)), cpu.mem_read(PLAY+0x142, 1)[0],
                                    tuple(map(bool, bases(a))), a.word(SEED), cpu.mem_read(ATT_ENTRY+0x295, 1)[0])
                        actual = (tuple(ab.play[4:7]), ab.play[0x142],
                                  tuple(map(bool, (ab.first, ab.second, ab.third))), seed.value, ab.reserved)
                        assert actual == expected, (slot, mask, outs, pattern, initial, result, actual, expected)
                        n += 1
    assert outcomes == set(range(8)), outcomes
    print(f'{n} contact resolutions matched across every base mask and out count')


def walks(z):
    # Seed runners on separated bases, then play ball four through the
    # original live defense. Check the identities of the runners who hold.
    for mask in (2, 4, 5, 6):
        a = machine(z)
        reset()
        order = [i+1 for i in range(3) if mask & (1<<i)]
        for i in reversed(range(len(order))):
            a.call(0xec2ec, SIM, order[i]-(order[i-1] if i else 0))
        before = bases(a)
        slots = {obj: i+2 for i, obj in enumerate(before) if obj}
        ab.first, ab.second, ab.third = (slots.get(obj, 0) for obj in before)
        take_four(a)
        a.call(0xad114, DEFENSE)
        for tick in range(200):
            if a.call(0xad5b4, DEFENSE):
                break
        else:
            raise RuntimeError('walk did not finish')
        ab.play[11], ab.play[5], ab.reserved = 3, 4, 1
        assert dll.bs2_game_judged(game, ab)==8
        expected = tuple(slots.get(obj, 1) if obj else 0 for obj in bases(a))
        assert (ab.first, ab.second, ab.third)==expected
        assert ab.play[0x142]==a.cpu.mem_read(PLAY+0x142,1)[0]
    print('All four walks with a gap matched live runner identities and score')


def home_turns(z):
    a = machine(z)
    cpu = a.cpu
    skipped = walkoffs = advanced = finals = 0
    for inning, away, home in ((8, 1, 2), (9, 0, 1), (9, 3, 3), (10, 3, 2),
                                (14, 3, 3), (19, 4, 3), (32, 4, 4)):
        for slot in range(9):
            seed = (inning*0x13579bdf+slot*0x98765431) & 0xffffffff
            reset(seed)
            game.home_slot = slot
            ab.play[6] = 3
            ab.play[0x12f] = inning
            ab.play[0x142:0x144] = [away, home]
            ab.play[0x130+2*(inning%9)] = 1 if away else 0
            ab.reserved, ab.next_slot, ab.first, ab.third = 1, 1, 2, 3
            cpu.mem_write(PLAY, bytes(ab.play))
            cpu.mem_write(ATT_ENTRY+0x32, bytes([slot]))
            a.put(SEED, seed)
            pitches = 0
            expected = 2
            if a.call(0xd7f98, PLAY):
                skipped += 1
            else:
                assert a.call(0xd8230, PLAY)==1
                a.call(0xc84d4, RUNNER_MGR)
                for pitches in range(1, 513):
                    arm_pitch(a)
                    three = cpu.mem_read(PLAY+6, 1)[0]==3
                    if a.call(0xd7f98, PLAY):
                        walkoffs += not three
                        finals += three
                        break
                    if three:
                        assert a.call(0xd8230, PLAY)==1
                        expected = 1
                        advanced += 1
                        break
                else:
                    raise AssertionError('ARM turn did not finish')
            where = (inning, away, home, slot, seed)
            state = dll.bs2_game_next(game, ab, image, len(image))
            p = bytes(cpu.mem_read(PLAY, 0x180))
            for lo, hi in ((6, 7), (9, 11), (0x12d, 0x144), (0x158, 0x15a)):
                assert bytes(ab.play[lo:hi])==p[lo:hi], (where, hex(lo), state)
            assert (state, game.pitches, game.runs)==(expected, pitches, p[0x143]-home), where
            assert (game.seed, game.home_slot)==(a.word(SEED), cpu.mem_read(ATT_ENTRY+0x32, 1)[0]), where
            assert not (ab.first or ab.second or ab.third), where
            if state==1:
                assert ab.slot==1 and not ab.reserved, where
    assert skipped and walkoffs and advanced and finals
    print(f'ARM matched {advanced} new innings, {skipped} skipped halves, '
          f'{walkoffs} walk-offs and {finals} third-out finals')

    reset(42)
    ab.reserved, ab.next_slot, ab.first, ab.play[6] = 1, 1, 4, 3
    before = bytes(game), bytes(ab)
    for bad in (image[:16], b'BAD!'+image[4:]):
        assert dll.bs2_game_next(game, ab, bad, len(bad))<0
        assert (bytes(game), bytes(ab))==before
    assert dll.bs2_game_start(game, ab, data, len(data)-1, 42)<0
    assert (bytes(game), bytes(ab))==before


def innings(z):
    a = machine(z)
    for inning in (1, 8, 9, 10, 18):
        for side in range(2):
            reset()
            p = ab.play
            p[0x12f] = inning
            p[9:11] = [side, 1-side]
            p[4:7] = [2, 3, 3]
            p[0x130:0x142] = range(18)
            a.cpu.mem_write(PLAY, bytes(p))
            for _ in range(101):
                dll.bs2_game_score(p)
                a.call(0xd814c, PLAY, side)
                assert bytes(p)==a.cpu.mem_read(PLAY, len(p))
            assert dll.bs2_game_switch(p)==a.call(0xd8230, PLAY)==1
            assert bytes(p)==a.cpu.mem_read(PLAY, len(p))
    wins = losses = extras = walkoffs = 0
    for seed in range(1, 65):
        reset(seed)
        for i in range(60):
            p = ab.play
            start = p[0x12f]
            if start>9:
                extras += 1
            if seed%2 and start<=9:
                assert dll.bs2_game_contact(game, ab, 21, U(i))==7
                assert dll.bs2_game_next(game, ab, image, len(image))==0
            for out in range(3):
                p[6], p[11] = out+1, 5
                ab.reserved, ab.next_slot = 1, (ab.slot+1)%9
                assert dll.bs2_game_judged(game, ab)==9
                next_state = dll.bs2_game_next(game, ab, image, len(image))
                if out<2:
                    assert next_state==0
            if next_state==2:
                assert start>=9 and p[0x142]!=p[0x143]
                wins += p[0x142]>p[0x143]
                losses += p[0x142]<p[0x143]
                walkoffs += p[9]==1 and p[6]<3
                break
            assert next_state==1 and p[0x12f]==start+1 and not p[6] and not p[9]
        else:
            raise AssertionError(f'game did not finish for seed {seed}')
    assert wins and losses and extras and walkoffs
    print(f'64 games, {wins} wins, {losses} losses, {extras} extra innings, {walkoffs} walk-offs')


with zipfile.ZipFile(sys.argv[1]) as archive:
    targets(archive)
    contacts(archive)
    walks(archive)
    home_turns(archive)
    innings(archive)
