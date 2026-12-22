# Checkpoint 44 | Extra innings and full Tournament openers

The Windows game completed both Tournament opening games from the first pitch through results. Exhibition reached the bottom of the ninth and went as far as the twelfth. This checkpoint adds tests and playing instructions. The standalone executable and save format are unchanged.

## Exhibition

Choose **Menu** and then **Auto Play** during an Exhibition game. The game charges 100 G Points when you confirm. To resume manual play, click **Stop** and confirm **Yes**. Wait for the field to return before quitting. In the tenth-inning test, quitting at the confirmation prompt would have kept the first-inning save even though the fee was already spent.

Each funded run started from an independent copy of the same 3,000-point grant from the Windows shop. Shifting the opening taps changed the games. All four finished at 2,900 points. A separate zero-balance run dismissed the insufficient-points notice and returned to batting.

| Final inning | Dragons vs Seamews | What the test covers |
| --- | --- | --- |
| 9 | 6-5 | The home team bats in the ninth and makes the third out |
| 10 | 1-2 | Stop at 1-1 with one out, restart, bat and pitch through a walk-off loss |
| 11 | 4-3 | Break a tie in the eleventh and defend the lead |
| 12 | 6-7 | Walk-off loss after three extra innings |

Seven visits matched the ARM library across 5,965 frames and 133 taps. The comparisons include RGB565 pixels, sound requests and profile contents. The offline grant runs separately on Windows. After the manual finish, Continue opened team selection and left the finished match file intact.

## Tournament

The opening games use normal controls throughout. A test-only function reads and resets entry coverage for each frame. The input driver watches the game's drawing routines to recognize the scoreboard, player information and pitching or batting controls. It sends taps and records them for replay. It does not change guest memory or advance the score. The driver always swings at the same point in the pitch sequence and cycles through six pitch selections. The lopsided losses reflect those scripted inputs.

| Opening matchup | Windows frames | Taps | G Points before | After restart |
| --- | ---: | ---: | ---: | ---: |
| Dragons 0-19 Lions in GBC | 25,630 | 796 | 3,000 | 3,104 |
| Korea 44-0 All Stars in International League | 35,473 | 1,078 | 4,717 | 4,821 |

GBC started from a newly created Season team. International League used the All Stars unlock earned in the [Season replay](CHECKPOINT-40.md). Each game checks the scoreboard at half-inning changes and the final result. A snapshot of the game's save at the start of the ninth allowed a separate return visit without interrupting the full game.

Six return visits matched ARM across 1,788 frames. Each competition reopened in the top of the ninth with the saved score. Reopening the finished game showed the elimination bracket. Confirmation removed the Tournament file. The next launch showed a fresh competition, the same 104-point reward and a byte-for-byte unchanged Season file.

## Standalone checks

A separate real-time Windows run used the balance bar to add 3,000 points, started Exhibition, stopped Auto Play and closed the process. Continue restored the third inning at 1-0 with one out and 2,900 points. Separate copies of the finished Tournament profiles also passed elimination and a second launch in the standalone executable. Each test ran with only the executable in its game folder.

## Scope and reproduction

The two full Tournament games ran on Windows. The ARM comparisons here cover the return visits. The optional `--arm` flag replays the entire recorded game against ARM and takes longer. The title routes in [checkpoint 40](CHECKPOINT-40.md) and [checkpoint 42](CHECKPOINT-42.md) still use prepared ninth innings. A championship won by playing every inning remains unverified.

Run from the repository root with the supported APK. The International League command first plays through Season. These checks use private profiles.

```powershell
python -m pip install -r tests/requirements.txt
python build_windows.py --verify
python tests/test_autoplay.py baseball-superstars-ii.apk build/game
python tests/test_tournament_games.py baseball-superstars-ii.apk build/game
python tests/test_tournament_games.py baseball-superstars-ii.apk build/game --international
```
