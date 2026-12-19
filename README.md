# Baseball Superstars II for Windows

This project recompiles the Android edition of *Baseball Superstars II* for native 64-bit Windows. The goal is the full offline game, including modes, saves and progression.

**Start from the original main menu.** Build from your own APK and open `Play-Original-Menu.cmd`. [Checkpoint 37](source/CHECKPOINT-37.md) adds persistent Windows saves and verifies early progression in Season and both My League careers. [Checkpoint 36](source/CHECKPOINT-36.md) covers sound, display and the first Exhibition inning.

Click a mode to center it, then click the highlighted name. In Season and My League, click the name box and use the game's on-screen keyboard. Repeated clicks on a letter group cycle through its letters. The bent arrow accepts the name. Click a highlighted choice again to confirm it.

### Saves and controls

**M** toggles sound, **F5** returns to the main menu with the last saved profile and **Esc** exits. The game decides when to save. You may restart at an earlier play or menu. To resume, select the same mode and role. In Exhibition choose **Continue**.

Windows keeps two generations in `%LOCALAPPDATA%\BaseballSuperstarsII`. To back up your progress, close the game and copy both `profile-0.dat` and `profile-1.dat` if present. They contain one shared profile. A second window cannot write to the same profile. If saving fails, fix the disk or folder issue and press **R** to retry before exiting.

### Starting a new Exhibition

1. Click **Exhibition**, click the highlighted name again, then choose **New Game**.
2. Select your team and the CPU team. Use the lower-right arrow for the stadium, super players and game information.
3. Click the field to clear the introduction. Click the bat button at the lower right to swing.
4. After the side changes, click a pitch type, then click a location on the enlarged plate to aim. Click the yellow ring as it fills to stop the pitching meter. Click the field again to dismiss the next batter's introduction.

The window title reports an unavailable audio device or a stopped game. A full nine-inning Exhibition game still needs verification.

**Choose the separate batter game for a complete match.** Open `Play-Batter-Game.cmd` after a full build.

The separate batter game puts you on the visiting team for nine innings. The pitcher chooses a location using the APK's normal-difficulty tables. Click to pitch, then click as the ball reaches the plate to swing, or let it pass. Bat through the nine lineup slots, carry runners and outs into the next appearance, and see the line score after each opposing turn. Tied games go to extra innings. The final screen shows hits, home runs, walks and strikeouts.

This fixed matchup puts Ara and Medica against Celine. Nine defenders and the runners act on the live ball. The view switches from the swing to the stadium for catches, throws and baserunning. Walks use the same runner manager. The CPU plays its half pitch by pitch using the recompiled simulation. The result appears on the inning scoreboard.

## Build and play

Use 64-bit Windows 10 or 11, Visual Studio 2022 C++ Build Tools with the Windows SDK, and Python 3.11. Place your matching APK at `baseball-superstars-ii.apk` in the checkout or pass its path with `--apk`. The build uses FFmpeg to decode the APK's sound files. The commands below install a packaged copy. If `ffmpeg` is already on PATH you can omit `imageio-ffmpeg`. For the original menu and Exhibition path alone, run these commands from the repository root in PowerShell.

```powershell
python -m pip install pyelftools unicorn Pillow imageio-ffmpeg==0.6.0
python verify_windows.py --verify-startup
.\Play-Original-Menu.cmd
```

For additional comparisons of saves, progression and mode unlocks, run `python verify_windows.py --verify-modes`. The tests use private, temporary profiles. See [checkpoint 37](source/CHECKPOINT-37.md) for longer replays.

For both executables and the original gameplay and practice tests, use the following commands.

```powershell
python -m pip install pyelftools unicorn Pillow imageio-ffmpeg==0.6.0
python verify_windows.py
.\Play-Batter-Game.cmd
```

