"""Follow home runs from empty bases through bases loaded through the original defense and score display."""
from pathlib import Path
import struct
import sys
import zipfile

from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R8

from extract_batted_flight import DEFENSE, GAME, PATTERNS, PLAY
from extract_fly_outs import (ATT_ENTRY, DEF_ENTRY, RUNNERS, STATS, advance_reserved_batter, advance_batter_on_first, begin_play, minimap, seed_for)
from extract_walk import ROUTE, bases, setup_walk, walk
from first_base_pitch_reference import prepare_pitch_judge

HEADER = struct.Struct('<4B2HI')
WIDTH = HEADER.size + 10*ROUTE.size


def prepare_score_display(arm, score):
    cpu = arm.cpu
    prepare_pitch_judge(arm)
    cpu.mem_write(PLAY+0x11, bytes([1]))
    cpu.mem_write(PLAY+0x142, bytes(score))
    arm.put(STATS+12, ATT_ENTRY)
    arm.put(STATS+16, DEF_ENTRY)
    arm.put(GAME+0x208, DEF_ENTRY)
    arm.put(0x1ed2f8, 0x615000)  # Screen geometry for the score overlay.

    def skip_draw(cpu, pc, size, context):
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    arm.hook(0x17dba4, skip_draw)  # Bitmap lookup
    arm.hook(0x16b924, skip_draw)  # Team logo blit
    assert arm.call(0x164264, GAME) == 1
    return arm.word(0x1f9d44)


def draw_score(arm, env):
    # CL_DRAW_HANDLER_GSTATE_DEFENSE calls DrawDefenseScore each frame.
    visible = arm.call(0x16bc54, GAME)
    arm.cpu.mem_write(env+0xb8, bytes([int(bool(visible))]))


def home_run(archive, flights, group, batter, outs=0, slot=0, count=(0, 0), score=(0, 0)):
    arm, _ = begin_play(archive, group, 0, batter, outs, seed_for(flights, group, 0), slot, count)
    cpu = arm.cpu
    env = prepare_score_display(arm, score)
    runner = arm.word(RUNNERS)
    draw = minimap(arm)
    routes, frames = [], []
    call_tick = score_tick = duration = 0

    def move(cpu, pc, size, context):
        if cpu.reg_read(arm.regs[0]) != runner:
            return
        route = struct.unpack('<6i', cpu.mem_read(runner+0x20, 24)) + (arm.word(runner+0x3c),)
        assert all(arm.word(runner+i) == 0 for i in (0x18, 0x24, 0x30, 0x40, 0x44))
        if not routes or routes[-1][3:6] != route[3:6]:
            assert not routes or route[:3] == routes[-1][3:6]
            routes.append(route)
        assert routes[-1][6] == route[6]

    arm.hook(0xcf264, move)
    for tick in range(1, 241):
        ended = arm.call(0xad5b4, DEFENSE)
        call = cpu.mem_read(PLAY+11, 1)[0]
        if call and not call_tick:
            call_tick = tick
        assert call == (6 if call_tick else 0)
        runs = tuple(cpu.mem_read(PLAY+0x142, 2))
        if runs != score and not score_tick:
            score_tick = tick
            # Windows presents the run on the minimap. Supply its completion
            # signal in place of the Android particle/animation renderer.
            cpu.mem_write(GAME+0x1241, bytes([1]))
            duration = cpu.mem_read(GAME+0x391, 1)[0]
            assert arm.word(GAME+0x388) == duration and arm.word(GAME+0x38c) == 1
        assert cpu.mem_read(PLAY+0x130, 1)[0] == int(bool(score_tick))
        assert runs == (score[0]+int(bool(score_tick)), score[1])
        assert bytes(cpu.mem_read(PLAY+4, 3)) == bytes((*count, outs))
        draw_score(arm, env)
        occupied = bases(arm)
        assert all(obj in (0, runner) for obj in occupied)
        frames.append((bytes(cpu.mem_read(runner+0x20, 12)), tuple(map(bool, occupied)),
                       runs, call, cpu.mem_read(ATT_ENTRY+0x295, 1)[0], draw()))
        if ended:
            break
    else:
        raise RuntimeError(f'Home run {group}/{batter} failed to finish')
    assert len(routes) == 4 and routes[-1][3:6] == routes[0][:3]
    assert 0 < call_tick < score_tick and tick == score_tick+2*duration+1
    assert not any(occupied) and arm.word(DEFENSE+0x18) == 14
    assert bytes(cpu.mem_read(ATT_ENTRY+0x295, 3))[::2] == bytes((1, (slot+1)%9))
    return arm, routes, frames, call_tick, duration


