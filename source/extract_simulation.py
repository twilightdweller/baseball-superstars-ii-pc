"""Build match inputs or reproduce the checkpoint 33 CPU reference recordings."""
import struct
import sys
import zipfile
from pathlib import Path

from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0

from extract_fly_outs import (ATT_ENTRY, ATT_TEAM, DEF_ENTRY, DEF_TEAM, GAME, LEVEL, PLAY,
                              RUNNER_MGR, RUNNERS, STATS, advance_reserved_batter, defense)
from first_base_pitch_reference import prepare_pitch_judge

SIM, RULE, SEED = 0x640000, 0x641000, 0x2fd35c
VARIANTS = 64
LINEUP = bytes([1, 0]*4 + [1])


def machine(archive):
    arm, _ = defense(archive)
    prepare_pitch_judge(arm)
    cpu = arm.cpu
    arm.put(STATS+12, ATT_ENTRY)
    arm.put(STATS+16, DEF_ENTRY)
    arm.put(GAME+0x208, DEF_ENTRY)
    arm.put(RULE+8, PLAY)
    cpu.mem_write(ATT_ENTRY+0xe, LINEUP)
    arm.call(0xed400, SIM)
    arm.call(0xeb5e8, SIM, PLAY, RULE, STATS, ATT_ENTRY, DEF_ENTRY, 0, 0, LEVEL, RUNNER_MGR, 0, 0)
    arm.put(SIM+0x74, ATT_ENTRY)
    arm.put(SIM+0x78, DEF_ENTRY)
    arm.put(ATT_TEAM+0xc, 1)
    cpu.mem_write(ATT_TEAM+0x14, bytes(cpu.mem_read(DEF_TEAM+0x14, 0x44)))
    arm.put(0x1eb8e8, 0x614000)

    def skip_stats(cpu, pc, size, context):
        cpu.reg_write(UC_ARM_REG_R0, 0)
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))
    for pc in (0xc60b0, 0xc6394, 0xc38f0):
        arm.hook(pc, skip_stats)
    # Packing (0xc8e56) only copies a surviving runner into a vacated slot
    # when the destination has its own auxiliary record.
    for i in range(4):
        arm.put(arm.word(RUNNERS+4*i)+0xcc, 0x650000+0x100*i)
    arm.call(0xc84d4, RUNNER_MGR)  # RemoveAll also clears inactive runners.
    return arm


def half(arm, slot, seed, inning=1):
    cpu = arm.cpu
    arm.call(0xc84d4, RUNNER_MGR)
    cpu.mem_write(PLAY, bytes(0x180))
    cpu.mem_write(PLAY+9, bytes([1, 0]))
    cpu.mem_write(PLAY+0x12d, bytes([9, 0, inning]))
    cpu.mem_write(ATT_ENTRY+0x32, bytes([slot]))
    arm.put(SEED, seed)
    events = bytearray()
    runs = 0
    for _ in range(512):
        arm.call(0xd7f64, PLAY)
        arm.put(SIM+0xc4, 0)
        # CSimulation::Simulate, 0xecb1e. Keep the fixed matchup throughout.
        roll = arm.call(0xd4f6c, 0, 100)
        arm.call(0xec3e4 if roll < 60 else 0xebf10, SIM)
        outs = cpu.mem_read(PLAY+6, 1)[0]
        score = cpu.mem_read(PLAY+0x143, 1)[0]
        changed = cpu.mem_read(ATT_ENTRY+0x295, 1)[0]
        if changed:
            advance_reserved_batter(arm)
        if changed or score != runs or outs >= 3:
            assert runs <= score <= runs+4 and outs <= 3
            events.extend((score-runs, outs, cpu.mem_read(ATT_ENTRY+0x32, 1)[0]))
            runs = score
        if outs == 3:
            return bytes(events)
    raise RuntimeError(f'Unfinished half for slot {slot}, seed {seed}')


def match_inputs(archive, arm):
    speeds = []
    for slot in (0, 1):
        arm.cpu.mem_write(ATT_ENTRY+0x32, bytes([slot]))
        batter = arm.call(0xcc2d0, ATT_ENTRY)
        speeds.append(arm.call(0xd6a78, ATT_TEAM, 3, batter, 1, 90, 1))
    table = archive.read('assets/data/pitchpattern_normal.arr')
    if len(table) != 658 or table[:10] != bytes([9]+[1]*9):
        raise ValueError('Unsupported pitch pattern array')
    return struct.pack('<4sHH', b'MAT1', *speeds) + table[10:]


def extract(archive):
    # Keep the old recording format and selector unchanged for regression
    # comparisons. Only the MAT1 table is linked into the Windows game.
    arm = machine(archive)
    inputs = match_inputs(archive, arm)
    records = [half(arm, slot, 1+slot*VARIANTS+i)
               for slot in range(9) for i in range(VARIANTS)]
    # Batting at 0xec64c adds five per extra inning when the factor exceeds
    # 50 and caps at 100. The adjustment has saturated by inning 19.
    records.extend(half(arm, slot, 1+inning*9*VARIANTS+slot*VARIANTS+i, inning)
                   for inning in range(10, 20) for slot in range(9) for i in range(VARIANTS//4))
    header = b'SIM2' + inputs[4:8] + struct.pack('<I', VARIANTS) + inputs[8:]
    pos = len(header) + 4*(len(records)+1)
    offsets = [pos]
    for record in records:
        offsets.append(offsets[-1]+len(record))
    return header + struct.pack(f'<{len(offsets)}I', *offsets) + b''.join(records)


if __name__ == '__main__':
    match_only = '--match' in sys.argv[3:]
    with zipfile.ZipFile(sys.argv[1]) as archive:
        data = match_inputs(archive, machine(archive)) if match_only else extract(archive)
    Path(sys.argv[2]).write_bytes(data)
    print(f'Match inputs, {len(data)} bytes' if match_only else
          f'{9*(VARIANTS+10*(VARIANTS//4))} reference half-innings, {len(data)} bytes')
