"""Compare native trajectory generation and movement with the original movable object, including its last frame."""
import ctypes as C
from pathlib import Path
import struct
import sys
import zipfile
from extract_batted_flight import BALL, FIELD_BALL, NORMAL_GROUPS, PATTERNS, PLAY, launch_field, setup_field, stadium

class Flight(C.Structure):
    _fields_ = [('samples', C.c_void_p), ('count', C.c_uint), ('untouched_foul', C.c_uint)]

class MovingBall(C.Structure):
    _fields_ = [('flight', C.POINTER(Flight)), ('cursor', C.c_uint), ('stopped', C.c_uint),
                ('disabled', C.c_uint), ('position', C.c_int32*3)]

native = C.CDLL(sys.argv[2])
native.bs2_open_flight.argtypes = [C.c_void_p, C.c_size_t, C.c_int, C.POINTER(C.c_uint), C.POINTER(Flight)]
native.bs2_flight_position.argtypes = [C.POINTER(Flight), C.c_uint, C.c_void_p]
native.bs2_start_ball.argtypes = [C.POINTER(MovingBall), C.POINTER(Flight)]
native.bs2_move_ball.argtypes = [C.POINTER(MovingBall)]
native.bs2_move_ball.restype = None
data = Path(sys.argv[3]).read_bytes()
launches = Path(sys.argv[3]).with_name('batting-launch.bin').read_bytes()
generate = native.bs2_generate_flight
generate.argtypes = [C.c_void_p, C.c_size_t, C.c_int, C.POINTER(C.c_uint), C.c_void_p, C.POINTER(Flight)]
path = (C.c_int32 * (150*3))()
generated = Flight()


def compare_path(group, variant, order, flight):
    assert generate(launches, len(launches), group, order, path, generated) == 0, (group, variant)
    assert generated.samples == C.addressof(path)
    assert generated.count == flight.count and generated.untouched_foul == flight.untouched_foul
    samples = bytes(path)[:12*generated.count]
    assert samples == C.string_at(flight.samples, len(samples)), (group, variant)
    return samples


# Optional development pass. The default path below always runs the ARM comparison.
if sys.argv[1] == '--cached':
    paths = samples = 0
    for group in NORMAL_GROUPS:
        count, = struct.unpack_from('<I', data, group*8)
        assert count > 0
        order, generated_order, flight = C.c_uint(), C.c_uint(), Flight()
        for variant in range(count):
            assert native.bs2_open_flight(data, len(data), group, order, flight) == 0
            compare_path(group, variant, generated_order, flight)
            assert generated_order.value == order.value
            paths += 1
            samples += flight.count
        assert order.value == 0
    print(f'PASS: {paths} native trajectories, {samples} samples matched cached APK data. ARM was not run.')
    sys.exit(0)

with zipfile.ZipFile(sys.argv[1]) as archive:
    arm = stadium(archive)
setup_field(arm)
point = (C.c_int32*3)()
paths = ticks = fouls = 0
for group in NORMAL_GROUPS:
    order = C.c_uint()
    generated_order = C.c_uint()
    flight = Flight()
    count = arm.word(PATTERNS+4+28*group)
    for variant in range(count):
        index = arm.call(0x95510, PATTERNS, group)
        assert native.bs2_open_flight(data, len(data), group, C.byref(order), C.byref(flight)) == 0
        # Batting and field views launch different trajectories from the same pattern.
        _, table = struct.unpack_from('<II', data, 8*group)
        seed, = struct.unpack_from('<I', data, table+16*variant+8)
        arm.put(0x2fd35c, seed)
        arm.call(0xaa910, group, index)
        assert flight.count == arm.word(BALL+0x9b0)
        samples = compare_path(group, variant, generated_order, flight)
        assert generated_order.value == order.value
        assert samples == arm.cpu.mem_read(BALL+0x48, len(samples)), (group, variant)
        ball = MovingBall()
        assert native.bs2_start_ball(C.byref(ball), C.byref(generated)) == 0
        for tick in range(flight.count+2):
            arm.call(0xb8dd0, BALL)
            assert native.bs2_flight_position(C.byref(flight), tick, point) == 0
            expected = struct.unpack('<3i', arm.cpu.mem_read(BALL+0x9c0, 12))
            assert tuple(point) == expected, (group, variant, index, tick, tuple(point), expected)
            native.bs2_move_ball(C.byref(ball))
            assert tuple(ball.position) == expected and ball.cursor == arm.word(BALL+0x9ac)
            assert ball.stopped == arm.cpu.mem_read(BALL+0x9b4, 1)[0]
            ticks += 1
        field_ticks = launch_field(arm, group, index)
        for _ in range(field_ticks):
            arm.call(0xb8dd0, FIELD_BALL)
            arm.call(0xae97c)
        original_foul = arm.cpu.mem_read(PLAY+0x1c, 1)[0]
        assert original_foul == flight.untouched_foul, (group, variant, original_foul)
        fouls += original_foul
        paths += 1
        arm.call(0x9554c, PATTERNS, group)
    assert order.value == 0
for size, group in ((191, 0), (len(data), 6), (len(data), -1), (len(data), 24)):
    assert native.bs2_open_flight(data, size, group, C.byref(order), C.byref(flight)) == -1
for size, group in ((195, 3), (len(launches), 6), (len(launches), -1), (len(launches), 24)):
    assert generate(launches, size, group, order, path, generated) == -1 and order.value == 0
last_count, = struct.unpack_from('<I', launches, 4+8*23)
last = C.c_uint(last_count-1)
assert generate(launches, len(launches)-1, 23, last, path, generated) == -1 and last.value == last_count-1

# Change a grounder's velocity outside the extracted variant set. Call
# CalcTrajectory directly so the original does not reload the stock launch.
arm.call(0xaa910, 3, arm.call(0x95510, PATTERNS, 3))
table, = struct.unpack_from('<I', launches, 8+8*3)
offset, = struct.unpack_from('<I', launches, table)
x, y, z, vx, vy, vz, _, responses = struct.unpack_from('<6iII', launches, offset)
assert responses == 0
for delta in (-262144, 131072, 524288):
    modified = bytearray(launches)
    struct.pack_into('<i', modified, offset+12, vx+delta)
    assert generate(bytes(modified), len(modified), 3, C.c_uint(), path, generated) == 0
    arm.call(0xb6d40, BALL, 0, x, y, z, vx+delta, vy, vz)
    assert generated.count == arm.word(BALL+0x750)
    assert bytes(path)[:12*generated.count] == arm.cpu.mem_read(BALL+0x48, 12*generated.count), delta
print(f'PASS: {paths} native trajectories and three modified launch velocities matched ARM byte for byte.')
assert 0 < fouls < paths
print(f'PASS: {fouls} untouched fouls matched the original defense judge after stepping every field trajectory.')
print(f'PASS: {paths} original batted-ball paths, {ticks} movement ticks, all 18 groups and every variant cursor wrap.')