def begin_normal_pitch(arm):
    # INIT_HANDLER_GSTATE_PITCH sets both action fields to 1. Execute the
    # stores with the game's register inputs, skipping the animation reset.
    cpu = arm.cpu
    cpu.reg_write(UC_ARM_REG_R5, GAME)
    cpu.reg_write(UC_ARM_REG_R6, 1)  # movs r6,#1 at 0x1726a6
    cpu.reg_write(UC_ARM_REG_R8, (0x17263c+arm.word(0x172850)) & 0xffffffff)
    cpu.emu_start(0x1726bb, 0x1726da, count=32)
    assert cpu.reg_read(UC_ARM_REG_PC) == 0x1726da
    assert cpu.mem_read(PLAY+0x26, 1)[0] == arm.word(arm.word(0x1f9d44)+0xc0) == 1


def begin_occupied_contact(archive, flights, group, outs=0, *, walked=False, hitter=0, count=1, order=0, pitch_count=(0, 0)):
    assert 1 <= count <= 3
    if walked:
        lineup = [hitter ^ ((i-count) % 2) for i in range(9)]
        arm = setup_walk(archive, lineup, 0, outs)
        draw = minimap(arm)
        for i in range(count):
            walk(arm, draw)
            assert arm.word(arm.word(0x1f9d44)+0xc0) == 2
            assert advance_reserved_batter(arm) == i+1
    else:
        assert hitter == 0 and count == 1
        arm, _ = begin_play(archive, 4, 0, 1, outs, seed_for(flights, 4, 0), 0, (0, 0))
        for _ in range(200):
            if arm.call(0xad5b4, DEFENSE):
                break
        else:
            raise AssertionError('Opening single did not finish')
        draw = minimap(arm)
        lead, slot = advance_batter_on_first(arm)
        assert slot == 1 and bases(arm)[0] == lead
    runners = bases(arm)[:count]
    assert all(runners) and len(set(runners)) == count
    arm.call(0xd7f64, PLAY)
    begin_normal_pitch(arm)
    arm.cpu.mem_write(PLAY+0x11, bytes([1]))
    arm.cpu.mem_write(PLAY+4, bytes(pitch_count))
    for _ in range(order):
        arm.call(0x9554c, PATTERNS, group)
    arm.call(0x163c0c, group, arm.call(0x95510, PATTERNS, group))
    arm.put(0x2fd35c, seed_for(flights, group, order))
    arm.call(0xad114, DEFENSE)
    return arm, draw, runners


