# Baseball Superstars II for Windows

This project is recovering the Android edition of *Baseball Superstars II* for native 64-bit Windows. The immediate goal is to play a complete baseball game as the batter, from the first pitch to the final score. The longer-term goal includes the original game modes and progression, with offline play and an optional premium-currency grant.

**Playable now.** Bat as Ara or Medica against Celine. You can take pitches, swing, walk, strike out, or stay at the plate after an empty-base foul. Nine empty-base grounders can end in a hit or an out at first. With empty bases, the first three variants in each of the three single directions now play through to a hit, an out at first or a catch. Four fly-ball variants also work after one to three consecutive walks or Ara's first group 4 single. Those plays include early infield fly calls and a scoring tag-up. Both batters can hit a solo home run in each of three directions on the first variant of that direction. One, two or three consecutive walks can now set up a two-run homer, a three-run homer or a grand slam. Medica can also drive in Ara after a supported single. A grounder back to the pitcher can end in a double play. With two outs the pitcher throws directly to first to end the half. The next batter inherits the count of outs and the remaining runners. Walks can load the bases and score runs. The scoreboard and all three runners carry into the next plate appearance. Unresolved batted balls still end the sequence.

## Build and play

Use Windows x64, Visual Studio 2022 C++ Build Tools with the Windows SDK, and Python 3.11 with `pyelftools`, `unicorn`, and `Pillow`. Place your own matching APK at `baseball-superstars-ii.apk` in the checkout, or pass its path with `--apk`. From the repository root in PowerShell, run:

```powershell
python -m pip install pyelftools unicorn Pillow
python verify_windows.py
.\Play-At-Bat.cmd
```

For an APK in a different folder, use `python verify_windows.py --apk "C:\Games\BaseballSuperstarsII.apk"`. The tested APK has SHA-256 `8c5072f3d249752846c176d95e6dea400a0e65a6d9fa511b6dcf9e3ed545a2b4`. The build embeds artwork, batting launch inputs and fielding data from that file. Windows calculates the batting-view flight after contact.

**Mouse-only batting.** Open the game and click **Bat**. Click the field once to start delivery. Press the left mouse button again as the ball arrives to swing, or let the pitch pass. The swing registers on the press, so holding the button and releasing it later cannot advance the game. Click again after the result to continue.

| Action | Mouse | Keyboard |
| --- | --- | --- |
| Pitch or continue | Click the field | Space |
| Swing during delivery | Left button down | X |
| Aim between pitches | Click `<` or `>`, or scroll down for left and up for right | A / D or Left / Right |
| Center the target | Click **Center** | Home |
| Select a pitch in the browser | Click `<` or `>` | A / D or Left / Right |
| Switch batter and camera in the browser | Click **Camera** | Up / Down |
| Replay a pitch in the browser | Click the field | Space |
| Start batting from the browser | Click **Bat** | T |
| Return to the pitch browser and reset practice | | T |
| Exit | Window close button | Esc |

The buttons use the same 480x320 coordinates as the menu. Drag off a button before releasing to cancel. Black borders ignore clicks. These Windows practice controls cover the playable actions above. The Android game's full touch interface and gestures remain to be recovered.

From the centered target, take three pitches for a called strikeout. Space brings up the next batter. For a walk, move the target right six times and take four pitches. The executable opens the pitch browser by default. The launcher opens batting practice.

To hit a solo home run, start a fresh process with the command below. Leave the target centered, press Space and press X about 0.30 seconds later. Watch Ara round the bases on the minimap. After the 1-0 score appears and the play finishes, press Space to bring up Medica. Swing timing matters even with a fixed seed.

```powershell
.\build\BS2-Pitch-Motion.exe --at-bat --seed 7
```

To score twice on a hit, start a fresh process with seed 6676. Press Space and immediately press X for Ara's single. Once she's safe, press Space to bring up Medica. Press Space again, then X about 0.30 seconds later. The score changes to 1-0 and then 2-0. Press Space after the play to continue with the third batter.

```powershell
.\build\BS2-Pitch-Motion.exe --at-bat --seed 6676
```

To try a walk followed by a home run, start a fresh process with the command below. Tap Right six times and use Space to take four pitches, waiting for each call. Once Ara reaches first, press Space for Medica. Leave the target centered, press Space and swing with X about 0.30 seconds later. Both runners score. Press Space to continue with empty bases and a 2-0 lead.

```powershell
.\build\BS2-Pitch-Motion.exe --at-bat --seed 7
```

To try the reverse order, use seed 169. Take three called strikes with Ara, advance to Medica and walk her using the same controls. Bring up Ara and swing at the same timing. The next batter inherits the 2-0 score and one out.

