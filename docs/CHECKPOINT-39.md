# Checkpoint 39 | Exhibition through the final out

The Dragons lost 2–44 to the Seamews in a scripted game started from a blank profile. The Dragons hit a two-run homer in the ninth. The Seamews were already ahead at home, so the third out ended the game. The score reflects the test inputs, which repeat swings and pitch selections.

## What was verified

The replay goes through the original menus, selects both teams and a stadium, then plays both sides of the ball using touch events. It uses no Auto Play, unlock changes or edited game state. Between sessions the Windows save store writes the complete profile to a private directory and reads it back. Each new game instance must resume from that profile.

| Check | Observed result |
| --- | --- |
| Exhibition and postgame restart | 36,217 frames across ten sessions and 1,384 taps. The comparison checks every RGB565 upload, sound requests and final save contents against the supplied ARM library. |
| Last out and rewards | The scoreboard, results, More Info and main menu showed the completed game and its 45 G Points. On the next launch the points remained and Continue opened team selection. |
| Standalone Windows EXE | Loaded a ninth-inning test profile and played to the final out with mouse inputs. A separate live run earned 30 G Points, which remained after closing and reopening the EXE. The game directory contained only the EXE. |
| Regression tests | Both existing Exhibition routes, 21 mode sessions and 11 extended progression sessions passed. The long replay shares its opening 2,968 frames with the first Exhibition route. |

The ARM and Windows tests use the same platform responses. They measure the selected game paths. The real-time Windows test covers the finish separately. The full replay spans multiple sessions and does not test a single uninterrupted game, a home team batting in the ninth, a tie or extra innings.

## Runtime and build

The translator keeps 4,412 direct branches local to selected drawing, decompression and allocation routines. MSVC optimizes those blocks and the dispatcher. Other blocks retain the faster build setting. Direct branches still check the execution budget, stop address and memory faults, and record coverage. A focused test exercises all three exit conditions on a byte-copy loop. The test DLLs load through ctypes, so the linker can skip their unused import libraries.

On the same PC, the 2,968-frame Exhibition replay averaged **45.64 ms before and 15.75 ms after** in CPU time per frame, a reduction of about 65%. The measurement covered native input handling and rendering to RGB565. It excluded the Windows timer, screen presentation and audio playback. The frame stream, six state snapshots and saved profile matched. The original game still selects the frame rate.

## Reproduce

Follow the [Windows build instructions](../README.md#build-on-windows), then run these commands at the project root.

```powershell
python -m pip install -r tests/requirements.txt
python build_windows.py --verify-modes
python tests/test_exhibition.py baseball-superstars-ii.apk build/game --arm
```

The long replay runs separately because it takes substantially longer than a normal build. Omit `--arm` for the native route with screen and save checks. With `--arm`, up to four workers compare the individual sessions as the native game produces their starting profiles. All test saves use temporary directories. If the APK is elsewhere, supply its path to both the build and the replay.

See [checkpoint 38](CHECKPOINT-38.md) for the standalone packaging, save compatibility and earlier work.