def occupied_home_run(archive, flights, group, outs=0, *, walked=False, hitter=0, count=1):
    arm, draw, runners = begin_occupied_contact(archive, flights, group, outs, walked=walked,
                                                hitter=hitter, count=count)
    env = prepare_score_display(arm, (0, 0))
    movers = (arm.word(RUNNERS+4*count), *runners)
    routes = {obj: [] for obj in movers}
    slots = {obj: count+1-i for i, obj in enumerate(movers)}
    slots[0] = 0
    frames = []

    def move(cpu, pc, size, context):
        obj = cpu.reg_read(arm.regs[0])
        if obj not in routes:
            return
        legs = routes[obj]
        leg = struct.unpack('<6i', cpu.mem_read(obj+0x20, 24)) + (arm.word(obj+0x3c),)
        assert all(arm.word(obj+i) == 0 for i in (0x18, 0x24, 0x30, 0x40, 0x44))
        if not legs or legs[-1][3:6] != leg[3:6]:
            assert not legs or legs[-1][3:6] == leg[:3]
            legs.append(leg)
        assert leg[6] == legs[-1][6]

    arm.hook(0xcf264, move)
    call_tick = 0
    score_tick = 0
    score_changes = []
    for tick in range(1, 251):
        ended = arm.call(0xad5b4, DEFENSE)
        cpu = arm.cpu
        call = cpu.mem_read(PLAY+11, 1)[0]
        if call and not call_tick:
            call_tick = tick
        assert call == (6 if call_tick else 0)
        runs = cpu.mem_read(PLAY+0x142, 1)[0]
        if runs > len(score_changes):
            score_changes.append(tick)
        assert runs == len(score_changes) == cpu.mem_read(PLAY+0x130, 1)[0]
        assert cpu.mem_read(PLAY+0x143, 1)[0] == 0 and cpu.mem_read(PLAY+6, 1)[0] == outs
        if runs == count+1 and not score_tick:
            score_tick = tick
            duration = cpu.mem_read(GAME+0x391, 1)[0]
            assert arm.word(GAME+0x388) == runs*duration and arm.word(GAME+0x38c) == runs
            cpu.mem_write(GAME+0x1241, bytes([1]))
        draw_score(arm, env)
        occupied = tuple(slots[obj] for obj in bases(arm))
        positions = tuple(bytes(cpu.mem_read(obj+0x20, 12)) for obj in movers)
        frames.append((positions, occupied, runs, call, cpu.mem_read(ATT_ENTRY+0x295, 1)[0], draw()))
        if ended:
            break
    else:
        raise RuntimeError(f'Home run stalled with {count} runners, group {group}, hitter {hitter}')
    assert arm.word(DEFENSE+0x18) == 14 and not any(occupied)
    assert all(len(routes[obj]) == 4-i for i, obj in enumerate(movers))
    assert score_tick and tick == score_tick+(count+2)*duration+1
    if count == 1:
        assert score_changes == ([85, 119] if hitter else [82, 123])
        second, third, home = (23, 53, 84) if hitter else (22, 51, 81)
        first_b, second_b, third_b, home_b = (30, 59, 88, 118) if hitter else (31, 61, 91, 122)
        for t, frame in enumerate(frames, 1):
            assert frame[1] == (1 if t < second else 2 if first_b <= t < second_b else 0,
                                1 if second <= t < third else 2 if second_b <= t < third_b else 0,
                                1 if third <= t < home else 2 if third_b <= t < home_b else 0)
        assert tick == home_b+62
    elif count == 2:
        assert score_changes == ([50, 85, 119] if hitter else [52, 82, 123])
    else:
        assert score_changes == ([25, 50, 85, 139] if hitter else [24, 52, 82, 139])
    return arm, [leg for obj in movers for leg in routes[obj]], frames, call_tick, duration


def record(archive, flights, group, batter, count):
    if count:
        result = occupied_home_run(archive, flights, group, walked=True, hitter=batter, count=count)
    else:
        result = home_run(archive, flights, group, batter)
    _, routes, frames, call, duration = result
    return group, batter, count, routes, call, duration, len(frames), b''.join(f[-1] for f in frames)


def write_records(records, destination):
    output = bytearray(b'HR04'+bytes(24*WIDTH))
    for group, batter, count, routes, call, duration, end, commands in records:
        offset = 4+(8*(group-21)+batter+2*count)*WIDTH
        HEADER.pack_into(output, offset, group, batter, call, duration, end, count, len(output))
        for i, route in enumerate(routes):
            ROUTE.pack_into(output, offset+HEADER.size+i*ROUTE.size, *route)
        output.extend(commands)
    temp = destination.with_suffix('.tmp')
    temp.write_bytes(output)
    temp.replace(destination)


def extract(apk, flights, destination):
    with zipfile.ZipFile(apk) as archive:
        write_records((record(archive, flights, group, batter, count)
                       for group in range(21, 24) for count in range(4) for batter in range(2)), destination)
    print('24 home runs verified from empty bases through bases loaded.')


if __name__ == '__main__':
    extract(sys.argv[1], Path(sys.argv[2]).read_bytes(), Path(sys.argv[3]))
