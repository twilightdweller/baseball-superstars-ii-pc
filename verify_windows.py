"""Build the unchanged recovered C code and run the checkpoint tests on Windows.

Usage: python verify_windows.py [--apk PATH]
Requires VS C++ Build Tools, Windows SDK, pyelftools, unicorn, Pillow and FFmpeg.
The build extracts the viewer artwork from the APK. Verification also uses its original ARM library.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'source'
BUILD = ROOT / 'build'
SUPPORTED_APK = '8c5072f3d249752846c176d95e6dea400a0e65a6d9fa511b6dcf9e3ed545a2b4'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apk', type=Path, default=ROOT / 'baseball-superstars-ii.apk')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--verify-startup', action='store_true',
                      help='Build and check the original Windows menu from the APK. No match cache required.')
    mode.add_argument('--verify-modes', action='store_true',
                      help='Check offline progression and profile reloads against the supplied ARM library.')
    mode.add_argument('--verify-cpu', action='store_true',
                      help='Check native team loading and live CPU turns against ARM, without replacing the viewer.')
    mode.add_argument('--rebuild-game', action='store_true',
                      help='Rebuild the Windows game, field code and artwork using cached play data from the same APK.')
    mode.add_argument('--runner-games', action='store_true',
                      help='Run 25 accelerated games using the last built field routines and viewer resources.')
    mode.add_argument('--quick-flight', action='store_true',
                        help='Build just ball physics and compare with the last extracted paths. Skips live ARM tests.')
    args = parser.parse_args()
    if args.verify_modes:
        args.verify_startup = True
    apk = args.apk.resolve()
    if not (args.runner_games or args.quick_flight):
        if not apk.is_file() or hashlib.sha256(apk.read_bytes()).hexdigest()!=SUPPORTED_APK:
            parser.error('This translation requires the APK with SHA-256 ' + SUPPORTED_APK)
    output_dir = BUILD / 'startup' if args.verify_startup else BUILD
    output_dir.mkdir(parents=True,exist_ok=True)
    results = []
    env = os.environ.copy()
    env['BS2_TEST_LIB_DIR'] = str(output_dir)

    def run(label, command, cwd=SOURCE):
        result = subprocess.run(command, cwd=cwd, env=env, capture_output=True, text=True)
        output = result.stdout + result.stderr
        (output_dir / (label + '.log')).write_text(output, encoding='utf-8')
        results.append({'check': label, 'exit_code': result.returncode})
        print(f'{label}: {"PASS" if result.returncode == 0 else "FAIL"}')
        print(output[-3000:].rstrip(), flush=True)
        return result.returncode == 0

    vswhere = Path(os.environ.get('ProgramFiles(x86)', r'C:\Program Files (x86)')) / 'Microsoft Visual Studio/Installer/vswhere.exe'
    found = subprocess.check_output([str(vswhere), '-latest', '-products', '*', '-requires',
                                     'Microsoft.VisualStudio.Component.VC.Tools.x86.x64',
                                     '-property', 'installationPath'], text=True).strip()
    if not found:
        raise SystemExit('Visual Studio C++ build tools were not found.')
    vcvars = Path(found) / 'Common7/Tools/VsDevCmd.bat'
    common = ['cl', '/nologo', '/std:c11', '/O2', '/W4', '/WX', '/MT', '/Fo:' + str(output_dir) + '\\']

    def compile_target(name, sources, dll=False, gui=False):
        target_dir = BUILD if name=='BS2-Original' else output_dir
        output = target_dir / (name + ('.dll' if dll else '.exe'))
        # Remove a previous output so a failed build cannot run a stale binary.
        output.unlink(missing_ok=True)
        if dll:
            # LINK replaces its import library when the export table changes.
            for suffix in ('.lib', '.exp'):
                output.with_suffix(suffix).unlink(missing_ok=True)
        command = common + (['/LD'] if dll else []) + sources + ['/Fe:' + str(output)]
        compile_resources = ''
        if name=='BS2-Original':
            resource_file = output_dir/'original.rc'
            resource_file.write_text(
                f'101 RCDATA "{(output_dir/"program-data.bin").as_posix()}"\n'
                f'102 RCDATA "{(output_dir/"program-assets.bin").as_posix()}"\n'
                f'103 RCDATA "{(output_dir/"program-audio.bin").as_posix()}"\n', encoding='utf-16')
            resource = output_dir/'original.res'
            compile_resources = subprocess.list2cmdline(
                ['rc.exe','/nologo','/fo',str(resource),str(resource_file)])+'\nif errorlevel 1 exit /b 1\n'
            command += [str(resource),'/link','gdi32.lib','user32.lib','xaudio2.lib','ole32.lib','/SUBSYSTEM:WINDOWS']
        elif name=='test_audio':
            command += ['/link','xaudio2.lib','ole32.lib']
        elif gui:
            resource_file = BUILD / 'batting-art.rc'
            bitmap_names = ['batting-view-1.bmp', 'batting-view-2.bmp', 'pitch-ball.bmp', 'swing-1.bmp', 'swing-2.bmp']
            resource_file.write_text(''.join(
                f'{index} BITMAP "{(BUILD / bmp).as_posix()}"\n'
                for index, bmp in enumerate(bitmap_names, 101)) +
                f'106 RCDATA "{(BUILD / "batting-launch.bin").as_posix()}"\n'
                f'107 RCDATA "{(BUILD / "fly-outs.bin").as_posix()}"\n'
                f'108 RCDATA "{(BUILD / "ground-outs.bin").as_posix()}"\n'
                f'109 RCDATA "{(BUILD / "double-plays.bin").as_posix()}"\n'
                f'110 RCDATA "{(BUILD / "walks.bin").as_posix()}"\n'
                f'111 RCDATA "{(BUILD / "home-runs.bin").as_posix()}"\n'
                f'115 RCDATA "{(BUILD / "field-atlas.bin").as_posix()}"\n'
                f'114 RCDATA "{(BUILD / "field-native.bin").as_posix()}"\n'
                f'113 RCDATA "{(BUILD / "match.bin").as_posix()}"\n'
                f'112 RCDATA "{(BUILD / "occupied-fly.bin").as_posix()}"\n', encoding='utf-16')
            resource = BUILD / 'batting-art.res'
            compile_resources = subprocess.list2cmdline(
                ['rc.exe', '/nologo', '/fo', str(resource), str(resource_file)]) + '\nif errorlevel 1 exit /b 1\n'
            command += [str(resource), '/link', 'gdi32.lib', 'user32.lib', 'msimg32.lib', '/SUBSYSTEM:WINDOWS']
        elif dll:
            exports = sorted(set(symbol for file in sources if file.endswith('.c') for symbol in
                                 re.findall(r'\b(bs2_\w+)\s*\(', (SOURCE / file).read_text())))
            command += ['/link'] + ['/EXPORT:' + name for name in exports]
        script = output_dir / ('compile-' + name + '.cmd')
        script.write_text('@echo off\ncall "' + str(vcvars) + '" -arch=x64 -host_arch=x64\n'
                          'if errorlevel 1 exit /b 1\n' + compile_resources + subprocess.list2cmdline(command) + '\n')
        return run('build-' + name, ['cmd.exe', '/d', '/c', str(script)])

    if args.quick_flight:
        if not all((BUILD / name).is_file() for name in ('batted-flight.bin', 'batting-launch.bin')):
            parser.error('Run the full build first to extract the batting references.')
        sources = ['src/' + name + '.c' for name in ('trajectory', 'ball_motion', 'batted_flight', 'pitch_curve')]
        if not compile_target('bs2-flight-check', sources, dll=True):
            return 1
        return 0 if run('cached-flight', [sys.executable, 'test_batted_flight.py', '--cached',
                                        str(BUILD / 'bs2-flight-check.dll'), str(BUILD / 'batted-flight.bin')]) else 1

    viewer = ['src/' + name + '.c' for name in
              ['pitch_viewer', 'game', 'menu', 'pitch_path', 'pitch_curve', 'projection', 'pitch_scene', 'camera',
               'taken_pitch', 'pitch_rules', 'pitch_flow', 'batting', 'batted_flight', 'fly_out', 'ground_out', 'force_play', 'walk', 'home_run', 'trajectory', 'ball_motion']]
    field_obj = output_dir / 'field_pages.obj'
    viewer.extend(['src/live_field.c','src/field_raster.c','src/simulation.c',
                   'src/platform.c','src/program.c','src/roster.c',str(field_obj)])
    if args.runner_games:
        resources = BUILD / 'batting-art.res'
        if not resources.is_file() or not field_obj.is_file():
            parser.error('Run a full build first to generate the viewer resources and field routines.')
        test_sources = ['test_runner_games.c', *viewer[1:], str(resources),
                        'user32.lib', 'gdi32.lib', 'msimg32.lib']
        if not compile_target('test-runner-games', test_sources):
            return 1
        return 0 if run('runner-games', [str(BUILD / 'test-runner-games.exe')]) else 1

    def build_field():
        extra = ['--startup-only'] if args.verify_startup else []
        if not run('compile-field-source', [sys.executable, 'compile_field.py', str(apk), str(output_dir), *extra]):
            return False
        command = ['cl', '/nologo', '/std:c11', '/c', '/Od', '/bigobj', '/MT',
                   '/I' + str(output_dir), '/Fo' + str(field_obj), 'src/field_pages.c']
        script = output_dir / 'build-field-pages.cmd'
        script.write_text('@echo off\ncall "' + str(vcvars) + '" -arch=x64 -host_arch=x64\n'
                          'if errorlevel 1 exit /b 1\n' + subprocess.list2cmdline(command) + '\n')
        # This is by far the largest object. Check both inputs and output
        # before reusing it, even when the source timestamp has changed.
        key = hashlib.sha256(script.read_bytes())
        for path in [output_dir/'field_native.inc', SOURCE/'src/field_pages.c',
                     *sorted((SOURCE/'src').glob('*.h')), vcvars]:
            key.update(hashlib.sha256(path.read_bytes()).digest())
        stamp = field_obj.with_suffix('.sha256')
        def signature():
            return key.hexdigest() + ' ' + hashlib.sha256(field_obj.read_bytes()).hexdigest()
        if field_obj.exists() and stamp.exists() and stamp.read_text()==signature():
            print('Reusing verified translation object.', flush=True)
            return True
        if not run('build-field-pages', ['cmd.exe', '/d', '/c', str(script)]):
            return False
        stamp.write_text(signature())
        return True
    def rebuild_field():
        return (build_field() and
                run('extract-field-art', [sys.executable, 'field_scene.py', str(apk), str(BUILD)]) and
                run('extract-match', [sys.executable, 'extract_simulation.py', str(apk), str(BUILD / 'match.bin'), '--match']) and
                compile_target('bs2-live-field', [*viewer[1:], 'test_program.c'], dll=True))

    def test_runtime(*tests):
        inputs = [str(apk), str(output_dir / 'bs2-live-field.dll'), str(output_dir)]
        return all(run(test, [sys.executable, test+'.py', *inputs]) for test in tests)

    def check_store():
        return (compile_target('profile-store', ['src/profile_store.c'], dll=True) and
                run('test_profile', [sys.executable, 'test_profile.py', str(output_dir)]))

    def build_original():
        # Keep the APK's original compressed payloads. The translated game
        # asks for these by path and performs its own decompression.
        with zipfile.ZipFile(apk) as archive, (output_dir/'program-assets.bin').open('wb') as pack:
            files = [f for f in archive.infolist() if f.filename.startswith('assets/') and f.file_size]
            pack.write(struct.pack('<I', len(files)))
            for f in files:
                path = f.filename[len('assets/'):].encode('utf-8')+b'\0'
                pack.write(struct.pack('<II', len(path), f.file_size))
                pack.write(path)
                pack.write(archive.read(f))
        sounds = str(output_dir/'program-audio.bin')
        return (check_store() and run('pack_audio', [sys.executable, 'pack_audio.py', str(apk), sounds]) and
                compile_target('test_audio', ['test_audio.c', 'src/audio.c']) and
                run('test_audio', [str(output_dir/'test_audio.exe'), sounds]) and
                compile_target('BS2-Original', ['src/original.c', 'src/audio.c', 'src/live_field.c', 'src/platform.c',
                                                'src/program.c', 'src/profile_store.c', str(field_obj)]) and
                run('test_original_window', [sys.executable, 'test_original_window.py', str(apk),
                                              str(output_dir/'bs2-live-field.dll'), str(output_dir),
                                              str(BUILD/'BS2-Original.exe')]))

    if args.verify_startup:
        sources = ['src/live_field.c', 'src/platform.c', 'src/program.c', 'src/roster.c', str(field_obj), 'test_program.c']
        ok = build_field() and compile_target('bs2-live-field', sources, dll=True)
        if args.verify_modes:
            ok = ok and check_store() and test_runtime('test_modes')
        else:
            ok = ok and test_runtime('test_program', 'test_rosters', 'test_boot', 'test_display') and build_original()
        return 0 if ok else 1

    def test_cpu():
        return test_runtime('test_program', 'test_rosters', 'test_boot', 'test_simulation', 'test_game')

    def build_game():
        return (run('extract-batting-art', [sys.executable, 'extract_batting_art.py', str(apk), str(BUILD)]) and
                compile_target('BS2-Pitch-Motion', viewer, gui=True))

    def test_controls():
        return run('test-runner-controls', [sys.executable, 'test_at_bat_viewer.py',
                                            str(BUILD / 'BS2-Pitch-Motion.exe'), '--runner-controls'])

    if args.rebuild_game or args.verify_cpu:
        cached = (('batted-flight', 'simulation') if args.verify_cpu else
                  ('batted-flight', 'batting-launch', 'fly-outs', 'ground-outs', 'double-plays',
                   'walks', 'home-runs', 'occupied-fly'))
        hashes_file = BUILD / 'input-hashes.json'
        if not hashes_file.is_file() or not all((BUILD / (stem + '.bin')).is_file() for stem in cached):
            parser.error('Run the full build first to extract the play data.')
        if SUPPORTED_APK not in json.loads(hashes_file.read_text()).values():
            parser.error('The cached data belongs to a different APK. Run the full build.')
        ok = (compile_target('bs2-graphics', ['src/graphics.c'], dll=True) and rebuild_field() and
              (test_cpu() if args.verify_cpu else build_game() and test_controls()))
        return 0 if ok else 1

    libraries = {
        'currency': ['currency'], 'state': ['state'], 'title-flow': ['title_flow'],
        'graphics': ['graphics'], 'pitch-curve': ['pitch_curve'], 'projection': ['projection'],
        'pitch-path': ['pitch_path', 'pitch_curve', 'projection', 'pitch_scene'],
        'camera': ['camera', 'projection'],
        'pitch-rules': ['pitch_rules'],
        'pitch-flow': ['pitch_flow'],
        'taken-pitch': ['trajectory', 'ball_motion', 'walk', 'home_run', 'force_play', 'ground_out', 'fly_out', 'batted_flight', 'batting', 'taken_pitch', 'pitch_rules', 'pitch_flow', 'pitch_scene', 'projection', 'camera', 'pitch_path', 'pitch_curve'],
    }
    built_libraries = set()
    for name, sources in libraries.items():
        built = compile_target('bs2-' + name, ['src/' + item + '.c' for item in sources], dll=True)
        if built:
            built_libraries.add(name)
    flights = run('extract-batted-flight', [sys.executable, 'extract_batted_flight.py', str(apk), str(BUILD / 'batted-flight.bin')])
    defense = flights and run('extract-fly-outs', [sys.executable, 'extract_fly_outs.py', str(apk),
        str(BUILD / 'batted-flight.bin'), str(BUILD / 'fly-outs.bin')])
    simulation = run('extract-simulation', [sys.executable, 'extract_simulation.py',
        str(apk), str(BUILD / 'simulation.bin')])
    occupied_fly = defense and run('extract-occupied-fly', [sys.executable, 'extract_occupied_fly.py',
        str(apk), str(BUILD / 'batted-flight.bin'), str(BUILD / 'occupied-fly.bin')])
    ground = flights and run('extract-ground-outs', [sys.executable, 'extract_ground_outs.py', str(apk),
        str(BUILD / 'batted-flight.bin'), str(BUILD / 'ground-outs.bin')])
    double_plays = flights and run('extract-force-play', [sys.executable, 'extract_force_play.py', str(apk),
        str(BUILD / 'batted-flight.bin'), str(BUILD / 'double-plays.bin')])
    home_runs = flights and run('extract-home-run', [sys.executable, 'extract_home_run.py', str(apk),
        str(BUILD / 'batted-flight.bin'), str(BUILD / 'home-runs.bin')])
    walks = run('extract-walk', [sys.executable, 'extract_walk.py', str(apk), str(BUILD / 'walks.bin')])
    live = flights and 'graphics' in built_libraries and rebuild_field()
    if live:
        run('test-field-raster', [sys.executable, 'test_field_raster.py', str(apk),
                                  str(BUILD / 'bs2-live-field.dll'), str(BUILD)])
        run('test-live-field', [sys.executable,'test_live_field.py',str(apk),str(BUILD / 'bs2-live-field.dll'),str(BUILD),'--sweep'])
    if (live and simulation and test_cpu() and test_runtime('test_display') and build_original()
            and occupied_fly and home_runs and walks and double_plays and ground and defense and build_game()):
        test_controls()
        run('test-batter-game-viewer', [sys.executable, 'test_at_bat_viewer.py',
            str(BUILD / 'BS2-Pitch-Motion.exe'), '--game'])
        run('test-at-bat-viewer', [sys.executable, 'test_at_bat_viewer.py', str(BUILD / 'BS2-Pitch-Motion.exe')])
    if compile_target('test-menu', ['test_menu.c', 'src/menu.c']):
        run('test-menu', [str(BUILD / 'test-menu.exe')])

    with zipfile.ZipFile(apk) as archive:
        bad = archive.testzip()
        if bad:
            raise ValueError('APK CRC failed: ' + bad)
        original = BUILD / 'libgameDSO.so'
        original.write_bytes(archive.read('lib/armeabi/libgameDSO.so'))
    hashes = {str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p):
              hashlib.sha256(p.read_bytes()).hexdigest() for p in [apk, original]}
    (BUILD / 'input-hashes.json').write_text(json.dumps(hashes, indent=2))
    run('extract-pitch', [sys.executable, 'extract_pitch.py', str(apk), str(BUILD / 'pitch-records.json')])
    same = json.loads((BUILD / 'pitch-records.json').read_text()) == json.loads((SOURCE / 'pitch-records.json').read_text())
    results.append({'check': 'pitch-fixture-equality', 'exit_code': 0 if same else 1})
    run('extract-figure', [sys.executable, 'extract_figure.py', str(apk), str(BUILD / 'figure-assets')])
    for fixture in (SOURCE / 'figure-assets').iterdir():
        same = fixture.read_bytes() == (BUILD / 'figure-assets' / fixture.name).read_bytes()
        results.append({'check': 'figure-fixture-' + fixture.name, 'exit_code': 0 if same else 1})

    tests = {
        'check_original': [str(original)], 'test_native': [str(original)],
        'test_state': [str(original)], 'test_title_flow': [str(original)],
        'test_startup_sequence': [], 'test_graphics': [str(original), str(apk)],
        'test_batted_flight': [str(apk), str(BUILD / 'bs2-taken-pitch.dll'), str(BUILD / 'batted-flight.bin')],
        'test_ball_motion': [str(apk), str(BUILD / 'bs2-taken-pitch.dll'), str(BUILD / 'batted-flight.bin')],
        'test_home_run': [str(apk), str(BUILD / 'bs2-taken-pitch.dll'), str(BUILD)],
        'test_walk': [str(apk), str(BUILD / 'bs2-taken-pitch.dll'), str(BUILD)],
        'test_force_play': [str(apk), str(BUILD / 'bs2-taken-pitch.dll'), str(BUILD)],
        'test_ground_out': [str(apk), str(BUILD / 'bs2-taken-pitch.dll'), str(BUILD)],
        'test_occupied_fly': [str(apk), str(BUILD / 'bs2-taken-pitch.dll'), str(BUILD)],
        'test_fly_out': [str(apk), str(BUILD / 'bs2-taken-pitch.dll'), str(BUILD)],
        'test_swing': [str(original), str(apk), str(BUILD / 'bs2-taken-pitch.dll')],
        'test_batter_stance': [str(original), str(apk), str(BUILD)],
        'test_figure_selection': [str(original)],
    }
    for test, library in [('test_pitch_curve', 'pitch-curve'), ('test_cardinal', 'pitch-curve'),
                          ('test_projection', 'projection'), ('test_pitch_path', 'pitch-path'),
                          ('test_camera', 'camera'), ('test_pitch_rules', 'pitch-rules'),
                          ('test_pitch_flow', 'pitch-flow'), ('test_taken_pitch', 'taken-pitch')]:
        tests[test] = [str(original), str(BUILD / ('bs2-' + library + '.dll'))]
    for test, arguments in tests.items():
        run(test, [sys.executable, test + '.py', *arguments])
    (BUILD / 'results.json').write_text(json.dumps(results, indent=2))
    failures = [row['check'] for row in results if row['exit_code']]
    print('Failed checks: ' + ', '.join(failures) if failures else 'All checks passed.')
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
