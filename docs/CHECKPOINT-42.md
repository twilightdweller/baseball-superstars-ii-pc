# Checkpoint 42 | International League

Season and Tournament both reach the International League title. Each branch starts with a separate copy of the progress earned by winning Season in [checkpoint 40](CHECKPOINT-40.md).

## Season

All Stars beat Dominica, the US and Korea in Chance Play. A separate run from the same semifinal lost to the US 3-2 in eleven innings. After the win over Korea the balance rose from 4,720 to 5,720 G Points. The team set new goals and returned after a restart to year two, game 1 of 45, with 94,500 in team funds and the saved points.

## Tournament

The ARM simulator prepares the ninth inning of each actual saved matchup. Each win advances the bracket through the game's normal controls. The series bonuses are separate from the points earned during play.

| Opponent | Result | Bonus | Balance after win |
| --- | --- | ---: | ---: |
| Korea | 2-0 | 1,000 | 5,787 |
| US | 5-4 | 1,500 | 7,371 |
| Venezuela | 5-4 | 2,000 | 9,439 |

Alternate pitches in the final produced a 7-5 walk-off loss and a 5-5 tie that resumed in the tenth. Winning and losing both cleared the finished bracket and preserved the independent Season save. Winning unlocked Venezuela. Reopening Tournament after collecting the award started a new competition with 9,439 points.

## Championship crash

Confirming the winning bracket previously stopped at the stack check. The English notification requires 110 bytes including its terminator. Its local buffer had room for 100. The translator now checks the expected layout of this specific function, expands its stack frame to fit the formatter's 1,024-byte limit and moves the saved guard accordingly. The guard check still runs.

The game saves the final before displaying the notice. A player with that saved victory can reopen Tournament, confirm the bracket and collect the award. A separate Windows executable test recovered the win from 7,439 points, confirmed the reward and unlock, closed the program and reopened the tournament selection screen. A second profile verified the year-two Season screen and balance in the executable.

## Verification

| Route | Visits | Frames | Taps |
| --- | ---: | ---: | ---: |
| Season | 5 | 7,893 | 415 |
| Tournament | 12 | 10,027 | 256 |
| Total beyond the Season prerequisite | 17 | 17,920 | 671 |

The replays compare RGB565 frames, platform calls and profile data. The ARM test host provides separate scratch space at the championship formatter only when the message exceeds 100 bytes. This lets the comparison proceed past the original buffer limit. The Android library on disk stays unchanged. Both sides use the same platform responses. The tests do not cover every inning of Tournament or final Android display composition.

Run from the repository root with the supported APK. The replay first regenerates the Season prerequisite on Windows and uses private profiles for the comparisons.

```powershell
python -m pip install -r tests/requirements.txt
python build_windows.py --verify
python tests/test_international.py baseball-superstars-ii.apk build/game
```
