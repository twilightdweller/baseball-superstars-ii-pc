"""Compare home runs with zero to three runners and the next pitch against the APK's defense loop."""
import ctypes as C
from pathlib import Path
import sys
import zipfile

from extract_batted_flight import PLAY
from extract_fly_outs import advance_reserved_batter
from extract_home_run import home_run, occupied_home_run
from first_base_pitch_reference import compare_first_pitch, judge_sample


class AtBat(C.Structure):
    _fields_ = [('play', C.c_uint8*0x180), ('slot', C.c_uint8), ('reserved', C.c_uint8),
                ('next_slot', C.c_uint8), ('action', C.c_uint8), ('first', C.c_uint8), ('second', C.c_uint8),
                ('third', C.c_uint8)]


class Play(C.Structure):
    _fields_ = [('group', C.c_uint8), ('batter', C.c_uint8), ('call', C.c_uint8), ('duration', C.c_uint8),
                ('end', C.c_uint16), ('occupied', C.c_uint16), ('offset', C.c_uint32), ('routes', C.c_int32*70)]


class State(C.Structure):
    _fields_ = [('tick', C.c_uint), ('score_tick', C.c_uint), ('scored', C.c_uint),
                ('slots', C.c_uint8*4), ('bases', C.c_uint8*4), ('positions', (C.c_int32*3)*4)]


build = Path(sys.argv[3])
data = (build/'home-runs.bin').read_bytes()
flights = (build/'batted-flight.bin').read_bytes()
scene = (Path(__file__).parent/'figure-assets'/'bb2011_480x320.bin').read_bytes()
dll = C.CDLL(sys.argv[2])
lookup = dll.bs2_find_home_run
lookup.argtypes = [C.c_void_p, C.c_size_t, C.c_int, C.c_uint, C.c_int, C.c_int, C.POINTER(Play)]
step = dll.bs2_step_home_run
step.argtypes = [C.POINTER(AtBat), C.POINTER(State), C.POINTER(Play), C.c_uint]
frame = dll.bs2_field_map_frame
frame.argtypes = [C.c_void_p, C.c_size_t, C.c_size_t, C.c_uint, C.c_uint, C.POINTER(C.c_void_p)]
dll.bs2_begin_normal_pitch.argtypes = [C.POINTER(AtBat)]
dll.bs2_begin_normal_pitch.restype = None
advance = dll.bs2_begin_next_batter
advance.argtypes = [C.POINTER(AtBat)]



def compare(archive, group, batter, outs):
    slot, count, score = (8 if outs == 2 else 1-batter), (2, 3), (3, 2)
    arm, routes, frames, call, duration = home_run(archive, flights, group, batter, outs, slot, count, score)
    ab, state, play = AtBat(), State(), Play()
    ab.slot, ab.play[0x11], ab.play[0x12d] = slot, 1, 9
    ab.play[4:7] = (*count, outs)
    ab.play[0x142:0x144] = score
    assert lookup(data, len(data), group, 0, batter, 0, play) == 1
    assert (play.call, play.duration, play.end) == (call, duration, len(frames))
    for index, route in enumerate(routes):
        assert tuple(play.routes[7*index:7*index+7]) == route
    skipped = AtBat.from_buffer_copy(ab)
    assert step(skipped, State(), play, 999) == 14
    for tick, (position, occupied, runs, code, reserved, commands) in enumerate(frames, 1):
        case = group, batter, outs, tick
        assert step(ab, state, play, tick) == (14 if tick == play.end else 0), case
        assert bytes(state.positions[0]) == position, (case, tuple(state.positions[0]), position)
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