For a three-run home run or a grand slam, start a fresh process with the seed below. For each walk, tap Right six times, take four pitches and advance to the next batter. Leave the final target centered. Press Space and swing with X about 0.30 seconds later.

| Seed | Walks | Batter | Score after the play |
| ---: | ---: | --- | ---: |
| 169 | 2 | Ara | 3-0 |
| 7 | 3 | Medica | 4-0 |

Press Space once the play finishes. The next batter starts with empty bases and keeps the lead.

To test the new fielding paths, start a fresh process with `.\build\BS2-Pitch-Motion.exe --at-bat --seed 1`. Press Space, then X about 0.30 seconds later. Ara reaches first. Press Space to bring up Medica, then Space to take a pitch. Repeat with seed 3 to see the second baseman recover the ball and get Ara out at first.

For an infield fly, start with seed 25, take two consecutive walks and swing immediately on the next pitch. For a sacrifice fly, start with seed 8954. Press T, Up, T to start with Medica. Swing about 0.30 seconds after delivery for the first out. Take three consecutive walks, then swing with the same timing as Medica. The runner from third scores. Ara stays on first and Medica stays on second in the alternating practice lineup.

To score on walks, take four consecutive walks. For each batter, tap Right six times and press Space for each of the four pitches, waiting for the call between pitches. After each walk, press Space to bring up the next batter. The target returns to center. The third walk loads the bases, the fourth scores a run, and a fifth makes it 2-0 with the bases still loaded.

To play through a single and a double play, start a fresh process with the command below. With the target centered, press Space and immediately press X. Ara beats the throw. After the call, press Space to bring up Medica, then press Space and immediately press X again. The pitcher fields the ball, the second baseman forces Ara out, and the relay beats Medica to first. Press Space to continue with two outs and empty bases.

```powershell
.\build\BS2-Pitch-Motion.exe --at-bat --seed 1184
```

To play a single followed by a walk, use the same seed and opening swing. Once Medica comes up, tap Right six times and use Space to take four pitches, waiting for each call. Watch the runners advance on the minimap. Press Space for the next batter and again for a centered pitch with Medica on first and Ara on second.

To see the two-out decision with the same seed, start a fresh process and take two called strikeouts before swinging. The same pair of hits now ends with a direct throw to first. Seed 5 gives an opening single, seed 46 an opening ground out, and seed 25 a fly out to the third baseman.

## Milestones

**Estimated completion at checkpoint 27: about 25% of the full port and 39% of the batter-game milestone.** These are engineering estimates of implementation and integration effort. The full-port estimate weights all rows below. The batter-game estimate weights the four rows from pitching through match flow, which account for 45% of the full scope. Test case counts measure coverage of individual routines. An entire nine-inning game has yet to pass an end-to-end test.

| Milestone | Share of full port | Estimated complete | What works and what is next |
| --- | ---: | ---: | --- |
| Windows build and original-code verification | 5% | 90% | MSVC builds a standalone executable. Tests run against the APK's ARM library and drive the Windows UI. Clean-machine verification remains. |
| Graphics, startup and menus | 10% | 30% | Sprite decoding, title-state transitions, a menu preview and two batting views work. The menu still needs to launch a match. |
| Pitching and pitch judgment | 8% | 65% | The port reproduces curve geometry, release positions, camera projection, strike-zone checks and ordinary calls. Pitcher AI, delivery animation and live speed modifiers remain. |
| Batting and contact | 6% | 60% | Two batters can take or swing with recovered timing, matchup abilities, original frames and native ball physics. Other roster matchups, bunts and special swings remain. |
| Fielding and baserunning | 16% | 35% | Native C advances up to four runners on a walk and resolves arrivals at each base and home plate. It moves each runner independently on supported home runs, including grand slams, and resolves force outs at second and first on one occupied-base grounder. It also checks return throws and relays on supported singles. The build records fielder decisions, throw timing and runner decisions on fly balls. Other occupied-base hits and runner controls remain open. |
| Rosters, opposing turns and match flow | 15% | 22% | Practice tracks the first-inning score from home runs, sacrifice flies and repeated bases-loaded walks. Singles, strikeouts and one double play carry the correct outs and runners forward or end the half. Full lineups, scoring across innings and opposing turns remain open. |
| Original game modes, saves and progression | 28% | 0% | The currency encoding and optional grant have isolated tests. Playable modes, team progression and save/load integration remain. |
| Audio, input, presentation and release testing | 12% | 0% | Practice uses Windows keyboard and mouse controls. Game audio, final presentation and release compatibility testing remain. |

The next acceptance test is a single with a runner on first. Compare the runner's choice of second or third, throw target, final bases, outs and next pitch with the APK. Opposing turns, inning changes and a complete game remain open.

