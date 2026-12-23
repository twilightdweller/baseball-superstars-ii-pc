"""Build a single native Windows game from the supported Android APK."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parent
WORK = ROOT / 'build' / 'game'
GAME = 'BaseballSuperstarsII.exe'
OUTPUT = ROOT / 'dist' / GAME
SUPPORTED_APK = '8c5072f3d249752846c176d95e6dea400a0e65a6d9fa511b6dcf9e3ed545a2b4'
CORE = ['src/runtime.c', 'src/platform.c', 'src/program.c']
TEST_DLL = WORK / 'game-tests.dll'


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def toolchain():
    """Get the x64 developer environment once. Run subsequent tools directly."""
    pf = Path(os.environ.get('ProgramFiles(x86)', r'C:\Program Files (x86)'))
    vswhere = pf / 'Microsoft Visual Studio/Installer/vswhere.exe'
    if not vswhere.is_file():
        raise SystemExit('Install Visual Studio Build Tools with Desktop development with C++.')
    found = subprocess.check_output([vswhere, '-utf8', '-latest', '-products', '*', '-requires',
                                     'Microsoft.VisualStudio.Component.VC.Tools.x86.x64',
                                     '-property', 'installationPath']).decode('utf-8-sig').strip()
    if not found:
        raise SystemExit('The Visual Studio x64 C++ build tools are missing.')
    setup = Path(found) / 'Common7/Tools/VsDevCmd.bat'
    script = WORK / 'toolchain.cmd'
    script.write_text('@echo off\ncall "%BS2_VSDEV%" -no_logo -arch=x64 -host_arch=x64 >nul\n'
                      'if errorlevel 1 exit /b 1\nset\n', encoding='ascii')
    output = subprocess.check_output(['cmd.exe', '/d', '/u', '/c', script.name],
                                     cwd=WORK, env=dict(os.environ, BS2_VSDEV=str(setup)))
    env = {}
    for line in output.decode('utf-16-le').splitlines():
        name, sep, value = line.partition('=')
        if sep and name:
            env[name.upper()] = value
    for tool in ('cl.exe', 'rc.exe'):
        if not shutil.which(tool, path=env.get('PATH', '')):
            raise SystemExit(f'{tool} missing. Install the MSVC x64 tools and Windows SDK.')
    return env


def run(label, command, env=None):
    print(f'Running {label}', flush=True)
    log = WORK / (label + '.log')
    with log.open('wb') as output:
        result = subprocess.run(command, cwd=WORK, env=env, stdout=output, stderr=subprocess.STDOUT)
    if result.returncode:
        print(log.read_text(encoding='utf-8', errors='replace')[-3000:], file=sys.stderr)
        raise SystemExit(f'{label} failed. See {log}')
    print(f'{label} passed', flush=True)


def python(label, script, *args):
    # Test assertions must stay enabled even when PYTHONOPTIMIZE is set.
    run(label, [sys.executable, '-E', '-B', '-u', ROOT / script, *args])


def icon(archive):
    """Wrap the APK's three global application icons in a Windows ICO directory."""
    images = []
    for density in ('ldpi', 'mdpi', 'hdpi'):
        png = archive.read(f'res/drawable-{density}/icon_global.png')
        width, height = struct.unpack_from('>II', png, 16)
        images.append((width, height, png))
    out = bytearray(struct.pack('<HHH', 0, 1, len(images)))
    offset = len(out) + 16 * len(images)
    for width, height, png in images:
        out += struct.pack('<BBBBHHII', width, height, 0, 0, 1, 32, len(png), offset)
        offset += len(png)
    return out + b''.join(png for _, _, png in images)


def pack_resources(apk):
    with zipfile.ZipFile(apk) as archive, (WORK / 'program-assets.bin').open('wb') as pack:
        (WORK / 'game.ico').write_bytes(icon(archive))
        assets = [f for f in archive.infolist() if f.filename.startswith('assets/') and f.file_size]
        pack.write(struct.pack('<I', len(assets)))
        for asset in assets:
            path = asset.filename[len('assets/'):].encode('utf-8') + b'\0'
            pack.write(struct.pack('<II', len(path), asset.file_size))
            pack.write(path)
            pack.write(archive.read(asset))
    python('audio', 'tools/pack_audio.py', apk, WORK / 'program-audio.bin')
    python('points', 'tools/pack_points.py', apk, WORK / 'points_menu.inc')


