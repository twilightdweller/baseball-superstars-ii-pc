"""Grow a corpus of menu inputs using translated entry coverage and ARM replays."""
import argparse
import hashlib
import json
from pathlib import Path
from random import Random
import zipfile

from test_boot import EPOCH_MS, HOST, load_dll, resources
from test_display import ANDROID, verify_replay


def main(apk_path, directory, seed, trials):
    dll = load_dll(directory/'bs2-live-field.dll')
    image = (directory/'program-data.bin').read_bytes()
    inventory = json.loads((directory/'translation.json').read_text())
    entries = {int(a,16) for m in inventory['modules'].values() for a in m['entries']}-HOST-ANDROID
    # Treat the deterministic Exhibition replay as the starting coverage.
    baseline = directory/'display-coverage.json'
    covered = {int(a,16) for a in json.loads(baseline.read_text())['display_entries']} if baseline.exists() else set()
    initial = len(covered)
    rng = Random(seed)
    # Mutate one path at a time. Include the bottom tabs, dialog actions,
    # carousel, player roles and back buttons, plus occasional arbitrary taps.
    targets = [(240,y) for y in (31,56,82,110,147,172,198)]
    targets += [(x,239) for x in (47,144,240,334,429)]
    targets += [(x,215) for x in (145,235,330)] + [(24,304),(457,302),(308,290)]
    seeds = [[(150,240,y),(179,240,110)] for y in (31,56,82,147,172,198)]
    seeds += [[(150,x,239),(183,x,239)] for x in (47,144,334,429)]
    seeds += [[(150,240,110),(176,x,216)] for x in (165,330)]
    rng.shuffle(seeds)
    corpus = []
    output = directory/f'exploration-{seed}.json'

    def save(pending=None):
        record = dict(seed=seed, baseline=initial, reached=len(covered), corpus=corpus, pending=pending)
        output.write_text(json.dumps(record, indent=2)+'\n')

    with zipfile.ZipFile(apk_path) as apk:
        files = resources(apk)
        for iteration in range(trials):
            if seeds and (not corpus or iteration%2==0):
                taps = seeds.pop()
            else:
                taps = list(rng.choice(corpus)['taps']) if corpus else [(150,240,110)]
                if len(taps)>1 and (len(taps)>9 or rng.randrange(4)==0):
                    taps = taps[:rng.randint(1,len(taps)-1)]
            for _ in range(rng.randint(1,3)):
                x, y = rng.choice(targets) if rng.randrange(5) else (rng.randrange(480),rng.randrange(320))
                taps.append((taps[-1][0]+rng.randint(20,48),x,y))
            frames = taps[-1][0]+48
            case = dict(trial=iteration, frames=frames, taps=taps)
            # Keep the reproducer even if the native process dies mid-test.
            save(case)
            program = dll.bs2_program_open(image, len(image), files, len(files), 0, EPOCH_MS, None)
            assert program
            try:
                _, pixels, hits, _, _ = verify_replay(
                    apk, dll, image, program, frames, {i:(x,y) for i,x,y in taps}, {})
            finally:
                dll.bs2_program_close(program)
            new = {pc for pc in entries-covered if hits[pc>>4] & (1<<((pc>>1)&7))}
            if new:
                covered.update(new)
                corpus.append(dict(**case, added=[hex(a) for a in sorted(new)],
                                   last_frame=hashlib.sha256(pixels).hexdigest()))
            save()
            print(f'Trial {iteration}: {frames} frames matched, {len(new)} new entries.', flush=True)
    print(f'{len(corpus)} sequences retained, {len(covered)-initial} additional entries.')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('apk', type=Path)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--seed', type=int, default=37)
    parser.add_argument('--trials', type=int, default=12)
    args = parser.parse_args()
    if args.trials<1:
        parser.error('Trials must be positive.')
    main(args.apk.resolve(), args.directory.resolve(), args.seed, args.trials)