For an APK in a different folder, use `python verify_windows.py --apk "C:\Games\BaseballSuperstarsII.apk"`. The tested APK has SHA-256 `8c5072f3d249752846c176d95e6dea400a0e65a6d9fa511b6dcf9e3ed545a2b4`. The build embeds artwork, batting launch inputs and fielding data from that file. Windows calculates the batting-view flight after contact.

### Separate batter game controls

Double-click `Play-Batter-Game.cmd` or choose **Game** in the pitch browser. Click the field to start a pitch. A second click during delivery swings on button-down. Letting the pitch pass records a take. Click after the result to continue. Open `Play-At-Bat.cmd` or choose **Bat** for practice with manual pitch placement.

| Action | Mouse | Keyboard |
| --- | --- | --- |
| Pitch or continue | Click the field | Space |
| Swing during delivery | Left button down | X |
| Tell runners to return | Press **Return all** | A or Left |
| Restore automatic running | Press **Auto** | S or Down |
| Tell runners to advance | Press **Advance all** | D or Right |
| Target first, second or third | Click **1**, **2** or **3** on the diamond | 1, 2 or 3 |
| Target home plate | Click **H** on the diamond | H or 4 |
| Aim between practice pitches | Click `<` or `>`, or scroll down for left and up for right | A / D or Left / Right |
| Center the practice target | Click **Center** | Home |
| Select a pitch in the browser | Click `<` or `>` | A / D or Left / Right |
| Switch batter and camera in the browser | Click **Camera** | Up / Down |
| Replay a pitch in the browser | Click the field | Space |
| Start a batter game from the browser | Click **Game** | G |
| Start practice from the browser | Click **Bat** | T |
| Return to the pitch browser and reset practice | | T |
| Exit | Window close button | Esc |

Runners start each play on **Auto**. After contact, click a destination on the top-right diamond or use the team buttons along the bottom. A gold underline marks an occupied base. The highlighted button shows the current request. The game decides which runners can respond. Press **Auto** to cancel a pending request and return control to the computer.

During a force play, a command can wait briefly while two runners share a base. The latest request wins. After a dropped catch or a pause at a base, the game can resume automatic running.

The buttons use the same 480x320 coordinates as the menu. Runner buttons and swings act on press. Drag off a practice button before releasing to cancel. Black borders ignore clicks. The original menu executable forwards single-pointer input. Android multitouch and gestures remain open.

<details>
<summary>Practice controls and reproducible fielding plays</summary>

From the centered target, take three pitches for a called strikeout. Space brings up the next batter. For a walk, move the target right six times and take four pitches. The executable opens the pitch browser by default. The practice launcher opens batting practice.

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

</details>

## Recompilation progress

The translator builds all 7,219 sized Thumb functions and 33 ARM virtual-call adapters found in the supported library. That covers 7,252 of 7,329 distinct sized function addresses in its text section. The remaining 77 are ARM runtime routines, including compiler helpers. The host supplies the arithmetic operations used by the tested paths. Generated code counts do not measure how much of the game works.

| Path | Verified behavior |
| --- | --- |
| Original application startup | The JNI entry runs through the return from application initialization. Both tested locales load 24 assets and create or reload three saves. |
| Original menu and Exhibition | The 2,968-frame comparison covers team selection, batting, live fielding, pitching, six outs and the return to batting in the second inning. A second route checks the CPU scoring four runs. The Windows mouse test checks resizing, menu transitions and swing input. |
| Original sound | The build decodes 56 sounds. Windows plays looping music and effects independently. The Exhibition test compares every sound command with the ARM library. |
| Separate batter game | Live opposing turns, defense, base commands, scoring, skipped halves and walk-offs. See [checkpoint 34](source/CHECKPOINT-34.md). |
| My League | Both careers accept a name, play the ninth-inning introduction, choose goals, train and resume. The batter replay finishes the first scheduled game and reloads a 1-0 record. |
| Season and Tournament | Season training, a first game in Chance Play and reloaded standings. Both GBC and International League create brackets and resume saved matchups. The International test supplies a temporary eligible team. |
| Homerun Race and Mission | A temporary Hall of Fame roster reaches the race result and both first missions. A pitching win persisted with 500 G Points, one recorded success and Mission 2 available. Earning Hall of Fame membership through retirement remains unverified. |
| Online features | Match Mode needs a Season team and online registration. The Windows host stays offline and returns to the menu when a connection is required. Online opponents, downloadable events and purchases are unavailable. |

