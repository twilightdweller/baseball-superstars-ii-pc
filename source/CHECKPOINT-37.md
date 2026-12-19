# Checkpoint 37 | Windows profiles and offline progression

The original menu now uses a persistent profile. Open `Play-Original-Menu.cmd` after building. Click a mode to center it, then click its name. For Season or My League, click the name box, click a letter group repeatedly to cycle letters, then click the bent arrow to finish.

## Resuming a game

The game chooses its own save points. Press **F5** to return to the menu with the last committed profile or **Esc** to exit. Choose the same mode and role to resume. In Exhibition select **Continue**. The saved position can precede the last pitch. **M** toggles sound.

Close the game before backing up the `profile-0.dat` and `profile-1.dat` files in `%LOCALAPPDATA%\BaseballSuperstarsII`. Copy both if present. They are two generations of one profile. For a separate profile set `BS2_PROFILE_DIR` to another directory before launch. Tests always use temporary directories.

If a write fails, the window pauses. Fix the folder or disk problem and press **R**. F5 is disabled until the retry succeeds. Exiting at that point discards pending changes. If the title reports **Recovered backup**, the game loaded an older valid copy. With no valid copy left, the loader stops and preserves the damaged files for recovery.

## What changed

- The name editor uses bounded string copies and appends at `0x7782c` and `0x777a8`. Both host and ARM reference now implement these calls.
- A review prompt could leave a loaded team visible but unresponsive. For UI requests 36 and 37 the host sends the decline event from the APK's `ReplyComponent$2.onClick` through `handleCletEvent(41, 2, 0, 0)` before the next render. The timed callback uses the game's clock, timer ID and cancellation stamp.
- A successful writable close, rename or removal marks the virtual filesystem as changed. The window snapshots it after a successful tick once a screen has appeared and all writers have closed. It stores the original file names and contents. No CPU state or translated memory is required to resume.
- The Windows store holds an exclusive lock for the session. Each BSP1 file has a generation number, bounded name and data records and a CRC32. The writer flushes a temporary file before replacing the older generation. Guest file names never become host paths. The loader checks both generations and ignores a leftover temporary file.
- The host reports offline status. A connection request stops the waiting screen and displays a Windows message that returns to the menu. The host opens no network socket and submits no ID or team data.

## Checks against the supplied ARM library

| Path | Observed result |
| --- | --- |
| My League batter | Created a player, finished the opening appearance, chose goals and trained Hit from 120 to 124. A reload and a second training session reached 129. A separate branch won the first scheduled game 4-1 and reloaded the 1-0 standings. |
| My League pitcher | Created a pitcher, selected three pitches, won the rookie relief appearance and trained Control from 120 to 124. After reloading, training reached 128. |
| Season | Named the owner, chose objectives and trained pitching from 380 to 384, then 387 after a reload. The longer route played the first scheduled game using Chance Play, including batting, pitching and the original simulation between situations. A fresh session showed a 0-1 record and five G Points. |
| Tournament | Verified the Season and Superstars requirements on a fresh profile. Generated the GBC bracket after creating a Season team. In a separate test, the International League bracket paired All Stars with Venezuela. Both routes reached the first inning and reopened the saved matchup. |
| Exhibition | Swung, saved and continued the matchup. A separate real-time Windows check exited and started a second process, selected Continue and reached the first inning again. |
| Homerun Race and Mission | Verified the Hall of Fame requirements on a fresh profile. With a test roster the race ended after ten attempts. Both first missions ran. A pitching win earned 500 G Points. Reopening the mode showed that balance, Mission 2 available and one success on Mission 1. |
| Match | Verified the Season requirement and followed registration to the offline service boundary. No match save appeared. |
| Shared profile | Created both My League careers, Season, Tournament and Exhibition in order, with a disk round trip and new game instance between visits. Each additional mode preserved all earlier mode files byte for byte. |

The gated tests use two temporary profiles. For Mission and Homerun Race the ARM data manager copies one ace batter and one ace pitcher into the Hall of Fame and writes its own file. For International League the ARM menu's `DoHiddenOpen` routine records an eligible team through the game's option writer. These setups exist only in the tests. The executable keeps the normal unlock requirements.

The replay compares every 480 by 320 RGB565 upload and every sound command with the supplied ARM library. It checks final program state, transfer counts and every saved byte, with additional screen hashes and profile checks at selected intermediate points. Both sides receive the same clock, inputs and host responses. These comparisons stop before physical Android display and audio output.

The Windows store tests cover competing writers, truncated data, bad checksums, malformed records with valid checksums, duplicate names, maximum sizes, interrupted writes, backup recovery and refusal to overwrite two damaged generations. The window test blocks the first save, checks that F5 preserves it, removes the obstruction and retries with R. It also exercises resizing, twelve swings, restart, exit and Continue in a new process.

## Replay results

| Comparison | Sessions | Frames | Taps | File transfers | Sound events | Distinct translated entries |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Standard modes | 21 | 14,191 | 332 | 773 | 274 | 3,116 |
| Extended progression | 11 | 12,851 | 367 | 528 | 254 | 3,131 |
| Combined | 32 | 27,042 | 699 | 1,301 | 528 | 3,215 |

All 4,153,651,200 pixel comparisons matched. The extended results combine the Season and shared-profile run with the separately run Mission reward and International League groups. The startup and two Exhibition replays from [checkpoint 36](CHECKPOINT-36.md) also passed. Their union with the mode tests reached 3,220 translated function entries.

`explore_modes.py` mutates menu taps, compares every trial against ARM and keeps sequences that reach new entries. It records the pending input before running it so a crash leaves a reproducer. With seed 37, three of eight trials added 60 entries over the standard Exhibition baseline of 2,204. Five were new across all of the checks above, bringing the union to 3,225. These counts measure distinct entry addresses. They say nothing about unvisited branches or how much of a career is playable.

## Reproduce

Use the [Windows build dependencies](../README.md#build-and-play) and run from the checkout root. The first command builds the playable executable. The second runs the mode suite. The longer tests and exploration reuse the DLLs and data in `build/startup`.

```powershell
python verify_windows.py --verify-startup
python verify_windows.py --verify-modes
python source\test_modes.py baseball-superstars-ii.apk build\startup\bs2-live-field.dll build\startup --extended
python source\explore_modes.py baseball-superstars-ii.apk build\startup --seed 37 --trials 8
```

## Limits

Full seasons, career retirement, Hall of Fame induction, earning the Superstars unlock, tournament finals and a nine-inning Exhibition via the original menu remain unverified. The Mission and race checks do not establish every objective or reward. The Match test reaches the network request in the engine. The Windows message itself has not been tested with a mouse. Online opponents, purchases and downloadable content are unavailable.

Only source, tests and documentation are included in this checkpoint. Keep the APK, generated code, assets, executable, private profiles, screenshots and exploration output local.
