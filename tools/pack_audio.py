"""Decode the supported APK's numbered Ogg resources for the Windows host."""
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import zipfile


def decoder():
    # Support a private pip --target build/audio-tools installation as well.
    private = Path(__file__).resolve().parents[1]/'build/audio-tools/imageio_ffmpeg/binaries'
    local = next(private.glob('ffmpeg-*.exe'), None)
    if local:
        return str(local)
    installed = shutil.which('ffmpeg')
    if installed:
        return installed
    try:
        import imageio_ffmpeg
    except ImportError:
        raise SystemExit('Install FFmpeg or run python -m pip install imageio-ffmpeg==0.6.0')
    return imageio_ffmpeg.get_ffmpeg_exe()


def pack(apk, output):
    ffmpeg = decoder()
    command = [ffmpeg, '-nostdin', '-hide_banner', '-loglevel', 'error', '-xerror',
               '-f', 'ogg', '-i', 'pipe:0', '-map', '0:a:0', '-ar', '44100', '-ac', '2',
               '-c:a', 'pcm_s16le', '-f', 's16le', 'pipe:1']
    count = 56
    frames = 0
    with zipfile.ZipFile(apk) as archive, output.open('wb') as dst:
        dst.write(struct.pack('<4sI', b'SND1', count))
        for index in range(count):
            name = f'res/raw/s{index:03d}.ogg'
            pcm = subprocess.run(command, input=archive.read(name),
                                 stdout=subprocess.PIPE, check=True).stdout
            if not pcm or len(pcm)%4:
                raise ValueError(f'Invalid stereo PCM for {name}')
            frames += len(pcm)//4
            dst.write(struct.pack('<I', len(pcm)))
            dst.write(pcm)
    print(f'{count} APK sounds, {frames:,} stereo frames at 44100 Hz.')


if __name__=='__main__':
    pack(sys.argv[1], Path(sys.argv[2]))