The build records the translation inventory in `translation.json`. The original-menu build writes `boot-coverage.json` and `display-coverage.json` under `build/startup/`. The mode tests add `modes-coverage.json` and the extended tests add `progression-coverage.json` there. The full build uses `build/`.

Game mode now carries the random state from swing selection through batting flight, live defense and the next pitch. The field renderer draws fading ball trails. Across three plays, 264 field frames matched the APK's RGB565 drawing routines using the same scene commands. Other particles, celebrations and the camera transition still need comparison. See [checkpoint 31](source/CHECKPOINT-31.md).

[Checkpoint 32](source/CHECKPOINT-32.md) covers automatic running, manual overrides and three regression tests. The missed catch now produces a force out on Auto. A walk after a fly out advances the runner to second. A single after two fouls and a ball now brings up the next batter.

[Checkpoint 33](source/CHECKPOINT-33.md) adds individual base commands and the original defender alert animation. The missed catch that could strand two runners on first now finishes at all 50 tested input times for each of the six commands. Two inning-ending force plays preserve the original runner records until the side changes.

If an error appears or fielding runs for 12 seconds, click the field or press Space to restore the start of the pitch. This does not award a result.

## Implementation and verification

The Windows application uses C11, Win32, GDI and XAudio2. Python extracts the supplied APK data, builds the native targets and compares behavior against original ARM routines running in Unicorn. The standalone executable runs without Python, FFmpeg, Unicorn or Android. In the separate batter game, only the pitch tables and batter speed inputs remain in the opposing turn's match resource. The 2,016 earlier half-inning recordings are test references.

For live fielding, the build translates the supplied APK’s Thumb routines to C and compiles them with MSVC. The game runs these routines every 20 ms. The build keeps generated source, field data and extracted sprites in the local build directory. See [checkpoint 29](source/CHECKPOINT-29.md) for the verification scope.

The original application build works directly from the supplied APK and needs no gameplay cache. The other targeted commands below use data from a full build.

| Command | What it checks |
| --- | --- |
| `python verify_windows.py --verify-startup` | Compare boot, roster data, save reloads, a complete Exhibition inning and sound requests against ARM. Test audio and the standalone Windows application. |
| `python verify_windows.py --verify-cpu` | Recompiles the shared runtime and checks startup, rosters, CPU pitches, scoring and inning transitions against ARM. Leaves the playable executable in place. |
| `python verify_windows.py --rebuild-game` | Rebuilds the game, translated routines, graphics and artwork, then checks mouse and keyboard runner controls. Reuses the cached plays for the same APK. |
| `python verify_windows.py --runner-games` | Compiles the viewer with a simulated clock and plays 25 games using the most recent field routines and resources. |
| `python verify_windows.py --quick-flight` | Recompiles ball physics and compares all batting paths with the cached reference data. |

The solo home-run comparison covers both batters, three directions and all three starting out counts. It checks 2,916 defense frames and the next pitch after each of 18 plays. The Windows test swings with seed 7 and follows Ara through Medica's first called strike. The Windows score display stands in for the Android celebration. Practice stops on later unverified variants. Game mode runs live defense on these variants.

The two-run comparison covers 27 plays and 4,932 frames. Nine follow Ara's first group 4 single. Another 18 follow a walk with both batting orders, three directions and all three starting out counts. Each case uses the first home-run variant in its direction. The test checks both runner paths, the minimap, the two score changes and the third batter's first pitch. The Windows viewer also checks both batting orders after a walk.

