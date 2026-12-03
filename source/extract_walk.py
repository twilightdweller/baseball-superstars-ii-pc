"""Recover ordinary walk routes and defensive minimaps from a live runner manager."""
from itertools import product
from pathlib import Path
import struct
import sys
import zipfile

from unicorn import UC_HOOK_CODE

from extract_batted_flight import DEFENSE, GAME, PLAY
from extract_fly_outs import (ATT_ENTRY, DEF_ENTRY, FLOW, RUNNERS, RUNNER_MGR, STATS, advance_reserved_batter,
                              defense, minimap)
from first_base_pitch_reference import judge_sample, prepare_pitch_judge

# Index by runner count, then one bit per player from the batter to the lead runner.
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
    occupied = bases(arm)
    runners = [obj for obj in occupied if obj]
    assert occupied == tuple(runners) + (0,)*(3-len(runners))
    slot = arm.cpu.mem_read(ATT_ENTRY+0x32, 1)[0]
    outs = arm.cpu.mem_read(PLAY+6, 1)[0]
    scores = tuple(arm.cpu.mem_read(PLAY+0x142, 2))
    if len(runners) == 3:
        # Scoring looks up the defending pitcher in the statistics handler.
        arm.put(STATS+12, ATT_ENTRY)
        arm.put(STATS+16, DEF_ENTRY)
        arm.put(GAME+0x208, DEF_ENTRY)
    take_four(arm)
    arm.call(0xad114, DEFENSE)
    batter = arm.word(RUNNERS + 4*len(runners))
    movers = [batter, *runners]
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
            assert arm.cpu.mem_read(PLAY+6, 1)[0] == outs and arm.cpu.mem_read(PLAY+0xb, 1)[0] == 3
            positions = [bytes(arm.cpu.mem_read(obj+0x20, 12)) for obj in movers]
            if ended and len(movers) == 4:
                # Defense compacts the three surviving runners into objects 0..2.
                # Keep the pre-compaction identities for per-player comparisons.
                assert occupied == tuple(movers[1:])
                assert positions[1:] == frames[-1][1][:3]
                positions = positions[1:] + [frames[-1][1][3]]
                occupied = tuple(movers[:3])
            score = bytes(arm.cpu.mem_read(PLAY+0x142, 2))
            inning_runs = arm.cpu.mem_read(PLAY+0x130, 1)[0]
            frames.append((occupied, positions, map_frame(), score, inning_runs))
            if ended:
                break
        else:
            raise RuntimeError('Walk defense failed to release the next batter')
    finally:
        arm.cpu.hook_del(handle)
    assert occupied == tuple((movers+[0, 0])[:3])
    assert arm.call(0xc8614, RUNNER_MGR) == min(3, len(movers))
    assert tuple(score) == (scores[0]+int(len(movers) == 4), scores[1])
    assert arm.word(DEFENSE+0x18) == 14
    assert bytes(arm.cpu.mem_read(ATT_ENTRY+0x295, 3))[::2] == bytes((1, (slot+1)%9))
    return movers, routes, frames


def extract(apk, destination):
    records = {}
    with zipfile.ZipFile(apk) as archive:
        for lineup in product(range(2), repeat=4):
            arm = setup_walk(archive, list(lineup)+[0]*5, 0, 0)
            draw = minimap(arm)
            players = 0
            for slot, batter in enumerate(lineup):
                players = 2*players + batter
                _, routes, frames = walk(arm, draw)
                key = (slot+1, players)
                record = (routes, len(frames), b''.join(frame[2] for frame in frames))
                assert records.setdefault(key, record) == record
                advance_reserved_batter(arm)
    assert len(records) == 30
    width = HEADER.size+4*ROUTE.size
    output = bytearray(b'WLK2' + bytes(len(records)*width))
    for i, ((count, players), (routes, duration, commands)) in enumerate(sorted(records.items())):
        offset = 4+i*width
        HEADER.pack_into(output, offset, count, players, duration, 0, len(output))
        for j, route in enumerate(routes):
            ROUTE.pack_into(output, offset+HEADER.size+j*ROUTE.size, *route)
        output.extend(commands)
    temp = destination.with_suffix('.tmp')
    temp.write_bytes(output)
    temp.replace(destination)
    print('30 walk matchups from empty bases through bases loaded, with original routes and minimaps.')


if __name__ == '__main__':
    extract(sys.argv[1], Path(sys.argv[2]))
