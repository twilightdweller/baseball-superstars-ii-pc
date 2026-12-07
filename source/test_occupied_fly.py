"""Compare the Windows runner state and field display with fresh occupied-base ARM plays."""
import ctypes as C
from pathlib import Path
import struct
import sys

from extract_occupied_fly import observations
from first_base_pitch_reference import compare_first_pitch


class AtBat(C.Structure):
    _fields_ = [('play', C.c_uint8*0x180)] + [(name, C.c_uint8) for name in
        ('slot', 'reserved', 'next_slot', 'action', 'first', 'second', 'third')]


class Fly(C.Structure):
    _fields_ = [('field', C.c_uint8*8), ('offset', C.c_uint32), ('occupied', C.c_uint8),
                ('single', C.c_uint8), ('changes', C.c_uint8), ('score_tick', C.c_uint8)]


class State(C.Structure):
    _fields_ = [('slots', C.c_uint8*5), ('tick', C.c_uint), ('next_change', C.c_uint)]


def main():
    build = Path(sys.argv[3])
    data = (build/'occupied-fly.bin').read_bytes()
    dll = C.CDLL(sys.argv[2])
    find = dll.bs2_find_occupied_fly
    find.argtypes = [C.c_void_p, C.c_size_t] + [C.c_int]*6 + [C.POINTER(Fly)]
    step = dll.bs2_step_occupied_fly
    step.argtypes = [C.POINTER(AtBat), C.POINTER(State), C.POINTER(Fly), C.c_void_p, C.c_size_t, C.c_uint]
    frame = dll.bs2_fly_map_frame
    frame.argtypes = [C.c_void_p, C.c_size_t, C.POINTER(Fly), C.c_uint, C.POINTER(C.c_void_p)]
    advance = dll.bs2_begin_next_batter
    advance.argtypes = [C.POINTER(AtBat)]
    scene = (Path(__file__).parent/'figure-assets'/'bb2011_480x320.bin').read_bytes()
    cases = ticks = early = scores = next_pitches = 0
    for key, (field, frames, sample) in observations(sys.argv[1], build/'batted-flight.bin',
                                                    build/'fly-outs.bin', (1, 2)):
        group, order, hitter, outs, count, single = key
        fly = Fly()
        assert find(data, len(data), *key, fly) == 1 and tuple(fly.field) == field, key
        assert find(data, fly.offset, *key, Fly()) == -1
        ab, state = AtBat(), State()
        ab.slot = count
        ab.play[4:7] = (1, 2, outs)
        ab.play[0x11], ab.play[0x12d] = 1, 9
        ab.first, ab.second, ab.third = (count, max(0, count-1), max(0, count-2))
        skipped = AtBat.from_buffer_copy(ab)
        slots = (0, count+1, count, count-1, count-2)
        for tick, (original, occupied, drawing, runs) in enumerate(frames, 1):
            result = step(ab, state, fly, data, len(data), tick)
            assert result == ((25 if outs == 2 else 14) if tick == len(frames) else 0), (key, tick)
            assert tuple(ab.play[i] for i in (4, 5, 6, 11, 30, 31)) == original, (key, tick, original)
            assert (ab.first, ab.second, ab.third) == tuple(slots[i] for i in occupied), (key, tick)
            assert ab.play[0x130] == ab.play[0x142] == runs and not ab.play[0x143]
            assert ab.reserved == (tick == len(frames))
            commands = C.c_void_p()
            calls = frame(data, len(data), fly, tick, commands)
            assert calls == struct.unpack_from('<H', drawing)[0] and C.string_at(commands, 12*calls) == drawing[2:], (key, tick)
        assert ab.next_slot == count+1
        assert step(skipped, State(), fly, data, len(data), 999) == result and bytes(skipped) == bytes(ab)
        assert step(ab, state, fly, data, len(data), 999) == result and bytes(skipped) == bytes(ab)
        if sample is None:
            assert outs == 2 and advance(ab) == -1
        else:
            assert advance(ab) == 0 and ab.slot == count+1
            assert compare_first_pitch(dll, ab, scene, sample) == 1
            assert (ab.first, ab.second, ab.third) == tuple(slots[i] for i in occupied)
            assert ab.play[0x142] == runs
            next_pitches += 1
        early += field[6] < field[5]
        scores += runs
        cases += 1
        ticks += len(frames)
    assert cases == struct.unpack_from('<I', data)[0] and early and scores and next_pitches
    assert find(data, len(data), 1, 0, 0, 0, 0, 0, Fly()) == 0
    print(f'PASS: {cases} occupied fly balls, {ticks} frames, {early} early outs, '
          f'{scores} sacrifice flies and {next_pitches} subsequent pitches matched.')


if __name__ == '__main__':
    main()
