"""Check the public ZIP and launcher contract on Windows. --full builds a private game."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import urllib.request
import zipfile
import zlib

import jsonschema

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = 'https://recomplauncher.com/schema/recomplauncher.json'


def exercise(path, command, env, title):
    """Observe only the expected test executable, even if a user game is open."""
    import ctypes as C
    from ctypes import wintypes as W
    import time

    user = C.WinDLL('user32')
    kernel = C.WinDLL('kernel32')
    enum = C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
    user.EnumWindows.argtypes = [enum, W.LPARAM]
    user.GetWindowThreadProcessId.argtypes = [W.HWND, C.POINTER(W.DWORD)]
    user.GetWindowTextW.argtypes = [W.HWND, W.LPWSTR, C.c_int]
    user.PostMessageW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]
    kernel.OpenProcess.restype = W.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes = [W.HANDLE, W.DWORD, W.LPWSTR, C.POINTER(W.DWORD)]
    kernel.CloseHandle.argtypes = [W.HANDLE]
    windows = []

    @enum
    def visit(hwnd, unused):
        caption = C.create_unicode_buffer(240)
        user.GetWindowTextW(hwnd, caption, len(caption))
        if not caption.value.startswith('Baseball Superstars II'):
            return True
        pid = W.DWORD()
        user.GetWindowThreadProcessId(hwnd, C.byref(pid))
        handle = kernel.OpenProcess(0x1000, False, pid.value)
        if handle:
            image = C.create_unicode_buffer(1024)
            size = W.DWORD(len(image))
            if kernel.QueryFullProcessImageNameW(handle, 0, image, C.byref(size)) and Path(image.value) == path:
                windows.append((hwnd, caption.value))
            kernel.CloseHandle(handle)
        return True

    child = subprocess.Popen(command, cwd=command[0].parent, env=env)
    try:
        deadline = time.monotonic()+30
        while True:
            windows.clear()
            user.EnumWindows(visit, 0)
            if windows and title in windows[0][1]:
                break
            assert child.poll() is None and time.monotonic() < deadline, (child.poll(), windows)
            time.sleep(.1)
        print('Opened', windows[0][1], flush=True)
        time.sleep(7 if path != command[0] else .5)
        assert child.poll() is None
        assert user.PostMessageW(windows[0][0], 0x10, 0, 0)
        assert child.wait(timeout=10) == 0
    finally:
        if child.poll() is None:
            for hwnd, _ in windows:
                user.PostMessageW(hwnd, 0x10, 0, 0)
            child.kill()
            child.wait()


def check(archive, apk, schema, full):
    manifest = json.loads((ROOT/'recomplauncher.json').read_bytes())
    assert manifest['$schema'] == SCHEMA
    jsonschema.validate(manifest, schema)
    raw = apk.read_bytes()
    dump = manifest['inputs'][0]['dumps'][0]
    assert dump['size'] == len(raw) and dump['crc32'] == f'{zlib.crc32(raw):08x}'
    assert hashlib.sha256(raw).hexdigest() in (ROOT/'README.md').read_text(encoding='utf-8')
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    assert archive.with_suffix('.zip.sha256').read_text().strip() == f'{digest}  {archive.name}'
    name, = manifest['prepare']['program']
    assert manifest['start']['program'] == [name] == ['BaseballSuperstarsII-Launcher.exe']
    (ROOT/'build').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT/'build') as private:
        root = Path(private)
        install = root/'Portable game'
        with zipfile.ZipFile(archive) as package:
            assert sorted(package.namelist()) == sorted([name, 'recomplauncher.json', 'LICENSE'])
            for item in ('recomplauncher.json', 'LICENSE'):
                assert package.read(item) == (ROOT/item).read_bytes()
            package.extractall(install)
        exe = install/name
        data = install/'recompdata'
        system = Path(os.environ['SystemRoot'])
        local, temp = root/'Local AppData', root/'Temp'
        local.mkdir()
        temp.mkdir()
        env = dict(os.environ, LOCALAPPDATA=str(local), TEMP=str(temp), TMP=str(temp),
                   PATH=os.pathsep.join(map(str, (system/'System32', system))))
        for key in ('BS2_PROFILE_DIR', 'RECOMPLAUNCHER', 'RECOMPLAUNCHER_DATA'):
            env.pop(key, None)
        exercise(exe, [exe], env, 'Baseball Superstars II Launcher')
        env.update(RECOMPLAUNCHER='1', RECOMPLAUNCHER_DATA=str(data),
                   BS2_PROFILE_DIR=str(root/'Unrelated profile'))

        def args(step, copy=None):
            return [arg.replace('{data}', str(data)).replace('{input:game}', str(copy))
                    for arg in manifest[step]['args'] if copy or '{input:game}' not in arg]

        def run(argv, expected, ok=False):
            result = subprocess.run([exe, *argv], env=env, cwd=install, timeout=900,
                                    capture_output=True, encoding='utf-8')
            out = result.stdout if ok or expected.startswith('wrong-input') else result.stderr
            assert result.returncode == (0 if ok else 1) and expected in out, result
            return result.stdout.splitlines()

        wrong = root/'Unsupported copy.apk'
        wrong.write_bytes(b'wrong')
        run([], 'Set Up')
        run(['--install-only', str(apk)], 'Set Up')
        run(args('start'), 'needs a build')
        run(args('prepare'), 'wrong-input game ')
        run(args('prepare', wrong), 'wrong-input game ')
        run(args('prepare', apk), '--download-tools')
        assert not (data/'game').exists()
        scratch = data/'cache/bs2'
        scratch.mkdir()
        (scratch/'partial').write_bytes(b'unfinished')
        run(args('prepare'), 'cannot reuse')
        assert (scratch/'partial').is_file()
        (scratch/'.bs2-work').touch()
        run(args('prepare'), 'wrong-input game ')
        assert not scratch.exists()
        print('Schema, package, standalone window, input, consent and interrupted setup checks passed.')
        if not full:
            return

        tools, = manifest['prepare']['options']
        assert tools['required'] and not tools['default']
        progress = run(args('prepare', apk) + tools['args'], 'progress 1 Ready to play', True)
        values = [float(s.split()[1]) for s in progress if s.startswith('progress ')]
        assert values == sorted(values) and 0 <= values[0] < values[-1] == 1
        game, stamp = [Path(p.replace('{data}', str(data))) for p in manifest['prepare']['done']]
        assert game.is_file() and stamp.is_file() and not scratch.exists()
        assert (data/'game/source.apk').read_bytes() == raw == apk.read_bytes()
        dates = [p.stat().st_mtime_ns for p in (game, stamp)]
        run(args('prepare', wrong), 'wrong-input game ')
        run(args('prepare'), 'progress 1 Already built', True)
        assert dates == [p.stat().st_mtime_ns for p in (game, stamp)]
        valid = stamp.read_bytes()
        stamp.write_bytes(b'incomplete')
        run(args('start'), 'needs a build')
        run(args('prepare'), '--download-tools')
        stamp.write_bytes(valid)
        choices = manifest['settings'][0]['choices']
        exercise(game, [exe, *args('start'), *choices[1]['args']], env, 'Muted (M to unmute)')
        saves = [Path(p.replace('{data}', str(data))) for p in manifest['saves']]
        assert any(p.is_file() and p.stat().st_size for p in saves)
        exercise(game, [exe, *args('start'), *choices[0]['args']], env, 'M mute')
        assert not (root/'Unrelated profile').exists() and not (local/'BaseballSuperstarsII').exists()
        assert not (local/'Programs/BaseballSuperstarsII').exists()
        print('Private build, reuse, direct launches, child exit, sound options and isolated profile passed.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('zip', type=Path)
    parser.add_argument('apk', type=Path)
    parser.add_argument('--schema', type=Path, help='Local copy of the official schema')
    parser.add_argument('--full', action='store_true', help='Download tools, compile and start the game twice')
    options = parser.parse_args()
    if options.schema:
        spec = json.loads(options.schema.read_bytes())
    else:
        with urllib.request.urlopen(SCHEMA, timeout=30) as response:
            spec = json.load(response)
    check(options.zip.resolve(), options.apk.resolve(), spec, options.full)
