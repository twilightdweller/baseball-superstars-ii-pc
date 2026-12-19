# Checkpoint 38 | One Windows game

The build now has one player-facing target, `dist\BaseballSuperstarsII.exe`. It opens the original main menu. Batting, pitching, fielding and progression all run through the game's own controllers. The separate practice and fixed-match programs and their launch scripts have been retired.

## What belongs in the game folder

Only the executable. The translator generates native C and a relocated data image. MSVC links the translated code, the Windows host and the C runtime into the EXE. Windows resources hold the data image, compressed assets, 56 decoded sounds and the three application icons from the supplied APK. Graphics and sound use Windows components.

The game keeps the same save format and Local AppData folder as [checkpoint 37](https://github.com/twilightdweller/baseball-superstars-ii-pc/blob/6e42eab8d41c9e14ef70520f776b9bcfeb0ce712/source/CHECKPOINT-37.md). For a separate profile set `BS2_PROFILE_DIR` to a writable folder that supports atomic renames.

## Building and testing

Follow the [Windows setup](../README.md#build-on-windows) for a normal build. The build uses pyelftools to read and relocate the supported ELF directly. FFmpeg decodes the audio during the build. Unicorn and Pillow are used only in verification.

For development, run these commands from the project root.

```powershell
python -m pip install -r tests/requirements.txt
python build_windows.py --verify-modes
```

- `--verify` runs the package, profile, audio, JNI startup, roster, boot, two Exhibition replays and Windows input checks.
- `--verify-modes` includes those checks and the standard and extended progression suites.
- `--apk` accepts a separate path in either build. The APK stays outside the output.

The build stages the new EXE in `build/game/`. After all requested checks pass, it replaces the copy in `dist/`. Logs, test libraries, translation inventory and coverage reports stay in `build/game/`.

After verification you can run the optional input explorer against the same library.

```powershell
python tests/explore_modes.py baseball-superstars-ii.apk build/game --seed 37 --trials 8
```

## Verification scope

| Check | Evidence |
| --- | --- |
| Build dependencies | An isolated Python 3.11 environment with only pyelftools and imageio-ffmpeg produced matching translated code, assets, audio, icons and startup data. |
| Translation | 7,219 Thumb functions and 33 ARM adapters. The relocated data, compressed assets and decoded audio matched checkpoint 37 byte for byte. |
| Standalone play | Copied only the EXE to an empty folder. With just Windows on PATH, tested the title, icon, save failure and retry, resizing, team selection, twelve swing inputs, F5, exit and Continue in a second process. The folder still contained only the EXE. |
| Save compatibility | An isolated checkpoint 37 test profile contained 23 files and 93,680 bytes. After resuming Exhibition, all five mode files were unchanged. The previous store could read the resulting profile. |
| Replays | Two Exhibition routes plus 32 mode and progression sessions cover 32,860 frame comparisons in total. Each compares the original ARM library and native code using the same inputs and platform responses. |

The first isolated test put its profile on a temporary volume where Windows denied file replacement. The test now gives the EXE a private Local AppData folder on the build volume, separate from the isolated game folder. The save implementation and its atomic replacement behavior are unchanged.

The replays cover selected routes. International League, Homerun Race and Mission use temporary test profiles for prerequisites. See [current playability](../README.md#current-playability) for limits.

## Earlier work

The [checkpoint 37 tree](https://github.com/twilightdweller/baseball-superstars-ii-pc/tree/6e42eab8d41c9e14ef70520f776b9bcfeb0ce712) preserves the old demonstrations, research and their tests. The [startup](https://github.com/twilightdweller/baseball-superstars-ii-pc/blob/6e42eab8d41c9e14ef70520f776b9bcfeb0ce712/source/CHECKPOINT-35.md) and [sound and display](https://github.com/twilightdweller/baseball-superstars-ii-pc/blob/6e42eab8d41c9e14ef70520f776b9bcfeb0ce712/source/CHECKPOINT-36.md) notes describe the original application path. Build commands in older notes apply to their historical revisions.
