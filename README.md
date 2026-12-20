# Baseball Superstars II for Windows

A native 64-bit Windows port of the Android game. The project is in development. Build it locally from your own copy of the supported APK.

**Open `dist\BaseballSuperstarsII.exe` to play.** The game starts at the original main menu. This single executable contains the game code, graphics, menus and audio. You can copy it to an empty folder on another supported Windows PC. The APK, build tools and test files can stay on the build machine.

## Build on Windows

Use 64-bit Windows 10 or 11, 64-bit Python 3.11 and Visual Studio 2022 Build Tools. Select **Desktop development with C++**, including the x64 MSVC tools and a Windows SDK.

Place your APK in the project folder as `baseball-superstars-ii.apk`. Open PowerShell in that folder and run these commands.

```powershell
python -m pip install -r requirements.txt
python build_windows.py
```

If the APK is elsewhere, use `python build_windows.py --apk "C:\Games\BaseballSuperstarsII.apk"` for the build step. The build checks the file before translating it. The supported APK has SHA-256 `8c5072f3d249752846c176d95e6dea400a0e65a6d9fa511b6dcf9e3ed545a2b4`.

The first build compiles the entire translated game. Later builds reuse the compiled object when its inputs and contents match. Close the game before rebuilding. A failed build leaves the previous executable in place.

## Play

Use the left mouse button for the original touchscreen controls. Click a mode to center it, then click the highlighted name to open it.

- To start **Exhibition**, choose **New Game**, select both teams and use the lower-right arrow to advance. Click the field to dismiss introductions.
- To **bat**, click the bat button at the lower right to swing.
- To **pitch**, choose a pitch, click the enlarged plate to aim and click the yellow ring to stop the meter.
- To **enter a name**, click the name box in Season or My League. Repeated clicks on a letter group cycle through the letters. The bent arrow accepts the name.

| Key | Action |
| --- | --- |
| M | Toggle sound |
| F5 | Return to the menu with the last saved profile |
| Esc | Exit |
| R | Retry a failed save after fixing the disk or folder problem |

### Saves

The game saves at its own checkpoints. To resume, select the same mode and role. In Exhibition, choose **Continue** to pick up at the saved half-inning. When a game ends, click through the scoreboard and results screen to return to the menu. After a completed game, **Continue** opens team selection.

Windows stores progress separately in `%LOCALAPPDATA%\BaseballSuperstarsII`. Replacing the executable keeps your saves. To back up progress or move it to another PC, close the game and copy both `profile-0.dat` and `profile-1.dat` if present. They are two generations of one profile. Only one running game can use a profile at a time.

## Current playability

| Mode | Verified so far |
| --- | --- |
| Exhibition | A complete game through the top of the ninth, with batting, pitching, fielding, pitcher changes, saves, final results and earned G Points after a restart |
| My League | Both career introductions, goals, training and reloading. The batter route also completes the first scheduled game and reloads the standings. |
| Season | Team setup, training, first scheduled game in Chance Play, saved standings and earned points |
| Tournament | GBC and International League brackets, first innings and saved matchups |
| Homerun Race | Ten attempts through the results screen |
| Mission | First batting and pitching missions, a pitching victory, saved points and the next mission becoming available |

The home team led after the top of the ninth in the tested Exhibition game. A bottom-of-the-ninth finish, extra innings, full seasons, career retirement and tournament finals still need verification. The tests for International League, Homerun Race and Mission use temporary profiles that meet the prerequisites. The playable game keeps its normal unlock requirements. Online Match, purchases and downloadable events are unavailable.

## Development

`src/` contains the Windows host and runtime. `tools/` translates the ARM game and packages resources. `tests/` compares the Windows implementation with the supplied ARM library. See [checkpoint 39](docs/CHECKPOINT-39.md) for the full Exhibition replay, performance measurements and verification commands.

Keep the APK and local builds private. The repository provides the code for building the game. The executable includes resources from your copy of the APK.
