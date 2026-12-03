"""Recover ordinary walk routes and defensive minimaps from a live runner manager."""
from pathlib import Path
import struct
import sys
import zipfile

from unicorn import UC_HOOK_CODE

from extract_batted_flight import DEFENSE, PLAY
from extract_fly_outs import (ATT_ENTRY, FLOW, RUNNERS, RUNNER_MGR, advance_reserved_batter,
                              defense, minimap)
from first_base_pitch_reference import judge_sample, prepare_pitch_judge

# Six entries indexed by batter (0/1) and lead (empty/Medica/Ara).
HEADER = struct.Struct('<4BI')
ROUTE = struct.Struct('<7i')


def bases(arm):
    return tuple(arm.call(0xc8528, RUNNER_MGR, b, 1) for b in (1, 2, 3))


def setup_walk(archive, lineup, slot, outs):
    arm, _ = defense(archive)
    arm.cpu.mem_write(ATT_ENTRY+0xe, bytes(lineup))
    arm.cpu.mem_write(ATT_ENTRY+0x32, bytes([slot]))
    arm.cpu.mem_write(PLAY+6, bytes([outs]))
    prepare_pitch_judge(arm)
    return arm


def take_four(arm):
    for count in range(1, 5):
        arm.call(0xd7f64, PLAY)  # ResetMotion before each delivery.
        sample = judge_sample(arm, True)
        assert sample['call'] == (3 if count == 4 else 2) and sample['counts'][1] == count
    assert arm.call(0xcbfe8, FLOW) == 24  # NextStateAtPitchJudge
    assert arm.cpu.mem_read(PLAY+0x26, 1)[0] == 2


def walk(arm, map_frame):
    lead, second, third = bases(arm)
    assert not second and not third
    slot = arm.cpu.mem_read(ATT_ENTRY+0x32, 1)[0]
    outs = arm.cpu.mem_read(PLAY+6, 1)[0]
    scores = bytes(arm.cpu.mem_read(PLAY+0x142, 2))
    take_four(arm)
    arm.call(0xad114, DEFENSE)
    batter = arm.word(RUNNERS + (4 if lead else 0))
    movers = [batter, lead] if lead else [batter]
    routes = [None]*len(movers)
    frames = []

    def stride(cpu, pc, size, context):
        obj = cpu.reg_read(arm.regs[0])
        if obj in movers:
            index = movers.index(obj)
            route = struct.unpack('<6i', cpu.mem_read(obj+0x20, 24)) + (arm.word(obj+0x3c),)
            assert all(arm.word(obj+i) == 0 for i in (0x18, 0x24, 0x30, 0x40, 0x44))
            if routes[index] is None:
                routes[index] = route
            assert route[3:] == routes[index][3:]

    handle = arm.cpu.hook_add(UC_HOOK_CODE, stride, begin=0xcf264, end=0xcf264)
    try:
        for tick in range(1, 201):
            ended = arm.call(0xad5b4, DEFENSE)
            occupied = bases(arm)
            assert occupied[0] in (lead, batter, 0) and occupied[1] in (lead, 0) and not occupied[2]
            assert bytes(arm.cpu.mem_read(PLAY+0x142, 2)) == scores and arm.cpu.mem_read(PLAY+6, 1)[0] == outs
            assert arm.cpu.mem_read(PLAY+0xb, 1)[0] == 3
            positions = [bytes(arm.cpu.mem_read(obj+0x20, 12)) for obj in movers]
            frames.append((occupied, positions, map_frame()))
            if ended:
                break
        else:
            raise RuntimeError('Walk defense failed to release the next batter')
    finally:
        arm.cpu.hook_del(handle)
    assert occupied == (batter, lead, 0) and arm.call(0xc8614, RUNNER_MGR) == len(movers)
    assert arm.word(DEFENSE+0x18) == 14
    assert bytes(arm.cpu.mem_read(ATT_ENTRY+0x295, 3))[::2] == bytes((1, (slot+1)%9))
    return movers, routes, frames


def extract(apk, destination):
    records = []
    with zipfile.ZipFile(apk) as archive:
        for batter in (0, 1):
            for lead in (None, 0, 1):
                lineup = [batter]*9
                if lead is not None:
                    lineup[0] = lead
                arm = setup_walk(archive, lineup, 0, 0)
                draw = minimap(arm)
                if lead is not None:
                    walk(arm, draw)
                    advance_reserved_batter(arm)
                _, routes, frames = walk(arm, draw)
                records.append((routes, frames))
    output = bytearray(b'WLK1' + bytes(6*(HEADER.size+2*ROUTE.size)))
    for i, (routes, frames) in enumerate(records):
        offset = 4+i*(HEADER.size+2*ROUTE.size)
        HEADER.pack_into(output, offset, i//3, i%3, len(frames), 0, len(output))
        for j, route in enumerate(routes):
            ROUTE.pack_into(output, offset+HEADER.size+j*ROUTE.size, *route)
        output.extend(b''.join(frame[2] for frame in frames))
    temp = destination.with_suffix('.tmp')
    temp.write_bytes(output)
    temp.replace(destination)
    print('Six original walk routes and minimaps for both batters, with bases empty or a runner on first.')


if __name__ == '__main__':
    extract(sys.argv[1], Path(sys.argv[2]))
