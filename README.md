# Baseball Superstars II for Windows

<a href="https://recomplauncher.com"><picture><source media="(prefers-color-scheme: dark)" srcset="https://recomplauncher.com/assets/press/launcher/badge-light.svg"><img alt="Get it on RecompLauncher" src="https://recomplauncher.com/assets/press/launcher/badge-dark.svg" height="48"></picture></a>

A native 64-bit Windows port built locally from your own copy of the supported Android APK. The project is in development.

## Play using the launcher

Download the **Windows-x64.zip** from the [latest release](https://github.com/twilightdweller/baseball-superstars-ii-pc/releases/latest) for 64-bit Windows 10 or 11. Compare the ZIP's SHA-256 with the release notes using `Get-FileHash .\BaseballSuperstarsII-*-Windows-x64.zip` in PowerShell. Extract the ZIP and open **BaseballSuperstarsII-Launcher.exe**. The launcher is unsigned, so [Windows SmartScreen](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/smartscreen-reputation) may show a warning.

If the launcher finds your existing game, click **Play**. For a new installation, follow these steps.

1. Drag your APK onto the launcher or click **Browse**. You can also put `baseball-superstars-ii.apk` beside the launcher for automatic selection.
2. Optionally select **Create a desktop shortcut**. Click **Install and play**.
3. Allow 2 GB of free space and keep the launcher open. Setup and rebuilds need internet access to download about 240 MB of tools. The launcher checks each archive's size and SHA-256 against the [tool manifest](launcher/packages.txt) before extracting it. Your APK stays on your PC.

The launcher builds a standalone game in `%LOCALAPPDATA%\Programs\BaseballSuperstarsII\BaseballSuperstarsII.exe` and removes its temporary tools. Play offline from the launcher, the shortcut or the installed executable. Nothing else needs to stay beside the game.

The launcher prefers the installed copy over a game beside it. **Game folder** shows which copy it will start. **Open saves** opens the separate profile folder. To install a newer launcher build, open the new launcher, select **Rebuild**, choose the same APK and install again. Close the game before rebuilding. A failed download or build leaves the previous game in place.

The supported APK is 19,303,824 bytes. Its CRC32 is `9c8b715e` and its SHA-256 is `8c5072f3d249752846c176d95e6dea400a0e65a6d9fa511b6dcf9e3ed545a2b4`.

### Using RecompLauncher

To use the ZIP as a local build in [RecompLauncher](https://recomplauncher.com), extract it to a writable folder. In **Settings > Developers**, enable **Developer tools**, choose **Add a build** and select the folder containing `recomplauncher.json`.

Choose **Set Up**, select your APK and enable **Download temporary build tools**. Allow 2 GB free for the build. **Play** then opens the game directly. You can start muted or toggle sound with **M**.

RecompLauncher keeps the game and a private copy of the APK for rebuilds in `recompdata\game`. **Open Saves Folder** opens `recompdata\saves`. Standalone saves stay separate. To bring them over, close both games, back up your saves and copy the existing `profile-0.dat` and `profile-1.dat` files from `%LOCALAPPDATA%\BaseballSuperstarsII` into the empty saves folder before playing. Keep `recompdata` private.

## Build from source

### Launcher

This repository contains source code. To make the launcher, use 64-bit Python 3.11 with Pillow and the .NET Framework C# compiler on Windows.

```powershell
python -m pip install "Pillow>=10.1"
python build_launcher.py
```

This produces `dist\BaseballSuperstarsII-Launcher.exe`, a Windows release ZIP and its SHA-256 checksum. The ZIP contains the launcher, `recomplauncher.json` and the license. The standalone launcher works on its own. Building the launcher requires no APK.

### Direct game build with Visual Studio

Use 64-bit Windows 10 or 11, 64-bit Python 3.11 and Visual Studio 2022 Build Tools. Select **Desktop development with C++**, including the x64 MSVC tools and a Windows SDK.

Place your APK in the project folder as `baseball-superstars-ii.apk`. Open PowerShell in that folder and run these commands.

```powershell
python -m pip install -r requirements.txt
python build_windows.py
```

If the APK is elsewhere, use `python build_windows.py --apk "C:\Games\BaseballSuperstarsII.apk"` for the build step. Open **`dist\BaseballSuperstarsII.exe`** to play this build directly.

The first build compiles the entire translated game. Later builds reuse the compiled object when its inputs and contents match. Close the game before rebuilding. A failed build leaves the previous executable in place.

## Play

Use the left mouse button for the original touchscreen controls. Click a mode to center it, then click the highlighted name to open it.

- To start **Exhibition**, choose **New Game**, select both teams and use the lower-right arrow to advance. Click the field to dismiss introductions.
- To simulate part of an **Exhibition** game, choose **Menu** and then **Auto Play**. It costs 100 G Points. Use the arrows to adjust the speed. To take over or save your place, click **Stop**, confirm **Yes** and wait for the field to return before closing the game.
- To **bat**, click the bat button at the lower right to swing.
- To **pitch**, choose a pitch, click the enlarged plate to aim and click the yellow ring to stop the meter.
- To **enter a name**, click the name box in Season or My League. Repeated clicks on a letter group cycle through the letters. The bent arrow accepts the name.
- To **add G Points**, click the balance at the top right or open **G Points Shop**. Select 3,000, 17,500, 40,000, 135,000 or 250,000 to add that amount to your local profile for free. The game caps the balance at 999,999. **Back** closes the panel without adding points.
- For **one-time unlocks** in My League or Season, open **Item** and then **Special Item**. Click an icon once to unlock it for free. Heroes and Agent apply across modes. Other items belong to the current career or Season save. The separate **G Point Item** shop still spends G Points.

| Key | Action |
| --- | --- |
| M | Toggle sound |
| F5 | Return to the menu with the last saved profile |
| Esc | Exit |
| R | Retry a failed save after fixing the disk or folder problem |

### Saves

The game saves at its own checkpoints. To resume, select the same mode and role. In Exhibition, choose **Continue** to pick up at the saved half-inning. When a game ends, click through the scoreboard and results screen to return to the menu. After a completed game, **Continue** opens team selection.

In Season, select **Season** again to resume the schedule or playoff bracket. Some achievement rewards appear when you next visit the main menu. In Tournament, both GBC and International League resume the saved matchup. Winning the title or being eliminated clears the bracket and keeps your earned G Points. If an older build stopped on the International League title, reopen Tournament and confirm the saved victory to collect the reward.

In My League, a dismissal can come with an offer to continue for **10,000 G Points**. If you need points, choose **Yes** to visit the store, select an amount, then click the stadium and confirm the offer. Declining ends that career. The offer can appear again in later years.

If My League offers Hall of Fame registration at retirement, it costs **30,000 G Points**. The ending bonus counts toward the fee. If you need more points, select **Yes** to go to the store, choose an amount, then click the stadium scene to return to the registration prompt. After registering, dismiss the unlock notice and let the game return to the menu before closing it. The registered player can enter Mission Mode. Registered batters can also enter Homerun Race.

Standalone installations store progress in `%LOCALAPPDATA%\BaseballSuperstarsII`. RecompLauncher uses `recompdata\saves`. Replacing the executable keeps your saves. To back up progress or move it to another PC, close the game and copy both `profile-0.dat` and `profile-1.dat` if present. They are two generations of one profile. Only one running game can use a profile at a time.

## Current playability

| Mode | Verified so far |
| --- | --- |
| Exhibition | A complete game with manual controls, pitcher changes and saved rewards. Auto Play covers the bottom of the ninth and extra innings through the twelfth, including a tenth-inning restart and manual finish. |
| My League | Both roles from a new profile through 11 seasons, retirement and Hall of Fame registration. Each played 495 scheduled games. The batter also played five postseason games. |
| Season | All 45 games in Chance Play, a seven-game championship, the All Stars unlock, an International League title, an 11-inning elimination and year two with saved rewards |
| Tournament | GBC title through every inning, including a ten-inning semifinal and a restart after the final. Both competitions also cover elimination and ninth-inning saves. A separate International League title test covers the Venezuela unlock. |
| Homerun Race | Ten attempts with a registered My League batter, results and earned points after a restart |
| Mission | Two batting wins and one pitching win. Both paths reopen with the next mission unlocked and the earned points saved. |

The Season run starts from a blank profile and earns access to All Stars through play. The GBC run reopens at inning breaks and uses regular batting, pitching and substitution controls. The International League title test uses the game's simulator to reach the ninth inning of each round. The My League careers use the free G Points menu twice each. Both players accepted five offers to continue before retiring. A shorter retirement test also covers an earlier ending with prepared statistics.

## Known limitations

- Online Match, real-money purchases, online gifts and downloadable events are unavailable.
- An International League Tournament title with every inning played manually remains unverified.

## Reporting a problem

[Open an issue](https://github.com/twilightdweller/baseball-superstars-ii-pc/issues/new) with your Windows version, release version, steps to reproduce the problem and the exact error message or a screenshot. For setup failures, include the APK's SHA-256 and the step where setup stopped. Keep your APK and saves private.

## Development

`launcher/` contains the Windows installer. `src/` contains the Windows host and runtime. `tools/` translates the ARM game and packages resources. `tests/` compares the Windows implementation with the supplied ARM library.

- [Checkpoint 49](docs/CHECKPOINT-49.md) covers RecompLauncher setup, direct play and the Windows release ZIP.
- [Checkpoint 48](docs/CHECKPOINT-48.md) covers the standalone launcher and portable Windows build.
- [Checkpoint 47](docs/CHECKPOINT-47.md) covers a full GBC championship, three series bonuses and a new tournament after restart.
- [Checkpoint 46](docs/CHECKPOINT-46.md) covers both My League careers, annual test saves and Mission progress.
- [Checkpoint 45](docs/CHECKPOINT-45.md) covers free Special Items and both My League careers through year one.
- [Checkpoint 44](docs/CHECKPOINT-44.md) covers Exhibition extra innings and complete Tournament opening games.
- [Checkpoint 43](docs/CHECKPOINT-43.md) covers the offline G Points shop.
- [Checkpoint 42](docs/CHECKPOINT-42.md) covers International League.
- [Checkpoint 41](docs/CHECKPOINT-41.md) covers retirement and Hall of Fame registration.
- [Checkpoint 40](docs/CHECKPOINT-40.md) covers Season, My League and GBC.
- [Checkpoint 39](docs/CHECKPOINT-39.md) covers Exhibition and performance measurements.

## License

You can fork, modify and redistribute this project's original code and documentation under the [MIT License](LICENSE). Keep the copyright and license notices with copies or substantial portions of the project.

The license excludes the original game, its APK, translated game code and extracted assets. Third-party tools retain their own licenses. Keep your APK and locally built game private.
