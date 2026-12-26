"""Build the same standalone Windows game with private, portable LLVM tools."""
from pathlib import Path
import os
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import build_windows as build


def main():
    apk = ROOT / 'input.apk'
    if build.digest(apk) != build.SUPPORTED_APK:
        raise SystemExit('The APK changed during setup.')
    tools, = (ROOT / 'compiler').glob('llvm-mingw-*/bin')
    cc = tools / 'clang.exe'
    flags = ['-std=c11', '-O2', '-ffp-contract=off', '-I.', '-I../../src']
    build.WORK.mkdir(parents=True, exist_ok=True)
    # Keep compiler scratch files and tool lookup private to this installation.
    env = dict(os.environ, TEMP=str(build.WORK), TMP=str(build.WORK),
               PATH=os.pathsep.join((str(tools), str(Path(os.environ['SystemRoot'])/'System32'))))
    build.python('translate', 'tools/compile_game.py', apk, build.WORK)
    build.pack_resources(apk)
    build.run('resources', [tools/'llvm-rc.exe', '/I.', '/fo', 'game.res', '../../src/windows.rc'], env)
    build.run('compile', [cc, *flags, '-c', '../../src/translated.c', '-o', 'translated.obj'], env)
    sources = [*build.CORE, 'src/windows.c', 'src/audio.c', 'src/profile_store.c']
    build.run('link', [cc, *flags, '-DCOBJMACROS', *('../../'+s for s in sources),
                       'translated.obj', 'game.res', '-static', '-s', '-mwindows',
                       '-lgdi32', '-luser32', '-lxaudio2_9', '-lole32', '-o', build.GAME], env)
    build.python('check', 'tests/test_package.py', build.WORK/build.GAME, apk, build.WORK)


if __name__ == '__main__':
    main()