def compile_game(apk, env, tests):
    cl = Path(shutil.which('cl.exe', path=env['PATH']))
    rc = shutil.which('rc.exe', path=env['PATH'])
    python('translate', 'tools/compile_game.py', apk, WORK)
    obj = WORK / 'translated.obj'
    stamp = obj.with_suffix('.sha256')
    flags = ['/nologo', '/std:c11', '/c', '/O2', '/bigobj', '/MT', '/I.', '/Fo' + obj.name]
    key = hashlib.sha256(' '.join(flags).encode())
    for path in (WORK / 'game_native.inc', ROOT / 'src/translated.c', ROOT / 'src/machine.h',
                 cl, cl.with_name('c1.dll')):
        key.update(digest(path).encode())
    signature = key.hexdigest() + ' '
    if not (obj.exists() and stamp.exists() and stamp.read_text() == signature + digest(obj)):
        run('compile-translated', [cl, *flags, ROOT / 'src/translated.c'], env)
        stamp.write_text(signature + digest(obj))
    else:
        print('Reusing verified translation object.', flush=True)

    def link(output, sources, extra=(), libraries=()):
        dll = output.endswith('.dll')
        flags = ['/nologo', '/std:c11', '/O2', '/W4', '/WX', '/MT', '/I' + str(ROOT / 'src'), '/I.']
        paths = [ROOT / s for s in sources]
        options = list(libraries)
        if output==TEST_DLL.name:
            flags.append('/DBS2_TEST')
        if dll:
            flags.append('/LD')
            # ctypes loads both test DLLs directly. Avoid replacing an
            # otherwise unused import library on each verification build.
            options.append('/NOIMPLIB')
            exports = {symbol for p in paths for symbol in re.findall(r'\b(bs2_\w+)\s*\(', p.read_text())}
            options.extend('/EXPORT:' + name for name in sorted(exports))
        run('link-' + Path(output).stem, [cl, *flags, *paths, *extra, '/Fe:' + output,
                                         '/link', *options], env)

    pack_resources(apk)
    run('resources', [rc, '/nologo', '/I.', '/fo', 'game.res', ROOT / 'src/windows.rc'], env)
    link(GAME, [*CORE, 'src/windows.c', 'src/audio.c', 'src/profile_store.c'], [obj, 'game.res'],
         ['gdi32.lib', 'user32.lib', 'xaudio2.lib', 'ole32.lib', '/SUBSYSTEM:WINDOWS'])
    if tests:
        link(TEST_DLL.name, [*CORE, 'tests/roster.c', 'tests/test_program.c'], [obj])
        link('profile-store.dll', ['src/profile_store.c'])
        link('audio-test.exe', ['tests/test_audio.c', 'src/audio.c'],
             libraries=['xaudio2.lib', 'ole32.lib'])


def verify(apk, modes):
    inputs = [apk, TEST_DLL, WORK]
    python('test-package', 'tests/test_package.py', WORK / GAME, apk, WORK)
    run('test-audio', [WORK / 'audio-test.exe', WORK / 'program-audio.bin'])
    python('test-profile', 'tests/test_profile.py', WORK)
    for name in ('program', 'rosters', 'boot'):
        python('test-' + name, f'tests/test_{name}.py', *inputs)
    python('test-points', 'tests/test_points.py', apk, WORK, WORK / GAME)
    jobs = [
        ('test-unlocks', 'tests/test_unlocks.py', apk, WORK),
        ('test-window', 'tests/test_window.py', *inputs, WORK / GAME),
        ('test-display', 'tests/test_display.py', *inputs),
        ('test-fastballs', 'tests/test_display.py', *inputs, '--fastballs'),
    ]
    if modes:
        jobs += [('test-modes', 'tests/test_modes.py', *inputs),
                 ('test-progression', 'tests/test_modes.py', *inputs, '--extended')]
    with ThreadPoolExecutor(max_workers=min(len(jobs), os.cpu_count() or 1)) as pool:
        futures = [pool.submit(python, *job) for job in jobs]
        for future in futures:
            future.result()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apk', type=Path, default=ROOT / 'baseball-superstars-ii.apk',
                        help='Path to your matching APK.')
    checks = parser.add_mutually_exclusive_group()
    checks.add_argument('--verify', action='store_true',
                        help='Also test startup, sound, saves, G Points, item unlocks, Exhibition and the standalone executable.')
    checks.add_argument('--verify-modes', action='store_true',
                        help='Run all verification including the longer progression replays.')
    args = parser.parse_args()
    if sys.version_info < (3, 11):
        parser.error('Use 64-bit Python 3.11 or later.')
    apk = args.apk.resolve()
    if not apk.is_file():
        parser.error(f'APK missing at {apk}. Use --apk to select your file.')
    if digest(apk) != SUPPORTED_APK:
        parser.error('Unsupported APK. Required SHA-256 ' + SUPPORTED_APK)
    if sys.platform != 'win32':
        parser.error('Run this build on Windows with the MSVC x64 tools installed.')
    WORK.mkdir(parents=True, exist_ok=True)
    tests = args.verify or args.verify_modes
    compile_game(apk, toolchain(), tests)
    if tests:
        verify(apk, args.verify_modes)
    # A failed build or test must leave the last playable game intact.
    OUTPUT.parent.mkdir(exist_ok=True)
    try:
        (WORK / GAME).replace(OUTPUT)
    except PermissionError:
        raise SystemExit(f'Close the running game and make sure Windows can replace {OUTPUT}.')
    print(f'Game ready at {OUTPUT}')


if __name__ == '__main__':
    main()
