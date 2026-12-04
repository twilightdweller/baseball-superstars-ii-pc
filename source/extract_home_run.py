"""Follow empty-base home runs through the original defense and score display."""
from pathlib import Path
import struct
import sys
import zipfile

from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC

from extract_batted_flight import DEFENSE, GAME, PLAY
from extract_fly_outs import (ATT_ENTRY, DEF_ENTRY, RUNNERS, STATS, begin_play, minimap, seed_for)
from extract_walk import ROUTE, bases
from first_base_pitch_reference import prepare_pitch_judge

HEADER = struct.Struct('<4B2HI')
WIDTH = HEADER.size + 4*ROUTE.size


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


def extract(apk, flights, destination):
    output = bytearray(b'HR01'+bytes(6*WIDTH))
    with zipfile.ZipFile(apk) as archive:
        for group in range(21, 24):
            for batter in (0, 1):
                _, routes, frames, call, duration = home_run(archive, flights, group, batter)
                offset = 4+(2*(group-21)+batter)*WIDTH
                HEADER.pack_into(output, offset, group, batter, call, duration, len(frames), 0, len(output))
                for i, route in enumerate(routes):
                    ROUTE.pack_into(output, offset+HEADER.size+i*ROUTE.size, *route)
                output.extend(b''.join(f[-1] for f in frames))
    temp = destination.with_suffix('.tmp')
    temp.write_bytes(output)
    temp.replace(destination)
    print('Six solo home runs verified through score display and defense exit.')


if __name__ == '__main__':
    extract(sys.argv[1], Path(sys.argv[2]).read_bytes(), Path(sys.argv[3]))
