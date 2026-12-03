"""Compare walk advancement, including a single followed by ball four, against ARM."""
import ctypes as C
from itertools import product
from pathlib import Path
import sys
import zipfile

from extract_batted_flight import DEFENSE, GAME, PLAY
from extract_fly_outs import ATT_ENTRY, DEF_ENTRY, STATS, advance_reserved_batter, begin_play, minimap, seed_for
from extract_walk import bases, setup_walk, take_four, walk
from first_base_pitch_reference import compare_first_pitch, judge_sample, prepare_pitch_judge


class AtBat(C.Structure):
    _fields_ = [('play', C.c_uint8*0x180), ('slot', C.c_uint8), ('reserved', C.c_uint8),
                ('next_slot', C.c_uint8), ('action', C.c_uint8), ('first', C.c_uint8), ('second', C.c_uint8),
                ('third', C.c_uint8)]


class Play(C.Structure):
    _fields_ = [('count', C.c_uint8), ('players', C.c_uint8), ('end', C.c_uint8), ('padding', C.c_uint8),
                ('offset', C.c_uint32), ('routes', C.c_int32*28)]


class Walk(C.Structure):
    _fields_ = [('tick', C.c_uint), ('slots', C.c_uint8*4), ('arrived', C.c_uint),
                ('scored', C.c_uint), ('positions', (C.c_int32*3)*4)]


build = Path(sys.argv[3])
data = (build/'walks.bin').read_bytes()
flights = (build/'batted-flight.bin').read_bytes()
scene = (Path(__file__).parent/'figure-assets'/'bb2011_480x320.bin').read_bytes()
dll = C.CDLL(sys.argv[2])
lookup = dll.bs2_find_walk
lookup.argtypes = [C.c_void_p, C.c_size_t, C.c_int, C.c_int, C.POINTER(Play)]
step = dll.bs2_step_walk
step.argtypes = [C.POINTER(AtBat), C.POINTER(Walk), C.POINTER(Play), C.c_uint]
frame = dll.bs2_field_map_frame
frame.argtypes = [C.c_void_p, C.c_size_t, C.c_size_t, C.c_uint, C.c_uint, C.POINTER(C.c_void_p)]
advance = dll.bs2_begin_next_batter
advance.argtypes = [C.POINTER(AtBat)]


def compare(arm, draw, ab, batter, players):
    movers, routes, frames = walk(arm, draw)
    play, state = Play(), Walk()
    assert lookup(data, len(data), len(movers), players, play) == 0 and play.end == len(frames)
    for i, route in enumerate(routes):
        assert tuple(play.routes[7*i:7*i+7]) == route
    camera, zone = (C.c_int32*20)(), (C.c_int32*4)()
    assert dll.bs2_camera_from_figure(scene, len(scene), 1 if batter else 2, camera) == 0
    assert dll.bs2_strike_zone(scene, len(scene), camera, zone) == 0
    path = bytes((C.c_int32*3)(40*262144, -11*262144, -990*262144))*5
    for count in range(1, 5):
        assert dll.bs2_take_curve(C.byref(ab), path, 5, camera, zone) == (2 if count < 4 else 3)
        assert ab.play[5] == count
    assert ab.reserved and ab.next_slot == (ab.slot+1)%9
    slots = dict(zip(movers, [ab.slot+1, ab.first, ab.second, ab.third]))
    slots[0] = 0
    skipped = AtBat.from_buffer_copy(ab)
    assert step(skipped, Walk(), play, 999) == 14
    for tick, (occupied, positions, commands, score, inning_runs) in enumerate(frames, 1):
        assert step(ab, state, play, tick) == (14 if tick == play.end else 0)
        assert (ab.first, ab.second, ab.third) == tuple(slots[x] for x in occupied), (tick, players, ab.first, ab.second, ab.third, occupied)
        assert [bytes(state.positions[i]) for i in range(len(movers))] == positions, (tick, positions)
        assert bytes(ab.play[4:7]) == arm.cpu.mem_read(PLAY+4, 3)
        assert bytes(ab.play[0x142:0x144]) == score and ab.play[0x130] == inning_runs, (tick, score, inning_runs)
        out = C.c_void_p()
        count = frame(data, len(data), play.offset, play.end, tick, C.byref(out))
        assert count > 0 and C.string_at(out, count*12) == commands[2:], (tick, batter, players)
    assert step(ab, state, play, play.end+2) == 14 and bytes(ab) == bytes(skipped)
    assert advance(ab) == 0 and ab.slot == advance_reserved_batter(arm)
    assert not ab.reserved and not any(ab.play[4:6])
    return len(frames)