## Implementation and verification

The Windows gameplay and renderer are C11 using Win32 and GDI. Python extracts the APK data, builds the native targets, and compares their behavior against individual original ARM routines running in Unicorn. The Windows executable runs independently of Python, Unicorn and Android.

After a full build, use the following shortcut to recompile the ball physics and compare every batting trajectory with the local reference data. This skips extraction, live ARM comparisons and the viewer. Run the full verification after changing the APK or extractor.

```powershell
python verify_windows.py --quick-flight
```

The solo home-run comparison covers both batters, three directions and all three starting out counts. It checks 2,916 defense frames and the next pitch after each of 18 plays. The Windows test swings with seed 7 and follows Ara through Medica's first called strike. The Windows score display stands in for the Android celebration. Later variants of the same direction remain unresolved.

The two-run comparison covers 27 plays and 4,932 frames. Nine follow Ara's first group 4 single. Another 18 follow a walk with both batting orders, three directions and all three starting out counts. Each case uses the first home-run variant in its direction. The test checks both runner paths, the minimap, the two score changes and the third batter's first pitch. The Windows viewer also checks both batting orders after a walk.

The three-run and grand slam comparisons cover another 36 plays and 6,552 defense frames. All 81 home-run comparisons together cover 14,400 frames. The viewer supports two or three consecutive walks from empty bases with the alternating lineup. It leaves other routes to those base states unresolved, including a fourth walk and a lineup wrap that repeats the same batter.

Across 100 walks and 4,649 defensive frames, the tests cover all 30 combinations of practice batters and forced runners, including the 16 bases-loaded combinations. They check positions, base occupancy, minimap draws, scores, outs and the next pitch against the APK. The Windows keyboard test takes five walks, then checks a 2-0 score and a called strike for the sixth batter.

The occupied-base test compares six original plays across all three starting out counts, two earlier single variants, different counts and lineup slots. It checks both runner paths, collisions, possession, base occupancy, outs and minimap draws over 280 defensive frames. The Windows input test plays a single followed by the double play and a pitch to the next batter. It also plays the two-out version through the end of the half.

The empty-base fielding comparisons cover 51 outs on throws, 45 safe finishes and 36 catches. Occupied fly balls add 84 plays and 4,752 frames, including 16 early out calls, two scoring tag-ups and 56 next pitches. Earlier tests cover 6,518 original collision calls and 53,906 batted-ball motion updates.

The batting build uses a fixed matchup and a 20 ms display step. Native C generates the batting-view path from the original launch position and velocity. Across 1,232 variants, 950 need only those inputs, 196 also use an extracted fence reflection and 86 use extracted rebound velocities. The original foul verdict remains a build input. The solver matched all 51,442 positions and three additional launches with altered velocities. Arbitrary stadium collisions and random seeds remain open.

For fielding, the build runs the nine original fielder AIs and the batter-runner, collecting their minimap draws, candidate collision inputs, throw timing and each batter's starting position, destination and speed. On supported grounders, Windows moves the runners each tick and checks whether a fielder receives the ball before the forced runner reaches the bag. The stored ending guards against displaying a minimap for a different result. Pursuit and throw generation still run at extraction time. The practice lineup alternates the two batters.

| Location | Contents |
| --- | --- |
| `source/src/` | Native gameplay, projection, graphics and Windows entry points |
| `source/extract_*.py` | Decoders and build-time extraction from the supplied APK |
| `source/test_*.py` | Original-versus-native comparisons and Windows UI checks |
| `verify_windows.py` | Build and verification entry point; detailed results go into `build/` |
| `source/CHECKPOINT-*.md` | Recovery notes, original routine addresses and test boundaries |

The most recent recovery notes cover [occupied fly balls and single patterns](source/CHECKPOINT-27.md), [native ball physics](source/CHECKPOINT-26.md), [three-run homers and grand slams](source/CHECKPOINT-25.md), [home runs after walks](source/CHECKPOINT-24.md), [two-run home runs](source/CHECKPOINT-23.md), [solo home runs](source/CHECKPOINT-22.md), [bases-loaded walks and scoring](source/CHECKPOINT-21.md), [walks and forced advancement](source/CHECKPOINT-20.md), [the double play and two-out throw](source/CHECKPOINT-19.md), [safe at first and the next pitch](source/CHECKPOINT-18.md), [ground outs and native collision](source/CHECKPOINT-17.md), [fielding and the next batter](source/CHECKPOINT-16.md), [ball flight and foul judgment](source/CHECKPOINT-15.md), [swing timing and contact selection](source/CHECKPOINT-14.md), [batter artwork and handedness](source/CHECKPOINT-13.md), and [taken-pitch plate appearances](source/CHECKPOINT-12.md).
