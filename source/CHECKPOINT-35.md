# Checkpoint 35. Original menu to the first inning

The Windows executable now runs the game's startup, main menu and Exhibition setup from a clean library image. The tested path selects both teams, opens stadium and special-player selection, loads the matchup and reaches live pitches in the first inning. The older nine-inning batter game remains available separately.

## Run it

Place the matching APK in the repository root as `baseball-superstars-ii.apk`. Run these commands in PowerShell with the dependencies listed in the [README](../README.md).

```powershell
python verify_windows.py --verify-startup
.\Play-Original-Menu.cmd
```

The build embeds the local data image and raw assets in `build/BS2-Original.exe`. That executable runs without Python, Unicorn, Android or a network connection. The APK, generated C, packed assets, binaries, captures and test reports stay local.

1. Click **Exhibition** to center it. Click the highlighted name and choose **New Game**.
2. Click a team to center it, then click the centered team to confirm. Repeat for the opponent.
3. Use the bottom-right arrow on the stadium, super-player and game information screens.
4. Click the field during the introduction. Use the on-screen buttons for batting. F5 starts a fresh session. Esc closes the window.

The host keeps a private profile in memory. Exiting or pressing F5 discards that profile. No guest filename is passed to Windows. A failed call stops the session and displays the failing address in the window title.

## What changed

The translator now processes every sized Thumb function in the supported library, including virtual methods and callbacks. It checks the instruction mode and literal pools, validates long branches and decodes the ARM adapters that adjust a C++ object pointer before branching to Thumb. It rejects unrecognized adapter patterns and unsupported instruction encodings. MSVC compiles the generated code at build time. Windows dispatches to compiled blocks.

| Measurement | Count |
| --- | ---: |
| Distinct nonzero-sized function addresses in the executable text section | 7,329 |
| Thumb functions translated | 7,219 |
| ARM virtual-call adapters translated | 33 |
| ARM runtime functions outside the translator | 77 |
| Generated instruction labels | 587,849 |
| Entries observed across both locale settings and both launches | 582 |
| Entries observed from a fresh launch through the 600-frame Exhibition replay | 1,747 |
| Distinct entries across the two tests | 1,752 |

The entry counts exclude serviced platform calls. They record visits to function entry addresses, so they cannot establish branch coverage or mode completion. All 131,868 labels from [checkpoint 34](CHECKPOINT-34.md) retain the same generated operations. The clean and prepared data images also matched their previous versions byte for byte.

The original path uses its own C++ allocator, graphics, decompression, data manager and game controllers. The host supplies low-level memory operations, a bounded heap with a separate upper region for large resources, local assets, a clock, file operations and arithmetic helpers. The prepared field's 24 skipped callbacks do not apply to the original application.

The host runs `NativeInitWithBufferSize` at `0x1860a8` through the return from `EvAppStart`. It follows with `NativeInitDeviceInfo` at `0x1862d4`, `NativeResize` at `0x1867a8` and `NativeRender` at `0x1876b8`. The APK's renderer dequeues one event before each render. Mouse press, release and drag call `handleCletEvent` at `0x186030` with event numbers 23, 24 and 25, screen coordinates and pointer ID zero. The window scales the original 480 by 320 RGB565 buffer with letterboxing.

## Verification

| Check | Observed result |
| --- | --- |
| Startup | The first application event matched at 480 by 320, 800 by 480 and 960 by 640. Full startup matched at 480 by 320 for a fresh profile and a reload in both locales. Each launch read 24 assets. |
| State and saves | All 16 registers and non-stack memory in the initial 16 MiB matched on return. The three files contained 11,752 bytes. The initial launch made five writes. Reload made three reads and zero writes. |
| Failure handling | Invalid screen dimensions, malformed profiles and four missing startup assets could not produce an exported profile. |
| Arithmetic | 1,396 results matched ten original ARM floating-point helpers, including signed limits and conversion of infinities and NaN. |
| Roster records | Both language sets matched 25,520 bytes each, including 20 teams, 160 pitchers, 240 batters and ten aces. |
| Exhibition replay | Eleven taps over 600 consecutive frames matched all 92,160,000 pixels in the original texture uploads. The 490 nonblank frames contained 377 distinct images and 75,264,000 pixels. All 19 in-memory files and 30 transfers matched. |
| Standalone Windows app | Mouse messages passed through the main menu, Exhibition prompt, player team, CPU team, stadium, super-player selection and game information into the first inning. Stable screen labels matched, F5 returned to the main menu and Esc exited. |
| Separate batter game | 2,232 CPU halves and 24,359 pitches matched ARM. All 64 scripted games, 63 inning-end comparisons and 25 accelerated games passed. The accelerated tests covered 856 runner commands and 2,283 CPU pitches. |
| Field and rendering | All 300 missed-catch input timings and 1,232 launches completed. The reference matched 2,911 field updates and 764,386 commands. The raster test matched 301 views and 46,233,600 pixels. |

The startup comparison excludes the returned call's stack. A write trace attributed 44 differing bytes below the restored stack pointer to temporary values saved by the ARM arithmetic routines. The earlier comparison at the entry to `EvAppStart` still checks the active stack.

## Limits

The replay uses a fixed UTC clock, 55 ms steps and the same platform responses on both sides. It compares the original game's RGB565 uploads before OpenGL filtering, display scaling and Android overlays. The Windows host runs the blank loading frames before showing the first visible screen. The original Android title overlay, sound playback, vibration, network services and purchases are absent. Neither Android display timing nor final device pixels have been verified.

Only the opening of one original Exhibition route has an end-to-end comparison. Full nine-inning play via the original menu, pitching input, other modes, long sessions and durable saves need separate verification. The next test should continue the same input replay through a completed appearance, defensive play and change of sides, then reload a saved game in a new process.
