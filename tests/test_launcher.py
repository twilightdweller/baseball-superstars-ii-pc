"""Exercise the launcher in an isolated Windows account directory with no developer PATH."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


def test(launcher, apk):
    system = Path(os.environ['SystemRoot'])
    with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]/'build') as private:
        root = Path(private)
        downloads = root/'Downloads'
        downloads.mkdir()
        exe = downloads/launcher.name
        shutil.copyfile(launcher, exe)
        user = root/'Local AppData'
        env = dict(os.environ, LOCALAPPDATA=str(user),
                   PATH=os.pathsep.join(map(str, (system/'System32', system))))
        env.pop('BS2_PROFILE_DIR', None)
        saves = user/'BaseballSuperstarsII'
        saves.mkdir(parents=True)
        profile = {f'profile-{i}.dat': os.urandom(257+i) for i in range(2)}
        for name, data in profile.items():
            (saves/name).write_bytes(data)
        target = user/'Programs'/'BaseballSuperstarsII'/'BaseballSuperstarsII.exe'
        target.parent.mkdir(parents=True)
        previous = b'prior installation'
        target.write_bytes(previous)

        def run(path, success):
            result = subprocess.run([exe, '--install-only', path], env=env, cwd=downloads,
                                    capture_output=True, timeout=900)
            if result.stdout:
                print(result.stdout.decode(errors='replace').splitlines()[-1], flush=True)
            assert result.returncode == (0 if success else 1), result.stderr.decode(errors='replace')
            assert {p.name:p.read_bytes() for p in saves.iterdir()} == profile
            assert not list(user.glob('BS2-*'))
            assert list(downloads.iterdir()) == [exe]
            assert list(target.parent.iterdir()) == [target]
            if not success:
                assert target.read_bytes() == previous

        wrong = root/'wrong.apk'
        wrong.write_bytes(b'unsupported')
        run(wrong, False)
        run(root/'missing.apk', False)
        print('Missing and mismatched APKs left the installed game and both save generations intact.', flush=True)

        def digest(path):
            with path.open('rb') as source:
                return hashlib.file_digest(source, 'sha256').digest()

        picked = root/'Selected game copy.apk'
        shutil.copyfile(apk, picked)
        run(picked, True)
        assert digest(picked) == digest(apk)
        assert target.stat().st_size > 39000000
        with target.open('rb') as game:
            assert game.read(2) == b'MZ'
        print('Standalone launcher built and checked one Windows game with private tools and preserved both saves.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('launcher', type=Path)
    parser.add_argument('apk', type=Path)
    args = parser.parse_args()
    test(args.launcher.resolve(), args.apk.resolve())