def compare_occupied(archive, group, outs, *, walked=False, hitter=0, count=1):
    arm, routes, frames, call, duration = occupied_home_run(archive, flights, group, outs, walked=walked, hitter=hitter, count=count)
    play, ab, state = Play(), AtBat(), State()
    assert lookup(data, len(data), group, 0, hitter, count, play) == 1
    assert (play.call, play.duration, play.end, play.occupied) == (call, duration, len(frames), count)
    for i, leg in enumerate(routes):
        assert tuple(play.routes[7*i:7*i+7]) == leg
    ab.slot, ab.play[6], ab.play[0x11], ab.play[0x12d] = count, outs, 1, 9
    ab.first, ab.second, ab.third = count, max(count-1, 0), max(count-2, 0)
    ab.play[0x26] = ab.action = 2 if walked else 0
    dll.bs2_begin_normal_pitch(C.byref(ab))
    assert ab.play[0x26] == ab.action == arm.cpu.mem_read(PLAY+0x26, 1)[0] == 1
    skipped = AtBat.from_buffer_copy(ab)
    assert step(skipped, State(), play, 999) == 14
    for tick, (positions, slots, runs, code, reserved, commands) in enumerate(frames, 1):
        case = group, outs, walked, hitter, count, tick
        assert step(ab, state, play, tick) == (14 if tick == play.end else 0), case
        for i, expected in enumerate(positions):
            assert bytes(state.positions[i]) == expected, (case, i, expected, tuple(state.positions[i]))
        assert (ab.first, ab.second, ab.third) == slots, case
        assert ab.play[6] == outs and ab.play[11] == code and ab.reserved == reserved, case
        assert tuple(ab.play[0x142:0x144]) == (runs, 0) and ab.play[0x130] == runs, case
        out = C.c_void_p()
        n = frame(data, len(data), play.offset, play.end, tick, C.byref(out))
        assert n > 0 and C.string_at(out, n*12) == commands[2:], case
    assert step(ab, state, play, 999) == 14 and bytes(ab) == bytes(skipped)
    assert advance(ab) == 0 and ab.slot == advance_reserved_batter(arm) == count+1
    arm.call(0xd7f64, PLAY)
    sample = judge_sample(arm, False)
    assert sample['counts'] == bytes((1, 0, outs)) and compare_first_pitch(dll, ab, scene, sample) == 1
    assert tuple(arm.cpu.mem_read(PLAY+0x142, 2)) == tuple(ab.play[0x142:0x144]) == (count+1, 0)
    return len(frames)


play = Play()
assert lookup(data, len(data), 22, 0, 1, 4, play) == -1
assert lookup(data, len(data), 22, 0, 0, 3, play) == 1
invalid = AtBat()
invalid.slot, invalid.play[0x11] = 3, 1
for slots in ((3, 2, 0), (3, 0, 1), (3, 2, 2), (4, 2, 1), (3, 10, 1)):
    invalid.first, invalid.second, invalid.third = slots
    before = bytes(invalid)
    assert step(invalid, State(), play, 999) == -1 and bytes(invalid) == before
# A runner can cross the plate before the home-run call. Repeated updates
# at the same tick must not credit that runner a second time.
loaded, state = AtBat(), State()
loaded.slot, loaded.play[0x11] = 3, 1
loaded.first, loaded.second, loaded.third = 3, 2, 1
loaded.play[0x130], loaded.play[0x142], loaded.play[0x143] = 2, 5, 3
for tick, runs in ((23, 0), (24, 1), (52, 2), (82, 3), (139, 4), (190, 4)):
    for _ in range(2):
        assert step(loaded, state, play, tick) == (14 if tick == 190 else 0)
        assert loaded.play[0x130] == 2+runs and tuple(loaded.play[0x142:0x144]) == (5+runs, 3)
assert not (loaded.first or loaded.second or loaded.third) and loaded.next_slot == 4
assert lookup(data, len(data), 22, 1, 1, 1, play) == 0
assert lookup(data, len(data), 22, 0, 1, 1, play) == 1
assert lookup(data, len(data), 22, 0, 0, 1, play) == 1
invalid = AtBat()
invalid.slot, invalid.play[0x11] = 1, 1
assert step(invalid, State(), play, 999) == -1
invalid.first, invalid.second = 1, 3
assert step(invalid, State(), play, 999) == -1
assert not invalid.play[0x142]
assert lookup(data, 12, 21, 0, 1, 0, play) == -1
assert lookup(data, len(data), 21, 1, 1, 0, play) == 0
assert lookup(data, len(data), 20, 0, 1, 0, play) == 0
assert lookup(data, len(data), 21, 0, 1, 0, play) == 1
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
    ticks = sum(compare_occupied(archive, group, outs) for group in range(21, 24) for outs in range(3))
print(f'PASS: 9 two-run home runs after a single, {ticks} frames and next pitches matched.')

with zipfile.ZipFile(sys.argv[1]) as archive:
    for count in range(1, 4):
        ticks = sum(compare_occupied(archive, group, outs, walked=True, hitter=hitter, count=count)
                    for group in range(21, 24) for hitter in range(2) for outs in range(3))
        print(f'PASS: 18 home runs after {count} walk(s), {ticks} frames and next pitches matched.')
