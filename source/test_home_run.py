"""Compare solo home runs and the next pitch against the APK's defense loop."""
import ctypes as C
from pathlib import Path
import sys
import zipfile

from extract_batted_flight import DEFENSE, GAME, PATTERNS, PLAY
from extract_fly_outs import RUNNERS, advance_batter_on_first, advance_reserved_batter, begin_play, seed_for
from extract_home_run import draw_score, home_run, prepare_score_display
from extract_walk import bases
from first_base_pitch_reference import compare_first_pitch, judge_sample


class AtBat(C.Structure):
    _fields_ = [('play', C.c_uint8*0x180), ('slot', C.c_uint8), ('reserved', C.c_uint8),
                ('next_slot', C.c_uint8), ('action', C.c_uint8), ('first', C.c_uint8), ('second', C.c_uint8),
                ('third', C.c_uint8)]


class Play(C.Structure):
    _fields_ = [('group', C.c_uint8), ('batter', C.c_uint8), ('call', C.c_uint8), ('duration', C.c_uint8),
                ('end', C.c_uint16), ('padding', C.c_uint16), ('offset', C.c_uint32), ('routes', C.c_int32*28)]


class State(C.Structure):
    _fields_ = [('tick', C.c_uint), ('bases', C.c_uint), ('score_tick', C.c_uint), ('position', C.c_int32*3)]


build = Path(sys.argv[3])
data = (build/'home-runs.bin').read_bytes()
flights = (build/'batted-flight.bin').read_bytes()
scene = (Path(__file__).parent/'figure-assets'/'bb2011_480x320.bin').read_bytes()
dll = C.CDLL(sys.argv[2])
lookup = dll.bs2_find_home_run
lookup.argtypes = [C.c_void_p, C.c_size_t, C.c_int, C.c_uint, C.c_int, C.POINTER(Play)]
step = dll.bs2_step_home_run
step.argtypes = [C.POINTER(AtBat), C.POINTER(State), C.POINTER(Play), C.c_uint]
frame = dll.bs2_field_map_frame
frame.argtypes = [C.c_void_p, C.c_size_t, C.c_size_t, C.c_uint, C.c_uint, C.POINTER(C.c_void_p)]
advance = dll.bs2_begin_next_batter
advance.argtypes = [C.POINTER(AtBat)]



def compare(archive, group, batter, outs):
    slot, count, score = (8 if outs == 2 else 1-batter), (2, 3), (3, 2)
    arm, routes, frames, call, duration = home_run(archive, flights, group, batter, outs, slot, count, score)
    ab, state, play = AtBat(), State(), Play()
    ab.slot, ab.play[0x11], ab.play[0x12d] = slot, 1, 9
    ab.play[4:7] = (*count, outs)
    ab.play[0x142:0x144] = score
    assert lookup(data, len(data), group, 0, batter, play) == 1
    assert (play.call, play.duration, play.end) == (call, duration, len(frames))
    for index, route in enumerate(routes):
        assert tuple(play.routes[7*index:7*index+7]) == route
    skipped = AtBat.from_buffer_copy(ab)
    assert step(skipped, State(), play, 999) == 14
    for tick, (position, occupied, runs, code, reserved, commands) in enumerate(frames, 1):
        case = group, batter, outs, tick
        assert step(ab, state, play, tick) == (14 if tick == play.end else 0), case
        assert bytes(state.position) == position, (case, tuple(state.position), position)
        assert (ab.first, ab.second, ab.third) == tuple((slot+1)*x for x in occupied), case
        assert tuple(ab.play[4:7]) == (*count, outs) and ab.play[11] == code, case
        assert tuple(ab.play[0x142:0x144]) == runs and ab.play[0x130] == runs[0]-score[0], case
        assert ab.reserved == reserved, case
        out = C.c_void_p()
        n = frame(data, len(data), play.offset, play.end, tick, C.byref(out))
        assert n > 0 and C.string_at(out, n*12) == commands[2:], case
    assert step(ab, state, play, 999) == 14 and bytes(ab) == bytes(skipped)
    assert advance(ab) == 0 and ab.slot == advance_reserved_batter(arm)
    arm.call(0xd7f64, PLAY)
    outside = outs == 1
    assert compare_first_pitch(dll, ab, scene, judge_sample(arm, outside)) == (2 if outside else 1)
    assert tuple(ab.play[0x142:0x144]) == runs and not (ab.first or ab.second or ab.third)
    return len(frames)


def original_two_run_sequence(archive, outs):
    # ARM-only reference for a single followed by a home run with one aboard.
    arm, _ = begin_play(archive, 4, 0, 1, outs, seed_for(flights, 4, 0), 0, (0, 0))
    for _ in range(200):
        if arm.call(0xad5b4, DEFENSE):
            break
    else:
        raise AssertionError('Opening single did not finish')
    lead, slot = advance_batter_on_first(arm)
    assert slot == 1
    arm.call(0xd7f64, PLAY)
    arm.cpu.mem_write(PLAY+0x11, bytes([1]))
    arm.call(0x163c0c, 22, arm.call(0x95510, PATTERNS, 22))
    arm.put(0x2fd35c, seed_for(flights, 22, 0))
    arm.call(0xad114, DEFENSE)
    env = prepare_score_display(arm, (0, 0))
    batter = arm.word(RUNNERS+4)
    for tick in range(1, 185):
        ended = arm.call(0xad5b4, DEFENSE)
        runs = int(tick >= 82)+int(tick >= 123)
        assert tuple(arm.cpu.mem_read(PLAY+0x142, 2)) == (runs, 0)
        assert arm.cpu.mem_read(PLAY+0x130, 1)[0] == runs
        assert arm.cpu.mem_read(PLAY+6, 1)[0] == outs
        if tick == 123:
            assert arm.word(GAME+0x388) == 40 and arm.word(GAME+0x38c) == 2
            arm.cpu.mem_write(GAME+0x1241, bytes([1]))
        draw_score(arm, env)
        assert bases(arm) == (lead if tick < 22 else batter if 31 <= tick < 61 else 0,
                              lead if 22 <= tick < 51 else batter if 61 <= tick < 91 else 0,
                              lead if 51 <= tick < 81 else batter if 91 <= tick < 122 else 0)
        assert bool(ended) == (tick == 184)
    assert arm.word(DEFENSE+0x18) == 14 and advance_reserved_batter(arm) == 2
    arm.call(0xd7f64, PLAY)
    assert judge_sample(arm, False)['counts'] == bytes((1, 0, outs))
    assert tuple(arm.cpu.mem_read(PLAY+0x142, 2)) == (2, 0)


play = Play()
assert lookup(data, 12, 21, 0, 1, play) == -1
assert lookup(data, len(data), 21, 1, 1, play) == 0
assert lookup(data, len(data), 20, 0, 1, play) == 0
assert lookup(data, len(data), 21, 0, 1, play) == 1
invalid = AtBat()
invalid.play[0x11], invalid.first = 1, 3
assert step(invalid, State(), play, 999) == -1
invalid.first = 0
play.end += 1
assert step(invalid, State(), play, 999) == -1 and not invalid.play[0x142]
with zipfile.ZipFile(sys.argv[1]) as archive:
    ticks = sum(compare(archive, group, batter, outs)
                for group in range(21, 24) for batter in range(2) for outs in range(3))
print(f'PASS: 18 solo home runs, {ticks} defense frames, lineup changes and next pitches matched.')

with zipfile.ZipFile(sys.argv[1]) as archive:
    for outs in range(3):
        original_two_run_sequence(archive, outs)
print('PASS: ARM reference for a single followed by a two-run homer at zero, one and two outs.')
