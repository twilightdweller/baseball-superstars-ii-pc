# Checkpoint 48 | Windows launcher

The launcher builds a private Windows executable from a player-selected APK. The launcher itself contains the port's source, a list of tool downloads and an original icon. Building it requires no game files. The resulting game still contains the player's APK-derived code, art and sound and stays local.

## Installation

- Open `BaseballSuperstarsII-Launcher.exe` on 64-bit Windows 10 or 11. Drop the supported APK into the window or browse to it. A file called `baseball-superstars-ii.apk` beside the launcher is selected automatically.
- **Install and play** checks the APK against the same SHA-256 as the developer build. It downloads about 240 MB of tools over HTTPS and verifies each archive against its embedded length and SHA-256 before extraction. Setup requires 2 GB free. Only the tools are downloaded. The launcher never uploads the APK.
- Python, LLVM-MinGW, Pillow, pyelftools and FFmpeg run in a temporary folder. Setup uses the existing translator and packers. Clang uses the same optimization boundary as MSVC for the frequently executed loops. The game links against Windows system libraries and embeds its resources.
- The package check compares all three data resources, icon images and program metadata. Only after that succeeds does the installer replace the existing executable. **Rebuild** repeats the same process.
- The installed folder contains just `%LOCALAPPDATA%\Programs\BaseballSuperstarsII\BaseballSuperstarsII.exe`. The original `%LOCALAPPDATA%\BaseballSuperstarsII` folder holds the saves. A desktop shortcut is optional and points directly at the installed game.
- **Play** prefers the installed game, then a developer build beside the launcher. Neither path needs an internet connection. The launcher does not check for updates.

## Verification

A clean install completed in 72 seconds on the development PC. A separate install from a copy of the launcher with only Windows system folders on PATH replaced a previous file and kept both test profile files byte-for-byte intact. Missing and mismatched APKs left the previous file in place. No temporary build directory remained. The launcher window was checked for file selection, cancellation, retry, Rebuild, Back and the Play handoff using a test process.

The installed executable passed Windows mouse navigation, resize, swings, restart, exit, a second-process Exhibition resume and the G Points shop tests. A test library built with the same portable compiler passed the startup and floating-point comparisons against ARM, profile recovery, My League spending and all three Special Item paths. The muted XAudio2 test measured music and contact audio. These checks used isolated profiles. Full careers have not been replayed with this compiler.

## Reproduction

```powershell
python -m pip install "Pillow>=10.1"
python build_launcher.py
python tests/test_launcher.py dist/BaseballSuperstarsII-Launcher.exe baseball-superstars-ii.apk
```

The integration test uses the launcher's `--install-only` entry point with a private Local AppData directory. It downloads the same tools as a player installation. The launcher is unsigned. Testing on a clean Windows 10 machine and signing a public release are still outstanding.