dll.bs2_camera_from_figure.argtypes = [C.c_void_p, C.c_size_t, C.c_int, C.c_void_p]
dll.bs2_strike_zone.argtypes = [C.c_void_p, C.c_size_t, C.c_void_p, C.c_void_p]
dll.bs2_take_curve.argtypes = [C.c_void_p, C.c_void_p, C.c_size_t, C.c_void_p, C.c_void_p]
assert lookup(data, 12, 1, 0, Play()) == -1
assert lookup(data, len(data), 0, 3, Play()) == -1
cases = ticks = 0
with zipfile.ZipFile(sys.argv[1]) as archive:
    for outs in range(3):
        for lead, batter in ((1, 0), (0, 1), (1, 1), (0, 0)):
            ab = AtBat()
            ab.play[6], ab.play[0x12d] = outs, 9
            ab.play[0x142:0x144] = (3, 2)
            ab.slot = 7 if outs == 2 else 0
            lineup = [batter]*9
            lineup[ab.slot] = lead
            if lead == 1 and batter == 0:
                arm, _ = begin_play(archive, 4, 0, lead, outs, seed_for(flights, 4, 0), ab.slot, (0, 0))
                for _ in range(200):
                    if arm.call(0xad5b4, DEFENSE):
                        break
                else:
                    raise AssertionError('Single did not finish')
                ab.first = ab.slot+1
                ab.slot = advance_reserved_batter(arm)
                prepare_pitch_judge(arm)
                draw = minimap(arm)
            else:
                arm = setup_walk(archive, lineup, ab.slot, outs)
                draw = minimap(arm)
                arm.cpu.mem_write(PLAY+0x142, bytes(ab.play[0x142:0x144]))
                ticks += compare(arm, draw, ab, lead, lead)
                cases += 1
            arm.cpu.mem_write(PLAY+0x142, bytes(ab.play[0x142:0x144]))
            ab.play[4] = outs
            arm.cpu.mem_write(PLAY+4, bytes([outs]))
            ticks += compare(arm, draw, ab, batter, 2*lead+batter)
            cases += 1
            runners = bases(arm)
            before = (ab.first, ab.second)
            arm.call(0xd7f64, PLAY)
            sample = judge_sample(arm, False)
            assert compare_first_pitch(dll, ab, scene, sample) == 1
            assert bases(arm) == runners and (ab.first, ab.second) == before
            assert ab.play[6] == outs and tuple(ab.play[0x142:0x144]) == (3, 2)
print(f'PASS: {cases} walks, {ticks} ARM frames, both runner positions, maps, outs, scores and next pitches matched.')


def trace_loaded_walk(archive):
    """ARM acceptance case for the next scoring milestone."""
    arm = setup_walk(archive, [1, 0]*4+[1], 0, 0)
    # The scoring statistics handler looks up the defending team's pitcher.
    arm.put(STATS+12, ATT_ENTRY)
    arm.put(STATS+16, DEF_ENTRY)
    arm.put(GAME+0x208, DEF_ENTRY)
    for slot, end_tick in enumerate((45, 46, 45, 50)):
        take_four(arm)
        arm.call(0xad114, DEFENSE)
        for tick in range(1, end_tick+1):
            assert bool(arm.call(0xad5b4, DEFENSE)) == (tick == end_tick)
            assert arm.cpu.mem_read(PLAY+6, 1)[0] == 0
            assert tuple(arm.cpu.mem_read(PLAY+0x142, 2)) == (int(slot == 3 and tick >= 31), 0)
        assert arm.word(DEFENSE+0x18) == 14
        assert tuple(map(bool, bases(arm))) == tuple(i <= slot for i in range(3))
        assert advance_reserved_batter(arm) == slot+1
    arm.call(0xd7f64, PLAY)
    assert judge_sample(arm, False)['counts'] == bytes((1, 0, 0))
    assert all(bases(arm)) and tuple(arm.cpu.mem_read(PLAY+0x142, 2)) == (1, 0)


with zipfile.ZipFile(sys.argv[1]) as archive:
    trace_loaded_walk(archive)
print('ARM reference: four consecutive walks scored on tick 31 and left the bases loaded for slot five.')


def scoring_sequence(archive, lineup, outs, slot, length):
    arm = setup_walk(archive, lineup, slot, outs)
    draw = minimap(arm)
    ab = AtBat()
    ab.slot, ab.play[6], ab.play[0x12d] = slot, outs, 9
    total = 0
    for number in range(length):
        old_slots = (ab.slot+1, ab.first, ab.second, ab.third)
        players = sum(lineup[s-1] << i for i, s in enumerate(old_slots) if s)
        total += compare(arm, draw, ab, lineup[ab.slot], players)
        assert (ab.first, ab.second, ab.third) == old_slots[:3]
        assert ab.play[6] == outs and tuple(ab.play[0x142:0x144]) == (max(0, number-2), 0)
        if number >= 3:
            # The original manager has compacted the surviving runners by now.
            runners = bases(arm)
            assert all(runners) and len(set(runners)) == 3
            arm.call(0xd7f64, PLAY)
            sample = judge_sample(arm, False)
            assert compare_first_pitch(dll, ab, scene, sample) == 1
            assert bases(arm) == runners and (ab.first, ab.second, ab.third) == old_slots[:3]
            assert ab.play[0x142] == number-2
    return total


loaded_ticks = 0
with zipfile.ZipFile(sys.argv[1]) as archive:
    for i, order in enumerate(product(range(2), repeat=4)):
        lineup = list(order)+[0]*5
        loaded_ticks += scoring_sequence(archive, lineup, i%3, 0, 4)
    for outs in range(3):
        loaded_ticks += scoring_sequence(archive, [1, 0]*4+[1], outs, 7, 5)
print(f'PASS: 16 loaded lineups and three lineup wraps with repeat scoring, {loaded_ticks} frames matched.')
