# Checkpoint 49 | RecompLauncher for Windows

The Windows x64 ZIP contains `BaseballSuperstarsII-Launcher.exe`, `recomplauncher.json` and `LICENSE` at its root. The SHA-256 file sits beside the ZIP. The launcher has no self-updater. Without arguments it still opens the standalone installer. With `RECOMPLAUNCHER=1` it accepts only setup and play commands.

## How it works

- Easy Setup identifies the APK by the measured size and CRC32 in the [README](../README.md). The launcher verifies the full SHA-256 before accepting it. An unsupported copy returns `wrong-input game`, even when a build already exists.
- `--prepare` requires explicit permission to download temporary tools for a build. It reports progress on stdout. The next run can remove an interrupted build's marked scratch folder. It leaves unrelated folders alone.
- The launcher retains the verified APK at `recompdata/game/source.apk` for updates. It writes the completion marker last, recording the build inputs, APK and executable hashes. Repeat setup checks the build before downloading anything.
- `--play` starts the local game, waits for it to close and returns its exit code. RecompLauncher can start it muted. The two profile files in `recompdata/saves` are the only save entries. There is no automatic migration from standalone saves.
- The Windows build uses the same game source, graphics, sound and save format as the standalone build. No game files belong in a public ZIP.

## Verification

Run from the repository root on Windows with Python 3.11 and the supported APK. The two installation tests each download about 240 MB of tools and use isolated directories. The full test opens and closes the launcher and game windows.

```powershell
python -m pip install -r tests/requirements.txt
python build_launcher.py
python tests/test_launcher.py dist/BaseballSuperstarsII-Launcher.exe baseball-superstars-ii.apk
python tests/test_recomplauncher.py dist/BaseballSuperstarsII-v0.2.0-Windows-x64.zip baseball-superstars-ii.apk --full
```

The ZIP test checks the [official schema](https://recomplauncher.com/schema/recomplauncher.json), archive contents, checksum, no-argument window, invalid APKs, download consent, interrupted setup, build reuse, both sound choices and the separate profile. Pass `--schema PATH` to use a local schema. Omit `--full` to skip the build and game launches.

The Windows checks passed. A separate update test invalidated the build marker and rebuilt from the retained APK with no input argument. The test profile stayed byte-for-byte identical, and the next setup returned `Already built`.

## Limits and possible improvements

The tests exercise RecompLauncher's commands and environment directly. The RecompLauncher interface and cloud synchronization remain untested. There is no native Linux or macOS build. Proton and Steam Deck are untested. The README badge links to the homepage because the catalog had no matching repository when checked.

- A readable configuration file and rotating logs would help players share settings and diagnose failures (small).
- Remappable SDL controller support and controller navigation would make couch play easier (large).
- Native Linux and macOS builds would remove the need for a Windows compatibility layer (large).
- [Recomp Achievements](https://github.com/elripalda/RecompAchievements) could add achievements, completion tracking and leaderboards (large).