The three-run and grand slam comparisons cover another 36 plays and 6,552 defense frames. All 81 home-run comparisons together cover 14,400 frames. The practice viewer supports two or three consecutive walks from empty bases with the alternating lineup. It leaves other routes to those base states unresolved, including a fourth walk and a lineup wrap that repeats the same batter.

Across 100 walks and 4,649 defensive frames, the tests cover all 30 combinations of practice batters and forced runners, including the 16 bases-loaded combinations. They check positions, base occupancy, minimap draws, scores, outs and the next pitch against the APK. The Windows keyboard test takes five walks, then checks a 2-0 score and a called strike for the sixth batter.

The occupied-base test compares six original plays across all three starting out counts, two earlier single variants, different counts and lineup slots. It checks both runner paths, collisions, possession, base occupancy, outs and minimap draws over 280 defensive frames. The Windows input test plays a single followed by the double play and a pitch to the next batter. It also plays the two-out version through the end of the half.

The empty-base fielding comparisons cover 51 outs on throws, 45 safe finishes and 36 catches. Occupied fly balls add 84 plays and 4,752 frames, including 16 early out calls, two scoring tag-ups and 56 next pitches. Earlier tests cover 6,518 original collision calls and 53,906 batted-ball motion updates.

The practice build uses a fixed matchup and a 20 ms display step. Native C generates the batting-view path from the original launch position and velocity. Across 1,232 variants, 950 need only those inputs, 196 also use an extracted fence reflection and 86 use extracted rebound velocities. The original foul verdict remains a build input. The solver matched all 51,442 positions and three additional launches with altered velocities. Arbitrary stadium collisions and random seeds remain open.

For practice mode, the build runs the nine original fielder AIs and the batter-runner, collecting their minimap draws, candidate collision inputs, throw timing and each batter's starting position, destination and speed. On supported grounders, Windows moves the runners each tick and checks whether a fielder receives the ball before the forced runner reaches the bag. The stored ending guards against displaying a minimap for a different result. Practice uses pursuit and throws recorded at extraction time. The practice lineup alternates the two batters.

| Location | Contents |
| --- | --- |
| `source/src/` | Native gameplay, platform services, projection, graphics and Windows entry points |
| `source/compile_field.py` | Build-time Thumb translation and the generated coverage report |
| `source/android_scope.py` | Java method counts and native declarations in the supplied APK |
| `source/extract_*.py` | Decoders and build-time extraction from the supplied APK |
| `source/test_*.py` | Original-versus-native comparisons and Windows UI checks |
| `source/test_runner_games.c` | Accelerated full games, baserunning and inning changes |
| `verify_windows.py` | Build and verification entry point with detailed results in `build/` |
| `source/CHECKPOINT-*.md` | Recovery notes, original routine addresses and test boundaries |

Earlier recovery notes cover [live defense and stadium rendering](source/CHECKPOINT-29.md), [the full batter game](source/CHECKPOINT-28.md), [occupied fly balls and single patterns](source/CHECKPOINT-27.md), [native ball physics](source/CHECKPOINT-26.md), [three-run homers and grand slams](source/CHECKPOINT-25.md), [home runs after walks](source/CHECKPOINT-24.md), [two-run home runs](source/CHECKPOINT-23.md), [solo home runs](source/CHECKPOINT-22.md), [bases-loaded walks and scoring](source/CHECKPOINT-21.md), [walks and forced advancement](source/CHECKPOINT-20.md), [the double play and two-out throw](source/CHECKPOINT-19.md), [safe at first and the next pitch](source/CHECKPOINT-18.md), [ground outs and native collision](source/CHECKPOINT-17.md), [fielding and the next batter](source/CHECKPOINT-16.md), [ball flight and foul judgment](source/CHECKPOINT-15.md), [swing timing and contact selection](source/CHECKPOINT-14.md), [batter artwork and handedness](source/CHECKPOINT-13.md), and [taken-pitch plate appearances](source/CHECKPOINT-12.md).
