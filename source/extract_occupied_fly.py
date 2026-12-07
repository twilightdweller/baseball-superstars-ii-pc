"""Follow catches and runner decisions after walks or a single on the same ARM machine."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import struct
import sys
import zipfile

from extract_batted_flight import DEFENSE, GAME, PLAY
from extract_fly_outs import ATT_ENTRY, DEF_ENTRY, STATS, RUNNERS, advance_reserved_batter
from extract_home_run import begin_occupied_contact
from extract_walk import bases
from first_base_pitch_reference import judge_sample, prepare_pitch_judge

# Standard field descriptor, runner count, opening single flag, base change count, score tick.
HEADER = struct.Struct('<8BI4B')
CHANGE = struct.Struct('<4B')


def cases(fly_data):
    total, = struct.unpack_from('<I', fly_data)
    for i in range(total):
        group, order, hitter, outs = struct.unpack_from('<4B', fly_data, 4+12*i)
        if group >= 3:  # Only the original fly groups have occupied-base traces.
            continue
        for count in (1, 2, 3):
            yield group, order, hitter, outs, count, False
        if not hitter:
            yield group, order, hitter, outs, 1, True


def observe(args):
    apk, flight_path, key, pitch_count = args
    group, order, hitter, outs, count, single = key
    with zipfile.ZipFile(apk) as archive:
        arm, draw, runners = begin_occupied_contact(archive, Path(flight_path).read_bytes(), group, outs,
            walked=not single, hitter=hitter, count=count, order=order, pitch_count=pitch_count)
    # Relative lineup identities. 1 is the batter, 2 the runner initially on first.
    ids = {runner: i+2 for i, runner in enumerate(runners)}
    ids[arm.word(RUNNERS+4*count)] = 1
    ids[0] = 0
    # Credit a tag-up through the same statistics entries used on a loaded walk.
    if single:
        prepare_pitch_judge(arm)
        arm.cpu.mem_write(PLAY+0x11, bytes([1]))
    arm.put(STATS+12, ATT_ENTRY)
    arm.put(STATS+16, DEF_ENTRY)
    arm.put(GAME+0x208, DEF_ENTRY)
    holds, frames = [], []
    def caught(cpu, pc, size, context):
        holds.append((tick, arm.word(cpu.reg_read(arm.regs[0])+0x14)))
    arm.hook(0xa5ab0, caught)
    out_tick = 0
    for tick in range(1, 201):
        ended = arm.call(0xad5b4, DEFENSE)
        cpu = arm.cpu
        state = tuple(cpu.mem_read(PLAY+i, 1)[0] for i in (4, 5, 6, 11, 0x1e, 0x1f))
        if state[2] != outs and not out_tick:
            out_tick = tick
        assert state[:4] == (*pitch_count, outs+bool(out_tick), 13 if out_tick else 0), (key, tick, state)
        runs, against = cpu.mem_read(PLAY+0x142, 2)
        assert not against and runs == cpu.mem_read(PLAY+0x130, 1)[0] <= 1
        if runs:
            assert count == 3 and outs < 2 and out_tick
        if ended and runs:
            # RunnerMgr compacts surviving objects when the lead runner scores.
            assert bases(arm) == (runners[1], runners[2], 0)
            ids[runners[1]], ids[runners[2]] = 2, 3
        occupied = tuple(ids[obj] for obj in bases(arm))
        frames.append((state, occupied, draw(), runs))
        if ended:
            break
    assert ended and out_tick and holds, key
    catch, fielder = holds[0]
    assert arm.word(DEFENSE+0x18) == (25 if outs == 2 else 14)
    assert bytes(cpu.mem_read(ATT_ENTRY+0x295, 3))[::2] == bytes((1, count+1))
    sample = None
    if outs < 2:
        survivors = bases(arm)
        assert occupied == tuple(range(2, count+2-runs)) + (0,)*(3-count+runs), key
        assert advance_reserved_batter(arm) == count+1
        arm.call(0xd7f64, PLAY)
        sample = judge_sample(arm, False)
        assert bases(arm) == survivors
    return (group, order, hitter, outs, fielder, catch, out_tick, tick), frames, sample


def observations(apk, flight_path, fly_path, pitch_count):
    keys = list(cases(Path(fly_path).read_bytes()))
    with ProcessPoolExecutor(max_workers=6) as pool:
        results = pool.map(observe, ((apk, flight_path, key, pitch_count) for key in keys))
        yield from zip(keys, results)


def extract(apk, flight_path, destination):
    records, data = [], bytearray()
    for key, (field, frames, _) in observations(apk, flight_path, destination.with_name('fly-outs.bin'), (0, 0)):
        count, single = key[-2:]
        changes = bytearray()
        previous = tuple(range(2, count+2)) + (0,)*(3-count)
        score_tick = 0
        for tick, (state, occupied, _, runs) in enumerate(frames, 1):
            if runs and not score_tick:
                score_tick = tick
            if occupied != previous:
                changes.extend(CHANGE.pack(tick, *occupied))
                previous = occupied
        data.extend(changes)
        records.append((field, len(data), count, single, len(changes)//CHANGE.size, score_tick))
        data.extend(b''.join(frame[2] for frame in frames))
    assert records
    start = 4 + HEADER.size*len(records)
    table = b''.join(HEADER.pack(*field, start+offset, count, single, changes, score_tick)
                     for field, offset, count, single, changes, score_tick in records)
    temp = destination.with_suffix('.tmp')
    temp.write_bytes(struct.pack('<I', len(records)) + table + data)
    temp.replace(destination)
    print(f'{len(records)} occupied fly balls through defense end.')


if __name__ == '__main__':
    extract(sys.argv[1], sys.argv[2], Path(sys.argv[3]))
