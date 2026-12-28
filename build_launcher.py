"""Make the standalone Windows launcher without reading a game or APK."""
from io import BytesIO
from pathlib import Path
import hashlib
import os
import subprocess
import zipfile

from PIL import Image, ImageDraw

from build_windows import ROOT, SUPPORTED_APK

WORK = ROOT / 'build/launcher'
NAME = 'BaseballSuperstarsII-Launcher.exe'
# Explicit inputs only. Never include the local build tree, APK or saves.
SOURCE = (
    'build_windows.py', 'tools/portable_build.py', 'tools/compile_game.py',
    'tools/android_scope.py', 'tools/pack_audio.py', 'tools/pack_points.py',
    'src/runtime.c', 'src/runtime.h', 'src/platform.c', 'src/program.c', 'src/program.h',
    'src/audio.c', 'src/audio.h', 'src/profile_store.c', 'src/profile_store.h',
    'src/windows.c', 'src/windows.rc', 'src/machine.h', 'src/translated.c', 'src/points.h',
    'tests/test_package.py',
)


def icon():
    # Original baseball mark for Explorer. No artwork from a game install.
    image = Image.new('RGBA', (256, 256))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((0, 0, 255, 255), radius=54, fill='#112943')
    draw.ellipse((29, 29, 227, 227), fill='#fffaf0')
    for x, mirror in ((-78, False), (150, True)):
        draw.arc((x, 22, x+184, 234), 125 if mirror else -55, 235 if mirror else 55,
                 fill='#c63538', width=5)
        for i in range(-4, 5):
            y = i*17
            center = round(x+92+(-90 if mirror else 90)*(1-(y/106)**2)**0.5)
            draw.line((center-10, y+123, center+10, y+133), fill='#c63538', width=6)
    data = BytesIO()
    image.save(data, 'ICO')
    return data.getvalue()


def main():
    WORK.mkdir(parents=True, exist_ok=True)
    # Identify the game inputs, independent of ZIP dates or launcher-only UI changes.
    build_id = hashlib.sha256((ROOT/'launcher/packages.txt').read_bytes())
    with zipfile.ZipFile(WORK/'source.zip', 'w', zipfile.ZIP_DEFLATED) as source:
        for name in SOURCE:
            data = (ROOT/name).read_bytes()
            source.writestr(name, data)
            build_id.update(name.encode() + b'\0' + hashlib.sha256(data).digest())
    (WORK/'ball.ico').write_bytes(icon())
    (WORK/'BuildInfo.cs').write_text(
        'static class BuildInfo { public const string Apk = "'+SUPPORTED_APK+'"; '
        'public const string GameBuild = "'+build_id.hexdigest()+'"; }\n',
        encoding='ascii')
    compiler = Path(os.environ['SystemRoot'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    subprocess.run([compiler, '/nologo', '/warnaserror+', '/optimize+', '/platform:x64',
                    '/target:winexe', '/out:'+NAME, '/win32icon:ball.ico',
                    '/reference:System.IO.Compression.dll', '/reference:System.IO.Compression.FileSystem.dll',
                    '/resource:source.zip,source', r'/resource:..\..\launcher\packages.txt,packages',
                    'BuildInfo.cs', r'..\..\launcher\Installer.cs', r'..\..\launcher\Recomp.cs',
                    r'..\..\launcher\Launcher.cs'],
                   cwd=WORK, check=True)
    target = ROOT/'dist'/NAME
    target.parent.mkdir(exist_ok=True)
    (WORK/NAME).replace(target)
    print(f'Launcher ready at {target}')


if __name__ == '__main__':
    main()
