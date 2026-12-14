# Checkpoint 34. Live opposing turns and original startup

The goal is a native Windows build of the full offline game. The playable batter game now computes the CPU half as it happens. Two independent tests start from the relocated library data with no prepared teams, field or batting session. One follows the Android entry point into the first application event. The other loads the team records.

## Playable change

`CSimulation::Simulate` chooses a pitch outcome at `0xecb1e`. The translated block runs the original random draw, `AtSwing`, `Batting` or `Init_Judge`, then stops at the loop back to `0xecaf8`. The old recording script selected batting on rolls below 60. The original code also selects batting on every other roll in inning 14. This changed 124 of the 144 reference halves for that inning. Every other recorded half agreed.

The CPU starts each half with the current line score, batting slot and random state. Windows advances the lineup on a reservation, checks for a win after each pitch and exchanges sides after three outs. A failed turn leaves the result of the previous play intact. Click or press Space to retry. The 512-pitch limit is a diagnostic guard.

The executable's match resource now holds 656 bytes of speeds and pitch patterns. The 39,730-byte recording file remains a test input. The CPU half is still shown as a scoreboard summary. The fixture uses a fixed roster with separate memory for each CPU half. Full-game random call order, substitutions, statistics and manual pitching need their own comparisons.

## Original startup

Run `python verify_windows.py --verify-startup` with the supported APK. This compiles 45 functions and three partial blocks into an isolated test build under `build/startup/`. It needs no prior gameplay extraction.

1. `NativeInitWithBufferSize` at `0x1860a8` initializes display sizes. `startClet` creates the heap and application frame. The original virtual event dispatch takes event `0xa000` through `CBBStartUp::OnEvent` to the entry of `EvAppStart` at `0x134194`. The test compares registers R0 through R15 and memory changes at that boundary. Logging is omitted.
2. A separate run constructs `CBBGDataMgr` at `0x181d84` and executes the allocation and resource-loading blocks of `Initialization` from `0x1832bc` to `0x1832ee`. The default cleared language field selects the Korean paths. The second case sets the field to 1 before loading the other tables. The APK chooses the files and builds the team and ace records. The host supplies decompressed GXL files, a locale value, no device property and no sound device. The test stops before `ResetKoreaTeam` and save conversion.

The game executable still opens the fixed matchup directly. An ARM-only continuation of the 480x320 case reported the Android phone property as unavailable and reached `MC_knlCurrentTime` at `0x189a18`. The next native comparison should resume at `EvAppStart` with the original stack intact, reach that same clock request and supply a deterministic time. The following calls initialize sound, graphics and fonts before the data manager. Keep saved data isolated from any real user profile.

## What the counts measure

The combined build writes `build/translation.json`. It counts distinct nonzero-size function addresses in the library's `.text` section. A whole translated function gets one count even if multiple symbols point to it. A selected fragment gets a separate block count. Handwritten C, skipped callbacks and tests do not add to the translated count. A generated function can still have untested paths or call a host service.

| Translation group | Additional functions | Partial blocks |
| --- | ---: | ---: |
| Field and support | 1,583 | 0 |
| CPU turn | 8 | 1 |
| Rosters and options | 18 | 2 |
| Application startup | 24 | 1 |
| Combined | 1,633 of 7,329 | 4 |

The generated C contains 131,868 instruction labels. All 128,737 earlier field labels retained their original operations and the initialized field image matched checkpoint 33 byte for byte. The isolated build counts shared routines again because it starts without the field group. There are 24 existing skipped callbacks in the fixture.

The APK contains one DEX file with 488 classes and 2,999 method definitions, including 2,855 with bytecode. Of 18 native declarations, 16 have matching named exports. `NativeGetPlayerName` and `NativeUnLockItem` have no corresponding named export. A scan of method bodies found no direct static calls to either. Dynamic use remains unverified.

Starting at those 16 exports and `JNI_OnLoad`, a static walk of direct Thumb branches finds 75 functions including the roots. Of those, 21 are translated. The walk also records 20 register call sites. Virtual dispatch, callbacks, ARM-mode bodies and runtime registration can lead elsewhere. This walk alone cannot establish how much of the game runs offline.

## Verification

| Check | Result |
| --- | --- |
| Startup | Register and memory changes matched the original at 480x320, 800x480 and 960x640. |
| Team loading | Both language sets matched all 25,520 output bytes each. Each has 20 teams, 160 pitchers, 240 batters and ten aces. All ten missing-file cases and a truncated input failed without overwriting output. |
| CPU comparison | 24,359 pitches across 2,232 halves matched play data, occupied bases, batter reservations, lineup and random state. This includes 2,016 reference cases and 216 additional cases with nonzero scores. |
| Inning changes | 63 ARM comparisons covered 28 new innings, nine skipped halves, 17 walk-offs and nine third-out finals. Another 64 scripted games produced 32 wins, 32 losses and five walk-offs. |
| Batting and fielding | 2,304 pitch decisions and 2,016 contact cases matched. All 300 missed-catch input timings and 1,232 launch cases completed. |
| Taken pitches | The rebuilt pitch library matched 4,536 pitches in 840 appearances, plus 486 samples near the strike zone and 24 swinging strikeouts. |
| Rendering | 301 field views matched 46,233,600 pixels using the original RGB565 drawing primitives on the same commands. Android screen capture and timing remain unverified. |
| Windows game | 25 accelerated games completed without retries, with 2,283 CPU pitches, 856 runner commands, 210 inning changes and 753 runner checks. A separate forced CPU error recovered on retry. Mouse and keyboard controls passed and a mouse-only game reached the final score. |

After a full build, use `python verify_windows.py --verify-cpu` to compare the shared runtime against the supplied APK, `python verify_windows.py --rebuild-game` to replace the playable build and `python verify_windows.py --runner-games` for accelerated games. These targeted checks reuse cached gameplay data. The full suite is `python verify_windows.py`.
